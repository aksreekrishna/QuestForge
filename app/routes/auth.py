from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool

from .. import observability as obs
from .. import repository as repo
from ..config import get_settings
from ..deps import COOKIE, User
from ..errors import ApiError
from ..models import Credentials, PasswordConfirm, UserOut
from ..services import auth
from .common import errs

router = APIRouter(prefix="/api/v1/auth", tags=["auth"], responses=errs(422, 429))


def _user_out(uid: int, email: str) -> dict[str, Any]:
    return {"id": uid, "email": email, "is_admin": email in get_settings().admin_emails}


def _sign_in(response: Response, uid: int) -> None:
    s = get_settings()
    token = auth.new_token()  # a fresh token on every login (no session fixation)
    repo.create_auth_session(uid, auth.token_hash(token), datetime.now(UTC) + timedelta(days=s.session_days))
    response.set_cookie(
        COOKIE,
        token,
        max_age=s.session_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post(
    "/register",
    status_code=201,
    response_model=UserOut,
    summary="Create an account and sign in",
    responses=errs(409),
)
async def register(body: Credentials, response: Response) -> dict[str, Any]:
    auth.check_password_policy(body.email, body.password)
    pw_hash = await run_in_threadpool(auth.hash_password, body.password)
    try:
        uid = repo.create_user(body.email, pw_hash)
    except repo.EmailTaken as e:
        raise ApiError(409, "email_taken", "An account with this email already exists.") from e
    _sign_in(response, uid)
    obs.AUTH_EVENTS.labels("register").inc()
    return _user_out(uid, body.email)


@router.post("/login", response_model=UserOut, summary="Sign in", responses=errs(401))
async def login(body: Credentials, response: Response) -> dict[str, Any]:
    user = repo.get_user_by_email(body.email)
    stored = user["password_hash"] if user else auth.dummy_hash()  # same work either way: no timing leak
    ok = await run_in_threadpool(auth.verify_password, body.password, stored)
    if user is None or not ok:
        obs.AUTH_EVENTS.labels("login_fail").inc()
        raise ApiError(401, "invalid_credentials", "Invalid email or password.")
    _sign_in(response, user["id"])
    obs.AUTH_EVENTS.labels("login_ok").inc()
    return _user_out(user["id"], user["email"])


@router.post("/logout", summary="Sign out (safe to call when already signed out)")
async def logout(request: Request, response: Response) -> dict[str, bool]:
    if token := request.cookies.get(COOKIE):
        repo.delete_auth_session(auth.token_hash(token))
    response.delete_cookie(COOKIE, path="/")
    obs.AUTH_EVENTS.labels("logout").inc()
    return {"ok": True}


@router.get("/me", response_model=UserOut, summary="Current user", responses=errs(401))
async def me(user: User) -> dict[str, Any]:
    return _user_out(user["id"], user["email"])


@router.delete("/me", summary="Delete your account and all your data", responses=errs(401))
async def delete_account(body: PasswordConfirm, user: User, response: Response) -> dict[str, bool]:
    stored = (repo.get_user_by_email(user["email"]) or {}).get("password_hash", auth.dummy_hash())
    if not await run_in_threadpool(auth.verify_password, body.password, stored):
        raise ApiError(401, "invalid_credentials", "Password is incorrect.")
    repo.delete_user(user["id"])
    obs.AUTH_EVENTS.labels("account_deleted").inc()
    response.delete_cookie(COOKIE, path="/")
    return {"deleted": True}
