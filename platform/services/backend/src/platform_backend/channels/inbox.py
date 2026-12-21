"""Channel inbox: one inbound customer message becomes one bounded specialist run.

The inbox owns persistence (customer identity, conversation, messages, run, escalation)
and the customer-facing wording of each outcome. The specialist only proposes; the
trusted executor decides; this module never grants anything the model asked for.
"""

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID, uuid4

from platform_backend.agents.contracts import AgentOutcome, OutcomeStatus
from platform_backend.agents.provider import ProviderFailure
from platform_backend.agents.runtime import SpecialistAgent, SpecialistRequest
from platform_backend.channels.events import conversation_events
from platform_backend.channels.whatsapp import ChannelSendError, DeliveryStatus, InboundMessage
from platform_backend.domain.context import AgentRole, PrincipalContext, PrincipalKind
from platform_backend.orchestration.policy import (
    Mode,
    RoutingAction,
    Thresholds,
    adaptive_rule,
    confidence_bucket,
    static_rule,
)
from platform_backend.orchestration.router import (
    AGENT_FOR_CLASS,
    CLASS_DESCRIPTIONS,
    RouteClass,
    Router,
    RouterInput,
    SenderRole,
    mask_probabilities,
)
from platform_backend.repositories.postgres import PostgresDatabase

log = logging.getLogger(__name__)


class Sender(Protocol):
    def send_text(self, to: str, text: str) -> str: ...


@dataclass(frozen=True)
class ChannelReply:
    conversation_id: UUID
    run_id: UUID | None
    outcome: OutcomeStatus | None
    text: str
    delivered: bool


SUPPORT_HINTS = re.compile(
    r"\b(delivery|deliver(ed)?|shipped|shipping|track(ing)?|status|refund|return|where is)\b"
    r"|доставк|статус|возврат|где мой|жеткіз",
    re.IGNORECASE,
)
_YES_WORD = re.compile(
    r"^(да|ага|ок|окей|хорошо|конечно|верно|согласен|согласна|подтвержда\w*|подтвержу|"
    r"подтверждено|оформля\w*|оформи\w*|давай\w*|беру|беру\w*|иә|ия|иа|жарайды|келісемін|"
    r"растаймын|растау|рәсімде\w*|yes|yeah|yep|ok|okay|sure|confirm\w*|proceed|go)$"
)
_NO_WORD = re.compile(r"^(не|нет|неа|no|not|don'?t|cancel\w*|отмен\w*|жоқ|емес|стоп|stop)$")
_WORD = re.compile(r"[\w']+", re.UNICODE)


_KAZAKH_LETTERS = re.compile(r"[әғқңөұүһі]", re.IGNORECASE)
_CYRILLIC_LETTERS = re.compile(r"[а-яё]", re.IGNORECASE)


def customer_language(text: str) -> str:
    """Language of the platform's fixed texts for this customer message. A short Latin reply
    («Yes», «ok») in a Kazakhstan shop is not a reason to switch to English."""
    if _KAZAKH_LETTERS.search(text):
        return "kk"
    if _CYRILLIC_LETTERS.search(text):
        return "ru"
    return "en" if len(_WORD.findall(text)) >= 3 else "ru"


class _Affirmative:
    """A short reply that agrees to the pending change: «да», «Я подтверждаю заказ»,
    «да, оформляйте», «иә, растаймын», «yes please». Any negation word rules it out, and a
    long message is treated as a new request rather than a confirmation."""

    def match(self, text: str) -> bool | None:
        words = _WORD.findall(text.lower().replace("ё", "е"))
        if not words or len(words) > 8 or any(_NO_WORD.match(word) for word in words):
            return None
        return True if any(_YES_WORD.match(word) for word in words) else None


AFFIRMATIVE = _Affirmative()

UNSUPPORTED_REPLY = (
    "Пока я понимаю только текстовые сообщения. Напишите, пожалуйста, ваш вопрос текстом."
)
ESCALATED_REPLY = (
    "Thanks! I've passed this to our team and someone will get back to you here shortly."
)
UNKNOWN_REPLY = (
    "We're checking whether your request went through. Please don't send it again; "
    "we'll confirm here shortly."
)
FAILURE_REPLY = (
    "Здравствуйте! Спасибо за сообщение — сейчас к диалогу подключится наш менеджер и поможет вам."
)
UNKNOWN_REPLIES = {
    "ru": "Проверяем, прошёл ли ваш запрос. Пожалуйста, не отправляйте его повторно — "
    "мы подтвердим здесь в ближайшее время.",
    "kk": "Сұрауыңыздың өткенін тексеріп жатырмыз. Қайта жібермеңіз — жақын арада осында "
    "растаймыз.",
    "en": UNKNOWN_REPLY,
}
CONFIRM_REPLIES = {
    "ru": "Чтобы оформить, подтвердите, пожалуйста: ответьте «да».",
    "kk": "Рәсімдеу үшін растаңыз: «иә» деп жауап беріңіз.",
    "en": "Please confirm before I make this change: reply YES.",
}
# A routed handoff happens before any agent runs, so the wording follows the message language.
HANDOFF_REPLIES = {
    "ru": FAILURE_REPLY,
    "kk": "Хабарламаңызға рақмет — қазір диалогқа менеджеріміз қосылып, сізге көмектеседі.",
    "en": ESCALATED_REPLY,
}
_RUN_STATUS_ORDER = ("SUCCEEDED", "WAITING_HUMAN", "FAILED")
# Greet again only after this long without any message in the chat.
GREETING_PAUSE_SECONDS = 3 * 60 * 60
GREETING = re.compile(
    r"^\s*(здравствуйте|добрый\s+(день|вечер)|доброе\s+утро|привет(ствую)?|сәлеметсіз\s*бе|"
    r"сәлем|hello|hi|good\s+(morning|afternoon|evening))\b[^.!?\n]*?[.!?,]*\s*",
    re.IGNORECASE,
)


def without_greeting(text: str) -> str:
    """Drop a leading greeting so an ongoing chat does not hear «Здравствуйте» every time."""
    rest = GREETING.sub("", text, count=1)
    if not rest.strip():
        return text
    return rest[0].upper() + rest[1:]


CONFIRM_SUFFIX = " Reply YES to confirm."
CONFIRM_SUFFIXES = {
    "ru": " Ответьте «да», чтобы подтвердить.",
    "kk": " Растау үшін «иә» деп жауап беріңіз.",
    "en": CONFIRM_SUFFIX,
}
# The runtime's own fixed English text for a write proposed without confirmation.
_RUNTIME_CONFIRM_TEXT = "Please explicitly confirm before I make this change."


def route(text: str, available: frozenset[AgentRole] = frozenset(AgentRole)) -> AgentRole:
    """Deterministic first-hop routing; the specialist may still propose a handoff."""
    preferred = AgentRole.SUPPORT if SUPPORT_HINTS.search(text) else AgentRole.CONSULTANT
    if preferred in available:
        return preferred
    if AgentRole.CONSULTANT in available:
        return AgentRole.CONSULTANT
    return next(iter(sorted(available)))


def customer_wording(outcome: AgentOutcome, language: str = "en") -> str:
    """What the customer reads; the platform's own fixed texts follow the customer's language
    (ru / kk / en), the agent's answers are already written in it."""
    language = language if language in HANDOFF_REPLIES else "en"
    if outcome.status is OutcomeStatus.AUTONOMOUS_SUCCESS:
        return outcome.response
    if outcome.status is OutcomeStatus.CLARIFICATION_REQUIRED:
        if _write_was_held(outcome) and not _ASKS_FOR_YES.search(outcome.response):
            if outcome.response.strip() == _RUNTIME_CONFIRM_TEXT:
                return CONFIRM_REPLIES[language]
            return outcome.response.rstrip() + CONFIRM_SUFFIXES[language]
        return outcome.response
    if outcome.status is OutcomeStatus.CONTROLLED_ESCALATION:
        return HANDOFF_REPLIES[language]
    if outcome.status is OutcomeStatus.OUTCOME_UNKNOWN:
        return UNKNOWN_REPLIES[language]
    return FAILURE_REPLY if language != "kk" else HANDOFF_REPLIES["kk"]


def run_status(outcome: AgentOutcome) -> str:
    if outcome.status in {OutcomeStatus.AUTONOMOUS_SUCCESS, OutcomeStatus.CLARIFICATION_REQUIRED}:
        return "SUCCEEDED"
    if outcome.status in {OutcomeStatus.CONTROLLED_ESCALATION, OutcomeStatus.OUTCOME_UNKNOWN}:
        return "WAITING_HUMAN"
    return "FAILED"


_ASKS_FOR_YES = re.compile(
    r"ответьте\s+«?да»?|напишите\s+«?да»?|«иә»|reply\s+«?yes|подтвердите|растаңыз",
    re.IGNORECASE,
)


def _write_was_held(outcome: AgentOutcome) -> bool:
    """The runtime stopped a write because the customer had not confirmed it yet."""
    return any(
        event.kind == "TOOL_REJECTED" and event.reason_code == "CONFIRMATION_REQUIRED"
        for event in outcome.events
    )


def _awaits_confirmation(outcome: AgentOutcome) -> bool:
    """The next short «да» confirms the pending change: either the runtime held a write, or
    the agent itself ended its turn asking the customer to confirm (e.g. «Оформить заказ на
    1 пару? Ответьте «да»»), which is how the Consultant usually asks before create_order."""
    if _write_was_held(outcome):
        return True
    committed = any(event.kind == "WRITE" for event in outcome.events)
    # The model sometimes words its question «Оформить? Ответьте «да»» as a plain answer
    # (RESPOND) instead of CLARIFY; it still waits for the customer as long as nothing was
    # written yet.
    return (
        outcome.status in {OutcomeStatus.CLARIFICATION_REQUIRED, OutcomeStatus.AUTONOMOUS_SUCCESS}
        and not committed
        and outcome.role is AgentRole.CONSULTANT
        and (
            any(
                event.kind == "DECISION" and "CONFIRM" in event.reason_code.upper()
                for event in outcome.events
            )
            or _ASKS_FOR_YES.search(outcome.response) is not None
        )
    )


@dataclass(frozen=True)
class _Routed:
    """What the router decided for one message, before any agent runs."""

    roles: tuple[AgentRole, ...]
    scopes: tuple[str | None, ...]
    # Set when no agent runs: the router's own question, or the handoff wording.
    reply: str | None
    handoff: bool
    bucket: str
    reason_code: str
    metadata: dict[str, Any]


class ChannelInbox:
    def __init__(
        self,
        database: PostgresDatabase,
        specialists: dict[AgentRole, SpecialistAgent],
        sender: Sender,
        *,
        business_id: UUID,
        channel: str,
        policy_version: str = "m08-dev-1",
        run_timeout_seconds: int = 60,
        mode: Mode = Mode.SINGLE,
        router: Router | None = None,
        thresholds: Thresholds | None = None,
    ) -> None:
        self._database = database
        self._specialists = specialists
        self._sender = sender
        self._business_id = business_id
        self._channel = channel
        self._policy_version = policy_version
        self._timeout = run_timeout_seconds
        # SINGLE keeps the keyword route; STATIC and ADAPTIVE ask the router (note §1.4).
        self._mode = mode if router is not None else Mode.SINGLE
        self._router = router
        self._thresholds = thresholds or Thresholds()

    def record_status(self, provider_account_id: str, status: DeliveryStatus) -> bool:
        with self._database.transaction(self._business_id) as repository:
            integration = repository.get_integration(self._channel, provider_account_id)
            if integration is None:
                return False
            updated = repository.update_message_status_by_provider_id(
                status.provider_message_id, status.status
            )
        if updated:
            conversation_events.publish(self._business_id, None, "status")
        return updated

    def handle(self, provider_account_id: str, inbound: InboundMessage) -> ChannelReply | None:
        """Process one inbound message end to end; None for duplicates or unknown numbers."""
        correlation_id = uuid4()
        with self._database.transaction(self._business_id) as repository:
            integration = repository.get_integration(self._channel, provider_account_id)
            if integration is None or not integration["enabled"]:
                return None
            integration_id: UUID = integration["id"]
            if repository.find_message_by_provider_id(integration_id, inbound.provider_message_id):
                return None
            getattr(repository, "lock_sender", lambda _channel, _user: None)(
                self._channel, inbound.external_user_id
            )
            identity = repository.get_customer_identity(self._channel, inbound.external_user_id)
            if identity is None:
                customer_id, identity_id = uuid4(), uuid4()
                repository.insert_customer_with_identity(
                    customer_id,
                    identity_id,
                    self._channel,
                    inbound.external_user_id,
                    inbound.display_name,
                )
            else:
                customer_id, identity_id = identity["customer_id"], identity["id"]
            conversation_id = repository.find_open_conversation(identity_id)
            if conversation_id is None:
                conversation_id = uuid4()
                repository.insert_conversation(conversation_id, customer_id, identity_id)
            chat_active = bool(
                getattr(repository, "chat_active_since", lambda _cid, _s: False)(
                    conversation_id, GREETING_PAUSE_SECONDS
                )
            )
            staff_active = bool(
                getattr(repository, "has_staff_reply", lambda _cid: False)(conversation_id)
            )
            repeated = inbound.text is not None and bool(
                getattr(repository, "repeated_inbound", lambda _cid, _body: False)(
                    conversation_id, inbound.text
                )
            )
            message_id = uuid4()
            repository.insert_message(
                message_id,
                conversation_id,
                integration_id,
                inbound.provider_message_id,
                "INBOUND",
                inbound.text or f"[{inbound.message_type} message]",
                "PROCESSED" if staff_active or repeated else "PROCESSING",
                correlation_id,
            )
            previous = repository.latest_run_for_conversation(conversation_id)

        conversation_events.publish(self._business_id, conversation_id, "inbound")

        if staff_active or repeated:
            # A person is handling the chat, or this is a copy of a text just answered.
            return ChannelReply(conversation_id, None, None, "", False)

        if inbound.text is None:
            self._reply(
                conversation_id, inbound.external_user_id, UNSUPPORTED_REPLY, correlation_id
            )
            with self._database.transaction(self._business_id) as repository:
                repository.update_message_status(message_id, "PROCESSED")
            return ChannelReply(conversation_id, None, None, UNSUPPORTED_REPLY, True)

        awaiting = bool(
            previous and (previous["execution_metadata"] or {}).get("awaiting_confirmation")
        )
        write_confirmed = awaiting and AFFIRMATIVE.match(inbound.text) is not None
        available = frozenset(self._specialists)
        role = route(inbound.text, available)
        previous_agent = previous["active_agent"] if previous else None
        if awaiting and previous_agent in {item.value for item in available}:
            role = AgentRole(previous_agent)

        # Routed modes: the router picks the agent, except when the customer is answering a
        # confirmation request, which always returns to the agent that asked.
        routed = None if awaiting else self._route_message(inbound.text, previous)
        plan: list[tuple[AgentRole, str | None]] = [(role, None)]
        if routed is not None and routed.roles:
            plan = list(zip(routed.roles, routed.scopes, strict=True))

        run_id = uuid4()
        deadline = datetime.now(UTC) + timedelta(seconds=self._timeout * len(plan))
        base: dict[str, Any] = {"channel": self._channel, "write_confirmed": write_confirmed}
        with self._database.transaction(self._business_id) as repository:
            if routed is None:
                repository.insert_agent_run(run_id, message_id, plan[0][0].value, deadline, base)
            else:
                base.update(routed.metadata)
                repository.insert_agent_run(
                    run_id,
                    message_id,
                    plan[0][0].value if routed.roles else None,
                    deadline,
                    base,
                    mode=self._mode.value,
                    routing_confidence=routed.bucket,
                    reason_code=routed.reason_code,
                )

        if routed is not None and not routed.roles:
            return self._finish_without_agent(
                routed,
                run_id,
                message_id,
                conversation_id,
                inbound.external_user_id,
                correlation_id,
                base,
                chat_active,
            )

        principal = PrincipalContext(
            PrincipalKind.CUSTOMER,
            identity_id,
            self._business_id,
            customer_id=customer_id,
            identity_id=identity_id,
        )
        results: list[tuple[AgentOutcome, AgentRole]] = []
        hops = 0
        for index, (planned, scope) in enumerate(plan):
            if index:
                # The run row must name the next agent before it may call a tool.
                with self._database.transaction(self._business_id) as repository:
                    repository.set_run_active_agent(run_id, planned.value)
            agent_outcome, acted, agent_hops = self._run(
                principal,
                run_id,
                correlation_id,
                conversation_id,
                inbound.text,
                planned,
                write_confirmed,
                scope,
            )
            results.append((agent_outcome, acted))
            hops += agent_hops

        # With two agents the run takes the most demanding status; a pending confirmation
        # keeps its agent active so the customer's YES returns to it.
        outcome, role = max(results, key=lambda pair: _RUN_STATUS_ORDER.index(run_status(pair[0])))
        waiting = [pair for pair in results if _awaits_confirmation(pair[0])]
        if waiting:
            role = waiting[0][1]
        steps = sum(item.model_requests for item, _ in results)
        metadata: dict[str, Any] = {
            **base,
            "outcome": outcome.status.value,
            "awaiting_confirmation": bool(waiting),
            "events": [
                [event.kind, event.reason_code] for item, _ in results for event in item.events
            ][-20:],
            "model_requests": steps,
            "input_tokens": sum(item.input_tokens for item, _ in results),
            "output_tokens": sum(item.output_tokens for item, _ in results),
        }
        if len(results) > 1:
            metadata["agents"] = [
                {"role": acted.value, "status": item.status.value} for item, acted in results
            ]
        status = run_status(outcome)
        extra = {"routing_confidence": routed.bucket} if routed is not None else {}
        with self._database.transaction(self._business_id) as repository:
            repository.update_agent_run(
                run_id,
                status=status,
                active_agent=role.value,
                metadata=metadata,
                step_count=steps,
                handoff_count=hops,
                reason_code=outcome.status.value,
                **extra,
            )
            if status != "SUCCEEDED":
                repository.insert_escalation(uuid4(), run_id, outcome.status.value)
                repository.set_conversation_status(conversation_id, "ESCALATED")
            repository.update_message_status(message_id, "PROCESSED")

        if status == "FAILED" and previous is not None and previous.get("status") == "FAILED":
            conversation_events.publish(self._business_id, conversation_id, "run_updated")
            return ChannelReply(conversation_id, run_id, outcome.status, "", False)

        parts: list[str] = []
        for item, _ in results:
            wording = customer_wording(item, customer_language(inbound.text))
            if wording and wording not in parts:
                parts.append(wording)
        text = "\n\n".join(parts)
        if chat_active:
            text = without_greeting(text)
        delivered = self._reply(conversation_id, inbound.external_user_id, text, correlation_id)
        return ChannelReply(conversation_id, run_id, outcome.status, text, delivered)

    def _route_message(self, text: str, previous: Any) -> _Routed | None:
        """Ask the router which agent serves this message; None keeps the keyword route."""
        if self._mode is Mode.SINGLE or self._router is None:
            return None
        asked_about = ((previous["execution_metadata"] or {}) if previous else {}).get(
            "router_question_for"
        )
        try:
            result = self._router.classify(RouterInput(text, SenderRole.CUSTOMER, asked_about))
        except (ProviderFailure, ValueError, TypeError):
            log.warning("router unavailable; this message uses the keyword route")
            return None
        masked = mask_probabilities(result.probabilities, SenderRole.CUSTOMER)
        if self._mode is Mode.STATIC:
            decision = static_rule(masked)
        else:
            decision = adaptive_rule(
                masked,
                SenderRole.CUSTOMER,
                self._thresholds,
                already_clarified=asked_about is not None,
            )
        action, reason, classes = decision.action, decision.reason, decision.classes
        if action is RoutingAction.HANDOFF and reason == "BELOW_TAU_LOW":
            # A greeting or small talk matches no class. In a live chat the Consultant answers
            # it (and may still escalate); the bench keeps the strict handoff of §1.4.
            action, reason = RoutingAction.AGENT, "BELOW_TAU_LOW_DEFAULT_AGENT"
            classes = (RouteClass.CONSULTANT,)
        roles: tuple[AgentRole, ...] = ()
        if action in {RoutingAction.AGENT, RoutingAction.SPLIT}:
            if any(AGENT_FOR_CLASS.get(item) not in self._specialists for item in classes):
                return None
            roles = tuple(AGENT_FOR_CLASS[item] for item in classes)
        elif action not in {RoutingAction.CLARIFY, RoutingAction.HANDOFF}:
            return None

        from platform_backend.orchestration.orchestrator import (  # noqa: PLC0415 - import cycle
            CLARIFY_TEMPLATES,
            TOPIC_LABELS,
            detect_language,
        )

        language = detect_language(text)
        reply: str | None = None
        metadata: dict[str, Any] = {
            "mode": self._mode.value,
            "routing": {
                "action": action.value,
                "classes": [item.value for item in classes],
                "confidence": round(decision.confidence, 4),
                "reason": reason,
                "tau": self._thresholds.tau,
                "tau_low": self._thresholds.tau_low,
            },
            "router": {
                "router_id": result.router_id,
                "probabilities": {
                    key.value: round(value, 4) for key, value in result.probabilities.items()
                },
                "latency_ms": round(result.latency_ms, 1),
                "input_tokens": result.usage.input_tokens,
                "output_tokens": result.usage.output_tokens,
            },
        }
        if action is RoutingAction.CLARIFY:
            labels = TOPIC_LABELS[language]
            reply = CLARIFY_TEMPLATES[language].format(a=labels[classes[0]], b=labels[classes[1]])
            metadata["router_question_for"] = text
        elif action is RoutingAction.HANDOFF:
            reply = HANDOFF_REPLIES[language]
        scopes: tuple[str | None, ...] = tuple(None for _ in roles)
        if action is RoutingAction.SPLIT:
            scopes = tuple(f"{item.value}: {CLASS_DESCRIPTIONS[item]}" for item in classes)
        return _Routed(
            roles,
            scopes,
            reply,
            action is RoutingAction.HANDOFF,
            confidence_bucket(decision.confidence, self._thresholds),
            f"ROUTE_{action.value}_{reason}"[:80],
            metadata,
        )

    def _finish_without_agent(
        self,
        routed: _Routed,
        run_id: UUID,
        message_id: UUID,
        conversation_id: UUID,
        to: str,
        correlation_id: UUID,
        base: dict[str, Any],
        chat_active: bool,
    ) -> ChannelReply:
        """The router's own turn: one clarifying question, or a handoff to a person."""
        outcome = (
            OutcomeStatus.CONTROLLED_ESCALATION
            if routed.handoff
            else OutcomeStatus.CLARIFICATION_REQUIRED
        )
        metadata = {
            **base,
            "outcome": outcome.value,
            "awaiting_confirmation": False,
            "events": [["ROUTER", routed.reason_code]],
            "model_requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
        }
        with self._database.transaction(self._business_id) as repository:
            repository.update_agent_run(
                run_id,
                status="WAITING_HUMAN" if routed.handoff else "SUCCEEDED",
                active_agent=None,
                metadata=metadata,
                step_count=0,
                handoff_count=0,
                reason_code=outcome.value,
                routing_confidence=routed.bucket,
            )
            if routed.handoff:
                repository.insert_escalation(uuid4(), run_id, outcome.value)
                repository.set_conversation_status(conversation_id, "ESCALATED")
            repository.update_message_status(message_id, "PROCESSED")
        text = routed.reply or ""
        if chat_active:
            text = without_greeting(text)
        delivered = self._reply(conversation_id, to, text, correlation_id)
        return ChannelReply(conversation_id, run_id, outcome, text, delivered)

    def _run(
        self,
        principal: PrincipalContext,
        run_id: UUID,
        correlation_id: UUID,
        conversation_id: UUID,
        text: str,
        role: AgentRole,
        write_confirmed: bool,
        task_scope: str | None = None,
    ) -> tuple[AgentOutcome, AgentRole, int]:
        hops = 0
        while True:
            request = SpecialistRequest(
                uuid4(),
                run_id,
                correlation_id,
                principal,
                text,
                conversation_id=conversation_id,
                write_confirmed=write_confirmed,
                policy_version=self._policy_version,
                timeout_seconds=self._timeout,
                task_scope=task_scope,
            )
            outcome = self._specialists[role].run(request)
            target = outcome.handoff_proposal
            if target is None or hops >= 1 or target == role or target not in self._specialists:
                return outcome, role, hops
            # One bounded handoff: the run row must name the active specialist before it may act.
            hops += 1
            role = target
            with self._database.transaction(self._business_id) as repository:
                repository.update_agent_run(
                    run_id,
                    status="RUNNING",
                    active_agent=role.value,
                    metadata={"channel": self._channel, "handoff_from": outcome.role.value},
                    step_count=outcome.model_requests,
                    handoff_count=hops,
                    reason_code="HANDOFF",
                )

    def _reply(self, conversation_id: UUID, to: str, text: str, correlation_id: UUID) -> bool:
        outbound_id = uuid4()
        with self._database.transaction(self._business_id) as repository:
            repository.insert_message(
                outbound_id,
                conversation_id,
                None,
                None,
                "OUTBOUND",
                text,
                "PENDING_DELIVERY",
                correlation_id,
            )
        try:
            provider_message_id = self._sender.send_text(to, text)
        except ChannelSendError:
            with self._database.transaction(self._business_id) as repository:
                repository.update_message_status(outbound_id, "FAILED")
            conversation_events.publish(self._business_id, conversation_id, "outbound")
            return False
        # Channels without delivery receipts (Telegram) report acceptance as delivery.
        accepted = (
            "DELIVERED" if getattr(self._sender, "confirms_delivery", False) else "PENDING_DELIVERY"
        )
        with self._database.transaction(self._business_id) as repository:
            repository.update_message_status(outbound_id, accepted, provider_message_id)
        conversation_events.publish(self._business_id, conversation_id, "outbound")
        return True
