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
