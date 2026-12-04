"""Request dependencies: who is signed in, admin check, and the daily LLM quota."""

from typing import Annotated, Any

from fastapi import Depends, Request

from . import observability as obs
from . import repository as repo
from .config import get_settings
from .errors import ApiError
from .ratelimit import get_limiter
from .services import auth

COOKIE = "qf_session"


def current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(COOKIE)
    user = repo.get_session_user(auth.token_hash(token)) if token else None
    if user is None:
        raise ApiError(401, "not_authenticated", "Please sign in to continue.")
    user["is_admin"] = user["email"] in get_settings().admin_emails
    obs.context()["user_id"] = user["id"]  # shows up in every log line of this request
    return user


User = Annotated[dict[str, Any], Depends(current_user)]


def llm_user(user: User) -> dict[str, Any]:
    """Signed-in user who still has LLM calls left today (cost protection)."""
    ok, wait = get_limiter().hit("llm", str(user["id"]), get_settings().daily_llm_calls, 86400)
    if not ok:
        obs.RATE_LIMITED.labels("llm_daily").inc()
        raise ApiError(
            429,
            "daily_quota_exceeded",
            "You have reached today's AI usage limit. Try again tomorrow.",
            headers={"Retry-After": str(wait)},
        )
    return user


LlmUser = Annotated[dict[str, Any], Depends(llm_user)]


def admin_user(user: User) -> dict[str, Any]:
    if not user["is_admin"]:
        raise ApiError(403, "forbidden", "This action is for administrators only.")
    return user


AdminUser = Annotated[dict[str, Any], Depends(admin_user)]
