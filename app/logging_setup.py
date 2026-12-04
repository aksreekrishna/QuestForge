"""Structured logging: one JSON object per line, with request id and user id, and secrets scrubbed."""

import json
import logging
import re
import sys
import traceback
from datetime import UTC, datetime
from typing import IO

from . import observability as obs

_SECRET = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}|(?i:bearer)\s+[A-Za-z0-9._~+/=-]{12,}")
_SENSITIVE = {"password", "token", "secret", "authorization", "cookie", "set-cookie", "api_key", "apikey"}
_RESERVED = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


def scrub(text: str) -> str:
    return _SECRET.sub("[redacted]", text)


class ContextFilter(logging.Filter):
    """Adds the current request id / user id to every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        ctx = obs.context()
        record.request_id = ctx.get("request_id", "-")
        record.user_id = ctx.get("user_id")
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": scrub(record.getMessage()),
        }
        for k, v in record.__dict__.items():
            if k in _RESERVED or k.startswith("_") or v is None:
                continue
            data[k] = "[redacted]" if k.lower() in _SENSITIVE else v
        if record.exc_info:
            data["exc"] = scrub("".join(traceback.format_exception(*record.exc_info)))
        return json.dumps(data, default=str, ensure_ascii=False)


class _LiveStdout(logging.StreamHandler):
    """Writes to whatever sys.stdout is *now* (survives redirection and closed capture streams)."""

    def __init__(self) -> None:
        logging.Handler.__init__(self)

    @property
    def stream(self) -> IO[str]:
        return sys.stdout


def build_handler(stream: IO[str] | None = None, fmt: str = "json") -> logging.Handler:
    h: logging.Handler = logging.StreamHandler(stream) if stream is not None else _LiveStdout()
    h.addFilter(ContextFilter())
    h.setFormatter(
        JsonFormatter()
        if fmt == "json"
        else logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s")
    )
    h._qf = True  # type: ignore[attr-defined]  # marks our handler so setup is idempotent
    return h


def setup_logging(level: str = "INFO", fmt: str = "json") -> None:
    root = logging.getLogger()
    root.handlers = [h for h in root.handlers if not getattr(h, "_qf", False)]
    root.addHandler(build_handler(None, fmt))
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error"):  # route uvicorn's own logs through ours
        lg = logging.getLogger(name)
        lg.handlers, lg.propagate = [], True
    access = logging.getLogger("uvicorn.access")  # replaced by our access log (route templates, user id)
    access.handlers, access.propagate = [], False
    logging.getLogger("httpx").setLevel(logging.WARNING)
