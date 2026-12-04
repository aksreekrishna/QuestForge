"""The only module that touches the database. Returns plain dicts, never ORM objects.
Every quest, chat and job query is scoped by user_id: another user's data behaves as if it does not exist.
All timestamps leave this module as timezone-aware ISO-8601 (SQLite drops tzinfo on read)."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import session_scope
from .orm import AuthSession, ChatMessage, ChatSession, IdempotencyKey, Job, Quest, QuestVersion, User

IDEMPOTENCY_TTL = timedelta(hours=24)
ACTIVE_JOB_STATES = ("queued", "running")


class VersionConflict(Exception):
    def __init__(self, current: int) -> None:
        super().__init__(f"current version is {current}")
        self.current = current


class VersionNotFound(Exception):
    pass


class IdempotencyConflict(Exception):
    pass


class EmailTaken(Exception):
    pass


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _iso(dt: datetime) -> str:
    return _utc(dt).isoformat()


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _owned(s: Session, user_id: int, qid: int) -> Quest | None:
    q = s.get(Quest, qid)
    return q if q is not None and q.user_id == user_id else None


def _idem_key(user_id: int, key: str) -> str:
    return hashlib.sha256(f"{user_id}:{key}".encode()).hexdigest()  # keys are per user


# ---------- users and login sessions ----------
def create_user(email: str, password_hash: str) -> int:
    try:
        with session_scope() as s:
            u = User(email=email, password_hash=password_hash)
            s.add(u)
            s.flush()
            return u.id
    except IntegrityError as e:
        raise EmailTaken from e


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with session_scope() as s:
        u = s.scalar(select(User).where(User.email == email))
        return {"id": u.id, "email": u.email, "password_hash": u.password_hash} if u else None


def create_auth_session(user_id: int, token_hash: str, expires_at: datetime) -> None:
    with session_scope() as s:
        s.add(AuthSession(token_hash=token_hash, user_id=user_id, expires_at=expires_at))


def get_session_user(token_hash: str) -> dict[str, Any] | None:
    with session_scope() as s:
        row = s.get(AuthSession, token_hash)
        if row is None:
            return None
        if _utc(row.expires_at) < datetime.now(UTC):
            s.delete(row)
            return None
        u = s.get(User, row.user_id)
        return {"id": u.id, "email": u.email} if u else None


def delete_auth_session(token_hash: str) -> None:
    with session_scope() as s:
        row = s.get(AuthSession, token_hash)
        if row:
            s.delete(row)


def purge_expired_sessions() -> None:
    with session_scope() as s:
        for row in s.scalars(select(AuthSession).where(AuthSession.expires_at < datetime.now(UTC))):
            s.delete(row)


def delete_user(user_id: int) -> bool:
    """Delete the account and, through cascades, every quest, chat, job and login session it owns."""
    with session_scope() as s:
        u = s.get(User, user_id)
        if u is None:
            return False
        s.delete(u)
        return True


# ---------- quests ----------
def save_quest(
    user_id: int,
    theme: str,
    level: int,
    tone: str,
    body: dict[str, Any],
    *,
    extra: dict[str, Any] | None = None,
    idem: tuple[str, str] | None = None,
) -> int:
    """Create a quest. With `idem=(key, request_hash)` the quest and the idempotency record are
    written in one transaction, so a concurrent duplicate raises IdempotencyConflict."""
    try:
        with session_scope() as s:
            q = Quest(
                user_id=user_id, theme=theme, level=level, tone=tone, title=body["title"][:200], body=body
            )
            q.versions.append(QuestVersion(version=1, body=body))
            s.add(q)
            s.flush()
            if idem:
                s.add(
                    IdempotencyKey(
                        key=_idem_key(user_id, idem[0]),
                        request_hash=idem[1],
                        response={"id": q.id, **(extra or {}), "quest": body},
                    )
                )
                s.flush()
            return q.id
    except IntegrityError as e:
        if idem:
            raise IdempotencyConflict from e
        raise


def list_quests(
    user_id: int,
    limit: int = 20,
    offset: int = 0,
    q: str | None = None,
    min_level: int | None = None,
    max_level: int | None = None,
    sort: str = "newest",
    deleted: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    stmt = select(Quest).where(
        Quest.user_id == user_id, Quest.deleted_at.is_not(None) if deleted else Quest.deleted_at.is_(None)
    )
    if q:
        stmt = stmt.where(
            or_(Quest.title.ilike(_like(q), escape="\\"), Quest.theme.ilike(_like(q), escape="\\"))
        )
    if min_level is not None:
        stmt = stmt.where(Quest.level >= min_level)
    if max_level is not None:
        stmt = stmt.where(Quest.level <= max_level)
    with session_scope() as s:
        total = s.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        order = Quest.id.asc() if sort == "oldest" else Quest.id.desc()
        rows = s.scalars(stmt.order_by(order).limit(limit).offset(offset))
        items = [
            {
                "id": r.id,
                "theme": r.theme,
                "level": r.level,
                "title": r.title,
                "version": r.current_version,
                "created_at": _iso(r.created_at),
                "updated_at": _iso(r.updated_at),
                "deleted_at": _iso(r.deleted_at) if r.deleted_at else None,
            }
            for r in rows
        ]
    return items, total


def get_quest(user_id: int, qid: int) -> dict[str, Any] | None:
    full = get_quest_full(user_id, qid)
    return full["quest"] if full else None


def get_quest_full(user_id: int, qid: int, include_deleted: bool = False) -> dict[str, Any] | None:
    with session_scope() as s:
        q = _owned(s, user_id, qid)
        if q is None or (q.deleted_at is not None and not include_deleted):
            return None
        return {
            "id": q.id,
            "version": q.current_version,
            "quest": q.body,
            "deleted": q.deleted_at is not None,
            "created_at": _iso(q.created_at),
            "updated_at": _iso(q.updated_at),
        }


def update_quest(
    user_id: int, qid: int, body: dict[str, Any], expected_version: int | None = None
) -> int | None:
    with session_scope() as s:
        q = _owned(s, user_id, qid)
        if q is None or q.deleted_at is not None:
            return None
        if expected_version is not None and expected_version != q.current_version:
            raise VersionConflict(q.current_version)
        q.current_version += 1
        q.body, q.title = body, body["title"][:200]
        q.versions.append(QuestVersion(version=q.current_version, body=body))
        return q.current_version


def revert_quest(user_id: int, qid: int, version: int) -> int | None:
    with session_scope() as s:
        q = _owned(s, user_id, qid)
        if q is None or q.deleted_at is not None:
            return None
        old = next((v for v in q.versions if v.version == version), None)
        if old is None:
            raise VersionNotFound
        body = dict(old.body)
        q.current_version += 1
        q.body, q.title = body, body["title"][:200]
        q.versions.append(QuestVersion(version=q.current_version, body=body))
        return q.current_version


def list_versions(user_id: int, qid: int) -> list[dict[str, Any]]:
    with session_scope() as s:
        if _owned(s, user_id, qid) is None:
            return []
        rows = s.scalars(
            select(QuestVersion).where(QuestVersion.quest_id == qid).order_by(QuestVersion.version)
        )
        return [{"version": v.version, "created_at": _iso(v.created_at), "quest": v.body} for v in rows]


def delete_quest(user_id: int, qid: int) -> bool:
    with session_scope() as s:
        q = _owned(s, user_id, qid)
        if q is None or q.deleted_at is not None:
            return False
        q.deleted_at = datetime.now(UTC)
        return True


def restore_quest(user_id: int, qid: int) -> bool:
    with session_scope() as s:
        q = _owned(s, user_id, qid)
        if q is None or q.deleted_at is None:
            return False
        q.deleted_at = None
        return True


# ---------- idempotency ----------
def get_idempotency(user_id: int, key: str) -> dict[str, Any] | None:
    with session_scope() as s:
        row = s.get(IdempotencyKey, _idem_key(user_id, key))
        if row is None:
            return None
        if datetime.now(UTC) - _utc(row.created_at) > IDEMPOTENCY_TTL:
            s.delete(row)
            return None
        return {"request_hash": row.request_hash, "response": row.response}


# ---------- jobs ----------
def _job_dict(j: Job) -> dict[str, Any]:
    return {
        "id": j.id,
        "kind": j.kind,
        "status": j.status,
        "result": j.result,
        "error": j.error,
        "created_at": _iso(j.created_at),
        "updated_at": _iso(j.updated_at),
    }


def create_job(user_id: int, kind: str, request: dict[str, Any]) -> str:
    jid = str(uuid.uuid4())
    with session_scope() as s:
        s.add(Job(id=jid, user_id=user_id, kind=kind, status="queued", request=request))
    return jid


def get_job(user_id: int, job_id: str) -> dict[str, Any] | None:
    with session_scope() as s:
        j = s.get(Job, job_id)
        return _job_dict(j) if j is not None and j.user_id == user_id else None


def update_job(
    job_id: str, status: str, result: dict[str, Any] | None = None, error: dict[str, Any] | None = None
) -> None:
    with session_scope() as s:
        j = s.get(Job, job_id)
        if j:
            j.status, j.result, j.error = status, result, error


def count_active_jobs(user_id: int | None = None) -> int:
    stmt = select(func.count()).select_from(Job).where(Job.status.in_(ACTIVE_JOB_STATES))
    if user_id is not None:
        stmt = stmt.where(Job.user_id == user_id)
    with session_scope() as s:
        return s.scalar(stmt) or 0


def fail_stale_jobs(older_than: timedelta) -> int:
    """Fail queued/running jobs untouched for `older_than` (their worker died). Safe with several instances:
    a live instance's jobs are recent and are left alone."""
    cutoff = datetime.now(UTC) - older_than
    with session_scope() as s:
        jobs = list(s.scalars(select(Job).where(Job.status.in_(ACTIVE_JOB_STATES), Job.updated_at <= cutoff)))
        for j in jobs:
            j.status = "failed"
            j.error = {"code": "interrupted", "message": "The server stopped before this job finished."}
        return len(jobs)


# ---------- chat ----------
def create_chat(user_id: int, engine: str) -> int:
    with session_scope() as s:
        c = ChatSession(user_id=user_id, engine=engine)
        s.add(c)
        s.flush()
        return c.id


def get_chat(user_id: int, session_id: int) -> dict[str, Any] | None:
    with session_scope() as s:
        c = s.get(ChatSession, session_id)
        if c is None or c.user_id != user_id:
            return None
        return {"id": c.id, "engine": c.engine, "created_at": _iso(c.created_at)}


def add_message(session_id: int, role: str, content: str) -> None:
    with session_scope() as s:
        s.add(ChatMessage(session_id=session_id, role=role, content=content))


def get_messages(session_id: int) -> list[dict[str, str]]:
    """Callers must have checked ownership with get_chat first."""
    with session_scope() as s:
        rows = s.scalars(
            select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
        )
        return [{"role": m.role, "content": m.content, "created_at": _iso(m.created_at)} for m in rows]


def purge_chat(user_id: int, session_id: int) -> bool:
    with session_scope() as s:
        c = s.get(ChatSession, session_id)
        if c is None or c.user_id != user_id:
            return False
        s.delete(c)
        return True


def export_all(user_id: int | None = None) -> list[dict[str, Any]]:
    """Quests with versions, including soft-deleted ones (backups). `None` exports every user."""
    stmt = select(Quest).order_by(Quest.id)
    if user_id is not None:
        stmt = stmt.where(Quest.user_id == user_id)
    with session_scope() as s:
        return [
            {
                "id": q.id,
                "user_id": q.user_id,
                "theme": q.theme,
                "level": q.level,
                "tone": q.tone,
                "created_at": _iso(q.created_at),
                "deleted": q.deleted_at is not None,
                "versions": [{"version": v.version, "body": v.body} for v in q.versions],
            }
            for q in s.scalars(stmt)
        ]


def stats() -> dict[str, Any]:
    """Row counts for the admin dashboard."""
    with session_scope() as s:

        def n(model: Any, *where: Any) -> int:
            return s.scalar(select(func.count()).select_from(model).where(*where)) or 0

        counts = {
            "users": n(User),
            "quests": n(Quest, Quest.deleted_at.is_(None)),
            "quests_in_trash": n(Quest, Quest.deleted_at.is_not(None)),
            "chat_sessions": n(ChatSession),
            "chat_messages": n(ChatMessage),
            "login_sessions": n(AuthSession, AuthSession.expires_at > datetime.now(UTC)),
        }
        jobs = {st: n(Job, Job.status == st) for st in ("queued", "running", "succeeded", "failed")}
    return {"counts": counts, "jobs": jobs}
