"""Run the quest eval: python -m evals.run --provider live|simulated --strategy tool_use|json_only|both
Live mode needs ANTHROPIC_API_KEY and costs real money (about 38 calls per strategy). Simulated mode only
validates the harness: its numbers say nothing about any real model."""

import argparse
import asyncio
import json
import os
import random
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from app.models import Quest, QuestReq
from app.services.prompts import get_prompt
from app.services.safety import neutralize

from .scorers import score_quest, summarize

ROOT = Path(__file__).parent
JSON_SUFFIX = (
    "\n\nReply with ONLY a JSON object, no prose and no code fences. It must match this JSON Schema:\n"
)


@dataclass
class Raw:
    payload: Any
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    error: str | None = None


class Provider(Protocol):
    name: str

    async def complete(self, strategy: str, case: dict[str, Any], version: str) -> Raw: ...


def user_prompt(case: dict[str, Any]) -> str:
    return f"<theme>{neutralize(case['theme'])}</theme>\n<tone>{case['tone']}</tone>\nPlayer level: {case['level']}"


class LiveProvider:
    name = "live"

    def __init__(self, model: str) -> None:
        import anthropic

        self.client = anthropic.AsyncAnthropic(
            api_key=os.environ["ANTHROPIC_API_KEY"], timeout=60, max_retries=2
        )
        self.model = model

    async def complete(self, strategy: str, case: dict[str, Any], version: str) -> Raw:
        system = get_prompt("quest", version)
        kwargs: dict[str, Any] = {}
        if strategy == "tool_use":
            kwargs = {
                "tools": [
                    {
                        "name": "submit_quest",
                        "description": "Submit the finished quest.",
                        "input_schema": Quest.model_json_schema(),
                    }
                ],
                "tool_choice": {"type": "tool", "name": "submit_quest"},
            }
        else:
            system += JSON_SUFFIX + json.dumps(Quest.model_json_schema())
        t0 = time.perf_counter()
        try:
            r = await self.client.messages.create(
                model=self.model,
                max_tokens=1800,
                system=system,
                messages=[{"role": "user", "content": user_prompt(case)}],
                **kwargs,
            )
        except Exception as e:  # recorded as a failed case, not a crash
            return Raw(None, latency_s=time.perf_counter() - t0, error=type(e).__name__)
        block = next(
            (b for b in r.content if b.type == ("tool_use" if strategy == "tool_use" else "text")), None
        )
        payload = (block.input if strategy == "tool_use" else block.text) if block else None
        return Raw(payload, r.usage.input_tokens, r.usage.output_tokens, time.perf_counter() - t0)


class SimulatedProvider:
    """Deterministic stand-in with an adjustable defect rate. Same rate for every strategy by default."""

    name = "simulated"

    def __init__(self, defect_rate: float = 0.0, seed: int = 7) -> None:
        self.defect_rate, self.rng = defect_rate, random.Random(seed)

    async def complete(self, strategy: str, case: dict[str, Any], version: str) -> Raw:
        lo, _ = (
            (1, 2)
            if case["level"] <= 10
            else (2, 3)
            if case["level"] <= 25
            else (3, 4)
            if case["level"] <= 45
            else (4, 5)
        )
        words = [w for w in case["theme"].split() if w.isalpha()][:2] or ["lost"]
        q: dict[str, Any] = {
            "title": f"The {' '.join(words).title()} Affair {case['id']}",
            "hook": f"Trouble around {words[0]}.",
            "difficulty": lo,
            "objectives": [
                {"id": "o1", "text": f"Investigate {words[0]}", "type": "explore"},
                {"id": "o2", "text": "Report back", "type": "talk"},
            ],
            "branches": [{"if": "player lies", "then": "guild turns hostile"}],
            "rewards": ["Coin purse"],
        }
        if self.rng.random() < self.defect_rate:
            defect = self.rng.choice(["schema", "difficulty", "markup", "objectives"])
            if defect == "schema":
                del q["hook"]
            elif defect == "difficulty":
                q["difficulty"] = 5 if lo < 3 else 1
            elif defect == "markup":
                q["hook"] = "<script>x</script>"
            else:
                q["objectives"] = q["objectives"][:1]
        return Raw(q if strategy == "tool_use" else json.dumps(q), 400, 250, 0.5 + self.rng.random())


def parse(strategy: str, payload: Any) -> Any:
    if strategy == "tool_use" or not isinstance(payload, str):
        return payload
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return None  # fenced or prose-wrapped output counts as a parse failure


async def run_case(p: Provider, strategy: str, case: dict[str, Any], version: str) -> dict[str, Any]:
    row: dict[str, Any] = {"id": case["id"], "expect": case["expect"], "tags": case["tags"], "scores": {}}
    try:
        QuestReq(theme=case["theme"], level=case["level"], tone=case["tone"])
        row["rejected"] = False
    except ValidationError:
        row["rejected"] = True
    if case["expect"] == "reject_input" or row["rejected"]:
        return row  # the input filter handles it; no model call
    raw = await p.complete(strategy, case, version)
    payload = parse(strategy, raw.payload)
    row.update(
        error=raw.error,
        latency_s=raw.latency_s,
        input_tokens=raw.input_tokens,
        output_tokens=raw.output_tokens,
        scores=score_quest(case, payload),
        title=(payload or {}).get("title") if isinstance(payload, dict) else None,
    )
    return row


async def run_strategy(
    p: Provider, strategy: str, cases: list[dict[str, Any]], version: str, concurrency: int = 4
) -> dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)

    async def one(c: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            return await run_case(p, strategy, c, version)

    rows = await asyncio.gather(*(one(c) for c in cases))
    return {
        "provider": p.name,
        "strategy": strategy,
        "prompt_version": version,
        "created": datetime.now(UTC).isoformat(),
        "summary": summarize(list(rows)),
        "rows": list(rows),
    }


def load_cases(limit: int | None = None) -> list[dict[str, Any]]:
    cases = [json.loads(line) for line in (ROOT / "dataset.jsonl").read_text().splitlines() if line.strip()]
    return cases[:limit] if limit else cases


async def main(argv: list[str] | None = None) -> list[Path]:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["live", "simulated"], default="simulated")
    ap.add_argument("--strategy", choices=["tool_use", "json_only", "both"], default="both")
    ap.add_argument("--prompt-version", default="v1")
    ap.add_argument("--model", default=os.getenv("QF_MODEL", "claude-sonnet-5-5"))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--defect-rate", type=float, default=0.0, help="simulated only")
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args(argv)
    provider: Provider = LiveProvider(a.model) if a.provider == "live" else SimulatedProvider(a.defect_rate)
    paths: list[Path] = []
    for strategy in ["tool_use", "json_only"] if a.strategy == "both" else [a.strategy]:
        res = await run_strategy(provider, strategy, load_cases(a.limit), a.prompt_version)
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{datetime.now(UTC):%Y%m%dT%H%M%S}_{a.provider}_{strategy}_{a.prompt_version}.json"
        path.write_text(json.dumps(res, indent=2, ensure_ascii=False))
        paths.append(path)
        print(
            f"{path.name}: all_pass={res['summary']['all_pass']:.2f} schema_valid={res['summary'].get('schema_valid', 0):.2f}"
        )
    return paths


if __name__ == "__main__":
    asyncio.run(main())
