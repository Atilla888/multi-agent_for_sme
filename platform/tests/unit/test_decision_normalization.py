"""Model decisions are cleaned of empty and inapplicable fields before the strict check."""

import json

from platform_backend.agents.contracts import AgentDecision
from platform_backend.agents.runtime import _normalize_proposal


def test_empty_fields_and_foreign_tool_fields_are_dropped():
    cleaned = _normalize_proposal(
        {
            "decision": "RESPOND",
            "confidence": "HIGH",
            "reason_code": "STOCK_FOUND",
            "response": "Есть в наличии.",
            "clarification": "",
            "tool_name": "find_product",
            "tool_arguments": {},
            "target_agent": "Consultant",
            "evidence_refs": None,
        }
    )
    assert cleaned == {
        "decision": "RESPOND",
        "confidence": "HIGH",
        "reason_code": "STOCK_FOUND",
        "response": "Есть в наличии.",
    }


def test_a_long_reason_code_is_cut_to_its_label():
    cleaned = _normalize_proposal(
        {
            "decision": "CLARIFY",
            "confidence": "MEDIUM",
            "reason_code": "SIZE_MISSING: " + "the customer did not say which size they wear " * 3,
            "clarification": "Какой у вас размер?",
        }
    )
    assert cleaned["reason_code"] == "SIZE_MISSING"
    AgentDecision.model_validate_json(json.dumps(cleaned))


def test_each_step_gets_its_own_correction():
    """Pilot 2026-12-21: after a tool result the model wrote CALL_TOOL as text a second
    time, and because the one correction was already spent the customer went to a manager."""
    from uuid import uuid4

    from platform_backend.agents.contracts import OutcomeStatus
    from platform_backend.agents.runtime import SpecialistAgent
    from platform_backend.domain.context import AgentRole
    from tests.experimental.test_ollama_specialist_runtime import (
        ControlledProvider,
        RecordingExecutor,
        StubBrain,
        _make_request,
    )

    text_tool_call = {"decision": "CALL_TOOL", "confidence": "HIGH", "reason_code": "LOOKUP"}
    provider = ControlledProvider(
        [
            text_tool_call,
            {
                "decision": "CALL_TOOL",
                "confidence": "UNKNOWN",
                "reason_code": "MODEL_TOOL_PROPOSAL",
                "tool_name": "get_order",
                "tool_arguments": {"order_id": str(uuid4())},
                "evidence_refs": [],
            },
            text_tool_call,
            {
                "decision": "RESPOND",
                "confidence": "HIGH",
                "reason_code": "ANSWERED",
                "response": "Ваш заказ подтверждён.",
            },
        ]
    )
    agent = SpecialistAgent(
        AgentRole.SUPPORT, provider=provider, brain=StubBrain(), executor=RecordingExecutor()
    )
    outcome = agent.run(_make_request(AgentRole.SUPPORT, "Где мой заказ?"))
    # Both slips were corrected and the run reached the final decision (no safe failure).
    assert outcome.status is not OutcomeStatus.SAFE_FAILURE
    assert outcome.model_requests == 4
    assert [e.reason_code for e in outcome.events].count("INVALID_STRUCTURED_DECISION") == 2


def test_tool_without_parameters_keeps_its_empty_arguments():
    from platform_backend.agents.contracts import AgentDecision
    from platform_backend.agents.runtime import _normalize_proposal

    proposal = {
        "decision": "CALL_TOOL",
        "confidence": "UNKNOWN",
        "reason_code": "MODEL_TOOL_PROPOSAL",
        "tool_name": "find_customer",
        "tool_arguments": {},
        "evidence_refs": [],
    }
    import json

    decision = AgentDecision.model_validate_json(json.dumps(_normalize_proposal(proposal)))
    assert decision.tool_name == "find_customer" and decision.tool_arguments == {}


def test_order_quantity_may_be_a_whole_number():
    import json

    from platform_backend.tools.contracts import CreateOrderInput

    line = {
        "product_id": "bd49a8cc-87ce-5091-a5f1-6bc43d18fb28",
        "quantity": 1,
        "quoted_product_version": 1,
    }
    raw = json.dumps({"customer_id": "bd49a8cc-87ce-5091-a5f1-6bc43d18fb28", "items": [line]})
    assert CreateOrderInput.model_validate_json(raw).items[0].quantity == "1"
