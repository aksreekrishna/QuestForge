"""Postgres-only behaviour. Skipped unless the suite runs against Postgres: python -m scripts.run_tests_pg"""

import os
import pathlib
import shutil
import subprocess
import sys
import uuid

import pytest
from sqlalchemy.engine import make_url

PG_URL = os.environ.get("QF_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="needs a Postgres server (python -m scripts.run_tests_pg)")
ROOT = pathlib.Path(__file__).resolve().parent.parent


def pg_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    import pgserver

    return str(next(pathlib.Path(pgserver.__file__).parent.rglob(name)))


def make_database() -> str:
    """Create an empty database on the test server; return its SQLAlchemy URL."""
    import psycopg

    base = make_url(PG_URL or "")
    name = "qf_" + uuid.uuid4().hex[:10]
    with psycopg.connect(
        base.set(drivername="postgresql").render_as_string(hide_password=False), autocommit=True
    ) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    return base.set(database=name).render_as_string(hide_password=False)


def run(*args: str, url: str, check: bool = True, **kw: object) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "QF_DATABASE_URL": url, "QF_LOG_FORMAT": "text", "QF_LOG_LEVEL": "WARNING"}
    return subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=check,
        timeout=120,
        **kw,
    )  # type: ignore[call-overload, no-any-return]


def test_two_instances_migrating_at_once_do_not_collide() -> None:
    url = make_database()
    procs = [
        subprocess.Popen(
            [sys.executable, "-m", "scripts.migrate"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "QF_DATABASE_URL": url, "QF_LOG_LEVEL": "WARNING"},
        )
        for _ in range(3)
    ]
    results = [(p.wait(timeout=120), p.stderr.read() if p.stderr else "") for p in procs]
    assert [code for code, _ in results] == [0, 0, 0], results
    assert run("-m", "scripts.migrate", "--check", url=url).returncode == 0


def test_migrate_check_reports_pending_on_a_new_database() -> None:
    url = make_database()
    r = run("-m", "scripts.migrate", "--check", url=url, check=False)
    assert r.returncode == 1 and "code expects" in r.stdout


def test_migrations_round_trip_on_postgres() -> None:
    url = make_database()
    run("-m", "scripts.migrate", url=url)
    for cmd in (["downgrade", "base"], ["upgrade", "head"]):
        assert run("-m", "alembic", *cmd, url=url).returncode == 0
    assert run("-m", "scripts.migrate", "--check", url=url).returncode == 0


def test_app_refuses_to_start_on_the_wrong_schema_when_auto_migrate_is_off() -> None:
    url = make_database()  # empty database: nothing migrated
    code = "from fastapi.testclient import TestClient\nfrom app.main import app\nwith TestClient(app): pass"
    env = {**os.environ, "QF_DATABASE_URL": url, "QF_AUTO_MIGRATE": "0", "QF_LOG_LEVEL": "WARNING"}
    r = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120
    )
    assert r.returncode != 0 and (
        "alembic_version" in r.stderr or "Run: python -m scripts.migrate" in r.stderr
    )


def test_backup_and_restore_round_trip(tmp_path: pathlib.Path) -> None:
    src, scratch = make_database(), make_database()
    run("-m", "scripts.migrate", url=src)
    code = (
        "from app import repository as repo\nuid = repo.create_user('backup@example.com', 'h')\n"
        "repo.save_quest(uid, 'backup theme', 5, 'grim', {'title': 'Kept', 'hook': 'h', 'difficulty': 1, 'objectives': [], 'branches': [], 'rewards': []})"
    )
    run("-c", code, url=src)
    bin_dir = str(pathlib.Path(pg_bin("pg_dump")).parent)
    env = {
        **os.environ,
        "QF_DATABASE_URL": src,
        "PATH": bin_dir + os.pathsep + os.environ["PATH"],
        "KEEP": "2",
    }
    files = [
        subprocess.run(
            ["bash", "scripts/backup_db.sh", str(tmp_path)],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for _ in range(3)
    ]
    assert len(list(tmp_path.glob("questforge-*.sql.gz"))) == 2 and not list(
        tmp_path.glob("*.tmp")
    )  # retention keeps the newest two
    assert pathlib.Path(files[-1]).stat().st_size > 500
    if shutil.which("psql") or list(pathlib.Path(bin_dir).glob("psql*")):
        r = subprocess.run(
            ["bash", "scripts/restore_check.sh", files[-1], scratch],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0 and "users: 1" in r.stdout and "quests: 1" in r.stdout, r.stdout + r.stderr
