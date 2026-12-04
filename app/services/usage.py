"""Token accounting. Cost is an estimate and only shown when QF_PRICE_IN/OUT are set."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any

from .. import observability as obs
from ..config import get_settings


@dataclass
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class UsageTracker:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.totals: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))

    def record(self, model: str, raw: Any, label: str) -> Usage:
        s = get_settings()
        u = Usage(
            model=model,
            input_tokens=getattr(raw, "input_tokens", 0) or 0,
            output_tokens=getattr(raw, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(raw, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(raw, "cache_creation_input_tokens", 0) or 0,
        )
        if s.price_in is not None and s.price_out is not None:
            u.cost_usd = (u.input_tokens * s.price_in + u.output_tokens * s.price_out) / 1_000_000
        obs.observe_usage(model, u.input_tokens, u.output_tokens, u.cache_read_tokens, u.cost_usd)
        t = self.totals[label]
        t["requests"] += 1
        t["input_tokens"] += u.input_tokens
        t["output_tokens"] += u.output_tokens
        t["cache_read_tokens"] += u.cache_read_tokens
        t["cost_usd"] += u.cost_usd or 0.0
        return u

    def snapshot(self) -> dict[str, dict[str, float]]:
        return {k: dict(v) for k, v in self.totals.items()}


tracker = UsageTracker()
