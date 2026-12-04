from typing import Any

from ..models import ErrorResponse

_DESC = {
    401: "Not signed in",
    403: "Forbidden",
    404: "Not found",
    409: "Conflict",
    422: "Validation error",
    429: "Rate limited",
    502: "AI provider or output error",
    503: "AI service unavailable",
}


def errs(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {c: {"model": ErrorResponse, "description": _DESC[c]} for c in codes}


SSE_OK: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Server-Sent Events. Events: `token` (text chunk), `usage`, `error`, `done`.",
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    }
}
