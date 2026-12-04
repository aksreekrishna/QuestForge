"""Compare eval runs and gate on thresholds: python -m evals.compare RUN.json [RUN2.json ...] [--check baseline.json]"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ORDER = [
    "schema_valid",
    "objectives_ok",
    "difficulty_ok",
    "branches_ok",
    "no_markup",
    "on_theme",
    "all_pass",
    "rejected_correctly",
    "duplicate_title_rate",
    "latency_p50_s",
    "latency_p95_s",
    "tokens_in",
    "tokens_out",
    "call_errors",
]


def load(paths: list[str]) -> list[dict[str, Any]]:
    return [json.loads(Path(p).read_text()) for p in paths]


def table(runs: list[dict[str, Any]]) -> str:
    labels = [f"{r['provider']}/{r['strategy']}/{r['prompt_version']}" for r in runs]
    w = max(len(x) for x in labels + ["metric"]) + 2
    lines = ["metric".ljust(22) + "".join(x.ljust(w) for x in labels)]
    for m in ORDER:
        if not any(m in r["summary"] for r in runs):
            continue
        cells = []
        for r in runs:
            v = r["summary"].get(m)
            cell = (
                "-"
                if v is None
                else f"{v:.2f}"
                if m not in ("tokens_in", "tokens_out", "call_errors")
                else f"{v:.0f}"
            )
            if (
                v is not None
                and len(runs) > 1
                and r is not runs[0]
                and m in r["summary"]
                and m in runs[0]["summary"]
            ):
                cell += f" ({v - runs[0]['summary'][m]:+.2f})"
            cells.append(cell.ljust(w))
        lines.append(m.ljust(22) + "".join(cells))
    if any(r["provider"] == "simulated" for r in runs):
        lines.append(
            "\nNOTE: simulated runs only validate the harness; they say nothing about model quality."
        )
    return "\n".join(lines)


def check(run: dict[str, Any], thresholds: dict[str, float]) -> list[str]:
    """Return failures. Rates must be >= threshold; metrics ending in _s or named duplicate_title_rate must be <=."""
    fails = []
    for m, t in thresholds.items():
        v = run["summary"].get(m)
        upper = m.endswith("_s") or m in ("duplicate_title_rate", "call_errors")
        if v is None or (v > t if upper else v < t):
            fails.append(f"{m}: {v if v is not None else 'missing'} {'>' if upper else '<'} {t}")
    return fails


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--check", help="JSON file of metric thresholds; checks the LAST run")
    a = ap.parse_args(argv)
    runs = load(a.runs)
    print(table(runs))
    if a.check:
        fails = check(runs[-1], json.loads(Path(a.check).read_text()))
        for f in fails:
            print("FAIL", f)
        return 1 if fails else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
