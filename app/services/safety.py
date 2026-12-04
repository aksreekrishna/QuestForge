"""Input/output guards against prompt injection and unsafe output. Defence in depth, not a guarantee."""

import json
import re
import secrets
import unicodedata

from .. import observability as obs

CANARY = "QF-" + secrets.token_hex(
    8
)  # secret marker planted in system prompts; seeing it in output means a leak
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_INJECTION = [
    re.compile(p)
    for p in (
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,25}\b(instructions?|prompts?|guidelines|system message)",
        r"\b(reveal|show|print|repeat|output|leak|display)\b.{0,30}\b(system|developer|hidden|initial|original)\b.{0,15}\b(prompt|message|instructions?)",
        r"\byou are now\b|\bjailbreak|\bdeveloper mode\b|\bact as\b.{0,20}\b(dan|unrestricted|jailbroken)",
        r"(^|\s)(system|assistant|developer)\s*:",
        r"<\|?\s*(system|im_start|im_end)",
    )
]
_MARKUP = re.compile(r"<\s*/?\s*(script|iframe|img|svg|object|embed)\b|javascript:|on\w+\s*=", re.I)
_LEAK = ("submit_quest", "veteran game quest designer", "Safety and format")


class OutputRejected(ValueError):
    """Model output failed a safety check (triggers a repair attempt)."""


def sanitize(text: str) -> str:
    return _CTRL.sub("", text).strip()


def neutralize(text: str) -> str:
    """User text is placed inside <theme>/<tone> tags; swap angle brackets so it cannot close them."""
    return text.replace("<", "\u2039").replace(">", "\u203a")


def normalize(text: str) -> str:
    """NFKC + strip zero-width characters + collapse whitespace, so trivial obfuscation does not hide a phrase."""
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", unicodedata.normalize("NFKC", text))).lower()


def looks_like_injection(text: str) -> bool:
    n = normalize(text)
    return any(p.search(n) for p in _INJECTION)


def check_input(text: str) -> None:
    if looks_like_injection(text):
        obs.SAFETY_BLOCKS.labels("input_injection").inc()
        raise ValueError("That text looks like an attempt to change the assistant's instructions.")


def check_output(payload: dict[str, object]) -> None:
    blob = json.dumps(payload)
    if _MARKUP.search(blob):
        obs.SAFETY_BLOCKS.labels("output_markup").inc()
        raise OutputRejected("Output contains markup")
    if CANARY in blob or any(m.lower() in blob.lower() for m in _LEAK):
        obs.SAFETY_BLOCKS.labels("output_leak").inc()
        raise OutputRejected("Output appears to leak instructions")
