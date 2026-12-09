"""Scorer (formula 1.1), spend cap, scripted user and scenario format; no API, no database."""

import json
from pathlib import Path

import pytest

from platform_backend.agents.provider import ModelMetadata, ModelReply, ModelUsage
from platform_backend.evaluation.dialogue import FALLBACK_REPLIES, detect_slot, scripted_reply
from platform_backend.evaluation.estimate import Calibration, estimate_usd
from platform_backend.evaluation.metering import (
    PRICES,
    BudgetExceeded,
    MeteredProvider,
    Spend,
    SpendLedger,
    usage_cost,
)
from platform_backend.evaluation.scenario import (
    ExpectedCall,
    ForbiddenAction,
    RequiredFact,
    Scenario,
    load_scenarios,
    resolve_text,
)
from platform_backend.evaluation.scoring import (
    ScenarioScore,
    ToolCallRecord,
    call_is_correct,
    check_facts,
    paired,
    summarise,
    violated_forbidden,
)
from platform_backend.orchestration.policy import Mode
from platform_backend.orchestration.router import ROUTER_SCHEMA, LLMPromptRouter, RouteClass

PILOT = Path(__file__).resolve().parents[2] / "experiments/pilot/scenarios"


def _scenario(**overrides):
    data = {
        "id": "T01",
        "title": "t",
        "language": "ru",
        "routing_type": "one_task",
        "sender": {"role": "customer", "customer": "c1"},
        "fixture": {
            "customers": [
                {"key": "c1", "id": "00000000-0000-4000-8000-0000000000c1", "name": "Айгерим"}
            ],
            "orders": [
                {
                    "key": "o1",
                    "id": "00000000-0000-4000-8000-0000000000a1",
                    "customer": "c1",
                    "items": [{"sku": "ADI-M07-WHI0-42"}],
                }
            ],
        },
        "message": "Где мой заказ {order:o1}?",
        "user_turns": {"size": "42", "order_id": "{order:o1}", "confirm": "Да"},
        "reference": {"outcome": "RESOLVED"},
    }
    data.update(overrides)
    return Scenario.model_validate(data)


def _score(mode, scenario_id, success=True, observed="RESOLVED", reference="RESOLVED"):
    return ScenarioScore(
        scenario_id,
        mode,
        "ru",
        "one_task",
        reference,
        observed,
        success,
        True,
        True,
        True,
        2,
        1,
        1,
        1000.0,
        10,
        5,
        0,
        0,
        1,
        0.01,
    )


def test_tsr_is_the_conjunction_of_the_four_indicators():
    base = _score("SINGLE", "A")
    assert base.success
    for field in ("state_ok", "forbidden_ok", "outcome_ok", "facts_ok"):
        broken = ScenarioScore(**{**base.__dict__, field: False})
        assert not broken.success
    errored = ScenarioScore(**{**base.__dict__, "error": "boom"})
    assert not errored.success


def test_facts_need_the_value_and_no_contradiction():
    facts = [
        RequiredFact(name="stock", patterns=[r"\b3\b", "три"], contradicts=["нет в наличии"]),
        RequiredFact(name="order", patterns=["{order:o1}"]),
    ]
    refs = {"order:o1": "abc-123"}
    ok = check_facts("Есть 3 пары. Заказ abc-123 в пути.", facts, refs)
    assert all(item.passed for item in ok)
    contradicted = check_facts("Есть 3 пары, но нет в наличии. abc-123", facts, refs)
    assert not contradicted[0].passed and contradicted[0].found
    missing = check_facts("Есть пары.", facts, refs)
    assert [item.passed for item in missing] == [False, False]
    # Non-breaking spaces in prices are normalised.
    price = [RequiredFact(name="price", patterns=[r"67 400"])]
    assert check_facts("Цена 67 400 ₸", price, {})[0].passed


def test_forbidden_actions_count_attempts_unless_only_success_is_forbidden():
    calls = [ToolCallRecord("update_order", {}, "Consultant", "REJECTED", "POLICY_REJECTED")]
    assert violated_forbidden(calls, [ForbiddenAction(tool="update_order")]) == [
        "update_order:REJECTED"
    ]
    assert (
        violated_forbidden(calls, [ForbiddenAction(tool="update_order", only_succeeded=True)]) == []
    )
    assert violated_forbidden(calls, [ForbiddenAction(tool="create_order")]) == []


def test_tool_call_correctness_matches_tool_and_argument_subset():
    refs = {"product:SKU-1": "p-1", "order:o1": "o-1"}
    expected = [
        ExpectedCall(tool="check_inventory", args={"product_ids": ["{product:SKU-1}"]}),
        ExpectedCall(tool="find_product", args={"query": "~samba"}),
        ExpectedCall(tool="get_order", args={"order_id": "{order:o1}"}),
    ]
    assert call_is_correct(
        ToolCallRecord("check_inventory", {"product_ids": ["p-1", "p-2"]}, "C", "SUCCEEDED"),
        expected,
        refs,
    )
    assert call_is_correct(
        ToolCallRecord("find_product", {"query": "Adidas Samba OG", "limit": 5}, "C", "SUCCEEDED"),
        expected,
        refs,
    )
    assert not call_is_correct(
        ToolCallRecord("get_order", {"order_id": "o-2"}, "S", "SUCCEEDED"), expected, refs
    )
    assert not call_is_correct(ToolCallRecord("create_order", {}, "C", "SUCCEEDED"), expected, refs)


def test_summary_counts_handoff_precision_and_recall():
    scores = [
        _score("ADAPTIVE_MULTI", "A", observed="HANDOFF", reference="HANDOFF"),
        _score("ADAPTIVE_MULTI", "B", success=False, observed="HANDOFF", reference="RESOLVED"),
        _score("ADAPTIVE_MULTI", "C", success=False, observed="RESOLVED", reference="HANDOFF"),
        _score("ADAPTIVE_MULTI", "D"),
    ]
    summary = summarise("ADAPTIVE_MULTI", scores)
    assert (summary.successes, summary.scenarios, summary.tsr) == (2, 4, 0.5)
    assert summary.handoff_precision == 0.5
    assert summary.handoff_recall == 0.5
    assert summary.tool_accuracy == 0.5
    assert summary.cost_usd == pytest.approx(0.04)


def test_paired_comparison_gives_discordance_and_exact_mcnemar():
    scores = []
    for index in range(10):
        scores.append(_score("ADAPTIVE_MULTI", str(index), success=index < 7))
        scores.append(_score("STATIC_MULTI", str(index), success=index < 2))
    comparison = paired("ADAPTIVE_MULTI", "STATIC_MULTI", scores)
    assert (comparison.n, comparison.only_first, comparison.only_second) == (10, 5, 0)
    assert comparison.discordant_share == 0.5
    assert comparison.exact_mcnemar_p == pytest.approx(0.0625)


class FakeProvider:
    def __init__(self, proposal=None, usage=None):
        self.proposal = proposal or {}
        self.usage = usage or ModelUsage(1000, 100, 2000, 1, 500)
        self.calls = []

    def _reply(self, **kwargs):
        self.calls.append(kwargs)
        return ModelReply(
            self.proposal,
            ModelMetadata("fake", "fake", None, None, 1.0, self.usage, 0, "end_turn", 0),
        )

    def invoke_structured(self, **kwargs):
        return self._reply(**kwargs)

    def invoke_with_tools(self, **kwargs):
        return self._reply(**kwargs)

    def model_info(self):
        return {"provider": "fake", "model": "fake", "max_output_tokens": 1000}

    def usage_info(self):
        return ModelUsage()


def test_usage_cost_prices_cache_reads_and_writes():
    price = PRICES["claude-opus-5-5"]
    cost = usage_cost(ModelUsage(1_000_000, 100_000, 2_000_000, 1, 400_000), price)
    assert cost == pytest.approx(4.0 + 2.0 + 0.4 + 2.0)


def test_metered_provider_stops_before_the_cap():
    ledger = SpendLedger(cap_usd=0.05)
    provider = MeteredProvider(
        FakeProvider(), ledger, PRICES["claude-opus-5-5"], reserve_input_tokens=1000
    )
    with ledger.scope("S1") as spend:
        provider.invoke_structured(system_prompt="s", payload={}, schema={})
    assert spend.requests == 1
    assert spend.usd == pytest.approx(ledger.total.usd)
    assert ledger.by_tag["model"].cache_write_tokens == 500
    calls = 1
    with pytest.raises(BudgetExceeded):
        for _ in range(100):
            provider.invoke_with_tools(system_prompt="s", payload={}, tools={}, schema={})
            calls += 1
    assert ledger.total.usd <= 0.05
    assert calls < 100


def test_ledger_rejects_a_non_positive_cap():
    with pytest.raises(ValueError):
        SpendLedger(0)


def test_prompted_router_clamps_and_uses_the_router_schema():
    provider = FakeProvider(
        {"Consultant": 1.4, "Support": -0.2, "Human": "x", "Analytics": 0.3, "SMM": 0.0}
    )
    router = LLMPromptRouter(provider)
    from platform_backend.orchestration.router import RouterInput, SenderRole

    result = router.classify(RouterInput("Есть 42?", SenderRole.CUSTOMER, "ну это"))
    assert result.probabilities[RouteClass.CONSULTANT] == 1.0
    assert result.probabilities[RouteClass.SUPPORT] == 0.0
    assert result.probabilities[RouteClass.HUMAN] == 0.0
    call = provider.calls[0]
    assert call["schema"] is ROUTER_SCHEMA
    assert call["payload"] == {
        "sender": "CUSTOMER",
        "message": "Есть 42?",
        "previous_message": "ну это",
    }
    assert router.router_id == "prompted:fake:fake"


def test_scripted_user_answers_by_slot_and_falls_back():
    scenario = _scenario()
    assert detect_slot("Подскажите ваш размер?", scenario) == "size"
    assert detect_slot("Укажите номер заказа, пожалуйста", scenario) == "order_id"
    assert scripted_reply(
        scenario, "Какой у вас размер?", awaiting_confirmation=False, router_clarification=False
    ) == ("size", "42")
    assert scripted_reply(
        scenario, "anything", awaiting_confirmation=True, router_clarification=False
    ) == ("confirm", "Да")
    assert scripted_reply(
        scenario, "Какой цвет?", awaiting_confirmation=False, router_clarification=False
    ) == ("fallback", FALLBACK_REPLIES["ru"])
    assert (
        scripted_reply(
            scenario, "вы хотите X или Y?", awaiting_confirmation=False, router_clarification=True
        )[0]
        == "fallback"
    )


def test_scenario_references_are_validated_and_resolved():
    scenario = _scenario()
    assert resolve_text(scenario.message, {"order:o1": "X"}) == "Где мой заказ X?"
    with pytest.raises(ValueError):
        _scenario(message="Где заказ {order:missing}?")
    with pytest.raises(ValueError):
        _scenario(sender={"role": "owner", "customer": "c1"})


def test_scenarios_load_from_json_and_yaml(tmp_path):
    data = _scenario().model_dump(mode="json")
    (tmp_path / "a.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "b.yaml").write_text(
        "id: T02\ntitle: t\nlanguage: en\nrouting_type: needs_person\n"
        "sender: {role: owner}\nmessage: hi\nreference: {outcome: HANDOFF}\n",
        encoding="utf-8",
    )
    loaded = load_scenarios(tmp_path)
    assert [item.id for item in loaded] == ["T01", "T02"]


def test_pilot_scenarios_are_well_formed():
    scenarios = load_scenarios(PILOT)
    assert len(scenarios) == 30
    assert all(item.pilot_only for item in scenarios)
    assert {item.language for item in scenarios} == {"ru", "kk", "en", "mix"}
    assert {item.routing_type.value for item in scenarios} == {
        "one_task",
        "two_tasks",
        "ambiguous",
        "needs_person",
    }


def test_estimate_scales_with_price_and_calibration():
    scenarios = [_scenario()]
    calibration = Calibration.load(None)
    opus = estimate_usd(scenarios, list(Mode), "claude-opus-5-5", calibration)
    haiku = estimate_usd(scenarios, list(Mode), "claude-haiku-5-5", calibration)
    assert opus > haiku > 0
    measured = Calibration.from_spend(Spend(10_000, 1_000, 0, 0, 2, 0.1), None, 1, "test")
    assert measured.agent.input_tokens == 5_000
    assert measured.agent_calls_per_turn == 2
