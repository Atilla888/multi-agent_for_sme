"""Mode switch of the orchestrator with a fake router, fake agents and an in-memory store."""

from contextlib import contextmanager
from uuid import UUID, uuid4

import pytest

from platform_backend.agents.contracts import (
    AgentEvent,
    AgentOutcome,
    Confidence,
    OutcomeStatus,
)
from platform_backend.agents.runtime import SpecialistAgent
from platform_backend.domain.context import (
    AgentRole,
    ExecutionContext,
    PrincipalContext,
    PrincipalKind,
)
from platform_backend.orchestration.orchestrator import (
    DialogueState,
    Orchestrator,
    RunScopedExecutor,
    SenderContext,
    TerminalOutcome,
    detect_language,
)
from platform_backend.orchestration.policy import Mode, RoutingAction, Thresholds
from platform_backend.orchestration.router import RouteClass, RouterResult, SenderRole
from platform_backend.tools.contracts import ResultStatus, ToolResult

BUSINESS = uuid4()


class FakeRepository:
    def __init__(self, store):
        self.store = store

    def insert_message(
        self,
        message_id,
        conversation_id,
        integration_id,
        provider_id,
        direction,
        body,
        status,
        correlation_id,
    ):
        self.store["messages"].append((direction, body))

    def insert_agent_run(
        self,
        run_id,
        message_id,
        active_agent,
        deadline,
        metadata,
        *,
        mode,
        routing_confidence,
        reason_code,
    ):
        self.store["runs"][run_id] = {
            "mode": mode,
            "active_agent": active_agent,
            "routing_confidence": routing_confidence,
            "reason_code": reason_code,
            "status": "RUNNING",
        }

    def set_run_active_agent(self, run_id, active_agent):
        self.store["runs"][run_id]["active_agent"] = active_agent
        self.store["switches"].append(active_agent)

    def get_run_status(self, run_id):
        run = self.store["runs"][run_id]
        return (run["status"], None, run["active_agent"])

    def update_agent_run(
        self,
        run_id,
        *,
        status,
        active_agent,
        metadata,
        step_count,
        handoff_count,
        reason_code,
        routing_confidence=None,
    ):
        run = self.store["runs"][run_id]
        run.update(
            status=status, active_agent=active_agent, metadata=metadata, final_reason=reason_code
        )
        if routing_confidence is not None:
            run["routing_confidence"] = routing_confidence

    def insert_escalation(self, escalation_id, run_id, reason):
        self.store["escalations"].append(reason)

    def set_conversation_status(self, conversation_id, status):
        self.store["conversation_status"] = status

    def update_message_status(self, message_id, status):
        pass


class FakeDatabase:
    def __init__(self):
        self.store = {
            "messages": [],
            "runs": {},
            "escalations": [],
            "switches": [],
        }

    @contextmanager
    def transaction(self, business_id):
        yield FakeRepository(self.store)


class FakeRouter:
    router_id = "fake"

    def __init__(self, *probabilities):
        self.queue = list(probabilities)
        self.inputs = []

    def classify(self, request):
        self.inputs.append(request)
        values = self.queue.pop(0)
        return RouterResult({RouteClass(key): value for key, value in values.items()}, "fake", 1.0)


class FakeAgent:
    def __init__(
        self, role, status=OutcomeStatus.AUTONOMOUS_SUCCESS, text=None, events=(), extra_roles=()
    ):
        self.role = role
        self.roles = (role, *extra_roles)
        self.status = status
        self.text = text or f"{role.value} answer"
        self.events = events
        self.requests = []

    def run(self, request):
        self.requests.append(request)
        return AgentOutcome(
            request.run_id,
            self.role,
            self.status,
            self.text,
            Confidence.HIGH,
            (),
            (),
            tuple(self.events),
            "",
            "",
            1,
            10,
            5,
            1.0,
        )


def _sender(role=SenderRole.CUSTOMER):
    principal = PrincipalContext(
        PrincipalKind.CUSTOMER, uuid4(), BUSINESS, customer_id=uuid4(), identity_id=uuid4()
    )
    return SenderContext(role, principal, uuid4(), uuid4())


def _orchestrator(mode, router=None, agents=None, single=None):
    database = FakeDatabase()
    specialists = agents or {role: FakeAgent(role) for role in AgentRole}
    single_agents = single or {
        SenderRole.CUSTOMER: FakeAgent(
            AgentRole.CONSULTANT, text="single answer", extra_roles=(AgentRole.SUPPORT,)
        ),
        SenderRole.OWNER: FakeAgent(AgentRole.ANALYTICS, text="single owner answer"),
    }
    orchestrator = Orchestrator(
        database,
        mode=mode,
        specialists=specialists,
        single_agents=single_agents,
        executor=RunScopedExecutor(None, database),
        router=router,
        thresholds=Thresholds(0.5, 0.2),
    )
    return orchestrator, database, specialists, single_agents


def test_single_mode_uses_no_router_and_one_agent():
    orchestrator, database, specialists, single = _orchestrator(Mode.SINGLE)
    result, state = orchestrator.handle(_sender(), "Есть Samba 42?", DialogueState())
    assert result.outcome is TerminalOutcome.RESOLVED
    assert result.text == "single answer"
    assert result.router is None and result.routing is None
    assert len(single[SenderRole.CUSTOMER].requests) == 1
    assert all(not agent.requests for agent in specialists.values())
    run = next(iter(database.store["runs"].values()))
    assert run["mode"] == "SINGLE"
    assert run["routing_confidence"] == "UNKNOWN"


def test_static_and_adaptive_differ_only_in_the_rule():
    probabilities = {"Consultant": 0.3, "Support": 0.25, "Human": 0.05}
    static, static_db, static_agents, _ = _orchestrator(Mode.STATIC, FakeRouter(probabilities))
    adaptive, adaptive_db, adaptive_agents, _ = _orchestrator(
        Mode.ADAPTIVE, FakeRouter(probabilities)
    )
    static_result, _ = static.handle(_sender(), "ну это короче", DialogueState())
    adaptive_result, adaptive_state = adaptive.handle(_sender(), "ну это короче", DialogueState())

    assert static_result.routing.action is RoutingAction.AGENT
    assert static_result.outcome is TerminalOutcome.RESOLVED
    assert len(static_agents[AgentRole.CONSULTANT].requests) == 1
    assert next(iter(static_db.store["runs"].values()))["mode"] == "STATIC_MULTI"

    assert adaptive_result.routing.action is RoutingAction.CLARIFY
    assert adaptive_result.outcome is TerminalOutcome.CLARIFY
    assert adaptive_result.router_clarification
    assert "подобрать или заказать товар" in adaptive_result.text
    assert all(not agent.requests for agent in adaptive_agents.values())
    run = next(iter(adaptive_db.store["runs"].values()))
    assert run["mode"] == "ADAPTIVE_MULTI"
    assert run["routing_confidence"] == "MEDIUM"
    assert adaptive_state.router_question_for == "ну это короче"


def test_adaptive_split_runs_both_agents_with_a_scope_and_joins_replies():
    router = FakeRouter({"Consultant": 0.8, "Support": 0.9, "Human": 0.0})
    orchestrator, database, agents, _ = _orchestrator(Mode.ADAPTIVE, router)
    result, _ = orchestrator.handle(_sender(), "Есть 42? И где мой заказ?", DialogueState())
    assert result.routing.action is RoutingAction.SPLIT
    assert result.roles == (AgentRole.SUPPORT, AgentRole.CONSULTANT)
    assert result.text == "Support answer\n\nConsultant answer"
    support_request = agents[AgentRole.SUPPORT].requests[0]
    consultant_request = agents[AgentRole.CONSULTANT].requests[0]
    assert support_request.task_scope.startswith("Support")
    assert consultant_request.task_scope.startswith("Consultant")
    assert support_request.run_id == consultant_request.run_id
    assert database.store["switches"] == ["Support", "Consultant"]


def test_split_outcome_takes_the_most_demanding_part():
    agents = {role: FakeAgent(role) for role in AgentRole}
    agents[AgentRole.SUPPORT] = FakeAgent(AgentRole.SUPPORT, OutcomeStatus.CONTROLLED_ESCALATION)
    router = FakeRouter({"Consultant": 0.8, "Support": 0.9, "Human": 0.0})
    orchestrator, database, _, _ = _orchestrator(Mode.ADAPTIVE, router, agents)
    result, _ = orchestrator.handle(_sender(), "two tasks", DialogueState())
    assert result.outcome is TerminalOutcome.HANDOFF
    assert database.store["escalations"] == ["HANDOFF"]


def test_adaptive_human_hands_off_without_an_agent():
    router = FakeRouter({"Consultant": 0.6, "Support": 0.1, "Human": 0.9})
    orchestrator, database, agents, _ = _orchestrator(Mode.ADAPTIVE, router)
    result, _ = orchestrator.handle(_sender(), "Хочу вернуть товар", DialogueState())
    assert result.outcome is TerminalOutcome.HANDOFF
    assert all(not agent.requests for agent in agents.values())
    run = next(iter(database.store["runs"].values()))
    assert run["status"] == "WAITING_HUMAN"
    assert run["active_agent"] is None
    assert database.store["escalations"] == ["HANDOFF"]


def test_second_unclear_message_after_router_question_hands_off():
    router = FakeRouter(
        {"Consultant": 0.3, "Support": 0.25, "Human": 0.1},
        {"Consultant": 0.35, "Support": 0.3, "Human": 0.1},
    )
    orchestrator, _, _, _ = _orchestrator(Mode.ADAPTIVE, router)
    first, state = orchestrator.handle(_sender(), "ну это", DialogueState())
    second, _ = orchestrator.handle(_sender(), "не знаю", state)
    assert first.outcome is TerminalOutcome.CLARIFY
    assert router.inputs[1].previous_message == "ну это"
    assert second.routing.reason == "STILL_UNCLEAR_AFTER_CLARIFICATION"
    assert second.outcome is TerminalOutcome.HANDOFF


def test_confirmation_reply_returns_to_the_asking_agent_without_the_router():
    asks = AgentEvent("TOOL_REJECTED", "CONFIRMATION_REQUIRED")
    agents = {role: FakeAgent(role) for role in AgentRole}
    agents[AgentRole.CONSULTANT] = FakeAgent(
        AgentRole.CONSULTANT, OutcomeStatus.CLARIFICATION_REQUIRED, "Confirm?", (asks,)
    )
    router = FakeRouter({"Consultant": 0.9, "Support": 0.0, "Human": 0.0})
    orchestrator, _, _, _ = _orchestrator(Mode.ADAPTIVE, router, agents)
    first, state = orchestrator.handle(_sender(), "Оформите Samba 42", DialogueState())
    assert first.awaiting_confirmation
    assert state.awaiting_confirmation is AgentRole.CONSULTANT
    orchestrator.handle(_sender(), "Да", state)
    assert len(router.inputs) == 1  # no second router call
    assert agents[AgentRole.CONSULTANT].requests[1].write_confirmed is True
    orchestrator.handle(_sender(), "Подумаю", state)
    assert agents[AgentRole.CONSULTANT].requests[2].write_confirmed is False


def test_owner_class_without_agent_is_not_served():
    router = FakeRouter({"Analytics": 0.1, "SMM": 0.9})
    orchestrator, _, _, _ = _orchestrator(Mode.ADAPTIVE, router)
    owner = _sender(SenderRole.OWNER)
    result, _ = orchestrator.handle(owner, "Подготовь пост", DialogueState())
    assert result.routing.reason == "AGENT_NOT_IMPLEMENTED"
    assert result.outcome is TerminalOutcome.CLARIFY


def test_multi_modes_need_a_router():
    with pytest.raises(ValueError):
        _orchestrator(Mode.STATIC, None)


def test_language_detection_for_templates():
    assert detect_language("Сәлеметсіз бе, қанша тұрады?") == "kk"
    assert detect_language("Где мой заказ?") == "ru"
    assert detect_language("Where is my order?") == "en"


class RecordingInner:
    def __init__(self):
        self.calls = []

    def execute(self, tool_name, payload, context):
        self.calls.append((tool_name, context.agent_role))
        from datetime import UTC, datetime

        return ToolResult(
            tool_call_id=uuid4(), status=ResultStatus.SUCCEEDED, observed_at=datetime.now(UTC)
        )


def _context(run_id, role):
    from datetime import UTC, datetime, timedelta

    principal = PrincipalContext(PrincipalKind.CUSTOMER, uuid4(), BUSINESS)
    return ExecutionContext(
        principal, role, run_id, uuid4(), "v", datetime.now(UTC) + timedelta(minutes=1)
    )


def test_run_scoped_executor_moves_the_active_role_only_when_authorised():
    database = FakeDatabase()
    run_id = UUID(int=1)
    database.store["runs"][run_id] = {"status": "RUNNING", "active_agent": "Consultant"}
    inner = RecordingInner()
    executor = RunScopedExecutor(inner, database)
    executor.authorise(run_id, (AgentRole.CONSULTANT, AgentRole.SUPPORT))
    executor.execute("get_delivery_status", {}, _context(run_id, AgentRole.SUPPORT))
    assert database.store["runs"][run_id]["active_agent"] == "Support"
    executor.release(run_id)
    # Not authorised any more: the row is left alone and the executor's own check decides.
    executor.execute("get_sales_report", {}, _context(run_id, AgentRole.ANALYTICS))
    assert database.store["runs"][run_id]["active_agent"] == "Support"
    assert [call[0] for call in inner.calls] == ["get_delivery_status", "get_sales_report"]


def test_single_agent_tools_run_under_the_owning_role():
    agent = SpecialistAgent(
        AgentRole.CONSULTANT,
        provider=None,
        brain=None,
        executor=None,
        extra_roles=(AgentRole.SUPPORT,),
    )
    assert agent.roles == (AgentRole.CONSULTANT, AgentRole.SUPPORT)
    assert "get_delivery_status" in agent.allowed_tools
    assert "create_order" in agent.allowed_tools
    assert "get_sales_report" not in agent.allowed_tools
    assert agent.role_for_tool("get_delivery_status") is AgentRole.SUPPORT
    assert agent.role_for_tool("get_order") is AgentRole.CONSULTANT
    assert "Consultant duties" in agent.prompt and "Support duties" in agent.prompt
    specialist = SpecialistAgent(AgentRole.SUPPORT, provider=None, brain=None, executor=None)
    assert specialist.roles == (AgentRole.SUPPORT,)
    assert "duties" not in specialist.prompt
