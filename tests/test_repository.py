import uuid

import pytest

from app import repository as repo

BODY = {"title": "T1", "hook": "h", "difficulty": 2, "objectives": [], "branches": [], "rewards": []}


@pytest.fixture
def uid() -> int:
    return repo.create_user(f"{uuid.uuid4().hex[:10]}@example.com", "hash")


def test_versioning(uid: int) -> None:
    qid = repo.save_quest(uid, "theme", 5, "grim", BODY)
    assert repo.update_quest(uid, qid, {**BODY, "title": "T2"}) == 2
    versions = repo.list_versions(uid, qid)
    assert [v["version"] for v in versions] == [1, 2]
    assert versions[0]["quest"]["title"] == "T1" and (repo.get_quest(uid, qid) or {})["title"] == "T2"


def test_soft_delete_and_restore(uid: int) -> None:
    qid = repo.save_quest(uid, "theme", 5, "grim", BODY)
    assert repo.delete_quest(uid, qid) is True and repo.delete_quest(uid, qid) is False
    assert repo.get_quest(uid, qid) is None and all(
        q["id"] != qid for q in repo.list_quests(uid, limit=100)[0]
    )
    assert repo.update_quest(uid, qid, BODY) is None
    assert any(q["id"] == qid and q["deleted"] for q in repo.export_all(uid))
    assert repo.restore_quest(uid, qid) is True and repo.get_quest(uid, qid) is not None


def test_chat_cascade(uid: int) -> None:
    cid = repo.create_chat(uid, "Unity C#")
    repo.add_message(cid, "user", "hi")
    repo.add_message(cid, "assistant", "hello")
    assert [m["role"] for m in repo.get_messages(cid)] == ["user", "assistant"]
    assert repo.purge_chat(uid, cid) is True and repo.get_messages(cid) == []


def test_pagination(uid: int) -> None:
    for i in range(3):
        repo.save_quest(uid, f"p{i}", 1, "x", BODY)
    page1, total = repo.list_quests(uid, limit=2)
    page2, _ = repo.list_quests(uid, limit=2, offset=2)
    assert len(page1) == 2 and total == 3 and page2[0]["id"] < page1[1]["id"]


def test_every_function_is_owner_scoped(uid: int) -> None:
    other = repo.create_user(f"{uuid.uuid4().hex[:10]}@example.com", "hash")
    qid = repo.save_quest(uid, "mine", 5, "x", BODY)
    cid = repo.create_chat(uid, "Unity C#")
    jid = repo.create_job(uid, "quest", {})
    assert repo.get_quest_full(other, qid) is None and repo.list_versions(other, qid) == []
    assert repo.update_quest(other, qid, BODY) is None and repo.revert_quest(other, qid, 1) is None
    assert repo.delete_quest(other, qid) is False and repo.restore_quest(other, qid) is False
    assert (
        repo.list_quests(other)[1] == 0
        and repo.get_chat(other, cid) is None
        and repo.purge_chat(other, cid) is False
    )
    assert repo.get_job(other, jid) is None and repo.get_job(uid, jid) is not None
    assert repo.count_active_jobs(other) == 0 and repo.count_active_jobs(uid) == 1


def test_delete_user_cascades(uid: int) -> None:
    qid = repo.save_quest(uid, "x", 1, "x", BODY)
    cid = repo.create_chat(uid, "Unity C#")
    assert repo.delete_user(uid) is True and repo.delete_user(uid) is False
    assert repo.get_quest_full(uid, qid) is None and repo.get_chat(uid, cid) is None
