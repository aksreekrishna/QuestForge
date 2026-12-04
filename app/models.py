"""Request and response schemas shared by every layer. Engine code is NOT part of a quest."""

import re
from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .services.safety import check_input, neutralize, sanitize


class Msg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)

    @field_validator("content")
    @classmethod
    def _clean(cls, v: str) -> str:
        return sanitize(v)


class ChatReq(BaseModel):
    messages: list[Msg] = Field(max_length=30)
    engine: str = "Unity C#"


class Objective(BaseModel):
    id: str = Field(max_length=20)
    text: str = Field(max_length=300)
    type: Literal["kill", "fetch", "talk", "explore", "puzzle"]


class Branch(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    if_: str = Field(alias="if", max_length=200)
    then: str = Field(max_length=200)


class Quest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    hook: str = Field(max_length=400)
    difficulty: int = Field(ge=1, le=5)
    objectives: list[Objective] = Field(min_length=1, max_length=12)
    branches: list[Branch] = Field(max_length=8)
    rewards: list[str] = Field(max_length=6)


class QuestReq(BaseModel):
    theme: str = Field(min_length=2, max_length=300)
    level: int = Field(5, ge=1, le=60)
    tone: str = Field("mysterious", max_length=40)
    fresh: bool = False  # True skips the response cache

    @field_validator("theme", "tone")
    @classmethod
    def _safe(cls, v: str) -> str:
        v = sanitize(v)
        check_input(v)
        return neutralize(v)


# ---------- API response / request models (Layer 4) ----------
class FieldError(BaseModel):
    field: str
    message: str


class ErrorDetail(BaseModel):
    code: str = Field(description="Stable machine-readable code, e.g. quest_not_found")
    message: str = Field(description="Human-readable explanation, safe to show to users")
    request_id: str = Field(description="Quote this when reporting a problem (also in X-Request-ID)")
    details: list[FieldError] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthOut(BaseModel):
    ok: bool
    version: str
    release: str | None = None
    uptime_s: float
    mode: Literal["demo", "live"]
    model: str
    engines: list[str]


class QuestSummary(BaseModel):
    id: int
    theme: str
    level: int
    title: str
    version: int
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None


T = TypeVar("T")


class Page(BaseModel, Generic[T]):  # noqa: UP046
    items: list[T]
    total: int = Field(description="Total matches across all pages")
    limit: int
    offset: int
    next_offset: int | None = Field(description="Offset of the next page, or null on the last page")


class QuestOut(BaseModel):
    id: int
    version: int
    quest: Quest
    deleted: bool
    created_at: datetime
    updated_at: datetime


class QuestCreated(BaseModel):
    id: int
    mode: Literal["demo", "live"]
    cached: bool
    quest: Quest


class QuestUpdate(BaseModel):
    quest: Quest
    expected_version: int | None = Field(
        None, ge=1, description="If set and stale, the update fails with 409"
    )


class VersionOut(BaseModel):
    version: int
    created_at: datetime
    quest: Quest


class UpdateResult(BaseModel):
    id: int
    version: int


class DeleteResult(BaseModel):
    deleted: int


class ChatSessionIn(BaseModel):
    engine: str = "Unity C#"


class ChatSessionOut(BaseModel):
    id: int
    engine: str
    created_at: datetime


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)

    @field_validator("content")
    @classmethod
    def _clean(cls, v: str) -> str:
        return sanitize(v)


class MessageOut(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class JobError(BaseModel):
    code: str
    message: str


class JobOut(BaseModel):
    id: str
    kind: str
    status: Literal["queued", "running", "succeeded", "failed"]
    created_at: datetime
    updated_at: datetime
    result: QuestCreated | None = None
    error: JobError | None = None


_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL.match(v):
            raise ValueError("Enter a valid email address.")
        return v


class UserOut(BaseModel):
    id: int
    email: str
    is_admin: bool


class PasswordConfirm(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class HealthDetail(BaseModel):
    ok: bool
    detail: str | None = None
    ms: float


class ReadyOut(BaseModel):
    ready: bool
    checks: dict[str, HealthDetail]


class WindowSummary(BaseModel):
    window_s: float
    count: float
    errors: float
    error_rate: float
    p50_ms: float
    p95_ms: float


class AdminStats(BaseModel):
    generated_at: datetime
    uptime_s: float
    mode: Literal["demo", "live"]
    counts: dict[str, int]
    jobs: dict[str, int]
    llm_usage: dict[str, dict[str, float]]
    http: WindowSummary
    llm: WindowSummary
