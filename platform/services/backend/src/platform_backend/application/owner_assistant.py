"""The owner asks the Analytics agent a question from the Reports screen.

The question runs as a normal agent run in the owner's own conversation (not shown in the
customer inbox), so the executor's run, role and owner checks apply unchanged. The agent is
told where the sales history ends: the demo data stops in the past, and a forecast or report
"for this month" would otherwise ask for days that have no data.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import uuid4

from platform_backend.agents.contracts import AgentOutcome
from platform_backend.agents.runtime import SpecialistRequest
from platform_backend.domain.context import AgentRole, ExecutionContext, PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.security.policy import require_owner
from platform_backend.tools.contracts import ToolResult

MAX_QUESTION = 1000
RUN_SECONDS = 90


class Executor(Protocol):
    def execute(self, name: str, arguments: Any, context: ExecutionContext) -> ToolResult: ...


class Agent(Protocol):
    def run(self, request: SpecialistRequest) -> AgentOutcome: ...


class RecordingExecutor:
    """Passes each tool call through and remembers its name, for the answer's 'tools used'."""

    def __init__(self, inner: Executor) -> None:
        self._inner = inner
        self.names: list[str] = []

    def execute(self, name: str, arguments: Any, context: ExecutionContext) -> ToolResult:
        self.names.append(name)
        return self._inner.execute(name, arguments, context)


@dataclass(frozen=True)
class OwnerAnswer:
    answer: str
    status: str
    tools: tuple[str, ...]
    data_through: str
    latency_ms: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "status": self.status,
            "tools": list(self.tools),
            "data_through": self.data_through,
            "latency_ms": self.latency_ms,
        }


def data_note(last: str, next_day: str) -> str:
    return (
        f"[Data note for the analyst: confirmed sales history is available through {last} "
        f"(Asia/Almaty). Treat {last} as 'today' for reports: 'this month' means the month "
        f"of {last}, 'last month' the one before. For any forecast call forecast_sales with "
        f"as_of={next_day}T00:00:00+05:00 and granularity DAY. Answer in the owner's "
        "language, with the numbers from the tools. Pairs are CONFIRMED_ORDER_UNITS, tenge "
        "are CONFIRMED_ORDER_VALUE: when the owner asks for both, or compares periods, make "
        "one tool call for each. The dates being in the past is expected (this is the "
        "shop's latest data), not a reason to escalate: present the forecast_sales result as "
        "the forecast for the days after the last data day, with its total and range. "
        "Do not ask the owner to choose a period or a unit: when none is named, use the "
        "90 days up to the last data day for patterns (best weekdays, trends), the calendar "
        "month for month questions, and give both pairs and tenge. Say which period you "
        "used. Ask only if the question cannot be answered from sales data at all.]"
    )


STOCK_QUESTION = re.compile(
    r"остат|склад|в наличии|наличи|сколько (пар )?(осталось|есть)|қойма|қалд|stock|inventory",
    re.IGNORECASE,
)


def role_for(question: str) -> AgentRole:
    """Stock questions go to the Consultant (it has check_inventory); the rest to Analytics."""
    return AgentRole.CONSULTANT if STOCK_QUESTION.search(question) else AgentRole.ANALYTICS


class OwnerAnalyticsAssistant:
    def __init__(
        self,
        database: PostgresDatabase,
        agent_for: Callable[[RecordingExecutor, AgentRole], Agent],
        executor: Executor,
    ) -> None:
        self._database = database
        self._agent_for = agent_for
        self._executor = executor

    def ask(
        self, principal: PrincipalContext, question: str, *, fresh: bool = False
    ) -> OwnerAnswer:
        """Answer one question. fresh=True closes the previous chat first, so the first question
        of a new visit to the screen does not carry earlier answers into the agent's context."""
        text = question.strip()
        if not text or len(text) > MAX_QUESTION:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Question must be 1-1000 characters")
        run_id, message_id, correlation_id = uuid4(), uuid4(), uuid4()
        role = role_for(text)
        deadline = datetime.now(UTC) + timedelta(seconds=RUN_SECONDS)
        with self._database.transaction(principal.business_id) as repository:
            require_owner(principal, repository)
            last = repository.last_confirmed_sale_day()
            if last is None:
                raise DomainFailure(
                    ErrorCode.DEPENDENCY_UNAVAILABLE, "No sales history", detail="NO_SALES_HISTORY"
                )
            conversation_id = repository.find_open_owner_conversation(principal.subject_id)
            if conversation_id is not None and fresh:
                repository.set_conversation_status(conversation_id, "CLOSED")
                conversation_id = None
            if conversation_id is None:
                conversation_id = uuid4()
                repository.insert_owner_conversation(conversation_id, principal.subject_id)
            integration_id = repository.owner_dashboard_integration()
            repository.insert_message(
                message_id,
                conversation_id,
                integration_id,
                f"owner-ask:{message_id}",
                "INBOUND",
                text,
                "PROCESSING",
                correlation_id,
            )
            repository.insert_agent_run(
                run_id,
                message_id,
                role.value,
                deadline,
                {"mode": "OWNER_ASK"},
                mode="SINGLE",
                reason_code="OWNER_ANALYTICS_ASK",
            )
        note = data_note(last.isoformat(), (last + timedelta(1)).isoformat())
        recorder = RecordingExecutor(self._executor)
        started = datetime.now(UTC)
        outcome = self._agent_for(recorder, role).run(
            SpecialistRequest(
                request_id=uuid4(),
                run_id=run_id,
                correlation_id=correlation_id,
                principal=principal,
                message=f"{note}\n\n{text}" if role is AgentRole.ANALYTICS else text,
                conversation_id=conversation_id,
                timeout_seconds=RUN_SECONDS,
                max_model_calls=8,
                max_tool_calls=6,
            )
        )
        latency = int((datetime.now(UTC) - started).total_seconds() * 1000)
        answer = outcome.response.strip() or "Не удалось получить ответ. Попробуйте спросить иначе."
        with self._database.transaction(principal.business_id) as repository:
            repository.update_agent_run(
                run_id,
                status="SUCCEEDED" if outcome.status.value == "AUTONOMOUS_SUCCESS" else "FAILED",
                active_agent=role.value,
                metadata={"mode": "OWNER_ASK", "tools": recorder.names},
                step_count=outcome.model_requests,
                handoff_count=0,
                reason_code=outcome.status.value,
            )
            repository.update_message_status(message_id, "PROCESSED")
            repository.insert_message(
                uuid4(),
                conversation_id,
                None,
                None,
                "OUTBOUND",
                answer,
                "DELIVERED",
                correlation_id,
            )
        return OwnerAnswer(
            answer, outcome.status.value, tuple(recorder.names), last.isoformat(), latency
        )


def owner_assistant(database: PostgresDatabase) -> OwnerAnalyticsAssistant:
    """The live assistant: the configured LLM provider, Business Brain and tool executor."""
    from platform_backend.agents.provider import provider_from_environment
    from platform_backend.agents.runtime import SpecialistAgent
    from platform_backend.channels.wiring import business_brain, tool_executor

    provider = provider_from_environment()
    brain = business_brain(database)

    def agent_for(executor: RecordingExecutor, role: AgentRole) -> Agent:
        return SpecialistAgent(role, provider=provider, brain=brain, executor=executor)

    return OwnerAnalyticsAssistant(database, agent_for, tool_executor(database))
