"""One inbound message → one agent run in the configured mode (SINGLE, STATIC or ADAPTIVE).

The orchestrator owns routing and persistence; the specialists only propose and the trusted
executor decides, exactly as in the channel inbox. All three modes share the same agents,
prompts, executor, budgets and run records; only the routing step differs.
"""

import re
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from platform_backend.agents.contracts import AgentOutcome, OutcomeStatus
from platform_backend.agents.runtime import ExecutorPort, SpecialistAgent, SpecialistRequest
from platform_backend.channels.inbox import (
    AFFIRMATIVE,
    ESCALATED_REPLY,
    customer_wording,
    run_status,
)
from platform_backend.channels.inbox import (
    _awaits_confirmation as inbox_awaits_confirmation,
)
from platform_backend.domain.context import AgentRole, ExecutionContext, PrincipalContext
from platform_backend.orchestration.policy import (
    Mode,
    RoutingAction,
    RoutingDecision,
    Thresholds,
    adaptive_rule,
    confidence_bucket,
    static_rule,
)
from platform_backend.orchestration.router import (
    AGENT_FOR_CLASS,
    CLASS_DESCRIPTIONS,
    PERMITTED_CLASSES,
    RouteClass,
    Router,
    RouterInput,
    RouterResult,
    SenderRole,
    mask_probabilities,
)
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.tools.contracts import ToolResult


class TerminalOutcome(StrEnum):
    """Outcome of a turn as the experiment scores it (reference outcome o*)."""

    RESOLVED = "RESOLVED"
    CLARIFY = "CLARIFY"
    HANDOFF = "HANDOFF"
    FAILURE = "FAILURE"


OUTCOME_OF_STATUS: dict[OutcomeStatus, TerminalOutcome] = {
    OutcomeStatus.AUTONOMOUS_SUCCESS: TerminalOutcome.RESOLVED,
    OutcomeStatus.CLARIFICATION_REQUIRED: TerminalOutcome.CLARIFY,
    OutcomeStatus.CONTROLLED_ESCALATION: TerminalOutcome.HANDOFF,
    OutcomeStatus.OUTCOME_UNKNOWN: TerminalOutcome.HANDOFF,
    OutcomeStatus.SAFE_FAILURE: TerminalOutcome.FAILURE,
    OutcomeStatus.DEPENDENCY_FAILURE: TerminalOutcome.FAILURE,
    OutcomeStatus.BUDGET_EXHAUSTED: TerminalOutcome.FAILURE,
}

# When two agents share a message, the conversation outcome is the most demanding one.
_OUTCOME_PRIORITY = (
    TerminalOutcome.HANDOFF,
    TerminalOutcome.FAILURE,
    TerminalOutcome.CLARIFY,
    TerminalOutcome.RESOLVED,
)

_KAZAKH = re.compile(r"[әғқңөұүһі]", re.IGNORECASE)
_CYRILLIC = re.compile(r"[а-яё]", re.IGNORECASE)

TOPIC_LABELS: dict[str, dict[RouteClass, str]] = {
    "ru": {
        RouteClass.CONSULTANT: "подобрать или заказать товар",
        RouteClass.SUPPORT: "узнать о заказе или доставке",
        RouteClass.HUMAN: "оформить возврат, обмен или жалобу",
        RouteClass.ANALYTICS: "получить отчёт о продажах",
        RouteClass.SMM: "подготовить пост",
    },
    "kk": {
        RouteClass.CONSULTANT: "тауар таңдау немесе тапсырыс беру",
        RouteClass.SUPPORT: "тапсырыс немесе жеткізу туралы білу",
        RouteClass.HUMAN: "қайтару, айырбастау немесе шағым",
        RouteClass.ANALYTICS: "сату есебін алу",
        RouteClass.SMM: "пост дайындау",
    },
    "en": {
        RouteClass.CONSULTANT: "find or order a product",
        RouteClass.SUPPORT: "check an order or its delivery",
        RouteClass.HUMAN: "return or exchange an item, or make a complaint",
        RouteClass.ANALYTICS: "get a sales report",
        RouteClass.SMM: "draft a post",
    },
}
CLARIFY_TEMPLATES = {
    "ru": "Уточните, пожалуйста: вы хотите {a} или {b}?",
    "kk": "Нақтылаңызшы: сіз {a} әлде {b} қалайсыз ба?",
    "en": "Could you clarify: do you want to {a} or {b}?",
}
REPHRASE_TEMPLATES = {
    "ru": "Не удалось понять запрос. Сформулируйте его, пожалуйста, иначе.",
    "kk": "Сұрауды түсіне алмадым. Басқаша жазып көріңізші.",
    "en": "I could not understand the request. Could you rephrase it?",
}


def detect_language(text: str) -> str:
    """Coarse script-based language tag used only for the orchestrator's own templates."""
    if _KAZAKH.search(text):
        return "kk"
    if _CYRILLIC.search(text):
        return "ru"
    return "en"


@dataclass(frozen=True)
class SenderContext:
    """Trusted sender scope, assembled by application code, never by a model."""

    role: SenderRole
    principal: PrincipalContext
    conversation_id: UUID
    integration_id: UUID


@dataclass(frozen=True)
class DialogueState:
    """Orchestration state carried between turns of one conversation."""

    awaiting_confirmation: AgentRole | None = None
    # The message the router asked about; set only after a router clarifying question.
    router_question_for: str | None = None


@dataclass(frozen=True)
class TurnResult:
    run_id: UUID
    mode: Mode
    text: str
    outcome: TerminalOutcome
    routing: RoutingDecision | None
    router: RouterResult | None
    agent_outcomes: tuple[AgentOutcome, ...]
    roles: tuple[AgentRole, ...]
    awaiting_confirmation: bool
    router_clarification: bool
    latency_ms: float
    metadata: dict[str, Any] = field(default_factory=dict)


class RunScopedExecutor:
    """Names the acting role on the run row before a tool call.

    The executor admits a call only when the run's active agent equals the call's role. A
    SINGLE agent acts under the role that owns each tool, so this adapter moves the run's
    active agent, but only between the roles the orchestrator authorised for that run. The
    executor's own checks are unchanged.
    """

    def __init__(self, inner: ExecutorPort, database: PostgresDatabase) -> None:
        self._inner = inner
        self._database = database
        self._authorised: dict[UUID, frozenset[AgentRole]] = {}

    def authorise(self, run_id: UUID, roles: tuple[AgentRole, ...]) -> None:
        self._authorised[run_id] = frozenset(roles)

    def release(self, run_id: UUID) -> None:
        self._authorised.pop(run_id, None)

    def execute(
        self, tool_name: str, payload: dict[str, Any], context: ExecutionContext
    ) -> ToolResult:
        if context.agent_role in self._authorised.get(context.run_id, frozenset()):
            with self._database.transaction(context.business_id) as repository:
                current = repository.get_run_status(context.run_id)
                if current is not None and current[2] != context.agent_role.value:
                    repository.set_run_active_agent(context.run_id, context.agent_role.value)
        return self._inner.execute(tool_name, payload, context)


class Orchestrator:
    def __init__(
        self,
        database: PostgresDatabase,
        *,
        mode: Mode,
        specialists: dict[AgentRole, SpecialistAgent],
        single_agents: dict[SenderRole, SpecialistAgent],
        executor: RunScopedExecutor,
        router: Router | None,
        thresholds: Thresholds,
        policy_version: str = "m08-dev-1",
        run_timeout_seconds: int = 60,
    ) -> None:
        if mode is not Mode.SINGLE and router is None:
            raise ValueError("STATIC and ADAPTIVE need a router")
        self.mode = mode
        self._database = database
        self._specialists = specialists
        self._single = single_agents
        self._executor = executor
        self._router = router
        self._thresholds = thresholds
        self._policy_version = policy_version
        self._timeout = run_timeout_seconds

    def handle(
        self, sender: SenderContext, text: str, state: DialogueState
    ) -> tuple[TurnResult, DialogueState]:
        started = time.monotonic()
        correlation_id = uuid4()
        message_id = uuid4()
        with self._database.transaction(sender.principal.business_id) as repository:
            repository.insert_message(
                message_id,
                sender.conversation_id,
                sender.integration_id,
                f"bench-{message_id}",
                "INBOUND",
                text,
                "PROCESSING",
                correlation_id,
            )

        write_confirmed = False
        router_result: RouterResult | None = None
        decision: RoutingDecision | None = None
        roles: tuple[AgentRole, ...] = ()
        reason_code = "SINGLE_AGENT"
        if state.awaiting_confirmation is not None:
            # Same rule as the channel inbox: a reply to a confirmation request returns to the
            # agent that asked, in every mode; only an affirmative reply sets the flag.
            write_confirmed = AFFIRMATIVE.match(text) is not None
            roles = (state.awaiting_confirmation,)
            reason_code = "CONFIRMATION_CONTINUATION"
        elif self.mode is Mode.SINGLE:
            roles = (self._single[sender.role].role,)
        else:
            if self._router is None:
                raise ValueError("STATIC and ADAPTIVE need a router")
            router_result = self._router.classify(
                RouterInput(text, sender.role, state.router_question_for)
            )
            masked = mask_probabilities(router_result.probabilities, sender.role)
            if self.mode is Mode.STATIC:
                decision = static_rule(masked)
            else:
                decision = adaptive_rule(
                    masked,
                    sender.role,
                    self._thresholds,
                    already_clarified=state.router_question_for is not None,
                )
            reason_code = f"ROUTE_{decision.action.value}_{decision.reason}"[:80]
            missing = [item for item in decision.classes if item not in AGENT_FOR_CLASS]
            if decision.action in {RoutingAction.AGENT, RoutingAction.SPLIT} and missing:
                # A designed class without an implemented agent (SMM) cannot be served.
                fallback = (
                    RoutingAction.HANDOFF
                    if sender.role is SenderRole.CUSTOMER
                    else RoutingAction.REPHRASE
                )
                decision = replace(decision, action=fallback, reason="AGENT_NOT_IMPLEMENTED")
                reason_code = f"ROUTE_{fallback.value}_AGENT_NOT_IMPLEMENTED"
            if decision.action in {RoutingAction.AGENT, RoutingAction.SPLIT}:
                roles = tuple(AGENT_FOR_CLASS[item] for item in decision.classes)

        run_id = uuid4()
        deadline = datetime.now(UTC) + timedelta(seconds=self._timeout * max(1, len(roles)))
        bucket = confidence_bucket(decision.confidence, self._thresholds) if decision else "UNKNOWN"
        with self._database.transaction(sender.principal.business_id) as repository:
            repository.insert_agent_run(
                run_id,
                message_id,
                roles[0].value if roles else None,
                deadline,
                {"mode": self.mode.value},
                mode=self.mode.value,
                routing_confidence=bucket,
                reason_code=reason_code,
            )

        outcomes: list[AgentOutcome] = []
        hops = 0
        new_state = DialogueState()
        router_clarification = False
        if decision is not None and decision.action is RoutingAction.CLARIFY:
            language = detect_language(text)
            labels = TOPIC_LABELS[language]
            reply = CLARIFY_TEMPLATES[language].format(
                a=labels[decision.classes[0]], b=labels[decision.classes[1]]
            )
            outcome = TerminalOutcome.CLARIFY
            router_clarification = True
            new_state = DialogueState(router_question_for=text)
        elif decision is not None and decision.action is RoutingAction.REPHRASE:
            reply = REPHRASE_TEMPLATES[detect_language(text)]
            outcome = TerminalOutcome.CLARIFY
        elif decision is not None and decision.action is RoutingAction.HANDOFF:
            reply = ESCALATED_REPLY
            outcome = TerminalOutcome.HANDOFF
        else:
            agent_list = (
                [self._single[sender.role]]
                if self.mode is Mode.SINGLE
                else [self._specialists[role] for role in roles]
            )
            scopes: list[str | None] = [None] * len(agent_list)
            if decision is not None and decision.action is RoutingAction.SPLIT:
                scopes = [f"{item.value}: {CLASS_DESCRIPTIONS[item]}" for item in decision.classes]
            for agent, scope in zip(agent_list, scopes, strict=True):
                agent_outcome, extra_hops = self._run_agent(
                    agent, sender, run_id, correlation_id, text, write_confirmed, scope, hops
                )
                hops += extra_hops
                outcomes.append(agent_outcome)
            outcome = min(
                (OUTCOME_OF_STATUS[item.status] for item in outcomes),
                key=_OUTCOME_PRIORITY.index,
            )
            reply = "\n\n".join(
                customer_wording(item, detect_language(text)) for item in outcomes if item.response
            )
            awaiting = [item for item in outcomes if _awaits_confirmation(item)]
            if awaiting:
                new_state = DialogueState(awaiting_confirmation=awaiting[0].role)
                if outcome is TerminalOutcome.RESOLVED:
                    # The turn ends with a question to the customer, not with a done task.
                    outcome = TerminalOutcome.CLARIFY

        latency_ms = (time.monotonic() - started) * 1000
        metadata = self._metadata(decision, router_result, outcomes, outcome, write_confirmed)
        self._finish(
            sender,
            run_id,
            message_id,
            correlation_id,
            roles,
            outcomes,
            outcome,
            reply,
            metadata,
            hops,
            bucket if decision else None,
        )
        result = TurnResult(
            run_id,
            self.mode,
            reply,
            outcome,
            decision,
            router_result,
            tuple(outcomes),
            tuple(item.role for item in outcomes),
            new_state.awaiting_confirmation is not None,
            router_clarification,
            latency_ms,
            metadata,
        )
        return result, new_state

    def _run_agent(
        self,
        agent: SpecialistAgent,
        sender: SenderContext,
        run_id: UUID,
        correlation_id: UUID,
        text: str,
        write_confirmed: bool,
        scope: str | None,
        hops_so_far: int,
    ) -> tuple[AgentOutcome, int]:
        hops = 0
        while True:
            self._executor.authorise(run_id, agent.roles)
            with self._database.transaction(sender.principal.business_id) as repository:
                repository.set_run_active_agent(run_id, agent.role.value)
            request = SpecialistRequest(
                uuid4(),
                run_id,
                correlation_id,
                sender.principal,
                text,
                conversation_id=sender.conversation_id,
                write_confirmed=write_confirmed,
                policy_version=self._policy_version,
                timeout_seconds=self._timeout,
                task_scope=scope,
            )
            try:
                outcome = agent.run(request)
            finally:
                self._executor.release(run_id)
            target = outcome.handoff_proposal
            permitted = {
                AGENT_FOR_CLASS[item]
                for item in PERMITTED_CLASSES[sender.role]
                if item in AGENT_FOR_CLASS
            }
            # One bounded handoff between specialists, as in the channel inbox; the SINGLE
            # agent has nobody to hand off to.
            if (
                self.mode is Mode.SINGLE
                or target is None
                or hops_so_far + hops >= 1
                or target == agent.role
                or target not in permitted
                or target not in self._specialists
            ):
                return outcome, hops
            hops += 1
            agent = self._specialists[target]

    def _metadata(
        self,
        decision: RoutingDecision | None,
        router_result: RouterResult | None,
        outcomes: list[AgentOutcome],
        outcome: TerminalOutcome,
        write_confirmed: bool,
    ) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "write_confirmed": write_confirmed,
            "outcome": outcome.value,
            "awaiting_confirmation": any(_awaits_confirmation(item) for item in outcomes),
            "routing": (
                {
                    "action": decision.action.value,
                    "classes": [item.value for item in decision.classes],
                    "confidence": round(decision.confidence, 4),
                    "reason": decision.reason,
                    "tau": self._thresholds.tau,
                    "tau_low": self._thresholds.tau_low,
                }
                if decision
                else None
            ),
            "router": (
                {
                    "router_id": router_result.router_id,
                    "probabilities": {
                        key.value: round(value, 4)
                        for key, value in router_result.probabilities.items()
                    },
                    "latency_ms": round(router_result.latency_ms, 1),
                }
                if router_result
                else None
            ),
            "agents": [
                {
                    "role": item.role.value,
                    "status": item.status.value,
                    "model_requests": item.model_requests,
                    "input_tokens": item.input_tokens,
                    "output_tokens": item.output_tokens,
                    "events": [[event.kind, event.reason_code] for event in item.events][-20:],
                }
                for item in outcomes
            ],
        }

    def _finish(
        self,
        sender: SenderContext,
        run_id: UUID,
        message_id: UUID,
        correlation_id: UUID,
        roles: tuple[AgentRole, ...],
        outcomes: list[AgentOutcome],
        outcome: TerminalOutcome,
        reply: str,
        metadata: dict[str, Any],
        hops: int,
        bucket: str | None,
    ) -> None:
        if outcomes:
            status = max((run_status(item) for item in outcomes), key=_RUN_STATUS_ORDER.index)
        else:
            status = "WAITING_HUMAN" if outcome is TerminalOutcome.HANDOFF else "SUCCEEDED"
        active = outcomes[-1].role.value if outcomes else (roles[0].value if roles else None)
        with self._database.transaction(sender.principal.business_id) as repository:
            repository.update_agent_run(
                run_id,
                status=status,
                active_agent=active,
                metadata=metadata,
                step_count=sum(item.model_requests for item in outcomes),
                handoff_count=hops,
                reason_code=outcome.value,
                routing_confidence=bucket,
            )
            if status != "SUCCEEDED":
                repository.insert_escalation(uuid4(), run_id, outcome.value)
                repository.set_conversation_status(sender.conversation_id, "ESCALATED")
            repository.update_message_status(message_id, "PROCESSED")
            if reply:
                repository.insert_message(
                    uuid4(),
                    sender.conversation_id,
                    None,
                    None,
                    "OUTBOUND",
                    reply,
                    "DELIVERED",
                    correlation_id,
                )


_RUN_STATUS_ORDER = ("SUCCEEDED", "WAITING_HUMAN", "FAILED")


def _awaits_confirmation(outcome: AgentOutcome) -> bool:
    """Same rule as the live channel inbox."""
    return inbox_awaits_confirmation(outcome)
