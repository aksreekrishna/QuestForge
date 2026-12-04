"""Central configuration, read from environment variables (see .env.example)."""

import os
from dataclasses import dataclass, field
from functools import lru_cache

ENGINES: tuple[str, ...] = ("Unity C#", "Godot GDScript", "Unreal C++", "JavaScript")


@dataclass(frozen=True)
class Settings:
    api_key: str | None = field(repr=False)  # never printed or logged
    model: str
    database_url: str = field(repr=False)  # may contain a password
    rate_per_min: int
    fallback_model: str
    timeout_s: float
    max_retries: int
    retry_base_delay: float
    prompt_version: str
    context_budget_tokens: int
    cache_ttl_s: int
    cache_max: int
    price_in: float | None  # USD per million input tokens (set to enable cost estimates)
    price_out: float | None
    cors_origins: tuple[str, ...]
    auto_migrate: bool
    db_pool_size: int
    job_stale_minutes: int
    max_jobs: int
    cookie_secure: bool
    session_days: int
    scrypt_n: int
    admin_emails: tuple[str, ...]
    redis_url: str | None
    auth_rate_per_min: int
    daily_llm_calls: int
    trust_proxy: bool
    max_body_bytes: int
    log_level: str
    log_format: str
    env: str
    release: str | None
    metrics_token: str | None = field(repr=False)
    sentry_dsn: str | None = field(repr=False)
    sentry_traces: float

    @property
    def demo(self) -> bool:
        return not self.api_key


def _database_url() -> str:
    """QF_DATABASE_URL wins (postgres:// is mapped to the psycopg 3 driver); otherwise SQLite at QF_DB."""
    url = os.getenv("QF_DATABASE_URL", "").strip()
    if not url:
        return f"sqlite:///{os.getenv('QF_DB', 'qf.db')}"
    for old in ("postgres://", "postgresql://"):
        if url.startswith(old):
            return "postgresql+psycopg://" + url[len(old) :]
    return url


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in ("1", "true", "yes")


def _opt_float(name: str) -> float | None:
    v = os.getenv(name)
    return float(v) if v else None


@lru_cache
def get_settings() -> Settings:
    return Settings(
        api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        model=os.getenv("QF_MODEL", "claude-sonnet-5-5"),
        database_url=_database_url(),
        rate_per_min=int(os.getenv("QF_RATE_PER_MIN", "20")),
        fallback_model=os.getenv("QF_FALLBACK_MODEL", "claude-haiku-5-5"),
        timeout_s=float(os.getenv("QF_TIMEOUT_S", "30")),
        max_retries=int(os.getenv("QF_MAX_RETRIES", "2")),
        retry_base_delay=float(os.getenv("QF_RETRY_BASE_DELAY", "0.5")),
        prompt_version=os.getenv("QF_PROMPT_VERSION", "v1"),
        context_budget_tokens=int(os.getenv("QF_CONTEXT_BUDGET", "6000")),
        cache_ttl_s=int(os.getenv("QF_CACHE_TTL_S", "600")),
        cache_max=int(os.getenv("QF_CACHE_MAX", "128")),
        price_in=_opt_float("QF_PRICE_IN"),
        price_out=_opt_float("QF_PRICE_OUT"),
        auto_migrate=_bool(
            "QF_AUTO_MIGRATE", True
        ),  # set 0 in production and run `python -m scripts.migrate` as a release step
        db_pool_size=int(os.getenv("QF_DB_POOL_SIZE", "5")),
        job_stale_minutes=int(os.getenv("QF_JOB_STALE_MINUTES", "10")),
        cors_origins=tuple(o.strip() for o in os.getenv("QF_CORS_ORIGINS", "").split(",") if o.strip()),
        max_jobs=int(os.getenv("QF_MAX_JOBS", "3")),
        cookie_secure=_bool("QF_COOKIE_SECURE", True),  # set 0 only for plain-http, non-localhost development
        session_days=int(os.getenv("QF_SESSION_DAYS", "7")),
        scrypt_n=int(os.getenv("QF_SCRYPT_N", "32768")),
        admin_emails=tuple(
            e.strip().lower() for e in os.getenv("QF_ADMIN_EMAILS", "").split(",") if e.strip()
        ),
        redis_url=os.getenv("QF_REDIS_URL") or None,
        auth_rate_per_min=int(os.getenv("QF_AUTH_RATE_PER_MIN", "10")),
        daily_llm_calls=int(os.getenv("QF_DAILY_LLM_CALLS", "200")),
        trust_proxy=_bool("QF_TRUST_PROXY", False),  # only behind a proxy that sets X-Forwarded-For
        max_body_bytes=int(os.getenv("QF_MAX_BODY_BYTES", "256000")),
        log_level=os.getenv("QF_LOG_LEVEL", "INFO"),
        log_format=os.getenv("QF_LOG_FORMAT", "json"),  # json for production, text for reading in a terminal
        env=os.getenv("QF_ENV", "development"),
        release=os.getenv("QF_RELEASE") or os.getenv("RENDER_GIT_COMMIT") or None,
        metrics_token=os.getenv("QF_METRICS_TOKEN") or None,  # lets a Prometheus scraper read /metrics
        sentry_dsn=os.getenv("QF_SENTRY_DSN") or None,
        sentry_traces=float(os.getenv("QF_SENTRY_TRACES", "0")),
    )
