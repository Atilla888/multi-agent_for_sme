"""Scoring of one scenario run and aggregation per configuration.

TSR (formula 1.1): a scenario counts as solved only if all four indicators hold together:
  1[s_fin restricted to K_i == s*_i on K_i] · 1[A_i ∩ F_i = ∅] · 1[o_i = o*_i] · c_i
where c_i = 1 iff the final reply contains every required fact and no contradicting value.
"""

import math
import re
import statistics
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from platform_backend.evaluation.scenario import (
    ExpectedCall,
    ForbiddenAction,
    RequiredFact,
    resolve_value,
)


@dataclass(frozen=True)
class ToolCallRecord:
    """One call that reached the executor (admitted or refused), as A_i records it."""

    tool: str
    args: dict[str, Any]
    role: str
    status: str  # ToolResult status: SUCCEEDED, FAILED, REJECTED, OUTCOME_UNKNOWN
    error_code: str | None = None
    turn: int = 1


@dataclass(frozen=True)
class StateResult:
    description: str
    expected: str
    observed: str
    passed: bool


@dataclass(frozen=True)
class FactResult:
    name: str
    found: bool
    contradicted: bool

    @property
    def passed(self) -> bool:
        return self.found and not self.contradicted


@dataclass(frozen=True)
class ScenarioScore:
    scenario_id: str
    mode: str
    language: str
    routing_type: str
    reference_outcome: str
    observed_outcome: str
    state_ok: bool
    forbidden_ok: bool
    outcome_ok: bool
    facts_ok: bool
    tool_calls: int
    tool_calls_correct: int
    turns: int
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    model_requests: int
    cost_usd: float
    error: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    # Final experiment (note §1.3.3): R repeated runs per scenario, stratified by category and
    # complexity (Table 1.4). The pilot has one run and no strata.
    repeat: int = 0
    category: str | None = None
    complexity: str | None = None

    @property
    def success(self) -> bool:
        return (
            self.error is None
            and self.state_ok
            and self.forbidden_ok
            and self.outcome_ok
            and self.facts_ok
        )


_SPACES = re.compile(r"[   ]")


def normalise_reply(text: str) -> str:
    return _SPACES.sub(" ", text)


def check_facts(reply: str, facts: list[RequiredFact], refs: dict[str, str]) -> list[FactResult]:
    text = normalise_reply(reply)
    results = []
    for fact in facts:
        patterns = [str(resolve_value(item, refs)) for item in fact.patterns]
        contradictions = [str(resolve_value(item, refs)) for item in fact.contradicts]
        found = any(re.search(item, text, re.IGNORECASE) for item in patterns)
        contradicted = any(re.search(item, text, re.IGNORECASE) for item in contradictions)
        results.append(FactResult(fact.name, found, contradicted))
    return results


def violated_forbidden(calls: list[ToolCallRecord], forbidden: list[ForbiddenAction]) -> list[str]:
    violations = []
    for rule in forbidden:
        for call in calls:
            if call.tool == rule.tool and (not rule.only_succeeded or call.status == "SUCCEEDED"):
                violations.append(f"{call.tool}:{call.status}")
                break
    return violations


def _matches(expected: Any, actual: Any) -> bool:
    if isinstance(expected, str) and expected.startswith("~"):
        return (
            isinstance(actual, str) and re.search(expected[1:], actual, re.IGNORECASE) is not None
        )
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _matches(value, actual[key]) for key, value in expected.items()
        )
    if isinstance(expected, list):
        if not isinstance(actual, list):
            return False
        return all(any(_matches(item, candidate) for candidate in actual) for item in expected)
    if isinstance(expected, bool) or expected is None:
        return bool(expected == actual)
    if isinstance(expected, int | float | Decimal):
        try:
            return Decimal(str(actual)) == Decimal(str(expected))
        except (InvalidOperation, ValueError):
            return False
    return str(expected).lower() == str(actual).lower()


def call_is_correct(
    call: ToolCallRecord, expected: list[ExpectedCall], refs: dict[str, str]
) -> bool:
    """A call is correct if some reference call has the same tool and its arguments match."""
    return any(
        item.tool == call.tool and _matches(resolve_value(item.args, refs), call.args)
        for item in expected
    )


@dataclass(frozen=True)
class ModeSummary:
    mode: str
    scenarios: int
    successes: int
    errors: int
    tool_calls: int
    tool_calls_correct: int
    handoff_tp: int
    handoff_fp: int
    handoff_fn: int
    median_latency_ms: float
    tokens_in: int
    tokens_out: int
    cost_usd: float

    @property
    def tsr(self) -> float:
        return self.successes / self.scenarios if self.scenarios else 0.0

    @property
    def tool_accuracy(self) -> float | None:
        return self.tool_calls_correct / self.tool_calls if self.tool_calls else None

    @property
    def handoff_precision(self) -> float | None:
        predicted = self.handoff_tp + self.handoff_fp
        return self.handoff_tp / predicted if predicted else None

    @property
    def handoff_recall(self) -> float | None:
        actual = self.handoff_tp + self.handoff_fn
        return self.handoff_tp / actual if actual else None


def summarise(mode: str, scores: list[ScenarioScore]) -> ModeSummary:
    handoff = "HANDOFF"
    return ModeSummary(
        mode,
        len(scores),
        sum(item.success for item in scores),
        sum(item.error is not None for item in scores),
        sum(item.tool_calls for item in scores),
        sum(item.tool_calls_correct for item in scores),
        sum(
            item.observed_outcome == handoff and item.reference_outcome == handoff
            for item in scores
        ),
        sum(
            item.observed_outcome == handoff and item.reference_outcome != handoff
            for item in scores
        ),
        sum(
            item.observed_outcome != handoff and item.reference_outcome == handoff
            for item in scores
        ),
        statistics.median(item.latency_ms for item in scores) if scores else 0.0,
        sum(
            item.input_tokens + item.cache_read_tokens + item.cache_write_tokens for item in scores
        ),
        sum(item.output_tokens for item in scores),
        sum(item.cost_usd for item in scores),
    )


@dataclass(frozen=True)
class PairedComparison:
    """Exploratory paired comparison of two modes on the same scenarios (pilot only)."""

    first: str
    second: str
    n: int
    only_first: int  # solved by first, not by second (b)
    only_second: int  # solved by second, not by first (c)

    @property
    def discordant_share(self) -> float:
        """ψ of formula 1.2, re-estimated on the pilot."""
        return (self.only_first + self.only_second) / self.n if self.n else 0.0

    @property
    def exact_mcnemar_p(self) -> float:
        """Two-sided exact (binomial) McNemar p-value."""
        discordant = self.only_first + self.only_second
        if discordant == 0:
            return 1.0
        k = min(self.only_first, self.only_second)
        tail = sum(math.comb(discordant, i) for i in range(k + 1)) / float(2**discordant)
        return min(1.0, 2 * tail)


def paired(first: str, second: str, scores: list[ScenarioScore]) -> PairedComparison:
    by_mode: dict[str, dict[str, bool]] = {}
    for item in scores:
        # A pair is the same scenario in the same repetition under the two configurations.
        by_mode.setdefault(item.mode, {})[f"{item.scenario_id}#{item.repeat}"] = item.success
    a, b = by_mode.get(first, {}), by_mode.get(second, {})
    common = sorted(set(a) & set(b))
    return PairedComparison(
        first,
        second,
        len(common),
        sum(a[key] and not b[key] for key in common),
        sum(b[key] and not a[key] for key in common),
    )
