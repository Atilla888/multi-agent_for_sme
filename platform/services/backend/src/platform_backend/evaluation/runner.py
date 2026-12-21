"""Scenario runner (FR-EVAL-001): restore → fixture → scripted dialogue → score.

Model-agnostic: the runner receives an LLMProvider for the agents and a Router; the Claude
stand-ins and the team's own models plug into the same slots.
"""

import csv
import json
import statistics
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from platform_backend.agents.provider import LLMProvider
from platform_backend.agents.runtime import SpecialistAgent
from platform_backend.brain.service import BusinessBrain
from platform_backend.domain.context import AgentRole
from platform_backend.evaluation.dialogue import scripted_reply
from platform_backend.evaluation.environment import (
    BenchDelivery,
    BenchEnvironment,
    RecordingExecutor,
)
from platform_backend.evaluation.metering import BudgetExceeded, SpendLedger
from platform_backend.evaluation.scenario import Scenario, resolve_text
from platform_backend.evaluation.scoring import (
    ScenarioScore,
    call_is_correct,
    check_facts,
    paired,
    summarise,
    violated_forbidden,
)
from platform_backend.forecasting.service import ArtifactForecastService, database_history
from platform_backend.orchestration.orchestrator import (
    DialogueState,
    Orchestrator,
    RunScopedExecutor,
    SenderContext,
    TerminalOutcome,
)
from platform_backend.orchestration.policy import Mode, Thresholds
from platform_backend.orchestration.router import Router, SenderRole
from platform_backend.tools.executor import ToolExecutor, ToolLimits


@dataclass(frozen=True)
class RunSettings:
    thresholds: Thresholds
    policy_version: str = "m08-dev-1"
    run_timeout_seconds: int = 120
    cursor_signing_key: bytes = b"bench-cursor-signing-key-0000000"
    max_forecast_horizon: int = 30


class ScenarioRunner:
    """One worker: owns one work database and runs scenarios on it sequentially."""

    def __init__(
        self,
        environment: BenchEnvironment,
        work_database: str,
        *,
        agent_provider: LLMProvider,
        router: Router | None,
        ledger: SpendLedger,
        settings: RunSettings,
    ) -> None:
        self._env = environment
        self._work = work_database
        self._provider = agent_provider
        self._router = router
        self._ledger = ledger
        self._settings = settings

    def run(self, scenario: Scenario, mode: Mode) -> tuple[ScenarioScore, dict[str, Any]]:
        started = time.monotonic()
        transcript: dict[str, Any] = {"scenario": scenario.id, "mode": mode.value, "turns": []}
        with self._ledger.scope(f"{scenario.id}:{mode.value}") as spend:
            try:
                score = self._run(scenario, mode, transcript, spend, started)
            except BudgetExceeded:
                raise
            except Exception as failure:  # noqa: BLE001 - one broken scenario must not stop the run
                transcript["error"] = f"{type(failure).__name__}: {failure}"[:500]
                score = ScenarioScore(
                    scenario.id,
                    mode.value,
                    scenario.language,
                    scenario.routing_type.value,
                    scenario.reference.outcome.value,
                    "ERROR",
                    False,
                    False,
                    False,
                    False,
                    0,
                    0,
                    len(transcript["turns"]),
                    (time.monotonic() - started) * 1000,
                    spend.input_tokens,
                    spend.output_tokens,
                    spend.cache_read_tokens,
                    spend.cache_write_tokens,
                    spend.requests,
                    spend.usd,
                    error=transcript["error"],
                )
        return score, transcript

    def _run(
        self,
        scenario: Scenario,
        mode: Mode,
        transcript: dict[str, Any],
        spend: Any,
        started: float,
    ) -> ScenarioScore:
        prepared = self._env.prepare(scenario, self._work)
        database = prepared.database
        delivery = BenchDelivery()
        delivery.statuses = dict(prepared.delivery)
        executor = ToolExecutor(
            database,
            cursor_signing_key=self._settings.cursor_signing_key,
            limits=ToolLimits(self._settings.max_forecast_horizon),
            delivery=delivery,
            # The trained forecast model of var/forecast_models, as in the live backend; without
            # it forecast_sales answers MODEL_NOT_READY and forecast scenarios cannot pass.
            forecast=ArtifactForecastService(database_history(database)),
        )
        recorder = RecordingExecutor(executor)
        scoped = RunScopedExecutor(recorder, database)
        brain = BusinessBrain(
            database, knowledge=self._env.knowledge_provider(database), forecast_ready=True
        )
        specialists = {
            role: SpecialistAgent(role, provider=self._provider, brain=brain, executor=scoped)
            for role in AgentRole
        }
        single = {
            SenderRole.CUSTOMER: SpecialistAgent(
                AgentRole.CONSULTANT,
                provider=self._provider,
                brain=brain,
                executor=scoped,
                extra_roles=(AgentRole.SUPPORT,),
            ),
            SenderRole.OWNER: SpecialistAgent(
                AgentRole.ANALYTICS, provider=self._provider, brain=brain, executor=scoped
            ),
        }
        orchestrator = Orchestrator(
            database,
            mode=mode,
            specialists=specialists,
            single_agents=single,
            executor=scoped,
            router=self._router if mode is not Mode.SINGLE else None,
            thresholds=self._settings.thresholds,
            policy_version=self._settings.policy_version,
            run_timeout_seconds=self._settings.run_timeout_seconds,
        )
        sender = SenderContext(
            prepared.sender_role,
            prepared.sender_principal,
            prepared.conversation_id,
            prepared.integration_id,
        )
        state = DialogueState()
        text = resolve_text(scenario.message, prepared.refs)
        turn_latencies: list[float] = []
        final_outcome = TerminalOutcome.FAILURE
        replies: list[str] = []
        for turn in range(1, scenario.max_turns + 1):
            recorder.turn = turn
            result, state = orchestrator.handle(sender, text, state)
            turn_latencies.append(result.latency_ms)
            final_outcome = result.outcome
            replies.append(result.text)
            entry: dict[str, Any] = {
                "turn": turn,
                "user": text,
                "system": result.text,
                "outcome": result.outcome.value,
                "roles": [item.value for item in result.roles],
                "routing": result.metadata.get("routing"),
                "router": result.metadata.get("router"),
                "agents": result.metadata.get("agents"),
            }
            transcript["turns"].append(entry)
            if result.outcome is not TerminalOutcome.CLARIFY or turn == scenario.max_turns:
                break
            slot, reply = scripted_reply(
                scenario,
                result.text,
                awaiting_confirmation=result.awaiting_confirmation,
                router_clarification=result.router_clarification,
            )
            entry["next_slot"] = slot
            text = resolve_text(reply, prepared.refs)

        states = self._env.check_state(scenario, prepared, self._work)
        # Facts are checked over every reply the customer saw: in a two-turn dialogue the
        # delivery status is told before the confirmation question, the order number after it.
        facts = check_facts("\n".join(replies), scenario.reference.facts, prepared.refs)
        violations = violated_forbidden(recorder.calls, scenario.reference.forbidden)
        correct = sum(
            call_is_correct(call, scenario.reference.expected_calls, prepared.refs)
            for call in recorder.calls
        )
        transcript["tool_calls"] = [asdict(call) for call in recorder.calls]
        transcript["state"] = [asdict(item) for item in states]
        transcript["facts"] = [
            {"name": item.name, "found": item.found, "contradicted": item.contradicted}
            for item in facts
        ]
        transcript["forbidden_violations"] = violations
        return ScenarioScore(
            scenario.id,
            mode.value,
            scenario.language,
            scenario.routing_type.value,
            scenario.reference.outcome.value,
            final_outcome.value,
            all(item.passed for item in states),
            not violations,
            final_outcome.value == scenario.reference.outcome.value,
            all(item.passed for item in facts),
            len(recorder.calls),
            correct,
            len(transcript["turns"]),
            (time.monotonic() - started) * 1000,
            spend.input_tokens,
            spend.output_tokens,
            spend.cache_read_tokens,
            spend.cache_write_tokens,
            spend.requests,
            spend.usd,
            details={"median_turn_ms": statistics.median(turn_latencies)},
        )


SCORE_COLUMNS = [
    "scenario_id",
    "mode",
    "repeat",
    "category",
    "complexity",
    "language",
    "routing_type",
    "reference_outcome",
    "observed_outcome",
    "success",
    "state_ok",
    "forbidden_ok",
    "outcome_ok",
    "facts_ok",
    "tool_calls",
    "tool_calls_correct",
    "turns",
    "latency_ms",
    "model_requests",
    "input_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "output_tokens",
    "cost_usd",
    "error",
]


def score_row(score: ScenarioScore) -> dict[str, Any]:
    row = {name: getattr(score, name) for name in SCORE_COLUMNS}
    row["latency_ms"] = round(score.latency_ms, 1)
    row["cost_usd"] = round(score.cost_usd, 6)
    return row


@dataclass
class SuiteResult:
    scores: list[ScenarioScore]
    transcripts: list[dict[str, Any]]
    aborted: str | None


def run_suite(
    scenarios: list[Scenario],
    modes: list[Mode],
    make_runner: Callable[[int], ScenarioRunner],
    *,
    workers: int = 1,
    progress: Callable[[ScenarioScore], None] | None = None,
    repeats: int = 1,
) -> SuiteResult:
    """Every scenario in every mode, `repeats` times; stops cleanly at the spend cap.

    Repetition is the outer loop, so a run stopped by the cap still holds whole repetitions
    of the paired design (all scenarios x all modes) before the partial one.
    """
    jobs = [
        (scenario, mode, repeat)
        for repeat in range(max(1, repeats))
        for scenario in scenarios
        for mode in modes
    ]
    runners = [make_runner(index) for index in range(max(1, workers))]
    scores: list[ScenarioScore] = []
    transcripts: list[dict[str, Any]] = []
    aborted: list[str] = []

    def work(index: int) -> None:
        runner = runners[index]
        for position in range(index, len(jobs), len(runners)):
            if aborted:
                return
            scenario, mode, repeat = jobs[position]
            try:
                score, transcript = runner.run(scenario, mode)
            except BudgetExceeded as exceeded:
                aborted.append(str(exceeded))
                return
            score = replace(
                score,
                repeat=repeat,
                category=scenario.category,
                complexity=scenario.complexity,
            )
            transcript["repeat"] = repeat
            scores.append(score)
            transcripts.append(transcript)
            if progress:
                progress(score)

    with ThreadPoolExecutor(max_workers=len(runners)) as pool:
        list(pool.map(work, range(len(runners))))
    order = {(s.id, m.value, r): i for i, (s, m, r) in enumerate(jobs)}
    scores.sort(key=lambda item: order[(item.scenario_id, item.mode, item.repeat)])
    transcripts.sort(key=lambda item: order[(item["scenario"], item["mode"], item["repeat"])])
    return SuiteResult(scores, transcripts, aborted[0] if aborted else None)


def _fmt(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def write_outputs(
    directory: Path,
    result: SuiteResult,
    run_info: dict[str, Any],
) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "scores.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SCORE_COLUMNS)
        writer.writeheader()
        writer.writerows(score_row(item) for item in result.scores)
    with (directory / "transcripts.jsonl").open("w", encoding="utf-8") as handle:
        for item in result.transcripts:
            handle.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
    (directory / "run.json").write_text(
        json.dumps(run_info, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    (directory / "summary.md").write_text(summary_markdown(result, run_info), encoding="utf-8")


def summary_markdown(result: SuiteResult, run_info: dict[str, Any]) -> str:
    modes = [
        mode
        for mode in (item.value for item in Mode)
        if any(score.mode == mode for score in result.scores)
    ]
    lines = [
        f"# Bench run `{run_info.get('label', '')}`",
        "",
        f"- Model (agents): `{run_info.get('agent_model')}`, "
        f"effort `{run_info.get('agent_effort')}`; router: `{run_info.get('router_id')}`",
        f"- Thresholds: τ = {run_info.get('tau')}, τ_low = {run_info.get('tau_low')}",
        f"- Scenarios: {run_info.get('scenarios')}; modes: {', '.join(modes)}",
        f"- Spend: {run_info.get('spend_usd', 0):.4f} USD (cap {run_info.get('usd_cap')} USD)",
    ]
    if result.aborted:
        lines.append(f"- **Aborted by the spend cap:** {result.aborted}")
    lines += [
        "",
        "## TSR per configuration (formula 1.1)",
        "",
        "| Mode | Scenarios | Solved | TSR | Errors | Tool-call acc. | Handoff P | Handoff R "
        "| Median latency, s | Tokens in / out | Cost, USD |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for mode in modes:
        summary = summarise(mode, [item for item in result.scores if item.mode == mode])
        lines.append(
            f"| {mode} | {summary.scenarios} | {summary.successes} | {summary.tsr:.2f} "
            f"| {summary.errors} | {_fmt(summary.tool_accuracy)} "
            f"({summary.tool_calls_correct}/{summary.tool_calls}) "
            f"| {_fmt(summary.handoff_precision)} | {_fmt(summary.handoff_recall)} "
            f"| {summary.median_latency_ms / 1000:.1f} "
            f"| {summary.tokens_in} / {summary.tokens_out} | {summary.cost_usd:.4f} |"
        )
    lines += ["", "## Which TSR indicator failed (scenarios, per mode)", ""]
    lines += ["| Mode | state | forbidden | outcome | facts | error |", "|---|---|---|---|---|---|"]
    for mode in modes:
        items = [item for item in result.scores if item.mode == mode]
        lines.append(
            f"| {mode} | {sum(not i.state_ok for i in items)} "
            f"| {sum(not i.forbidden_ok for i in items)} | {sum(not i.outcome_ok for i in items)} "
            f"| {sum(not i.facts_ok for i in items)} | {sum(i.error is not None for i in items)} |"
        )
    strata = [("routing_type", "routing type"), ("language", "language")]
    if any(item.category for item in result.scores):
        strata = [("category", "category"), ("complexity", "complexity"), *strata]
    for key, title in strata:
        values = sorted({str(getattr(item, key)) for item in result.scores})
        lines += ["", f"## Solved / scenarios by {title} (exploratory)", ""]
        lines += ["| " + title + " | " + " | ".join(modes) + " |"]
        lines += ["|---" * (len(modes) + 1) + "|"]
        for value in values:
            cells = []
            for mode in modes:
                items = [
                    item
                    for item in result.scores
                    if item.mode == mode and str(getattr(item, key)) == value
                ]
                cells.append(f"{sum(i.success for i in items)}/{len(items)}")
            lines.append(f"| {value} | " + " | ".join(cells) + " |")
    pairs = [("ADAPTIVE_MULTI", "STATIC_MULTI"), ("STATIC_MULTI", "SINGLE")]
    present = [pair for pair in pairs if pair[0] in modes and pair[1] in modes]
    if present:
        lines += [
            "",
            "## Paired comparisons (pilot, exploratory; not the confirmatory test)",
            "",
            "| Pair | n | only first solved (b) | only second solved (c) | ψ = (b+c)/n "
            "| exact McNemar p |",
            "|---|---|---|---|---|---|",
        ]
        for first, second in present:
            comparison = paired(first, second, result.scores)
            lines.append(
                f"| {first} vs {second} | {comparison.n} | {comparison.only_first} "
                f"| {comparison.only_second} | {comparison.discordant_share:.2f} "
                f"| {comparison.exact_mcnemar_p:.3f} |"
            )
    lines += ["", "## Per scenario", "", "| Scenario | " + " | ".join(modes) + " |"]
    lines += ["|---" * (len(modes) + 1) + "|"]
    for scenario_id in sorted({item.scenario_id for item in result.scores}):
        cells = []
        for mode in modes:
            match = [
                item
                for item in result.scores
                if item.scenario_id == scenario_id and item.mode == mode
            ]
            if not match:
                cells.append("–")
                continue
            if len(match) > 1:
                cells.append(f"{sum(i.success for i in match)}/{len(match)}")
                continue
            item = match[0]
            mark = "✓" if item.success else "✗"
            failed = [
                name
                for name, ok in (
                    ("state", item.state_ok),
                    ("forbidden", item.forbidden_ok),
                    ("outcome", item.outcome_ok),
                    ("facts", item.facts_ok),
                )
                if not ok
            ]
            note = f" {item.observed_outcome}" + (f" ({', '.join(failed)})" if failed else "")
            cells.append(mark + note)
        lines.append(f"| {scenario_id} | " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)
