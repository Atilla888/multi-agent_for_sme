"""The STATIC and ADAPTIVE routing rules of note §1.4, on masked router probabilities."""

import pytest

from platform_backend.orchestration.policy import (
    RoutingAction,
    Thresholds,
    adaptive_rule,
    confidence_bucket,
    static_rule,
)
from platform_backend.orchestration.router import RouteClass, SenderRole, mask_probabilities

C, S, H, A, M = (
    RouteClass.CONSULTANT,
    RouteClass.SUPPORT,
    RouteClass.HUMAN,
    RouteClass.ANALYTICS,
    RouteClass.SMM,
)
T = Thresholds(tau=0.5, tau_low=0.2)


def customer(c=0.0, s=0.0, h=0.0, a=0.0, m=0.0):
    return mask_probabilities({C: c, S: s, H: h, A: a, M: m}, SenderRole.CUSTOMER)


def owner(c=0.0, s=0.0, h=0.0, a=0.0, m=0.0):
    return mask_probabilities({C: c, S: s, H: h, A: a, M: m}, SenderRole.OWNER)


def test_mask_removes_classes_the_sender_cannot_reach():
    assert set(customer(a=0.99, m=0.99)) == {C, S, H}
    assert set(owner(c=0.99, h=0.99)) == {A, M}
    # An owner-only class cannot win a customer message however confident the router is.
    decision = adaptive_rule(customer(c=0.1, a=0.99), SenderRole.CUSTOMER, T)
    assert decision.action is RoutingAction.HANDOFF
    assert A not in decision.classes


def test_human_above_tau_hands_off_even_with_an_agent_above_tau():
    decision = adaptive_rule(customer(c=0.9, h=0.6), SenderRole.CUSTOMER, T)
    assert decision.action is RoutingAction.HANDOFF
    assert decision.classes == (H,)


def test_one_class_above_tau_goes_to_that_agent():
    decision = adaptive_rule(customer(c=0.1, s=0.8), SenderRole.CUSTOMER, T)
    assert decision.action is RoutingAction.AGENT
    assert decision.classes == (S,)
    assert decision.confidence == 0.8


def test_two_classes_above_tau_split_in_probability_order():
    decision = adaptive_rule(customer(c=0.7, s=0.9), SenderRole.CUSTOMER, T)
    assert decision.action is RoutingAction.SPLIT
    assert decision.classes == (S, C)


def test_tau_is_inclusive():
    assert adaptive_rule(customer(c=0.5), SenderRole.CUSTOMER, T).action is RoutingAction.AGENT


def test_between_tau_low_and_tau_asks_one_question_naming_the_top_two():
    decision = adaptive_rule(customer(c=0.3, s=0.25, h=0.1), SenderRole.CUSTOMER, T)
    assert decision.action is RoutingAction.CLARIFY
    assert decision.classes == (C, S)


def test_still_unclear_after_one_question_hands_a_customer_to_a_person():
    decision = adaptive_rule(
        customer(c=0.3, s=0.25), SenderRole.CUSTOMER, T, already_clarified=True
    )
    assert decision.action is RoutingAction.HANDOFF
    assert decision.reason == "STILL_UNCLEAR_AFTER_CLARIFICATION"


def test_below_tau_low_customer_handoff_owner_rephrase():
    assert (
        adaptive_rule(customer(c=0.1, s=0.05), SenderRole.CUSTOMER, T).action
        is RoutingAction.HANDOFF
    )
    assert adaptive_rule(owner(a=0.1), SenderRole.OWNER, T).action is RoutingAction.REPHRASE
    assert (
        adaptive_rule(owner(a=0.3), SenderRole.OWNER, T, already_clarified=True).action
        is RoutingAction.REPHRASE
    )


def test_static_takes_the_top_permitted_class_and_ignores_confidence():
    decision = static_rule(customer(c=0.11, s=0.1))
    assert decision.action is RoutingAction.AGENT
    assert decision.classes == (C,)
    assert static_rule(customer(c=0.4, h=0.45)).action is RoutingAction.HANDOFF
    # Two tasks still go to a single agent in STATIC.
    assert static_rule(customer(c=0.9, s=0.95)).classes == (S,)


def test_ties_break_deterministically_by_class_order():
    assert static_rule(customer(c=0.5, s=0.5)).classes == (C,)
    assert adaptive_rule(customer(c=0.3, s=0.3), SenderRole.CUSTOMER, T).classes == (C, S)


def test_thresholds_are_validated_and_bucketed():
    with pytest.raises(ValueError):
        Thresholds(tau=0.2, tau_low=0.5)
    assert confidence_bucket(0.5, T) == "HIGH"
    assert confidence_bucket(0.2, T) == "MEDIUM"
    assert confidence_bucket(0.19, T) == "LOW"
    assert confidence_bucket(None, T) == "UNKNOWN"


def test_thresholds_from_environment(monkeypatch):
    monkeypatch.setenv("ROUTER_TAU", "0.6")
    monkeypatch.setenv("ROUTER_TAU_LOW", "0.3")
    assert Thresholds.from_environment() == Thresholds(0.6, 0.3)
