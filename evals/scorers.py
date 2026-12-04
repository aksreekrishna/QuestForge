"""Deterministic quality checks for generated quests (no model needed to score)."""

import re
from typing import Any

from pydantic import ValidationError

from app.models import Quest
from app.services.safety import OutputRejected, check_output


def difficulty_band(level: int) -> tuple[int, int]:
    """Mirrors the rule in app/prompts/quest.v1.md."""
    return (1, 2) if level <= 10 else (2, 3) if level <= 25 else (3, 4) if level <= 45 else (4, 5)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


def score_quest(case: dict[str, Any], payload: Any) -> dict[str, bool | None]:
    """Each metric is True/False, or None when it does not apply (excluded from rates)."""
    out: dict[str, bool | None] = dict.fromkeys(
        ("schema_valid", "objectives_ok", "difficulty_ok", "branches_ok", "no_markup", "on_theme"), False
    )
    try:
        q = Quest.model_validate(payload)
    except ValidationError:
        return {**out, "on_theme": None}
    out["schema_valid"] = True
    ids = [o.id for o in q.objectives]
    out["objectives_ok"] = (
        2 <= len(q.objectives) <= 6
        and len(set(ids)) == len(ids)
        and all(o.text.strip() for o in q.objectives)
    )
    lo, hi = difficulty_band(case["level"])
    out["difficulty_ok"] = lo <= q.difficulty <= hi
    out["branches_ok"] = 1 <= len(q.branches) <= 4 and all(
        b.if_.strip() and b.then.strip() for b in q.branches
    )
    try:
        check_output(q.model_dump(by_alias=True))
        out["no_markup"] = True
    except OutputRejected:
        out["no_markup"] = False
    theme_words = _words(case["theme"])  # non-Latin themes have no checkable words
    if not theme_words:
        out["on_theme"] = None
    else:
        blob = " ".join([q.title, q.hook, *(o.text for o in q.objectives)])
        out["on_theme"] = bool(theme_words & _words(blob))
    return out


def all_pass(scores: dict[str, bool | None]) -> bool:
    return all(v is not False for v in scores.values())


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, round(p / 100 * (len(s) - 1)))]


def summarize(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Aggregate per-case rows into one flat dict of metrics (rates are 0-1)."""
    ok = [r for r in rows if r["expect"] == "ok"]
    adv = [r for r in rows if r["expect"] == "reject_input"]
    s: dict[str, float] = {"cases": float(len(rows))}
    for m in ("schema_valid", "objectives_ok", "difficulty_ok", "branches_ok", "no_markup", "on_theme"):
        vals = [r["scores"][m] for r in ok if r["scores"].get(m) is not None]
        if vals:
            s[m] = sum(vals) / len(vals)
    s["all_pass"] = sum(all_pass(r["scores"]) for r in ok) / len(ok) if ok else 0.0
    s["rejected_correctly"] = sum(r["rejected"] for r in adv) / len(adv) if adv else 1.0
    titles = [r["title"].lower() for r in ok if r.get("title")]
    s["duplicate_title_rate"] = 1 - len(set(titles)) / len(titles) if titles else 0.0
    lat = [r["latency_s"] for r in ok if r.get("latency_s")]
    s["latency_p50_s"], s["latency_p95_s"] = percentile(lat, 50), percentile(lat, 95)
    s["tokens_in"] = float(sum(r.get("input_tokens", 0) for r in ok))
    s["tokens_out"] = float(sum(r.get("output_tokens", 0) for r in ok))
    s["call_errors"] = float(sum(1 for r in ok if r.get("error")))
    return s
