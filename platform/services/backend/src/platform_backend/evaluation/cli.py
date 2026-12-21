"""Bench command line.

    python -m platform_backend.evaluation prepare            # build the template database
    python -m platform_backend.evaluation credentials        # check API credentials (free)
    python -m platform_backend.evaluation estimate           # dry-run cost estimate
    python -m platform_backend.evaluation run --only P01     # dry run: estimate and stop
    python -m platform_backend.evaluation run --only P01 --yes --usd-cap 2

A paid run needs --yes; without it the command prints the estimate and exits. The agent
model comes from DEV_LLM_MODEL (default claude-opus-5-5); ROUTER_LLM_MODEL overrides the
router's model.
"""

import argparse
import os
import shutil
import subprocess  # noqa: S404 - fixed argv (git, ant), no shell
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anthropic
import yaml  # type: ignore[import-untyped]

from platform_backend.agents.provider import DEFAULT_MODELS, ClaudeProvider, DevModelConfig
from platform_backend.evaluation.environment import BenchEnvironment, DatabaseSettings
from platform_backend.evaluation.estimate import Calibration, estimate_table
from platform_backend.evaluation.metering import MeteredProvider, SpendLedger, price_for
from platform_backend.evaluation.runner import (
    RunSettings,
    ScenarioRunner,
    run_suite,
    write_outputs,
)
from platform_backend.evaluation.scenario import Scenario, load_scenarios
from platform_backend.orchestration.policy import Mode, Thresholds
from platform_backend.orchestration.router import LLMPromptRouter
from platform_backend.orchestration.xlmr_router import XLMRRouter, router_model_dir

PLATFORM_ROOT = Path(__file__).resolve().parents[5]
REPO_ROOT = PLATFORM_ROOT.parent
DEFAULT_CONFIG = PLATFORM_ROOT / "experiments/pilot/bench.yaml"
MODE_NAMES = {"SINGLE": Mode.SINGLE, "STATIC": Mode.STATIC, "ADAPTIVE": Mode.ADAPTIVE}


@dataclass(frozen=True)
class BenchConfig:
    base_dir: Path
    scenarios: Path
    results: Path
    tau: float
    tau_low: float
    usd_cap: float
    workers: int
    agent_effort: str
    agent_max_output_tokens: int
    router_effort: str
    router_max_output_tokens: int
    timeout_seconds: float
    max_retries: int

    @classmethod
    def load(cls, path: Path) -> "BenchConfig":
        data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
        base = path.parent
        agent = data.get("agent", {})
        router = data.get("router", {})
        return cls(
            base,
            base / data.get("scenarios", "scenarios"),
            base / data.get("results", "results"),
            float(os.getenv("ROUTER_TAU", data["tau"])),
            float(os.getenv("ROUTER_TAU_LOW", data["tau_low"])),
            float(data["usd_cap"]),
            int(data.get("workers", 1)),
            str(agent.get("effort", "medium")),
            int(agent.get("max_output_tokens", 8192)),
            str(router.get("effort", "low")),
            int(router.get("max_output_tokens", 2048)),
            float(agent.get("timeout_seconds", 120)),
            int(agent.get("max_retries", 2)),
        )


def agent_model() -> str:
    return os.getenv("DEV_LLM_MODEL", DEFAULT_MODELS["claude"])


def router_model() -> str:
    return os.getenv("ROUTER_LLM_MODEL", agent_model())


def credential_source() -> str | None:
    """Where API credentials would come from, without reading or printing any secret."""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if key and not key.startswith(("CHANGE_ME", "replace-with")):
        return "ANTHROPIC_API_KEY"
    if os.getenv("ANTHROPIC_AUTH_TOKEN"):
        return "ANTHROPIC_AUTH_TOKEN"
    ant = shutil.which("ant")
    if ant:
        status = subprocess.run(  # noqa: S603
            [ant, "auth", "status"], capture_output=True, text=True, check=False
        )
        if "(active)" in status.stdout:
            return "ant auth profile"
    return None


def check_credentials(model: str) -> tuple[bool, str]:
    source = credential_source()
    if source is None:
        return False, (
            "No Anthropic credentials found. Run `ant auth login` in your own terminal, or "
            "export ANTHROPIC_API_KEY there (never paste a key into chat)."
        )
    try:
        client = anthropic.Anthropic(max_retries=1, timeout=20)
        client.models.retrieve(model)  # free: no tokens are billed
    except anthropic.AuthenticationError:
        return False, f"Credentials from {source} were rejected (401)."
    except anthropic.APIError as error:
        return False, f"Credentials from {source}: API check failed ({type(error).__name__})."
    return True, f"Credentials OK ({source}); model {model} is available."


def _claude(model: str, effort: str, max_tokens: int, config: BenchConfig) -> ClaudeProvider:
    settings = DevModelConfig(
        provider="claude",
        model=model,
        max_output_tokens=max_tokens,
        timeout_seconds=config.timeout_seconds,
        max_retries=config.max_retries,
        effort=effort,
    )
    client = anthropic.Anthropic(timeout=config.timeout_seconds, max_retries=config.max_retries)
    return ClaudeProvider(settings, client=client)


def _environment() -> BenchEnvironment:
    return BenchEnvironment(
        DatabaseSettings.from_environment(), PLATFORM_ROOT, REPO_ROOT / "data/sneaker_dataset"
    )


def _select(scenarios: list[Scenario], only: str | None, limit: int | None) -> list[Scenario]:
    if only:
        wanted = {item.strip() for item in only.split(",") if item.strip()}
        scenarios = [item for item in scenarios if item.id in wanted]
    return scenarios[:limit] if limit else scenarios


def _print_estimate(
    scenarios: list[Scenario], modes: list[Mode], calibration: Calibration, chosen: str
) -> float:
    print(
        f"Dry-run estimate: {len(scenarios)} scenario(s) x {len(modes)} mode(s) "
        f"(calibration: {calibration.source})"
    )
    chosen_cost = 0.0
    for model, price, usd in estimate_table(scenarios, modes, calibration):
        marker = " <- DEV_LLM_MODEL" if model == chosen else ""
        print(
            f"  {model:<20} in ${price.input:.2f}/MTok out ${price.output:.2f}/MTok "
            f"cache read ${price.cache_read:.2f}/MTok  ->  ~${usd:.2f}{marker}"
        )
        if model == chosen:
            chosen_cost = usd
    return chosen_cost


def command_prepare(args: argparse.Namespace) -> int:
    environment = _environment()
    counts = environment.build_template(with_documents=not args.no_documents)
    print(f"Template {environment.settings.template} ready: {counts}")
    return 0


def command_credentials(args: argparse.Namespace) -> int:
    ok, message = check_credentials(agent_model())
    print(message)
    return 0 if ok else 1


def command_estimate(args: argparse.Namespace) -> int:
    config = BenchConfig.load(args.config)
    scenarios = _select(load_scenarios(config.scenarios), args.only, args.limit)
    modes = [MODE_NAMES[item] for item in args.modes.split(",")]
    calibration = Calibration.load(config.base_dir / "calibration.json")
    _print_estimate(scenarios, modes, calibration, agent_model())
    return 0


def command_run(args: argparse.Namespace) -> int:
    config = BenchConfig.load(args.config)
    scenarios = _select(load_scenarios(config.scenarios), args.only, args.limit)
    modes = [MODE_NAMES[item] for item in args.modes.split(",")]
    model, rmodel = agent_model(), router_model()
    cap = args.usd_cap if args.usd_cap is not None else config.usd_cap
    calibration = Calibration.load(config.base_dir / "calibration.json")
    estimated = _print_estimate(scenarios, modes, calibration, model)
    print(f"Spend cap for this run: ${cap:.2f}. Agent model {model}, router model {rmodel}.")
    if not args.yes:
        print("Dry run only. Add --yes to make paid API calls.")
        return 0
    ok, message = check_credentials(model)
    print(message)
    if not ok:
        return 1
    if estimated > cap:
        print(f"Warning: the estimate (${estimated:.2f}) exceeds the cap; the run will stop at it.")
    environment = _environment()
    if not environment.template_exists():
        print("Template database missing; run `prepare` first.")
        return 1
    ledger = SpendLedger(cap)
    thresholds = Thresholds(config.tau, config.tau_low)
    agent_provider = MeteredProvider(
        _claude(model, config.agent_effort, config.agent_max_output_tokens, config),
        ledger,
        price_for(model),
        tag="agent",
    )
    model_dir = router_model_dir() if os.getenv("ROUTER_KIND", "").lower() != "prompted" else None
    router = (
        XLMRRouter(model_dir)
        if model_dir
        else LLMPromptRouter(
            MeteredProvider(
                _claude(rmodel, config.router_effort, config.router_max_output_tokens, config),
                ledger,
                price_for(rmodel),
                tag="router",
                reserve_input_tokens=2_000,
            )
        )
    )
    settings = RunSettings(thresholds, run_timeout_seconds=int(config.timeout_seconds) * 3)

    def make_runner(index: int) -> ScenarioRunner:
        return ScenarioRunner(
            environment,
            f"bench_work_{index}",
            agent_provider=agent_provider,
            router=router,
            ledger=ledger,
            settings=settings,
        )

    def progress(score: Any) -> None:
        mark = "ok " if score.success else "-- "
        print(
            f"{mark}{score.scenario_id:<5} {score.mode:<15} {score.observed_outcome:<9} "
            f"ref={score.reference_outcome:<9} ${score.cost_usd:.4f} "
            f"total ${ledger.total.usd:.4f}" + (f" ERROR {score.error}" if score.error else ""),
            flush=True,
        )

    started = datetime.now(UTC)
    result = run_suite(
        scenarios,
        modes,
        make_runner,
        workers=args.workers or config.workers,
        progress=progress,
        repeats=args.repeats,
    )
    label = args.label or f"{started:%Y%m%d-%H%M%S}"
    run_info: dict[str, Any] = {
        "label": label,
        "started_at": started.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(),
        "agent_model": model,
        "agent_effort": config.agent_effort,
        "router_model": rmodel,
        "router_effort": config.router_effort,
        "router_id": router.router_id,
        "tau": config.tau,
        "tau_low": config.tau_low,
        "usd_cap": cap,
        "scenarios": len(scenarios),
        "repeats": args.repeats,
        "modes": [item.value for item in modes],
        "estimated_usd": round(estimated, 4),
        "spend_usd": ledger.total.usd,
        "spend": {tag: asdict(spend) for tag, spend in ledger.by_tag.items()},
        "aborted": result.aborted,
        "pilot_only": all(item.pilot_only for item in scenarios),
    }
    out = config.results / label
    write_outputs(out, result, run_info)
    turns = sum(len(item["turns"]) for item in result.transcripts)
    if args.calibrate and ledger.by_tag.get("agent"):
        Calibration.from_spend(
            ledger.by_tag["agent"], ledger.by_tag.get("router"), turns, f"run {label}"
        ).save(config.base_dir / "calibration.json")
        print(f"Calibration updated from run {label}.")
    print(f"Spent ${ledger.total.usd:.4f}. Results: {out}")
    return 2 if result.aborted else 0


def _git_commit() -> str | None:
    try:
        output = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
            cwd=PLATFORM_ROOT,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return output.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m platform_backend.evaluation")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="build the template database")
    prepare.add_argument("--no-documents", action="store_true")
    commands.add_parser("credentials", help="check API credentials (free call)")
    for name in ("estimate", "run"):
        sub = commands.add_parser(name)
        sub.add_argument("--modes", default="SINGLE,STATIC,ADAPTIVE")
        sub.add_argument("--only", help="comma-separated scenario ids")
        sub.add_argument("--limit", type=int)
        if name == "run":
            sub.add_argument("--yes", action="store_true", help="allow paid API calls")
            sub.add_argument("--usd-cap", type=float)
            sub.add_argument("--label")
            sub.add_argument("--repeats", type=int, default=1, help="runs per scenario and mode")
            sub.add_argument("--workers", type=int)
            sub.add_argument("--calibrate", action="store_true")
    args = parser.parse_args(argv)
    handler = {
        "prepare": command_prepare,
        "credentials": command_credentials,
        "estimate": command_estimate,
        "run": command_run,
    }[args.command]
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
