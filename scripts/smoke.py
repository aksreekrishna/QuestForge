"""Smoke test a running deployment.
    python -m scripts.smoke URL [--expect-release SHA] [--full] [--wait SECONDS]
Standard library only. Read-only by default, so it is safe against production. --full also signs up a
throwaway account, creates a quest (uses the AI provider, costs a little), then deletes the account."""

import argparse
import http.cookiejar
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from typing import Any

Result = tuple[str, bool, str]


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(
        self, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], str]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        try:
            with self.opener.open(req, timeout=60) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode()


def wait_for(c: Client, expect_release: str | None, seconds: float) -> Result:
    """Poll /api/health until it answers (and reports the expected release, if given)."""
    deadline, last = time.time() + seconds, "no answer"
    while True:
        try:
            status, _, body = c.call("GET", "/api/health")
            info = json.loads(body) if status == 200 else {}
            last = f"status {status}, release {info.get('release')}"
            if status == 200 and (not expect_release or info.get("release") == expect_release):
                return (
                    "health",
                    True,
                    f"version {info.get('version')}, release {info.get('release')}, {info.get('mode')} mode",
                )
        except (OSError, ValueError) as e:
            last = type(e).__name__
        if time.time() >= deadline:
            return (
                "health",
                False,
                f"not healthy before the deadline ({last}); expected release {expect_release or 'any'}",
            )
        time.sleep(2)


def run(base: str, expect_release: str | None = None, full: bool = False, wait: float = 120) -> list[Result]:
    c = Client(base)
    results = [wait_for(c, expect_release, wait)]
    if not results[0][1]:
        return results

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, ok, detail))

    s, _, b = c.call("GET", "/api/ready")
    ready = json.loads(b) if s in (200, 503) else {}
    check(
        "ready",
        s == 200 and ready.get("ready") is True,
        ", ".join(f"{k}={'ok' if v['ok'] else v['detail']}" for k, v in ready.get("checks", {}).items())
        or f"status {s}",
    )
    s, h, b = c.call("GET", "/")
    check("home page", s == 200 and "QuestForge" in b, f"status {s}")
    need = {"content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy"}
    check(
        "security headers",
        need <= set(h),
        "missing: " + ", ".join(sorted(need - set(h))) if need - set(h) else "present",
    )
    if base.startswith("https"):
        check(
            "HSTS",
            "strict-transport-security" in h,
            "header present" if "strict-transport-security" in h else "missing on https",
        )
    s, _, b = c.call("GET", "/api/v1/quests")
    err = json.loads(b).get("error", {}) if s == 401 else {}
    check("private data needs login", s == 401 and err.get("code") == "not_authenticated", f"status {s}")
    s, _, _ = c.call("GET", "/metrics")
    check("metrics not public", s in (401, 403), f"status {s}")
    if full:
        email, pw = f"smoke+{secrets.token_hex(5)}@example.com", secrets.token_urlsafe(18)
        s, _, _ = c.call("POST", "/api/v1/auth/register", {"email": email, "password": pw})
        check("sign up", s == 201, f"status {s}")
        if s == 201:
            s, _, b = c.call("POST", "/api/v1/quests", {"theme": "smoke test lighthouse", "level": 5})
            check("create quest", s == 201 and bool(json.loads(b).get("id")), f"status {s}")
            s, _, b = c.call("GET", "/api/v1/quests")
            check("list quests", s == 200 and json.loads(b).get("total") == 1, f"status {s}")
            s, _, _ = c.call("DELETE", "/api/v1/auth/me", {"password": pw})
            check("delete account", s == 200, f"status {s}")
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--expect-release")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--wait", type=float, default=120)
    a = ap.parse_args(argv)
    results = run(a.url, a.expect_release, a.full, a.wait)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
