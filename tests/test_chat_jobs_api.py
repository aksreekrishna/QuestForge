import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import repository as repo
from app.services import jobs
from app.services.errors import LLMUnavailable


def test_chat_stateless_and_bad_engine(client: TestClient) -> None:
    body = {"messages": [{"role": "user", "content": "hi"}]}
    assert "event: token" in client.post("/api/v1/chat", json=body).text
    assert client.post("/api/v1/chat", json={**body, "engine": "COBOL"}).status_code == 422


def test_chat_session_persistence(client: TestClient) -> None:
    s = client.post("/api/v1/chat/sessions", json={"engine": "Godot GDScript"})
    sid = s.json()["id"]
    assert s.status_code == 201 and s.json()["engine"] == "Godot GDScript"
    text = client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"content": "How do I jump?"}).text
    assert "event: token" in text and "event: done" in text
    msgs = client.get(f"/api/v1/chat/sessions/{sid}/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[0]["content"] == "How do I jump?"
    assert client.delete(f"/api/v1/chat/sessions/{sid}").json() == {"deleted": sid}
    assert client.get(f"/api/v1/chat/sessions/{sid}/messages").json()["error"]["code"] == "session_not_found"
    assert client.post("/api/v1/chat/sessions/999999/messages", json={"content": "x"}).status_code == 404
    assert client.post("/api/v1/chat/sessions", json={"engine": "COBOL"}).status_code == 422


def test_chat_session_full(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = client.post("/api/v1/chat/sessions", json={}).json()["id"]
    monkeypatch.setattr("app.routes.chat.MAX_SESSION_MESSAGES", 1)
    client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"content": "one"})
    assert (
        client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"content": "two"}).json()["error"]["code"]
        == "session_full"
    )


def poll(client: TestClient, url: str) -> dict:
    for _ in range(60):
        j = client.get(url).json()
        if j["status"] in ("succeeded", "failed"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_job_success(client: TestClient) -> None:
    r = client.post("/api/v1/jobs/quests", json={"theme": "background quest", "level": 7})
    assert r.status_code == 202 and r.json()["status"] == "queued" and r.headers["Retry-After"] == "1"
    done = poll(client, r.headers["Location"])
    assert done["status"] == "succeeded" and done["error"] is None
    assert (
        client.get(f"/api/v1/quests/{done['result']['id']}").json()["quest"]["title"]
        == done["result"]["quest"]["title"]
    )


def test_job_failure_is_reported(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def down(_req: object) -> dict:
        raise LLMUnavailable()

    monkeypatch.setattr(jobs, "generate_quest", down)
    r = client.post("/api/v1/jobs/quests", json={"theme": "doomed job"})
    done = poll(client, r.headers["Location"])
    assert done["status"] == "failed" and done["error"]["code"] == "ai_unavailable" and done["result"] is None


def test_job_crash_and_unknown(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def crash(_req: object) -> dict:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(jobs, "generate_quest", crash)
    done = poll(client, client.post("/api/v1/jobs/quests", json={"theme": "crash job"}).headers["Location"])
    assert done["error"]["code"] == "internal_error" and "secret" not in str(done)
    assert client.get("/api/v1/jobs/not-a-job").json()["error"]["code"] == "job_not_found"


def test_job_backpressure(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "MAX_PENDING", 0)
    r = client.post("/api/v1/jobs/quests", json={"theme": "too many"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_jobs"


def test_orphaned_jobs_fail_on_startup() -> None:
    uid = repo.create_user("orphan-owner@example.com", "hash")
    jid = repo.create_job(uid, "quest", {"theme": "orphan"})
    assert repo.fail_stale_jobs(timedelta(minutes=10)) == 0  # a fresh job is left alone
    assert repo.fail_stale_jobs(timedelta(0)) >= 1
    job = repo.get_job(uid, jid)
    assert job and job["status"] == "failed" and job["error"]["code"] == "interrupted"
