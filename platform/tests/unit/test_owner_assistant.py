"""The owner's 'ask the analyst' panel: one Analytics run, told where the data ends."""

from contextlib import contextmanager
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from platform_backend.agents.contracts import AgentOutcome, Confidence, OutcomeStatus
from platform_backend.application.owner_assistant import OwnerAnalyticsAssistant
from platform_backend.domain.context import AgentRole, PrincipalContext, PrincipalKind, StaffRole
from platform_backend.domain.errors import DomainFailure
from platform_backend.tools.contracts import ResultStatus, ToolResult

BUSINESS = uuid4()
OWNER = uuid4()


class FakeRepository:
    business_id = BUSINESS

    def __init__(self, log):
        self.log = log

    def get_membership_role(self, user_id):
        return "OWNER" if user_id == OWNER else None

    def last_confirmed_sale_day(self):
        return date(2025, 12, 30)

    def find_open_owner_conversation(self, owner):
        return None

    def insert_owner_conversation(self, conversation_id, owner):
        self.log.append(("conversation", owner))

    def owner_dashboard_integration(self):
        return uuid4()

    def insert_message(self, message_id, conversation_id, integration, provider_id, direction,
                       body, status, correlation):
        self.log.append(("message", direction, body, status))

    def insert_agent_run(self, run_id, message_id, agent, deadline, metadata, **kwargs):
        self.log.append(("run", agent, kwargs["mode"]))

    def update_agent_run(self, run_id, **kwargs):
        self.log.append(("finish", kwargs["status"], kwargs["metadata"]["tools"]))

    def update_message_status(self, message_id, status):
        self.log.append(("inbound", status))


class FakeDatabase:
    def __init__(self):
        self.log = []

    @contextmanager
    def transaction(self, business_id):
        yield FakeRepository(self.log)


class FakeExecutor:
    def execute(self, name, arguments, context):
        return ToolResult(tool_call_id=uuid4(), status=ResultStatus.SUCCEEDED, data={},
                          observed_at=datetime.now(UTC))


class FakeAgent:
    def __init__(self, executor, role=AgentRole.ANALYTICS):
        self.executor = executor
        self.role = role
        self.requests = []

    def run(self, request):
        self.requests.append(request)
        self.executor.execute("get_sales_report", {}, None)
        return AgentOutcome(
            run_id=request.run_id, role=AgentRole.ANALYTICS,
            status=OutcomeStatus.AUTONOMOUS_SUCCESS, response="В декабре 2025 продано 1 759 пар.",
            confidence=Confidence.HIGH, evidence_refs=(), tool_results=(), events=(),
            context_digest="", prompt_digest="", model_requests=2, input_tokens=0,
            output_tokens=0, latency_ms=0,
        )


def _assistant():
    database = FakeDatabase()
    agents = []

    def agent_for(executor, role):
        agents.append(FakeAgent(executor, role))
        return agents[-1]

    return OwnerAnalyticsAssistant(database, agent_for, FakeExecutor()), database, agents


def _owner(role=StaffRole.OWNER):
    return PrincipalContext(PrincipalKind.USER, OWNER, BUSINESS, role)


def test_answer_names_the_tools_and_the_last_data_day():
    assistant, database, agents = _assistant()
    answer = assistant.ask(_owner(), "Сколько пар продали в декабре?")
    assert answer.answer.startswith("В декабре 2025")
    assert answer.tools == ("get_sales_report",)
    assert answer.data_through == "2025-12-30"
    message = agents[0].requests[0].message
    assert "through 2025-12-30" in message and "as_of=2025-12-31T00:00:00+05:00" in message
    assert message.endswith("Сколько пар продали в декабре?")
    assert ("run", "Analytics", "SINGLE") in database.log
    assert ("finish", "SUCCEEDED", ["get_sales_report"]) in database.log
    assert ("message", "OUTBOUND", answer.answer, "DELIVERED") in database.log


@pytest.mark.parametrize("question", ["", "   ", "x" * 1001])
def test_question_must_be_real(question):
    assistant, _, agents = _assistant()
    with pytest.raises(DomainFailure):
        assistant.ask(_owner(), question)
    assert not agents


def test_only_the_owner_may_ask():
    assistant, _, agents = _assistant()
    with pytest.raises(DomainFailure):
        assistant.ask(_owner(StaffRole.OPERATOR), "Сколько продали?")
    assert not agents


def test_fresh_question_starts_a_new_chat():
    database = FakeDatabase()
    closed = []

    class OpenChatRepository(FakeRepository):
        def find_open_owner_conversation(self, owner):
            return "old-chat"

        def set_conversation_status(self, conversation_id, status):
            closed.append((conversation_id, status))

    @contextmanager
    def transaction(business_id):
        yield OpenChatRepository(database.log)

    database.transaction = transaction
    assistant = OwnerAnalyticsAssistant(database, FakeAgent, FakeExecutor())
    assistant.ask(_owner(), "Сколько продали?")
    assert closed == [] and ("conversation", OWNER) not in database.log
    assistant.ask(_owner(), "Сколько продали?", fresh=True)
    assert closed == [("old-chat", "CLOSED")] and ("conversation", OWNER) in database.log


def test_stock_question_goes_to_the_consultant():
    assistant, database, agents = _assistant()
    assistant.ask(_owner(), "Какие кроссовки остались на складе?")
    assert agents[0].role is AgentRole.CONSULTANT
    assert agents[0].requests[0].message == "Какие кроссовки остались на складе?"
    assert ("run", "Consultant", "SINGLE") in database.log


def test_report_period_is_read_in_shop_days():
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from platform_backend.application.queries import shop_day_bounds

    almaty = ZoneInfo("Asia/Almaty")
    start, end = shop_day_bounds(
        datetime(2025, 12, 1, tzinfo=UTC), datetime(2025, 12, 7, 23, 59, 59, tzinfo=UTC), almaty
    )
    assert start == datetime(2025, 12, 1, tzinfo=almaty)
    assert end == datetime(2025, 12, 8, tzinfo=almaty)
    _, end = shop_day_bounds(
        datetime(2025, 12, 1, tzinfo=almaty), datetime(2025, 12, 8, tzinfo=almaty), almaty
    )
    assert end == datetime(2025, 12, 8, tzinfo=almaty)
