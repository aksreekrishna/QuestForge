"""Engine, sessions and migration runner."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings

ROOT = Path(__file__).resolve().parent.parent
MIGRATION_LOCK = 7_261_001  # arbitrary constant: Postgres advisory lock so concurrent starters do not race


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    if not s.database_url.startswith("sqlite"):
        # pre_ping drops dead connections (restarts, idle timeouts); recycle stays under typical proxy limits
        return create_engine(
            s.database_url,
            pool_pre_ping=True,
            pool_size=s.db_pool_size,
            max_overflow=s.db_pool_size,
            pool_recycle=1800,
        )
    engine = create_engine(s.database_url)

    @event.listens_for(engine, "connect")
    def _pragmas(conn: Any, _rec: Any) -> None:
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")  # SQLite ignores FKs unless asked
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    return engine


@contextmanager
def session_scope() -> Iterator[Session]:
    """One transaction per call: commit on success, roll back on error."""
    with sessionmaker(get_engine(), expire_on_commit=False)() as s:
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise


def init() -> None:
    """Apply all pending migrations (idempotent)."""
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    engine = get_engine()
    if engine.dialect.name != "postgresql":
        command.upgrade(cfg, "head")
        return
    with (
        engine.connect() as lock
    ):  # a session-level lock serialises migrators; the second one finds nothing to do
        lock.execute(text("SELECT pg_advisory_lock(:k)"), {"k": MIGRATION_LOCK})
        try:
            command.upgrade(cfg, "head")
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": MIGRATION_LOCK})
            lock.commit()


def migration_status() -> tuple[str | None, str]:
    """(revision the database is at, revision the code expects)."""
    from alembic.script import ScriptDirectory

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    head = ScriptDirectory.from_config(cfg).get_current_head() or ""
    with get_engine().connect() as c:
        row = c.execute(text("SELECT version_num FROM alembic_version")).first()
    return (row[0] if row else None), head
