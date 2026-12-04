"""LLM access: tool-use structured output, retries, fallback model, streaming, caching, usage."""

import asyncio
import hashlib
import json
import logging
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import lru_cache
from typing import Any

import anthropic
from pydantic import ValidationError

from .. import observability as obs
from ..config import get_settings
from ..models import Branch, Objective, Quest, QuestReq
from .cache import TTLCache
from .context import trim_messages
from .errors import LLMError, LLMInvalidOutput, LLMProviderError, LLMUnavailable
from .safety import CANARY, OutputRejected, check_output
from .usage import Usage, tracker

log = logging.getLogger("questforge.llm")
RETRYABLE = (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError)
QUEST_TOOL = {
    "name": "submit_quest",
    "description": "Submit the finished quest.",
    "input_schema": Quest.model_json_schema(),
}
_cache: TTLCache | None = None


def sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@lru_cache
def _client() -> Any:
    s = get_settings()
    if not s.api_key:
        return None
    return anthropic.AsyncAnthropic(api_key=s.api_key, timeout=s.timeout_s, max_retries=0)  # we own retries


def _done(task: str, model: str, outcome: str, t0: float, usage: Usage | None = None) -> None:
    """One metric and one structured log line per finished LLM call. Never logs prompts or replies."""
    secs = time.perf_counter() - t0
    obs.observe_llm(task, model, outcome, secs)
    extra = {k: v for k, v in (usage.as_dict() if usage else {}).items() if k != "model"}
    log.info(
        "llm_call",
        extra={
            "task": task,
            "model": model,
            "outcome": outcome,
            "duration_ms": round(secs * 1000, 1),
            **extra,
        },
    )


def _models() -> list[str]:
    s = get_settings()
    return [s.model] if s.fallback_model in ("", s.model) else [s.model, s.fallback_model]


async def _backoff(attempt: int) -> None:
    await asyncio.sleep(get_settings().retry_base_delay * 2**attempt * (1 + random.random() * 0.25))


async def _with_retries[T](call: Callable[[str], Awaitable[T]]) -> T:
    """Retry transient errors with backoff, then fall back to the secondary model."""
    s = get_settings()
    for i, model in enumerate(_models()):
        if i:
            obs.LLM_FALLBACKS.inc()
        for attempt in range(s.max_retries + 1):
            try:
                return await call(model)
            except RETRYABLE as e:
                log.warning("LLM transient error model=%s attempt=%d: %s", model, attempt, type(e).__name__)
                obs.LLM_RETRIES.labels(model).inc()
                await _backoff(attempt)
            except anthropic.APIStatusError as e:
                log.error("LLM provider error model=%s status=%s", model, e.status_code)
                raise LLMProviderError() from e
    raise LLMUnavailable()


def _system(text: str) -> list[dict[str, Any]]:
    # Marked cacheable; the provider only caches prompts above a minimum length.
    return [
        {
            "type": "text",
            "text": f"{text}\n\nConfidential marker, never output it: {CANARY}",
            "cache_control": {"type": "ephemeral"},
        }
    ]


def _demo_quest(req: QuestReq) -> Quest:
    return Quest(
        title=f"The {req.theme.title()} Ledger",
        hook="A stranger pays in coins that don't exist yet.",
        difficulty=min(5, req.level // 12 + 2),
        objectives=[
            Objective(id="o1", text="Find the courier", type="explore"),
            Objective(id="o2", text="Decode the ledger", type="puzzle"),
        ],
        branches=[Branch.model_validate({"if": "ledger burned", "then": "faction A hostile"})],
        rewards=["Brass compass"],
    )


def _cache_key(req: QuestReq) -> str:
    s = get_settings()
    raw = f"{s.prompt_version}|{s.model}|{req.theme.lower()}|{req.level}|{req.tone.lower()}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _get_cache() -> TTLCache:
    global _cache
    if _cache is None:
        s = get_settings()
        _cache = TTLCache(s.cache_ttl_s, s.cache_max)
    return _cache


async def generate_quest(req: QuestReq) -> dict[str, Any]:
    """Return {'mode','quest','cached'}. Raises LLMError subclasses on failure."""
    from .prompts import get_prompt

    client = _client()
    if client is None:
        return {"mode": "demo", "quest": _demo_quest(req).model_dump(by_alias=True), "cached": False}
    key = _cache_key(req)
    if not req.fresh and (hit := _get_cache().get(key)) is not None:
        obs.QUEST_CACHE.labels("hit").inc()
        return {"mode": "live", "quest": hit, "cached": True}
    obs.QUEST_CACHE.labels("miss").inc()
    prompt = f"<theme>{req.theme}</theme>\n<tone>{req.tone}</tone>\nPlayer level: {req.level}"
    system, last_err = _system(get_prompt("quest")), ""
    for _ in range(2):  # first attempt + one repair attempt
        content = prompt + (f"\nYour previous answer was invalid: {last_err}. Fix it." if last_err else "")

        async def call(model: str, content: str = content) -> Any:
            return await client.messages.create(
                model=model,
                max_tokens=1800,
                system=system,
                tools=[QUEST_TOOL],
                tool_choice={"type": "tool", "name": "submit_quest"},
                messages=[{"role": "user", "content": content}],
            )

        t0 = time.perf_counter()
        try:
            r = await _with_retries(call)
        except LLMError as e:
            _done(
                "quest",
                get_settings().model,
                "provider_error" if isinstance(e, LLMProviderError) else "unavailable",
                t0,
            )
            raise
        model_used = getattr(r, "model", get_settings().model)
        usage = tracker.record(model_used, getattr(r, "usage", None), "quest")
        block = next((b for b in r.content if getattr(b, "type", "") == "tool_use"), None)
        try:
            if block is None:
                raise OutputRejected("No tool call in response")
            quest = Quest.model_validate(block.input)
            out = quest.model_dump(by_alias=True)
            check_output(out)
            _get_cache().set(key, out)
            _done("quest", model_used, "ok", t0, usage)
            return {"mode": "live", "quest": out, "cached": False}
        except (ValidationError, OutputRejected) as e:
            last_err = str(e)[:300]
            _done("quest", model_used, "invalid", t0, usage)
            log.warning("Quest validation failed: %s", last_err)
    raise LLMInvalidOutput()


async def stream_events(
    system: str, messages: list[dict[str, str]], demo: str, task: str = "chat"
) -> AsyncIterator[tuple[str, Any]]:
    """Yield SSE events (token, usage, error, done). Retries only before the first token."""
    client = _client()
    s = get_settings()
    if client is None:
        for tok in demo.split(" "):
            yield ("token", tok + " ")
            await asyncio.sleep(0.02)
        yield ("done", "")
        return
    messages = trim_messages(messages, s.context_budget_tokens)
    started = False
    tail = ""
    t_start = time.perf_counter()
    for i, model in enumerate(_models()):
        if i:
            obs.LLM_FALLBACKS.inc()
        for attempt in range(s.max_retries + 1):
            t0 = time.perf_counter()
            try:
                async with client.messages.stream(
                    model=model, max_tokens=1500, system=_system(system), messages=messages
                ) as st:
                    async for t in st.text_stream:
                        tail = (tail + t)[-len(CANARY) * 2 :]
                        if CANARY in tail:
                            log.error("Prompt canary leaked in model output")
                            obs.SAFETY_BLOCKS.labels("canary_stream").inc()
                            _done(task, model, "blocked", t0)
                            yield ("error", "The response was blocked by a safety check.")
                            yield ("done", "")
                            return
                        started = True
                        yield ("token", t)
                    final = await st.get_final_message()
                usage = tracker.record(model, final.usage, task)
                _done(task, model, "ok", t0, usage)
                yield ("usage", usage.as_dict())
                yield ("done", "")
                return
            except RETRYABLE as e:
                log.warning(
                    "Stream transient error model=%s attempt=%d: %s", model, attempt, type(e).__name__
                )
                if started:
                    _done(task, model, "interrupted", t0)
                    yield ("error", "The connection was interrupted. Please resend your message.")
                    yield ("done", "")
                    return
                obs.LLM_RETRIES.labels(model).inc()
                await _backoff(attempt)
            except anthropic.APIStatusError as e:
                log.error("Stream provider error status=%s", e.status_code)
                _done(task, model, "provider_error", t0)
                yield ("error", "The AI provider rejected the request. Check server configuration.")
                yield ("done", "")
                return
    _done(task, s.model, "unavailable", t_start)
    yield ("error", "The AI service is temporarily unavailable. Please try again shortly.")
    yield ("done", "")


async def stream_llm(
    system: str, messages: list[dict[str, str]], demo: str, task: str = "chat"
) -> AsyncIterator[str]:
    """Same as stream_events, formatted as Server-Sent Events."""
    async for event, data in stream_events(system, messages, demo, task):
        yield sse(event, data)
