import os
import tempfile
from collections.abc import Iterator

os.environ.pop("ANTHROPIC_API_KEY", None)  # tests always run in demo mode
os.environ.update(
    QF_DB=tempfile.mktemp(suffix=".db"),
    QF_RATE_PER_MIN="1000",
    QF_AUTH_RATE_PER_MIN="1000",
    QF_RETRY_BASE_DELAY="0",
    QF_CORS_ORIGINS="http://localhost:5173",
    QF_COOKIE_SECURE="0",
    QF_SCRYPT_N="1024",
    QF_DAILY_LLM_CALLS="100000",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402

db.init()
PASSWORD = "correct-horse-9"


def new_user(email: str | None = None) -> TestClient:
    """A separate browser: its own cookie jar, registered and signed in."""
    import uuid

    c = TestClient(app)
    r = c.post(
        "/api/v1/auth/register",
        json={"email": email or f"{uuid.uuid4().hex[:10]}@example.com", "password": PASSWORD},
    )
    assert r.status_code == 201, r.text
    return c


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:  # one event loop for the session, so background jobs can finish
        r = c.post("/api/v1/auth/register", json={"email": "primary@example.com", "password": PASSWORD})
        assert r.status_code == 201
        yield c
