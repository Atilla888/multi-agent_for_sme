"""Shared M08 specialist runtime. Business effects always pass through ToolExecutor."""

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

from pydantic import ValidationError

from platform_backend.agents.contracts import (
    MODEL_DECISION_SCHEMA,
    AgentDecision,
    AgentEvent,
    AgentOutcome,
    Confidence,
    DecisionType,
    OutcomeStatus,
)
from platform_backend.agents.prompts import single_prompt, specialist_digest, specialist_prompt
from platform_backend.agents.provider import LLMProvider, ProviderFailure
from platform_backend.brain.contracts import ContextBundle, ContextPurpose, ContextRequest
from platform_backend.brain.service import BusinessBrain
from platform_backend.domain.context import AgentRole, ExecutionContext, PrincipalContext
from platform_backend.tools.contracts import TOOL_INPUTS, ResultStatus, ToolResult
from platform_backend.tools.executor import ROLE_TOOLS, WRITE_TOOLS, ToolExecutor


class BrainPort(Protocol):
    def build(self, request: ContextRequest) -> ContextBundle: ...


class ExecutorPort(Protocol):
    def execute(
        self, tool_name: str, payload: dict[str, Any], context: ExecutionContext
    ) -> ToolResult: ...


ROLE_PURPOSE = {
    AgentRole.CONSULTANT: ContextPurpose.CONSULTANT,
    AgentRole.SUPPORT: ContextPurpose.SUPPORT,
    AgentRole.ANALYTICS: ContextPurpose.ANALYTICS,
}


log = logging.getLogger(__name__)

_OPTIONAL_FIELDS = ("response", "clarification", "tool_name", "tool_arguments", "target_agent")

# Trusted wording for committed writes, in the customer's language: the model cannot
# reverse or invent a write in its own text, so these replace it after a successful write.
_EFFECT_TEXTS = {
    "en": {
        "create_order": "Order {order} was created.",
        "reserve_inventory": "Inventory reservation for order {order} succeeded.",
        "update": "Order {order} was updated.",
    },
    "ru": {
        "create_order": "Заказ оформлен, номер {short}. Оформленный заказ ещё не означает оплату.",
        "reserve_inventory": "Товар по заказу {short} зарезервирован на складе.",
        "update": "Заказ {short} обновлён.",
    },
    "kk": {
        "create_order": "Тапсырыс рәсімделді, нөмірі {short}. Рәсімделген тапсырыс әлі төлем емес.",
        "reserve_inventory": "{short} тапсырысы бойынша тауар қоймада брондалды.",
        "update": "{short} тапсырысы жаңартылды.",
    },
}
_KAZAKH_LETTERS = re.compile(r"[әғқңөұүһі]", re.IGNORECASE)
_CYRILLIC_LETTERS = re.compile(r"[а-яё]", re.IGNORECASE)


def _language(text: str) -> str:
    if _KAZAKH_LETTERS.search(text):
        return "kk"
    if _CYRILLIC_LETTERS.search(text):
        return "ru"
    # Latin script is English, except Russian typed in Latin letters for a bare «да».
    return "ru" if text.strip(" .!").lower() in {"da", "daa"} else "en"


def _normalize_proposal(proposal: Any) -> Any:
    """Models often fill every schema field: empty strings, nulls, or tool fields on a
    non-tool decision. Those carry no meaning, so they are dropped before the strict
    contract is checked; anything with content is still validated as sent."""
    if not isinstance(proposal, dict):
        return proposal
    cleaned = {
        key: value
        for key, value in proposal.items()
        if not (key in _OPTIONAL_FIELDS and value in (None, "", {}))
    }
    if cleaned.get("evidence_refs") is None:
        cleaned.pop("evidence_refs", None)
    if cleaned.get("decision") != "CALL_TOOL":
        cleaned.pop("tool_name", None)
        cleaned.pop("tool_arguments", None)
    elif cleaned.get("tool_name") and proposal.get("tool_arguments") == {}:
        # A tool without parameters (e.g. find_customer for the sender) is called with {}:
        # that is a real argument object, not an empty field to drop.
        cleaned["tool_arguments"] = {}
    if cleaned.get("decision") != "HANDOFF":
        cleaned.pop("target_agent", None)
    reason = cleaned.get("reason_code")
    if isinstance(reason, str) and len(reason) > 80:
        # A label, not content: models sometimes put their whole plan in it.
        cleaned["reason_code"] = reason.split(":", 1)[0].strip()[:80] or reason[:80]
    return cleaned


# Sent back once when a decision fails the contract, so the model can correct itself
# instead of the customer being handed to a manager.
CORRECTION_NOTE = (
    "Your previous answer was rejected by the validator ({errors}). To use a tool, call it "
    "as a tool (tool_use), not as JSON text. Otherwise return one JSON decision whose "
    "fields match the decision type; reason_code is a short UPPER_SNAKE label."
)


def _error_summary(error: Exception) -> str:
    if isinstance(error, ValidationError):
        return "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['type']}"
            for item in error.errors()
        )
    return type(error).__name__


@dataclass(frozen=True)
class SpecialistRequest:
    request_id: UUID
    run_id: UUID
    correlation_id: UUID
    principal: PrincipalContext
    message: str
    conversation_id: UUID | None = None
    write_confirmed: bool = False
    policy_version: str = "m08-dev-1"
    timeout_seconds: int = 60
    max_model_calls: int = 6
    max_tool_calls: int = 4
    # Set only by the orchestrator when one message is split between two agents.
    task_scope: str | None = None

    def __post_init__(self) -> None:
        if (
            not self.message.strip()
            or len(self.message) > 2000
            or not self.policy_version
            or self.timeout_seconds < 1
            or self.max_model_calls < 1
            or self.max_tool_calls < 0
        ):
            raise ValueError("Invalid specialist request")


class SpecialistAgent:
    """Explicit role, goal, tools, state and policy; not merely a prompt.

    `extra_roles` builds the SINGLE configuration: one agent whose tools are the union of
    several roles. Each tool call still runs under the executor role that owns the tool, so
    the executor's role, principal and run checks apply unchanged.
    """

    def __init__(
        self,
        role: AgentRole,
        *,
        provider: LLMProvider,
        brain: BrainPort,
        executor: ExecutorPort,
        extra_roles: tuple[AgentRole, ...] = (),
    ) -> None:
        self.role = role
        self.roles = (role, *[item for item in extra_roles if item != role])
        goals = {
            AgentRole.CONSULTANT: "Resolve authorized product and order tasks",
            AgentRole.SUPPORT: "Resolve authorized support questions",
            AgentRole.ANALYTICS: "Resolve owner-authorized analytics requests",
        }
        self.goal = "; ".join(goals[item] for item in self.roles)
        self.allowed_tools = frozenset().union(*(ROLE_TOOLS[item] for item in self.roles))
        self._prompt = (
            specialist_prompt(role) if len(self.roles) == 1 else single_prompt(self.roles)
        )
        self._provider = provider
        self._brain = brain
        self._executor = executor

    @property
    def prompt(self) -> str:
        return self._prompt

    def role_for_tool(self, tool_name: str) -> AgentRole:
        """The executor role that owns a tool; the primary role when several do."""
        return next((item for item in self.roles if tool_name in ROLE_TOOLS[item]), self.role)

    def run(self, request: SpecialistRequest) -> AgentOutcome:
        started = time.monotonic()
        deadline = datetime.now(UTC) + timedelta(seconds=request.timeout_seconds)
        tool_results: list[ToolResult] = []
        executed_names: list[str] = []
        events: list[AgentEvent] = []
        evidence: set[str] = set()
        input_tokens = 0
        output_tokens = 0
        model_calls = 0
        argument_retry_used = False
        lookup_retry_used = False
        context_digest = ""
        prompt_digest = (
            specialist_digest(self.role)
            if len(self.roles) == 1
            else hashlib.sha256(self._prompt.encode("utf-8")).hexdigest()
        )

        def outcome(
            status: OutcomeStatus,
            response: str,
            confidence: Confidence = Confidence.UNKNOWN,
            refs: tuple[str, ...] = (),
            handoff: AgentRole | None = None,
        ) -> AgentOutcome:
            confirmed = self._confirmed_effects(
                executed_names, tool_results, _language(request.message)
            )
            if confirmed and status in {OutcomeStatus.BUDGET_EXHAUSTED, OutcomeStatus.SAFE_FAILURE}:
                # The write committed and its trusted text says so; only an extra step after it
                # failed (a re-check, a repeated call). The customer's request is done.
                status = OutcomeStatus.AUTONOMOUS_SUCCESS
            if confirmed and status is OutcomeStatus.AUTONOMOUS_SUCCESS:
                refs = refs or tuple(
                    f"tool:{item.tool_call_id}"
                    for name, item in zip(executed_names, tool_results, strict=True)
                    if name in WRITE_TOOLS and item.status is ResultStatus.SUCCEEDED
                )
            if confirmed:
                # The model cannot reverse or invent a committed write in user-facing text.
                response = (
                    confirmed
                    if status is OutcomeStatus.AUTONOMOUS_SUCCESS
                    else (f"{confirmed} {response}")
                )
            events.append(AgentEvent("TERMINAL", status.value))
            return AgentOutcome(
                request.run_id,
                self.role,
                status,
                response,
                confidence,
                refs,
                tuple(tool_results),
                tuple(events),
                context_digest,
                prompt_digest,
                model_calls,
                input_tokens,
                output_tokens,
                (time.monotonic() - started) * 1000,
                handoff,
            )

        try:
            bundle = self._brain.build(
                ContextRequest(
                    request.request_id,
                    request.principal,
                    ROLE_PURPOSE[self.role],
                    request.message,
                    request.policy_version,
                    self.role,
                    conversation_id=request.conversation_id,
                    run_id=request.run_id,
                    include_knowledge=True,
                )
            )
        except Exception as failure:
            # Do not leak tenant/resource details from a failed Brain build.
            events.append(AgentEvent("CONTEXT_ERROR", type(failure).__name__))
            return outcome(OutcomeStatus.DEPENDENCY_FAILURE, "Context is unavailable.")
        context_digest = bundle.trace.context_digest
        events.append(AgentEvent("CONTEXT", "BUILT", context_digest))
        evidence = self._evidence_refs(bundle)
        permitted = set(bundle.permissions.potential_tools)
        if permitted:
            # Secondary SINGLE roles: the executor re-checks role and principal on every call.
            for extra in self.roles[1:]:
                permitted.update(ROLE_TOOLS[extra])
        visible_tools = self.allowed_tools.intersection(permitted)
        schemas = {name: TOOL_INPUTS[name].model_json_schema() for name in sorted(visible_tools)}
        prompt = self._prompt
        projection = bundle.model_projection()
        correction: str | None = None

        while model_calls < request.max_model_calls:
            if datetime.now(UTC) >= deadline:
                return outcome(OutcomeStatus.BUDGET_EXHAUSTED, "Time budget exhausted.")
            payload = {
                "context": projection,
                "allowed_tools": sorted(visible_tools),
                "valid_evidence_refs": sorted(evidence),
                "previous_tool_results": [
                    {
                        "reference": f"tool:{item.tool_call_id}",
                        "status": item.status.value,
                        "data": item.data,
                        "error_code": item.error.code if item.error else None,
                        "safe_message": item.error.safe_message if item.error else None,
                    }
                    for item in tool_results
                ],
            }
            if request.task_scope:
                payload["task_scope"] = request.task_scope
            if correction:
                payload["validator_feedback"] = correction
            try:
                reply = self._provider.invoke_with_tools(
                    system_prompt=prompt,
                    payload=payload,
                    tools=schemas,
                    schema=MODEL_DECISION_SCHEMA,
                )
                model_calls += 1
                input_tokens += reply.metadata.usage.input_tokens
                output_tokens += reply.metadata.usage.output_tokens
                decision = AgentDecision.model_validate_json(
                    json.dumps(_normalize_proposal(reply.proposal))
                )
            except ProviderFailure as failure:
                events.append(AgentEvent("PROVIDER_ERROR", failure.kind.value))
                return outcome(OutcomeStatus.DEPENDENCY_FAILURE, "Model service is unavailable.")
            except (ValidationError, ValueError, TypeError) as error:
                # Field names and error types only: no message text or tool arguments in logs.
                log.warning("model decision rejected: %s", _error_summary(error))
                events.append(AgentEvent("MODEL_REJECTED", "INVALID_STRUCTURED_DECISION"))
                if correction is None and model_calls < request.max_model_calls:
                    correction = CORRECTION_NOTE.format(errors=_error_summary(error))
                    continue
                return outcome(
                    OutcomeStatus.SAFE_FAILURE, "I could not validate the proposed action."
                )
            # One correction per step, not per run: a later slip (e.g. CALL_TOOL written as
            # text after a tool result) also gets its retry before a manager is called.
            correction = None
            events.append(AgentEvent("DECISION", decision.reason_code, decision.decision.value))
            if decision.decision is DecisionType.CALL_TOOL:
                if len(tool_results) >= request.max_tool_calls:
                    return outcome(OutcomeStatus.BUDGET_EXHAUSTED, "Tool budget exhausted.")
                if decision.tool_name is None or decision.tool_arguments is None:
                    return outcome(OutcomeStatus.SAFE_FAILURE, "Invalid tool proposal.")
                if decision.tool_name in WRITE_TOOLS and any(
                    event.kind == "WRITE" for event in events
                ):
                    # One confirmed write per customer «да»: a second one (a duplicate order, or
                    # a reservation the customer has not been asked about) is not run.
                    events.append(AgentEvent("TOOL_REJECTED", "ONE_WRITE_PER_CONFIRMATION"))
                    return outcome(OutcomeStatus.AUTONOMOUS_SUCCESS, "")
                if decision.tool_name in WRITE_TOOLS and not request.write_confirmed:
                    events.append(AgentEvent("TOOL_REJECTED", "CONFIRMATION_REQUIRED"))
                    return outcome(
                        OutcomeStatus.CLARIFICATION_REQUIRED,
                        "Please explicitly confirm before I make this change.",
                    )
                if decision.tool_name in WRITE_TOOLS and any(
                    item.status is ResultStatus.OUTCOME_UNKNOWN for item in tool_results
                ):
                    return outcome(
                        OutcomeStatus.OUTCOME_UNKNOWN,
                        "A previous write requires reconciliation before another write.",
                    )
                operation_key = None
                if decision.tool_name in WRITE_TOOLS:
                    digest = hashlib.sha256(
                        json.dumps(decision.tool_arguments, sort_keys=True, default=str).encode()
                    ).hexdigest()
                    operation_key = f"m08:{request.run_id}:{decision.tool_name}:{digest[:24]}"
                context = ExecutionContext(
                    request.principal,
                    self.role_for_tool(decision.tool_name),
                    request.run_id,
                    request.correlation_id,
                    request.policy_version,
                    deadline,
                    operation_key,
                )
                result = self._executor.execute(
                    decision.tool_name, decision.tool_arguments, context
                )
                if (
                    result.status is ResultStatus.REJECTED
                    and result.error is not None
                    and result.error.code == "VALIDATION_ERROR"
                    and not argument_retry_used
                    and model_calls < request.max_model_calls
                ):
                    # Nothing ran: the arguments did not fit the tool's schema. Tell the model
                    # which fields were wrong and let it call the tool again once.
                    argument_retry_used = True
                    events.append(AgentEvent("TOOL_REJECTED", "INVALID_ARGUMENTS_RETRY"))
                    correction = (
                        f"The {decision.tool_name} call was rejected before running: "
                        f"{result.error.detail or result.error.safe_message}. Call it again "
                        "with arguments that match its input schema exactly."
                    )
                    continue
                if (
                    result.status is ResultStatus.REJECTED
                    and result.error is not None
                    and result.error.code in {"NOT_FOUND", "NOT_ACCESSIBLE"}
                    and decision.tool_name not in WRITE_TOOLS
                    and not lookup_retry_used
                    and model_calls < request.max_model_calls
                ):
                    # A read with an ID that is not real (often a guessed UUID): nothing changed.
                    # One retry, told to use only IDs from tool results or the customer's words,
                    # instead of failing the whole answer.
                    lookup_retry_used = True
                    events.append(AgentEvent("TOOL_REJECTED", "UNKNOWN_ID_RETRY"))
                    correction = (
                        f"The {decision.tool_name} call found nothing for the ID you gave: never "
                        "guess IDs. Use only IDs from previous_tool_results or written by the "
                        "customer (find the product first if a tool for it is allowed). If this "
                        "part is outside your task_scope, leave it and answer your part."
                    )
                    continue
                executed_names.append(decision.tool_name)
                tool_results.append(result)
                reference = f"tool:{result.tool_call_id}"
                evidence.add(reference)
                evidence.update(result.source_refs)
                events.append(AgentEvent("TOOL_RESULT", result.status.value, reference))
                if decision.tool_name in WRITE_TOOLS and result.status is ResultStatus.SUCCEEDED:
                    events.append(AgentEvent("WRITE", "COMMITTED", reference))
                if result.status is ResultStatus.OUTCOME_UNKNOWN:
                    return outcome(
                        OutcomeStatus.OUTCOME_UNKNOWN,
                        "The write result is unknown and needs human reconciliation.",
                        refs=(reference,),
                    )
                if result.status is not ResultStatus.SUCCEEDED:
                    safe = result.error.safe_message if result.error else "Tool failed."
                    status = (
                        OutcomeStatus.DEPENDENCY_FAILURE
                        if result.status is ResultStatus.FAILED
                        else OutcomeStatus.SAFE_FAILURE
                    )
                    return outcome(status, safe, refs=(reference,))
                continue
            if decision.decision is DecisionType.CLARIFY:
                return outcome(
                    OutcomeStatus.CLARIFICATION_REQUIRED,
                    decision.clarification or "Please clarify.",
                    decision.confidence,
                )
            if decision.decision is DecisionType.ESCALATE:
                return outcome(
                    OutcomeStatus.CONTROLLED_ESCALATION,
                    "This needs human review.",
                    decision.confidence,
                )
            if decision.decision is DecisionType.HANDOFF:
                return outcome(
                    OutcomeStatus.SAFE_FAILURE,
                    "A specialist handoff was proposed but requires orchestration.",
                    decision.confidence,
                    handoff=decision.target_agent,
                )
            if decision.confidence in {Confidence.LOW, Confidence.UNKNOWN}:
                return outcome(
                    OutcomeStatus.CONTROLLED_ESCALATION,
                    "I cannot verify this with sufficient confidence.",
                    decision.confidence,
                )
            if not decision.evidence_refs or not set(decision.evidence_refs).issubset(evidence):
                events.append(AgentEvent("GROUNDING_REJECTED", "MISSING_OR_UNKNOWN_EVIDENCE"))
                return outcome(
                    OutcomeStatus.CLARIFICATION_REQUIRED,
                    "I need verified information before answering.",
                    decision.confidence,
                )
            if not decision.response:
                return outcome(OutcomeStatus.SAFE_FAILURE, "No validated answer was produced.")
            if any(item.status is not ResultStatus.SUCCEEDED for item in tool_results):
                return outcome(OutcomeStatus.SAFE_FAILURE, "A required tool did not succeed.")
            return outcome(
                OutcomeStatus.AUTONOMOUS_SUCCESS,
                decision.response,
                decision.confidence,
                decision.evidence_refs,
            )
        return outcome(OutcomeStatus.BUDGET_EXHAUSTED, "Model-call budget exhausted.")

    @staticmethod
    def _confirmed_effects(
        names: list[str], results: list[ToolResult], language: str = "en"
    ) -> str:
        statements: list[str] = []
        seen: set[tuple[str, str]] = set()
        for name, result in zip(names, results, strict=True):
            if name not in WRITE_TOOLS or result.status is not ResultStatus.SUCCEEDED:
                continue
            order_id = str((result.data or {}).get("order_id", ""))
            key = (name, order_id)
            if key in seen:
                continue
            seen.add(key)
            texts = _EFFECT_TEXTS.get(language, _EFFECT_TEXTS["en"])
            kind = name if name in ("create_order", "reserve_inventory") else "update"
            statements.append(texts[kind].format(order=order_id, short=order_id[:8]))
        return " ".join(statements)

    @staticmethod
    def _evidence_refs(bundle: ContextBundle) -> set[str]:
        refs = {item.provenance.source_reference for item in bundle.structured.products}
        refs.update(item.provenance.source_reference for item in bundle.structured.inventory)
        refs.update(item.provenance.source_reference for item in bundle.retrieved.evidence)
        refs.update(item.provenance.source_reference for item in bundle.rules.rules)
        for item in (bundle.structured.customer, bundle.structured.order, bundle.structured.report):
            if item is not None:
                refs.add(item.provenance.source_reference)
        return refs


def make_specialists(
    provider: LLMProvider, brain: BusinessBrain, executor: ToolExecutor
) -> dict[AgentRole, SpecialistAgent]:
    """One shared provider, Brain and executor for all three specialist roles."""
    return {
        role: SpecialistAgent(role, provider=provider, brain=brain, executor=executor)
        for role in AgentRole
    }
