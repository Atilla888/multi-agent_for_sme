"""Dry-run cost estimate before any paid run.

Number of model calls comes from the scenario structure; tokens per call come either from a
calibration file written by an earlier run (measured averages) or from fixed assumptions.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from platform_backend.evaluation.metering import PRICES, Price, Spend
from platform_backend.evaluation.scenario import RoutingType, Scenario
from platform_backend.orchestration.policy import Mode


@dataclass(frozen=True)
class CallProfile:
    """Average tokens of one model call."""

    input_tokens: float
    cache_read_tokens: float
    cache_write_tokens: float
    output_tokens: float

    def cost(self, price: Price) -> float:
        return (
            self.input_tokens * price.input
            + self.cache_read_tokens * price.cache_read
            + self.cache_write_tokens * price.cache_write
            + self.output_tokens * price.output
        ) / 1_000_000


# Assumptions before any measurement: ~5k tokens of context per agent call with the cached
# system prompt and tool schemas (~2.5k) mostly read from cache; ~700 output tokens with
# adaptive thinking at medium effort. Router calls are short.
DEFAULT_AGENT = CallProfile(5_000, 2_000, 300, 700)
DEFAULT_ROUTER = CallProfile(250, 600, 30, 250)


@dataclass(frozen=True)
class Calibration:
    agent: CallProfile
    router: CallProfile
    agent_calls_per_turn: float = 2.5
    source: str = "assumed"

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | None) -> "Calibration":
        if path is None or not path.exists():
            return cls(DEFAULT_AGENT, DEFAULT_ROUTER)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            CallProfile(**data["agent"]),
            CallProfile(**data["router"]),
            float(data.get("agent_calls_per_turn", 2.5)),
            str(data.get("source", path.name)),
        )

    @classmethod
    def from_spend(
        cls, agent: Spend, router: Spend | None, turns: int, source: str
    ) -> "Calibration":
        def profile(spend: Spend | None, default: CallProfile) -> CallProfile:
            if spend is None or spend.requests == 0:
                return default
            n = spend.requests
            return CallProfile(
                spend.input_tokens / n,
                spend.cache_read_tokens / n,
                spend.cache_write_tokens / n,
                spend.output_tokens / n,
            )

        return cls(
            profile(agent, DEFAULT_AGENT),
            profile(router, DEFAULT_ROUTER),
            agent.requests / turns if turns else 2.5,
            source,
        )


def expected_turns(scenario: Scenario) -> int:
    return min(scenario.max_turns, 1 + len(scenario.user_turns))


def expected_calls(scenario: Scenario, mode: Mode, calibration: Calibration) -> tuple[float, int]:
    """(agent calls, router calls) expected for one scenario in one mode."""
    turns = expected_turns(scenario)
    router_calls = 0 if mode is Mode.SINGLE else turns
    agents_per_turn = (
        2.0 if (mode is Mode.ADAPTIVE and scenario.routing_type is RoutingType.TWO_TASKS) else 1.0
    )
    if mode is not Mode.SINGLE and scenario.routing_type is RoutingType.NEEDS_PERSON:
        agents_per_turn = 0.5  # the router usually hands off without an agent call
    return turns * agents_per_turn * calibration.agent_calls_per_turn, router_calls


def estimate_usd(
    scenarios: list[Scenario], modes: list[Mode], model: str, calibration: Calibration
) -> float:
    price = PRICES[model]
    total = 0.0
    for scenario in scenarios:
        for mode in modes:
            agent_calls, router_calls = expected_calls(scenario, mode, calibration)
            total += agent_calls * calibration.agent.cost(price)
            total += router_calls * calibration.router.cost(price)
    return total


ESTIMATE_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")


def estimate_table(
    scenarios: list[Scenario], modes: list[Mode], calibration: Calibration
) -> list[tuple[str, Price, float]]:
    return [
        (model, PRICES[model], estimate_usd(scenarios, modes, model, calibration))
        for model in ESTIMATE_MODELS
    ]
