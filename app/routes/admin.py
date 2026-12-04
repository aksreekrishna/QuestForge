from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter

from .. import observability as obs
from .. import repository as repo
from ..config import get_settings
from ..deps import AdminUser
from ..models import AdminStats
from ..services.usage import tracker
from .common import errs
from .health import STARTED

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], responses=errs(401, 403, 429))


@router.get("/stats", response_model=AdminStats, summary="Operational snapshot for administrators")
async def stats(_admin: AdminUser) -> dict[str, Any]:
    """Counts, AI usage, and error rate / latency over the last 5 minutes. Rolling figures are per process
    and reset on restart; use /metrics and Prometheus for history."""
    import time

    return {
        "generated_at": datetime.now(UTC),
        "uptime_s": round(time.time() - STARTED, 1),
        "mode": "demo" if get_settings().demo else "live",
        **repo.stats(),
        "llm_usage": tracker.snapshot(),
        "http": obs.WINDOW.summary("http"),
        "llm": obs.WINDOW.summary("llm"),
    }
