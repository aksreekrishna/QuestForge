import hmac
import time
from collections.abc import Callable

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from .. import __version__
from .. import observability as obs
from ..config import ENGINES, get_settings
from ..db import get_engine, migration_status
from ..deps import AdminUser, current_user
from ..errors import ApiError
from ..models import HealthOut, ReadyOut
from ..ratelimit import get_limiter
from ..services.usage import tracker
from .common import errs

router = APIRouter(tags=["system"], responses=errs(422, 429))
STARTED = time.time()


class MigrationsPending(Exception):
    pass


def _check_db() -> str | None:
    with get_engine().connect() as c:
        c.execute(text("SELECT 1"))
    return None


def _check_migrations() -> str | None:
    current, head = migration_status()
    if current != head:
        raise MigrationsPending
    return head


def _check_limiter() -> str | None:
    limiter = get_limiter()
    if ping := getattr(limiter, "ping", None):
        ping()
    return type(limiter).__name__


def _timed(fn: Callable[[], str | None]) -> dict[str, object]:
    t0 = time.perf_counter()
    try:
        ok, detail = True, fn()
    except Exception as e:  # only the class name is reported, never the message
        ok, detail = False, type(e).__name__
    return {"ok": ok, "detail": detail, "ms": round((time.perf_counter() - t0) * 1000, 1)}


@router.get("/api/health", response_model=HealthOut, summary="Liveness: the process is up")
async def health() -> dict[str, object]:
    s = get_settings()
    return {
        "ok": True,
        "version": __version__,
        "release": s.release,
        "uptime_s": round(time.time() - STARTED, 1),
        "mode": "demo" if s.demo else "live",
        "model": s.model,
        "engines": list(ENGINES),
    }


@router.get(
    "/api/ready",
    response_model=ReadyOut,
    summary="Readiness: dependencies work",
    responses={503: {"model": ReadyOut, "description": "A dependency is failing"}},
)
async def ready(response: Response) -> dict[str, object]:
    """Checks the database, that migrations are current and that the rate limiter backend answers.
    It does not call the AI provider (that would cost money on every probe)."""
    checks = {
        "database": _timed(_check_db),
        "migrations": _timed(_check_migrations),
        "rate_limiter": _timed(_check_limiter),
    }
    ok = all(c["ok"] for c in checks.values())
    response.status_code = 200 if ok else 503
    return {"ready": ok, "checks": checks}


@router.get(
    "/api/v1/usage",
    response_model=dict[str, dict[str, float]],
    summary="Server-wide token usage (administrators only)",
)
async def usage(_admin: AdminUser) -> dict[str, dict[str, float]]:
    return tracker.snapshot()


@router.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    """Prometheus text format. With QF_METRICS_TOKEN set, a scraper sends `Authorization: Bearer <token>`;
    otherwise an administrator's session is required."""
    token = get_settings().metrics_token
    if token:
        given = request.headers.get("authorization", "")
        if not (given.startswith("Bearer ") and hmac.compare_digest(given[7:], token)):
            raise ApiError(
                401,
                "not_authenticated",
                "A valid metrics token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    elif not current_user(request)["is_admin"]:
        raise ApiError(403, "forbidden", "This action is for administrators only.")
    return Response(obs.metrics_text(), media_type=obs.CONTENT_TYPE)
