"""Request IDs, CSRF/Origin guard, body-size cap, rate limiting and security headers."""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

from fastapi import Request, Response

from . import observability as obs
from .config import get_settings
from .errors import error_response
from .ratelimit import get_limiter

_ID_OK = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_WRITES = {"POST", "PUT", "PATCH", "DELETE"}  # cheap GETs (incl. job polling) are not rate limited
Next = Callable[[Request], Awaitable[Response]]
access = logging.getLogger("questforge.access")
_QUIET_PATHS = {"/api/health", "/api/ready", "/metrics"}  # probes would drown the log


def _route(request: Request) -> str:
    """The route template (/api/v1/quests/{qid}), never the raw path: keeps metric labels low-cardinality."""
    path = request.url.path
    if path.startswith(("/assets", "/static")):
        return "static"
    route = request.scope.get("route")
    return getattr(route, "path", None) or "unmatched"


CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'self'; object-src 'none'"
)
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "frame-ancestors 'none'"
)  # Swagger/ReDoc need a looser policy; they are only the API docs pages


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy and (fwd := request.headers.get("x-forwarded-for")):
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def request_id(request: Request, call_next: Next) -> Response:
    rid = request.headers.get("X-Request-ID", "")
    if not _ID_OK.match(rid):
        rid = uuid.uuid4().hex
    request.state.request_id = rid
    ctx = obs.new_context(
        rid
    )  # log lines and the access log carry this request's id (and user id once known)
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        obs.observe_request(request.method, _route(request), 500, time.perf_counter() - t0)
        raise  # the unhandled-error handler logs the traceback and builds the 500 response
    secs = time.perf_counter() - t0
    response.headers["X-Request-ID"] = rid
    route = _route(request)
    obs.observe_request(request.method, route, response.status_code, secs)
    quiet = request.url.path in _QUIET_PATHS
    access.log(
        logging.DEBUG if quiet else logging.WARNING if response.status_code >= 500 else logging.INFO,
        "request",
        extra={
            "method": request.method,
            "route": route,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": round(secs * 1000, 1),
            "request_id": rid,
            "user_id": ctx.get("user_id"),
        },
    )
    return response


async def csrf_guard(request: Request, call_next: Next) -> Response:
    """Cookie sessions need CSRF defence: SameSite=Lax plus this Origin / Sec-Fetch-Site check on writes."""
    if request.method in _WRITES and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if origin is not None:
            ok = (
                urlparse(origin).netloc == request.headers.get("host", "")
                or origin in get_settings().cors_origins
            )
        else:
            ok = request.headers.get("sec-fetch-site") != "cross-site"
        if not ok:
            return error_response(request, 403, "csrf_blocked", "Cross-site request blocked.")
    return await call_next(request)


async def body_limit(request: Request, call_next: Next) -> Response:
    cl = request.headers.get("content-length", "")
    if request.url.path.startswith("/api/") and cl.isdigit() and int(cl) > get_settings().max_body_bytes:
        return error_response(request, 413, "payload_too_large", "The request body is too large.")
    return await call_next(request)


async def rate_limit(request: Request, call_next: Next) -> Response:
    path, s = request.url.path, get_settings()
    if path.startswith("/api/") and request.method in _WRITES:
        bucket, limit = (
            ("auth", s.auth_rate_per_min) if path.startswith("/api/v1/auth/") else ("write", s.rate_per_min)
        )
        ok, wait = get_limiter().hit(bucket, client_ip(request), limit, 60)
        if not ok:
            obs.RATE_LIMITED.labels(bucket).inc()
            return error_response(
                request,
                429,
                "rate_limited",
                "Too many requests. Wait a moment and retry.",
                headers={"Retry-After": str(wait)},
            )
    return await call_next(request)


async def security_headers(request: Request, call_next: Next) -> Response:
    response = await call_next(request)
    h, path = response.headers, request.url.path
    h["Content-Security-Policy"] = DOCS_CSP if path in ("/docs", "/redoc") else CSP
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    if path.startswith("/api/"):
        h["Cache-Control"] = "no-store"  # responses are private
    elif path.startswith("/assets/"):
        h["Cache-Control"] = "public, max-age=31536000, immutable"  # file names contain a content hash
    elif path == "/":
        h["Cache-Control"] = "no-cache"  # always revalidate the page that points at the hashed assets
    if get_settings().cookie_secure and (
        request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    ):
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response
