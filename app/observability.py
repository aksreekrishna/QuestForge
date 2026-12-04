"""Prometheus metrics, a small in-process rolling window for the admin dashboard, and per-request log context.
Everything here is per process: with several workers, scrape each one or use Prometheus multiprocess mode."""

import contextvars
import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Any

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

REGISTRY = CollectorRegistry()
_LLM_BUCKETS = (0.5, 1, 2, 5, 10, 20, 40, 80)


def _counter(name: str, doc: str, labels: list[str]) -> Counter:
    return Counter(name, doc, labels, registry=REGISTRY)


HTTP_REQUESTS = _counter(
    "qf_http_requests", "HTTP requests by route template and status", ["method", "route", "status"]
)
HTTP_SECONDS = Histogram(
    "qf_http_request_duration_seconds",
    "Time until the response starts",
    ["method", "route"],
    registry=REGISTRY,
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
LLM_CALLS = _counter(
    "qf_llm_calls", "LLM calls by task, model and final outcome", ["task", "model", "outcome"]
)
LLM_SECONDS = Histogram(
    "qf_llm_call_duration_seconds", "LLM call duration", ["task"], registry=REGISTRY, buckets=_LLM_BUCKETS
)
LLM_TOKENS = _counter("qf_llm_tokens", "Tokens by model and kind", ["model", "kind"])
LLM_COST = _counter("qf_llm_cost_usd", "Estimated cost in USD (needs QF_PRICE_IN/OUT)", ["model"])
LLM_RETRIES = _counter("qf_llm_retries", "Transient provider errors that were retried", ["model"])
LLM_FALLBACKS = _counter("qf_llm_fallbacks", "Times the fallback model was tried", [])
QUEST_CACHE = _counter("qf_quest_cache", "Quest response cache lookups", ["result"])
JOBS = _counter("qf_jobs", "Background jobs finished", ["status"])
JOBS_ACTIVE = Gauge("qf_jobs_active", "Background jobs queued or running", registry=REGISTRY)
RATE_LIMITED = _counter("qf_rate_limited", "Requests refused by a limiter", ["bucket"])
AUTH_EVENTS = _counter("qf_auth_events", "Account events", ["event"])
SAFETY_BLOCKS = _counter("qf_safety_blocks", "Inputs or outputs blocked by a safety check", ["kind"])

_ctx: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar("qf_ctx", default=None)


def new_context(request_id: str) -> dict[str, Any]:
    """One mutable dict per request; later code (e.g. the auth dependency) adds user_id to the same dict."""
    d: dict[str, Any] = {"request_id": request_id, "user_id": None}
    _ctx.set(d)
    return d


def context() -> dict[str, Any]:
    return _ctx.get() or {}


@dataclass
class Sample:
    t: float
    kind: str
    key: str
    ok: bool
    seconds: float


def _pct(sorted_vals: list[float], p: float) -> float:
    return (
        sorted_vals[min(len(sorted_vals) - 1, math.floor(p / 100 * len(sorted_vals)))] if sorted_vals else 0.0
    )


class RollingWindow:
    """Last N events, for error rate and latency percentiles over the past few minutes."""

    def __init__(self, size: int = 5000) -> None:
        self._d: deque[Sample] = deque(maxlen=size)

    def add(self, kind: str, key: str, ok: bool, seconds: float) -> None:
        self._d.append(Sample(time.time(), kind, key, ok, seconds))

    def summary(self, kind: str, window_s: int = 300) -> dict[str, float]:
        cutoff = time.time() - window_s
        rows = [s for s in self._d if s.kind == kind and s.t >= cutoff]
        secs = sorted(s.seconds for s in rows)
        errors = sum(not s.ok for s in rows)
        return {
            "window_s": float(window_s),
            "count": float(len(rows)),
            "errors": float(errors),
            "error_rate": errors / len(rows) if rows else 0.0,
            "p50_ms": round(_pct(secs, 50) * 1000, 1),
            "p95_ms": round(_pct(secs, 95) * 1000, 1),
        }

    def reset(self) -> None:
        self._d.clear()


WINDOW = RollingWindow()


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    HTTP_SECONDS.labels(method, route).observe(seconds)
    WINDOW.add("http", route, status < 500, seconds)


def observe_llm(task: str, model: str, outcome: str, seconds: float) -> None:
    LLM_CALLS.labels(task, model, outcome).inc()
    LLM_SECONDS.labels(task).observe(seconds)
    WINDOW.add("llm", task, outcome == "ok", seconds)


def observe_usage(
    model: str, input_tokens: int, output_tokens: int, cache_read: int, cost: float | None
) -> None:
    LLM_TOKENS.labels(model, "input").inc(input_tokens)
    LLM_TOKENS.labels(model, "output").inc(output_tokens)
    LLM_TOKENS.labels(model, "cache_read").inc(cache_read)
    if cost:
        LLM_COST.labels(model).inc(cost)


def metrics_text() -> bytes:
    return generate_latest(REGISTRY)


CONTENT_TYPE = CONTENT_TYPE_LATEST
