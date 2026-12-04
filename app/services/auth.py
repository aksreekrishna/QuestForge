"""Password hashing (scrypt, per-user salt), session tokens and the password policy."""

import base64
import hashlib
import hmac
import re
import secrets
from functools import lru_cache

from ..config import get_settings
from ..errors import ApiError

COMMON = {
    "password123",
    "1234567890",
    "qwertyuiop",
    "letmein123",
    "iloveyou12",
    "administrator",
    "welcome123",
}


def hash_password(password: str, n: int | None = None) -> str:
    n = n or get_settings().scrypt_n
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=n, r=8, p=1, maxmem=2**27, dklen=32)
    return f"scrypt${n}$8$1${base64.b64encode(salt).decode()}${base64.b64encode(h).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, expected = stored.split("$")
        h = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=2**27,
            dklen=32,
        )
        return hmac.compare_digest(h, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False


@lru_cache
def dummy_hash() -> str:
    """Verified when an email is unknown so login timing does not reveal which emails exist."""
    return hash_password("not-a-real-password")


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password_policy(email: str, password: str) -> None:
    parts = [x for x in re.split(r"[^a-z0-9]+", email.split("@")[0].lower()) if len(x) >= 4]
    problem = (
        "Use at least 10 characters."
        if len(password) < 10
        else "Choose a password with more than one repeated character."
        if len(set(password)) < 4
        else "That password is too common."
        if password.lower() in COMMON
        else "The password must not contain your email name."
        if any(x in password.lower() for x in parts)
        else None
    )
    if problem:
        raise ApiError(422, "weak_password", problem)
