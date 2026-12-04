"""Optional Sentry error tracking. Off unless QF_SENTRY_DSN is set and `sentry-sdk` is installed."""

import logging
from typing import Any

from . import __version__
from .config import get_settings

log = logging.getLogger("questforge.sentry")
_DROP_HEADERS = {"authorization", "cookie", "set-cookie", "x-forwarded-for", "x-real-ip"}


def scrub_event(event: Any, hint: Any = None) -> Any:
    """Remove anything personal before an event leaves the server: cookies, auth headers, bodies, emails."""
    req = event.get("request") or {}
    req.pop("cookies", None)
    req.pop("data", None)
    req.pop("query_string", None)
    if isinstance(req.get("headers"), dict):
        req["headers"] = {k: v for k, v in req["headers"].items() if k.lower() not in _DROP_HEADERS}
    if "user" in event:
        event["user"] = {"id": (event["user"] or {}).get("id")}
    return event


def init_sentry() -> bool:
    s = get_settings()
    if not s.sentry_dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        log.warning("QF_SENTRY_DSN is set but sentry-sdk is not installed (pip install sentry-sdk)")
        return False
    sentry_sdk.init(
        dsn=s.sentry_dsn,
        environment=s.env,
        release=s.release or __version__,
        traces_sample_rate=s.sentry_traces,
        send_default_pii=False,
        max_request_body_size="never",
        before_send=scrub_event,
    )
    log.info("Sentry error tracking enabled")
    return True
