import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles

from . import __version__, db
from . import repository as repo
from .config import get_settings
from .errors import install_handlers
from .logging_setup import setup_logging
from .middleware import body_limit, csrf_guard, rate_limit, request_id, security_headers
from .routes import admin, auth, chat, health, jobs, quests
from .sentry import init_sentry

settings = get_settings()
setup_logging(settings.log_level, settings.log_format)
init_sentry()
log = logging.getLogger("questforge")

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"  # fallback page used when the React app has not been built
DIST = ROOT / "frontend" / "dist"
DESCRIPTION = """AI quest designer and gameplay-code assistant.

**Auth:** sign in with `/auth/login`; the session is an HttpOnly cookie. Data is private to each user.
**Errors** always look like `{"error": {"code", "message", "request_id", "details?"}}`.
**Rate limit:** POST/PUT/DELETE are limited per IP; a 429 carries `Retry-After`.
**Idempotency:** send `Idempotency-Key` on `POST /quests` to make retries safe.
**Streaming** endpoints return Server-Sent Events (`token`, `usage`, `error`, `done`).
**Request IDs:** every response has `X-Request-ID`; send your own to trace a call.
**Operations:** `/api/health` (liveness), `/api/ready` (dependencies), `/metrics` (Prometheus)."""
TAGS = [
    {"name": "auth", "description": "Accounts and sessions (HttpOnly cookie)."},
    {"name": "quests", "description": "Create, browse, edit, version and delete quests."},
    {"name": "chat", "description": "Streamed code assistant, stateless or in saved sessions."},
    {"name": "jobs", "description": "Background quest generation with polling."},
    {"name": "admin", "description": "Operational snapshot (administrators only)."},
    {"name": "system", "description": "Health, readiness and usage."},
]


def _operation_id(route: APIRoute) -> str:
    return f"{(route.tags or ['app'])[0]}_{route.name}"


async def _sweep_stale_jobs() -> None:
    """Every minute, fail jobs whose worker died (another instance may have crashed)."""
    while True:
        await asyncio.sleep(60)
        try:
            n = await asyncio.to_thread(repo.fail_stale_jobs, timedelta(minutes=settings.job_stale_minutes))
            if n:
                log.warning("stale_jobs_failed", extra={"count": n})
        except Exception:
            log.exception("stale job sweep failed")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if settings.auto_migrate:
        db.init()  # apply pending migrations (development, single instance)
    else:  # production: migrations run as a release step; refuse to start against the wrong schema
        current, head = db.migration_status()
        if current != head:
            raise RuntimeError(
                f"Database is at {current}, code expects {head}. Run: python -m scripts.migrate"
            )
    stale = repo.fail_stale_jobs(timedelta(minutes=settings.job_stale_minutes))
    repo.purge_expired_sessions()
    log.info(
        "startup",
        extra={
            "version": __version__,
            "release": settings.release,
            "env": settings.env,
            "mode": "demo" if settings.demo else "live",
            "model": settings.model,
            "stale_jobs_failed": stale,
            "auto_migrate": settings.auto_migrate,
        },
    )
    sweeper = asyncio.create_task(_sweep_stale_jobs())
    yield
    sweeper.cancel()
    log.info("shutdown")


app = FastAPI(
    title="QuestForge API",
    version=__version__,
    description=DESCRIPTION,
    openapi_tags=TAGS,
    lifespan=lifespan,
    generate_unique_id_function=_operation_id,
)
# Middleware added later runs first. Order, outside to inside:
# CORS > security headers > request id + access log > rate limit > body size > CSRF guard.
for mw in (csrf_guard, body_limit, rate_limit, request_id, security_headers):
    app.middleware("http")(mw)
if origins := settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After", "Location", "Idempotent-Replay"],
        max_age=600,
    )
install_handlers(app)
for r in (health.router, auth.router, chat.router, quests.router, jobs.router, admin.router):
    app.include_router(r)


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    built = DIST / "index.html"
    return FileResponse(built if built.is_file() else STATIC / "index.html")


if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
