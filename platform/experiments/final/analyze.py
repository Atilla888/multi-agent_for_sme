"""Confirmatory analysis of a final bench run (note §1.3: paired t-test, bootstrap, Holm).

Usage: python experiments/final/analyze.py experiments/final/results/<label>

The unit of analysis is the scenario: each scenario's TSR (and FER) is its mean over the R
repeats, and the configurations are compared pairwise on the same 36 scenarios. H1 is
directional, so the t-tests are one-sided (ADAPTIVE better); the two primary contrasts per
metric (ADAPTIVE vs SINGLE, ADAPTIVE vs STATIC) are Holm-corrected at alpha = 0.05.

FER (formula 1.2) is computed from the checked units of every run: reference facts, final-state
checks and forbidden-action checks. An error unit is a fact contradicted by the answer, a
final-state check that failed, or a forbidden action that was executed.
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

MODES = ["SINGLE", "STATIC_MULTI", "ADAPTIVE_MULTI"]
PRIMARY = [("ADAPTIVE_MULTI", "SINGLE"), ("ADAPTIVE_MULTI", "STATIC_MULTI")]
EXPLORATORY = [("STATIC_MULTI", "SINGLE")]
B = 10_000
ALPHA = 0.05


def holm(pvalues: list[float]) -> list[float]:
    order = np.argsort(pvalues)
    adjusted = [0.0] * len(pvalues)
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, (len(pvalues) - rank) * pvalues[index])
        adjusted[index] = min(1.0, running)
    return adjusted


def bootstrap(diff: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    samples = rng.choice(diff, size=(B, len(diff)), replace=True).mean(axis=1)
    return float(np.percentile(samples, 2.5)), float(np.percentile(samples, 97.5))


def main(run: Path) -> None:
    rows = list(csv.DictReader((run / "scores.csv").open(encoding="utf-8")))
    success: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    meta: dict[str, tuple[str, str]] = {}
    for row in rows:
        success[row["scenario_id"]][row["mode"]].append(row["success"] == "True")
        meta[row["scenario_id"]] = (row["category"], row["complexity"])
    errors: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for line in (run / "transcripts.jsonl").open(encoding="utf-8"):
        item = json.loads(line)
        units = len(item["facts"]) + len(item["state"]) + 1
        bad = sum(1 for fact in item["facts"] if fact["contradicted"])
        bad += sum(1 for check in item["state"] if not check["passed"])
        bad += 1 if item["forbidden_violations"] else 0
        cell = errors[item["scenario"]][item["mode"]]
        cell[0] += bad
        cell[1] += units

    scenarios = sorted(s for s in success if all(success[s][m] for m in MODES))
    tsr = {m: np.array([np.mean(success[s][m]) for s in scenarios]) for m in MODES}
    fer = {
        m: np.array([errors[s][m][0] / max(1, errors[s][m][1]) for s in scenarios]) for m in MODES
    }
    repeats = {len(success[s][m]) for s in scenarios for m in MODES}
    total_err = {m: sum(errors[s][m][0] for s in scenarios) for m in MODES}
    total_units = {m: sum(errors[s][m][1] for s in scenarios) for m in MODES}

    out = [f"# Confirmatory analysis of `{run.name}`", ""]
    out.append(f"Scenarios: {len(scenarios)}; repeats per scenario and mode: {sorted(repeats)}")
    out += ["", "| Mode | TSR | 95% CI (bootstrap) | FER | errors / units |", "|---|---|---|---|---|"]
    rng = np.random.default_rng(2026)
    for m in MODES:
        low, high = bootstrap(tsr[m], rng)
        out.append(
            f"| {m} | {tsr[m].mean():.3f} | [{low:.3f}, {high:.3f}] | "
            f"{total_err[m] / total_units[m]:.3f} | {total_err[m]} / {total_units[m]} |"
        )

    for name, data, better in (("TSR", tsr, "greater"), ("FER", fer, "less")):
        out += [
            "",
            f"## {name}: paired comparison over scenarios (one-sided, H1: {better})",
            "",
            "| Pair | Mean diff | 95% CI (bootstrap) | t | p | p (Holm) | Wilcoxon p | Result |",
            "|---|---|---|---|---|---|---|---|",
        ]
        tests = []
        for a, b in PRIMARY + EXPLORATORY:
            diff = data[a] - data[b]
            t, p = stats.ttest_rel(data[a], data[b], alternative=better)
            try:
                w = stats.wilcoxon(data[a], data[b], alternative=better).pvalue
            except ValueError:
                w = float("nan")
            tests.append((a, b, diff, float(t), float(p), float(w)))
        adjusted = holm([test[4] for test in tests[: len(PRIMARY)]])
        for index, (a, b, diff, t, p, w) in enumerate(tests):
            low, high = bootstrap(diff, rng)
            if index < len(PRIMARY):
                holm_p = adjusted[index]
                verdict = "significant" if holm_p < ALPHA else "not significant"
                holm_text = f"{holm_p:.4f}"
            else:
                holm_text, verdict = "exploratory", "exploratory"
            out.append(
                f"| {a} vs {b} | {diff.mean():+.3f} | [{low:+.3f}, {high:+.3f}] | {t:.2f} | "
                f"{p:.4f} | {holm_text} | {w:.4f} | {verdict} |"
            )

    for label, key in (("category", 0), ("complexity", 1)):
        out += ["", f"## TSR by {label}", "", "| " + label + " | " + " | ".join(MODES) + " |"]
        out.append("|---" * (len(MODES) + 1) + "|")
        for value in sorted({meta[s][key] for s in scenarios}):
            group = [i for i, s in enumerate(scenarios) if meta[s][key] == value]
            cells = " | ".join(f"{tsr[m][group].mean():.2f}" for m in MODES)
            out.append(f"| {value} | {cells} |")

    text = "\n".join(out) + "\n"
    (run / "analysis.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
