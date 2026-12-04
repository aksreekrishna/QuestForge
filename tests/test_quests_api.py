import pytest
from fastapi.testclient import TestClient

BASE = "/api/v1/quests"


def make(client: TestClient, theme: str, level: int = 5, **kw: object) -> dict:
    r = client.post(BASE, json={"theme": theme, "level": level}, **kw)  # type: ignore[arg-type]
    assert r.status_code == 201
    return r.json()


def test_create_get_and_timestamps(client: TestClient) -> None:
    r = client.post(BASE, json={"theme": "haunted lighthouse", "level": 10})
    j = r.json()
    assert r.headers["Location"] == f"{BASE}/{j['id']}" and j["quest"]["branches"][0]["if"]
    got = client.get(f"{BASE}/{j['id']}").json()
    assert (
        got["version"] == 1
        and got["created_at"].endswith(("Z", "+00:00"))  # always timezone-aware
        and got["quest"]["title"] == j["quest"]["title"]
    )


def test_pagination_filter_sort(client: TestClient) -> None:
    ids = [make(client, f"pgtest zeta {i}", level=10 + i)["id"] for i in range(5)]
    page = client.get(BASE, params={"q": "pgtest zeta", "limit": 2}).json()
    assert (
        page["total"] == 5
        and len(page["items"]) == 2
        and page["next_offset"] == 2
        and page["items"][0]["id"] == ids[-1]
    )
    last = client.get(BASE, params={"q": "pgtest zeta", "limit": 2, "offset": 4}).json()
    assert len(last["items"]) == 1 and last["next_offset"] is None
    assert client.get(BASE, params={"q": "pgtest zeta", "sort": "oldest"}).json()["items"][0]["id"] == ids[0]
    lv = client.get(BASE, params={"q": "pgtest zeta", "min_level": 12, "max_level": 13}).json()
    assert lv["total"] == 2
    assert client.get(BASE, params={"q": "100%_nomatch"}).json()["total"] == 0  # wildcards are escaped
    assert (
        client.get(BASE, params={"limit": 0}).status_code == 422
        and client.get(BASE, params={"limit": 101}).status_code == 422
    )


def test_edit_versions_conflict_revert(client: TestClient) -> None:
    j = make(client, "editable quest")
    q = j["quest"]
    r = client.put(f"{BASE}/{j['id']}", json={"quest": {**q, "title": "Edited"}, "expected_version": 1})
    assert r.json() == {"id": j["id"], "version": 2}
    stale = client.put(f"{BASE}/{j['id']}", json={"quest": q, "expected_version": 1})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    assert [v["version"] for v in client.get(f"{BASE}/{j['id']}/versions").json()] == [1, 2]
    assert client.get(f"{BASE}/{j['id']}").json()["quest"]["title"] == "Edited"
    assert client.post(f"{BASE}/{j['id']}/versions/1/revert").json()["version"] == 3
    assert client.get(f"{BASE}/{j['id']}").json()["quest"]["title"] == q["title"]
    assert client.post(f"{BASE}/{j['id']}/versions/99/revert").json()["error"]["code"] == "version_not_found"
    bad = client.put(f"{BASE}/{j['id']}", json={"quest": {**q, "hook": "<script>x</script>"}})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "unsafe_content"
    assert client.put(f"{BASE}/{j['id']}", json={"quest": {**q, "difficulty": 9}}).status_code == 422
    assert client.put(f"{BASE}/424242", json={"quest": q}).status_code == 404


def test_trash_and_restore(client: TestClient) -> None:
    j = make(client, "trashable quest")
    assert client.delete(f"{BASE}/{j['id']}").json() == {"deleted": j["id"]}
    assert (
        client.get(f"{BASE}/{j['id']}").status_code == 404
        and client.delete(f"{BASE}/{j['id']}").status_code == 404
    )
    assert j["id"] in [
        x["id"] for x in client.get(BASE, params={"deleted": True, "q": "trashable"}).json()["items"]
    ]
    assert client.post(f"{BASE}/{j['id']}/restore").json()["id"] == j["id"]
    assert client.post(f"{BASE}/{j['id']}/restore").status_code == 404  # not in the trash any more
    assert client.get(f"{BASE}/{j['id']}").status_code == 200


def test_idempotency(client: TestClient) -> None:
    h = {"Idempotency-Key": "key-aaaa-0001"}
    a = client.post(BASE, json={"theme": "idem quest"}, headers=h)
    b = client.post(BASE, json={"theme": "idem quest"}, headers=h)
    assert (
        a.json()["id"] == b.json()["id"]
        and b.headers["Idempotent-Replay"] == "true"
        and "Idempotent-Replay" not in a.headers
    )
    assert client.get(BASE, params={"q": "idem quest"}).json()["total"] == 1
    clash = client.post(BASE, json={"theme": "different"}, headers=h)
    assert clash.status_code == 422 and clash.json()["error"]["code"] == "idempotency_key_reused"
    assert (
        client.post(BASE, json={"theme": "idem quest"}, headers={"Idempotency-Key": "short"}).status_code
        == 422
    )


def test_code_stream_and_errors(client: TestClient) -> None:
    qid = make(client, "frozen mine")["id"]
    assert "event: done" in client.post(f"{BASE}/{qid}/code", params={"engine": "Unity C#"}).text
    assert (
        client.post(f"{BASE}/{qid}/code", params={"engine": "COBOL"}).json()["error"]["code"]
        == "unknown_engine"
    )
    assert client.post(f"{BASE}/9999/code").status_code == 404


def test_idempotency_race_returns_the_winner(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app import repository as repo

    h = {"Idempotency-Key": "race-key-0001"}
    first = client.post(BASE, json={"theme": "race quest"}, headers=h).json()["id"]
    real, calls = repo.get_idempotency, []

    def lookup_misses_once(
        uid: int, key: str
    ) -> dict | None:  # simulates a concurrent request that has not saved yet
        calls.append(1)
        return None if len(calls) == 1 else real(uid, key)

    monkeypatch.setattr(repo, "get_idempotency", lookup_misses_once)
    again = client.post(BASE, json={"theme": "race quest"}, headers=h)
    assert again.json()["id"] == first and again.headers["Idempotent-Replay"] == "true"
    assert client.get(BASE, params={"q": "race quest"}).json()["total"] == 1  # no duplicate was left behind
