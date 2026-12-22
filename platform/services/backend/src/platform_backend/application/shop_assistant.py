"""The owner's assistant: one question about the open screen or the whole business.

The server reads the facts itself (assistant_facts.py) and passes them to the model as data. The
model may look a few more things up with four of the ten business tools, all read-only, through
the same executor, run and role checks every agent uses. It cannot write anything.

Each question is an ordinary agent run in the owner's own conversation, like the questions of
owner_assistant.py: it is audited, and it never appears in the customer inbox, which lists only
conversations that have a customer.
"""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol
from uuid import UUID, uuid4

from platform_backend.agents.owner_prompt import (
    ORDER_STATUS_NAMES,
    OWNER,
    REPLY_SCHEMA,
    SCREEN_NAMES,
)
from platform_backend.agents.provider import LLMProvider, ProviderFailure
from platform_backend.application.assistant_facts import SCREEN_LINKS, FactsReader, Link, redact
from platform_backend.application.assistant_screens import Screen, resolve_screen
from platform_backend.application.sales_summary import plain
from platform_backend.domain.context import AgentRole, ExecutionContext, PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.domain.models import OrderStatus
from platform_backend.repositories.postgres import PostgresDatabase, PostgresRepository
from platform_backend.security.policy import require_owner
from platform_backend.tools.contracts import TOOL_INPUTS, ToolResult

MAX_QUESTION = 1000
MAX_ANSWER = 4000
RUN_SECONDS = 90
# No new model call starts after this, so the last one still fits into RUN_SECONDS.
LAST_CALL_SECONDS = 55
MAX_MODEL_CALLS = 5
EARLIER_TURNS = 6
MAX_LINKS = 3
MAX_SERIES = 100

# The only tools offered, with the role the executor allows each one to.
READ_TOOLS = {
    "find_product": AgentRole.CONSULTANT,
    "check_inventory": AgentRole.CONSULTANT,
    "get_sales_report": AgentRole.ANALYTICS,
    "forecast_sales": AgentRole.ANALYTICS,
}
SALES_TOOLS = frozenset({"get_sales_report", "forecast_sales"})


class Executor(Protocol):
    def execute(
        self, tool_name: str, payload: dict[str, Any], context: ExecutionContext
    ) -> ToolResult: ...


@dataclass(frozen=True)
class AssistantAnswer:
    answer: str
    thread_id: UUID
    screen: Screen
    links: tuple[Link, ...]
    tools: tuple[str, ...]
    data_through: date | None
    latency_ms: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "thread_id": str(self.thread_id),
            "screen": self.screen.key,
            "links": [link.as_dict() for link in self.links],
            "tools": list(self.tools),
            "data_through": self.data_through.isoformat() if self.data_through else None,
            "latency_ms": self.latency_ms,
        }


@dataclass
class _Run:
    """What one question needs after its facts are read and it has been recorded."""

    id: UUID
    message_id: UUID
    correlation_id: UUID
    thread_id: UUID
    deadline: datetime
    links: dict[str, Link]
    data_through: date | None
    payload: dict[str, Any]
    tools: list[str]
    model_calls: int = 0


class ShopAssistant:
    def __init__(
        self,
        database: PostgresDatabase,
        provider: LLMProvider,
        executor: Executor,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._database = database
        self._provider = provider
        self._executor = executor
        self._clock = clock

    def ask(
        self,
        principal: PrincipalContext,
        question: str,
        *,
        path: str = "/",
        locale: str = "ru",
        thread_id: UUID | None = None,
        channel_connected: Callable[[str], bool] = lambda _: False,
    ) -> AssistantAnswer:
        text = question.strip()
        if not text or len(text) > MAX_QUESTION or "\x00" in text:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Question must be 1-1000 characters")
        started = time.monotonic()
        screen = resolve_screen(path)
        with self._database.transaction(principal.business_id) as repository:
            require_owner(principal, repository)
            run = self._prepare(
                principal, repository, text, screen, locale, thread_id, channel_connected
            )
        try:
            answer, refs = self._converse(principal, run, started)
        except Exception as error:
            kind = error.kind.value if isinstance(error, ProviderFailure) else "ASSISTANT_FAILED"
            self._finish(principal, run, screen, None, kind)
            if isinstance(error, ProviderFailure):
                raise DomainFailure(
                    ErrorCode.DEPENDENCY_UNAVAILABLE, "The assistant is unavailable", detail=kind
                ) from error
            raise
        self._finish(principal, run, screen, answer, "ANSWERED")
        return AssistantAnswer(
            answer,
            run.thread_id,
            screen,
            _links(refs, run.links, screen),
            tuple(run.tools),
            run.data_through,
            int((time.monotonic() - started) * 1000),
        )

    # -- before the model ------------------------------------------------------------------------

    def _prepare(
        self,
        principal: PrincipalContext,
        repository: PostgresRepository,
        question: str,
        screen: Screen,
        locale: str,
        thread_id: UUID | None,
        channel_connected: Callable[[str], bool],
    ) -> _Run:
        now = self._clock()
        reader = FactsReader(principal, repository, now, channel_connected)
        open_order = screen.record_id if screen.record == "order" else None
        language = locale if locale in SCREEN_NAMES else "en"
        last = reader.sales.last
        thread = self._own_thread(principal, repository, thread_id)
        payload: dict[str, Any] = {
            "question": redact(question),
            "interface_language": language,
            "names": {
                "screens": SCREEN_NAMES[language],
                "order_statuses": ORDER_STATUS_NAMES[language],
            },
            "screen": {
                "name": screen.key,
                "open_record": screen.record,
                "data": reader.screen(screen),
            },
            "business": reader.business(),
            "named_orders": reader.orders_named_in(question, open_order),
            "shop_rules": reader.rules(question, screen),
            "earlier_turns": self._earlier_turns(repository, thread, screen),
            "forecast_as_of": reader.forecast_as_of(),
        }
        payload["links"] = {
            ref: SCREEN_LINKS.get(ref, f"the {link.target} with this ref")
            for ref, link in reader.links.items()
        }
        if thread is None:
            thread = uuid4()
            repository.insert_owner_conversation(thread, principal.subject_id)
        run = _Run(
            uuid4(),
            uuid4(),
            uuid4(),
            thread,
            datetime.now(UTC) + timedelta(seconds=RUN_SECONDS),
            reader.links,
            last,
            payload,
            [],
        )
        repository.insert_message(
            run.message_id,
            thread,
            repository.owner_dashboard_integration(),
            f"owner-chat:{run.message_id}",
            "INBOUND",
            question,
            "PROCESSING",
            run.correlation_id,
        )
        repository.insert_agent_run(
            run.id,
            run.message_id,
            AgentRole.ANALYTICS.value,
            run.deadline,
            {"mode": "OWNER_CHAT", "screen": screen.as_metadata()},
            mode="SINGLE",
            reason_code="OWNER_CHAT",
        )
        return run

    @staticmethod
    def _own_thread(
        principal: PrincipalContext, repository: PostgresRepository, thread_id: UUID | None
    ) -> UUID | None:
        """The chat to go on with; one that is not this owner's starts a new chat instead."""
        row = repository.get_conversation(thread_id) if thread_id else None
        return thread_id if row and row["owner_user_id"] == principal.subject_id else None

    @staticmethod
    def _earlier_turns(
        repository: PostgresRepository, thread: UUID | None, screen: Screen
    ) -> list[dict[str, Any]]:
        if thread is None:
            return []
        turns = []
        for row in repository.facts.owner_thread(thread, EARLIER_TURNS):
            asked_on = (row["metadata"] or {}).get("screen") or {}
            record = asked_on.get("record_id")
            # An answer about a customer's record may name the customer, so it is passed on
            # only while the same record is open.
            hidden = record is not None and record != screen.as_metadata()["record_id"]
            turns.append(
                {
                    "asked_on": asked_on.get("key"),
                    "question": redact(row["question"]),
                    "answer": "(about another record that is not open now)"
                    if hidden
                    else redact(row["answer"])[:1500],
                }
            )
        return turns

    # -- the model -------------------------------------------------------------------------------

    def _converse(
        self, principal: PrincipalContext, run: _Run, started: float
    ) -> tuple[str, list[str]]:
        schemas = {
            name: TOOL_INPUTS[name].model_json_schema()
            for name in READ_TOOLS
            if run.data_through is not None or name not in SALES_TOOLS
        }
        results: list[dict[str, Any]] = []
        while True:
            run.model_calls += 1
            may_look_up = (
                run.model_calls < MAX_MODEL_CALLS
                and time.monotonic() - started < LAST_CALL_SECONDS
            )
            payload = {**run.payload, "tool_results": results}
            if may_look_up:
                reply = self._provider.invoke_with_tools(
                    system_prompt=OWNER.content, payload=payload, tools=schemas, schema=REPLY_SCHEMA
                )
            else:
                payload["note"] = "No more lookups: answer from what is here."
                reply = self._provider.invoke_structured(
                    system_prompt=OWNER.content, payload=payload, schema=REPLY_SCHEMA
                )
            proposal = reply.proposal
            if proposal.get("decision") != "CALL_TOOL":
                return _checked(proposal)
            if not may_look_up:
                raise DomainFailure(ErrorCode.DEPENDENCY_UNAVAILABLE, "The assistant had no answer")
            name, arguments = proposal.get("tool_name"), proposal.get("tool_arguments")
            if name not in schemas or not isinstance(arguments, dict):
                results.append({"tool": str(name)[:60], "error": "This tool is not available."})
                continue
            results.append(self._look_up(principal, run, name, arguments))

    def _look_up(
        self, principal: PrincipalContext, run: _Run, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        role = READ_TOOLS[name]
        with self._database.transaction(principal.business_id) as repository:
            repository.set_run_active_agent(run.id, role.value)
        result = self._executor.execute(
            name,
            arguments,
            ExecutionContext(
                principal, role, run.id, run.correlation_id, "owner-chat-1", run.deadline
            ),
        )
        run.tools.append(name)
        view: dict[str, Any] = {"tool": name, "arguments": arguments}
        if result.error is not None:
            detail = f" ({result.error.detail})" if result.error.detail else ""
            return {**view, "error": f"{result.error.safe_message}{detail}"}
        return {**view, "data": _with_total(result.data or {})}

    # -- after the model -------------------------------------------------------------------------

    def _finish(
        self,
        principal: PrincipalContext,
        run: _Run,
        screen: Screen,
        answer: str | None,
        outcome: str,
    ) -> None:
        with self._database.transaction(principal.business_id) as repository:
            repository.update_agent_run(
                run.id,
                status="FAILED" if answer is None else "SUCCEEDED",
                active_agent=AgentRole.ANALYTICS.value,
                metadata={
                    "mode": "OWNER_CHAT",
                    "screen": screen.as_metadata(),
                    "tools": run.tools,
                    "prompt": f"{OWNER.prompt_id}:{OWNER.version}",
                },
                step_count=run.model_calls,
                handoff_count=0,
                reason_code=outcome,
            )
            repository.update_message_status(
                run.message_id, "FAILED" if answer is None else "PROCESSED"
            )
            if answer is not None:
                repository.insert_message(
                    uuid4(),
                    run.thread_id,
                    None,
                    None,
                    "OUTBOUND",
                    answer,
                    "DELIVERED",
                    run.correlation_id,
                )


def _checked(proposal: dict[str, Any]) -> tuple[str, list[str]]:
    answer = proposal.get("response")
    text = _plain_text(answer) if isinstance(answer, str) else ""
    if not text:
        raise DomainFailure(ErrorCode.DEPENDENCY_UNAVAILABLE, "The assistant did not answer")
    refs = proposal.get("evidence_refs")
    chosen = refs if isinstance(refs, list) else []
    return text[:MAX_ANSWER], [ref for ref in chosen if isinstance(ref, str)]


def _plain_text(text: str) -> str:
    """The panel shows plain text, so Markdown emphasis and headings lose their marks."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE).strip()


def _links(refs: list[str], known: dict[str, Link], screen: Screen) -> tuple[Link, ...]:
    """Links the model picked from the offered ones, without the place the owner is already at."""
    status = screen.filters.get("status")
    here = {
        ("orders", OrderStatus.NEEDS_ATTENTION.value): "orders_waiting",
        ("products", "low"): "products_low",
        ("products", "out"): "products_out",
    }.get((screen.key, status or ""), screen.key)
    chosen: list[Link] = []
    for ref in refs:
        link = known.get(ref)
        if link is None or link in chosen or link.target == here:
            continue
        if link.id is not None and link.id == screen.record_id:
            continue
        chosen.append(link)
    return tuple(chosen[:MAX_LINKS])


def _with_total(data: dict[str, Any]) -> dict[str, Any]:
    """A sales report with its sum, so the model never adds up a long series itself."""
    series = data.get("series")
    if "target_definition" not in data or not isinstance(series, list) or "cutoff" not in data:
        return data
    totals: dict[str, Decimal] = {}
    try:
        for point in series:
            currency = str(point["currency"])
            totals[currency] = totals.get(currency, Decimal(0)) + Decimal(point["value"])
    except (KeyError, TypeError, InvalidOperation):
        return data
    view = {**data, "total": {currency: plain(total) for currency, total in totals.items()}}
    if len(series) > MAX_SERIES:
        view["series"] = "too long to list; ask for WEEK or MONTH if the split matters"
    return view


def shop_assistant(database: PostgresDatabase) -> ShopAssistant:
    """The live assistant: the configured LLM provider and the shared tool executor."""
    from platform_backend.agents.provider import DevModelConfig, provider_from_environment
    from platform_backend.channels.wiring import tool_executor

    config = DevModelConfig.from_environment()
    # Answers in Russian and Kazakh take more tokens than an agent's short decision.
    provider = provider_from_environment(
        replace(
            config,
            max_output_tokens=max(config.max_output_tokens, 2048),
            timeout_seconds=min(config.timeout_seconds, 20.0),
            max_retries=min(config.max_retries, 1),
        )
    )
    return ShopAssistant(database, provider, tool_executor(database))
