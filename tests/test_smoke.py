"""Run scripts/smoke.py against a real server process (the same check the deploy pipeline runs)."""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from scripts import smoke

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    port = free_port()
    env = {
        **os.environ,
        "QF_DB": str(tmp_path_factory.mktemp("smoke") / "s.db"),
        "QF_RELEASE": "build-abc123",
        "QF_LOG_LEVEL": "WARNING",
        "QF_COOKIE_SECURE": "0",
        "QF_SCRYPT_N": "1024",
        "ANTHROPIC_API_KEY": "",
        "QF_DAILY_LLM_CALLS": "1000",
    }
    env.pop("QF_DATABASE_URL", None)
    env.pop("QF_TEST_DATABASE_URL", None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT,
        env=env,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                if urllib.request.urlopen(url + "/api/health", timeout=1).status == 200:  # noqa: S310
                    break
            except OSError:
                time.sleep(0.5)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def test_smoke_passes_against_a_healthy_server(server: str) -> None:
    results = smoke.run(server, expect_release="build-abc123", full=True, wait=30)
    assert all(ok for _, ok, _ in results), results
    names = [n for n, _, _ in results]
    assert {
        "health",
        "ready",
        "home page",
        "security headers",
        "private data needs login",
        "metrics not public",
        "sign up",
        "create quest",
        "list quests",
        "delete account",
    } <= set(names)


def test_smoke_read_only_mode_creates_no_account(server: str) -> None:
    names = [n for n, _, _ in smoke.run(server, wait=30)]
    assert "sign up" not in names and smoke.main([server, "--wait", "30"]) == 0


def test_smoke_fails_when_the_wrong_build_is_live(server: str) -> None:
    results = smoke.run(server, expect_release="some-other-sha", wait=3)
    assert (
        results[0][0] == "health"
        and results[0][1] is False
        and "expected release some-other-sha" in results[0][2]
    )
    assert smoke.main([server, "--expect-release", "some-other-sha", "--wait", "3"]) == 1


def test_smoke_fails_when_nothing_is_listening() -> None:
    assert smoke.run(f"http://127.0.0.1:{free_port()}", wait=2)[0][1] is False
