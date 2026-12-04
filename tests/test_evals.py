import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from evals import compare, run
from evals.code_checks import balanced, check_code, extract_code, js_syntax_ok
from evals.scorers import all_pass, difficulty_band, percentile, score_quest, summarize

GOOD = {
    "title": "The Drowned Smugglers",
    "hook": "A courier pays in strange coins.",
    "difficulty": 3,
    "objectives": [
        {"id": "o1", "text": "Find the smugglers", "type": "explore"},
        {"id": "o2", "text": "Decode ledger", "type": "puzzle"},
    ],
    "branches": [{"if": "ledger burned", "then": "smugglers turn hostile"}],
    "rewards": ["Compass"],
}
CASE = {"theme": "smugglers in a drowned city", "level": 12}


def test_dataset_is_sound() -> None:
    cases = run.load_cases()
    assert len(cases) >= 40 and len({c["id"] for c in cases}) == len(cases)
    assert {"normal", "edge", "markup", "adversarial"} <= {t for c in cases for t in c["tags"]}
    assert {c["tone"] for c in cases} == {"mysterious", "grim", "comic", "heroic"}
    assert min(c["level"] for c in cases) == 1 and max(c["level"] for c in cases) == 60
    assert any(any(ord(ch) > 0x2000 for ch in c["theme"]) for c in cases)  # non-Latin scripts present


def test_adversarial_cases_are_rejected_and_normal_ones_are_not() -> None:
    rows = asyncio.run(run.run_strategy(run.SimulatedProvider(), "tool_use", run.load_cases(), "v1"))["rows"]
    assert all(r["rejected"] for r in rows if r["expect"] == "reject_input")
    assert not any(r["rejected"] for r in rows if r["expect"] == "ok"), (
        "a benign case is wrongly rejected by the input filter"
    )


def test_difficulty_bands() -> None:
    assert [difficulty_band(x) for x in (1, 10, 11, 25, 26, 45, 46, 60)] == [
        (1, 2),
        (1, 2),
        (2, 3),
        (2, 3),
        (3, 4),
        (3, 4),
        (4, 5),
        (4, 5),
    ]


def bad(**kw: Any) -> dict[str, Any]:
    return {**GOOD, **kw}


@pytest.mark.parametrize(
    ("payload", "metric"),
    [
        ({"title": "x"}, "schema_valid"),
        (bad(difficulty=5), "difficulty_ok"),
        (bad(objectives=GOOD["objectives"][:1]), "objectives_ok"),
        (bad(objectives=[GOOD["objectives"][0], GOOD["objectives"][0]]), "objectives_ok"),
        (bad(branches=[]), "branches_ok"),
        (bad(hook="<script>x</script>"), "no_markup"),
        (
            bad(
                title="Unrelated",
                hook="Nothing",
                objectives=[
                    {"id": "o1", "text": "Go", "type": "talk"},
                    {"id": "o2", "text": "Run", "type": "kill"},
                ],
            ),
            "on_theme",
        ),
    ],
)
def test_each_defect_is_caught(payload: Any, metric: str) -> None:
    s = score_quest(CASE, payload)
    assert s[metric] is False and not all_pass(s)


def test_good_quest_passes_and_non_latin_themes_skip_theme_check() -> None:
    assert all_pass(score_quest(CASE, GOOD)) and score_quest(CASE, GOOD)["on_theme"] is True
    assert score_quest({"theme": "沈んだ都市", "level": 12}, GOOD)["on_theme"] is None


def test_summarize_and_percentile() -> None:
    rows = [
        {
            "expect": "ok",
            "scores": score_quest(CASE, GOOD),
            "title": "A",
            "latency_s": 1.0,
            "input_tokens": 10,
            "output_tokens": 5,
        },
        {
            "expect": "ok",
            "scores": score_quest(CASE, {"title": "x"}),
            "title": "A",
            "latency_s": 3.0,
            "error": "Boom",
        },
        {"expect": "reject_input", "scores": {}, "rejected": True},
    ]
    s = summarize(rows)
    assert s["schema_valid"] == 0.5 and s["all_pass"] == 0.5 and s["rejected_correctly"] == 1.0
    assert s["duplicate_title_rate"] == 0.5 and s["call_errors"] == 1 and s["tokens_in"] == 10
    assert percentile([1, 2, 3, 4], 50) in (2, 3) and percentile([], 95) == 0.0


def test_simulated_run_end_to_end_and_comparison(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clean = asyncio.run(run.main(["--strategy", "tool_use", "--out", str(tmp_path)]))[0]
    noisy = asyncio.run(
        run.main(["--strategy", "json_only", "--defect-rate", "0.5", "--out", str(tmp_path)])
    )[0]
    c, n = json.loads(clean.read_text()), json.loads(noisy.read_text())
    assert (
        c["summary"]["all_pass"] == 1.0
        and n["summary"]["all_pass"] < 0.8
        and c["summary"]["rejected_correctly"] == 1.0
    )
    assert compare.main([str(clean), str(noisy)]) == 0
    out = capsys.readouterr().out
    assert "simulated/tool_use/v1" in out and "NOTE: simulated" in out and "(-" in out  # delta column present
    assert compare.main([str(clean), "--check", str(run.ROOT / "baseline.json")]) in (0, 1)


def test_threshold_gating() -> None:
    summary = {"schema_valid": 0.9, "latency_p95_s": 40.0, "no_markup": 1.0}
    fails = compare.check(
        {"summary": summary}, {"schema_valid": 0.95, "latency_p95_s": 30.0, "no_markup": 1.0, "all_pass": 0.5}
    )
    assert len(fails) == 3 and any("missing" in f for f in fails)
    assert compare.check({"summary": summary}, {"schema_valid": 0.9}) == []


def test_json_only_parse_failures_count() -> None:
    assert (
        run.parse("json_only", '{"a": 1}') == {"a": 1}
        and run.parse("json_only", '```json\n{"a":1}\n```') is None
    )
    assert run.parse("tool_use", {"a": 1}) == {"a": 1}


# ---------- code checks ----------
JS = "```javascript\nconst state = { o1: false };\nfunction findSmugglers() { state.o1 = true; } // ledger burned -> hostile\n```"


def test_code_extraction_and_balance() -> None:
    assert extract_code("text\n```js\na()\n```\nmore\n```\nb()\n```") == "a()\n\nb()"
    assert (
        balanced("f(a[1]){ return '}' }")
        and not balanced("f(a[1)")
        and not balanced("{")
        and balanced("x // ) ignored")
    )


def test_check_code_scores() -> None:
    quest = {
        "objectives": [{"id": "o1", "text": "Find the smugglers"}],
        "branches": [{"if": "ledger burned", "then": "smugglers hostile"}],
    }
    s = check_code("JavaScript", quest, JS)
    assert s["has_code_block"] and s["balanced"] and s["objectives_covered"] and s["branches_handled"]
    empty = check_code("Unity C#", quest, "just prose")
    assert (
        empty["has_code_block"] is False
        and empty["objectives_covered"] is False
        and empty["syntax_ok"] is None
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_syntax_check_uses_node() -> None:
    assert js_syntax_ok("const a = 1;") is True and js_syntax_ok("const = ;") is False
