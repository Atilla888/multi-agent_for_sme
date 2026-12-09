"""Routing rules of the STATIC and ADAPTIVE configurations (note §1.3.2, §1.4).

Both rules read only the masked router probabilities and the thresholds; they are pure
functions so the experiment's independent variable is exactly this code.
"""

import os
from dataclasses import dataclass
from enum import StrEnum

from platform_backend.orchestration.router import RouteClass, SenderRole


class Mode(StrEnum):
    """Values match the agent_runs.mode check constraint."""

    SINGLE = "SINGLE"
    STATIC = "STATIC_MULTI"
    ADAPTIVE = "ADAPTIVE_MULTI"


class RoutingAction(StrEnum):
    AGENT = "AGENT"  # one agent handles the message
    SPLIT = "SPLIT"  # two agents, each handles its own task, replies joined
    CLARIFY = "CLARIFY"  # one clarifying question naming the two most probable topics
    HANDOFF = "HANDOFF"  # a person takes the conversation (customer)
    REPHRASE = "REPHRASE"  # the owner is asked to rephrase


@dataclass(frozen=True)
class Thresholds:
    tau: float = 0.5
    tau_low: float = 0.2

    def __post_init__(self) -> None:
        if not 0.0 <= self.tau_low <= self.tau <= 1.0:
            raise ValueError("Router thresholds must satisfy 0 <= tau_low <= tau <= 1")

    @classmethod
    def from_environment(cls) -> "Thresholds":
        return cls(
            tau=float(os.getenv("ROUTER_TAU", "0.5")),
            tau_low=float(os.getenv("ROUTER_TAU_LOW", "0.2")),
        )


@dataclass(frozen=True)
class RoutingDecision:
    action: RoutingAction
    classes: tuple[RouteClass, ...]
    confidence: float
    reason: str


def _ranked(masked: dict[RouteClass, float]) -> list[tuple[RouteClass, float]]:
    # Ties break by the fixed class order so the decision is deterministic.
    order = {item: index for index, item in enumerate(RouteClass)}
    return sorted(masked.items(), key=lambda pair: (-pair[1], order[pair[0]]))


def static_rule(masked: dict[RouteClass, float]) -> RoutingDecision:
    """STATIC: always the most probable permitted class; the confidence is not used."""
    if not masked:
        raise ValueError("No permitted classes")
    top, probability = _ranked(masked)[0]
    if top is RouteClass.HUMAN:
        return RoutingDecision(RoutingAction.HANDOFF, (top,), probability, "TOP_CLASS_HUMAN")
    return RoutingDecision(RoutingAction.AGENT, (top,), probability, "TOP_CLASS")


def adaptive_rule(
    masked: dict[RouteClass, float],
    sender: SenderRole,
    thresholds: Thresholds,
    *,
    already_clarified: bool = False,
) -> RoutingDecision:
    """ADAPTIVE (§1.4, Figure 1.4), applied to the masked probabilities."""
    if not masked:
        raise ValueError("No permitted classes")
    ranked = _ranked(masked)
    top_probability = ranked[0][1]
    selected = [item for item, probability in ranked if probability >= thresholds.tau]
    if RouteClass.HUMAN in selected:
        return RoutingDecision(
            RoutingAction.HANDOFF, (RouteClass.HUMAN,), top_probability, "HUMAN_ABOVE_TAU"
        )
    if len(selected) == 1:
        return RoutingDecision(
            RoutingAction.AGENT, (selected[0],), top_probability, "ONE_ABOVE_TAU"
        )
    if len(selected) >= 2:
        # At most two agents per message; a third class above tau is dropped (not reachable
        # for the current class sets, where a sender has at most two agent classes).
        return RoutingDecision(
            RoutingAction.SPLIT, tuple(selected[:2]), top_probability, "TWO_ABOVE_TAU"
        )
    if top_probability >= thresholds.tau_low and not already_clarified:
        return RoutingDecision(
            RoutingAction.CLARIFY,
            tuple(item for item, _ in ranked[:2]),
            top_probability,
            "BETWEEN_TAU_LOW_AND_TAU",
        )
    reason = "STILL_UNCLEAR_AFTER_CLARIFICATION" if already_clarified else "BELOW_TAU_LOW"
    if sender is SenderRole.CUSTOMER:
        return RoutingDecision(RoutingAction.HANDOFF, (), top_probability, reason)
    return RoutingDecision(RoutingAction.REPHRASE, (), top_probability, reason)


def confidence_bucket(confidence: float | None, thresholds: Thresholds) -> str:
    """Categorical value for agent_runs.routing_confidence; the number goes to metadata."""
    if confidence is None:
        return "UNKNOWN"
    if confidence >= thresholds.tau:
        return "HIGH"
    if confidence >= thresholds.tau_low:
        return "MEDIUM"
    return "LOW"
