"""Generate the API reference from the running app so it cannot drift:
python -m scripts.export_openapi            writes docs/openapi.json and docs/12-api-reference.md
python -m scripts.export_openapi --check    exits 1 if the committed files are out of date"""

import json
import re
import sys
from pathlib import Path
from typing import Any

from fastapi.routing import APIRoute

from app.errors import CODES
from app.main import app

ROOT = Path(__file__).resolve().parent.parent
TAG_ORDER = ["auth", "quests", "chat", "jobs", "admin", "system"]
API_CALL = re.compile(r'ApiError\(\s*(\d{3}),\s*"([a-z_]+)",\s*f?"((?:[^"\\]|\\.)*)"', re.S)
RESP_CALL = re.compile(r'error_response\(\s*request,\s*(\d{3}),\s*"([a-z_]+)",\s*f?"((?:[^"\\]|\\.)*)"', re.S)
LLM_CLASS = re.compile(r'status = (\d{3})\s+code = "([a-z_]+)"\s+message = "((?:[^"\\]|\\.)*)"')


def api_routes() -> list[APIRoute]:
    """All API routes. Newer FastAPI keeps included routers as wrapper objects, so look inside those too."""
    found: list[APIRoute] = []
    for item in app.routes:
        inner = getattr(item, "original_router", None)
        found += [r for r in (inner.routes if inner else [item]) if isinstance(r, APIRoute) and r.tags]
    return found


def _dep_names(dependant: Any) -> set[str]:
    names = {getattr(dependant.call, "__name__", "")}
    for d in dependant.dependencies:
        names |= _dep_names(d)
    return names


def access(route: APIRoute) -> str:
    if route.path == "/metrics":  # checks its credentials by hand, not through a dependency
        return "metrics token or admin"
    names = _dep_names(route.dependant)
    if "admin_user" in names:
        return "admin"
    if "llm_user" in names:
        return "signed in + AI quota"
    return "signed in" if "current_user" in names else "public"


def error_codes() -> list[tuple[str, int, str]]:
    found: dict[str, tuple[int, str]] = {}
    for p in sorted((ROOT / "app").rglob("*.py")):
        text = p.read_text()
        pairs = [
            (m.group(2), int(m.group(1)), m.group(3))
            for rx in (API_CALL, RESP_CALL)
            for m in rx.finditer(text)
        ]
        pairs += [(m.group(2), int(m.group(1)), m.group(3)) for m in LLM_CLASS.finditer(text)]
        for code, status, msg in pairs:
            found.setdefault(code, (status, re.sub(r"\{[^}]*\}", "…", msg).replace('\\"', '"')))
    for status, code in CODES.items():  # generic framework errors, e.g. an unknown URL
        found.setdefault(
            code, (status, "Generic message from the framework (for example an unknown URL or wrong method)")
        )
    return sorted(((c, s, m) for c, (s, m) in found.items()), key=lambda x: (x[1], x[0]))


def render_markdown() -> str:
    by_tag: dict[str, list[APIRoute]] = {}
    for r in api_routes():  # the home page route has no tag and is not an API endpoint
        by_tag.setdefault(str(r.tags[0]), []).append(r)
    out = [
        "# API reference",
        "",
        "Generated from the running app by `python -m scripts.export_openapi`: do not edit by hand (a test fails if it is stale).",
        "Interactive docs are served at `/docs` and the machine-readable schema is `docs/openapi.json`.",
        "Conventions (errors, pagination, idempotency, streaming, rate limits) are in `06-api.md`.",
        "",
    ]
    for tag in [t for t in TAG_ORDER if t in by_tag] + [t for t in by_tag if t not in TAG_ORDER]:
        out += [f"## {tag}", "", "| Method | Path | Access | What it does |", "|---|---|---|---|"]
        for r in sorted(by_tag[tag], key=lambda x: (x.path, sorted(x.methods or [])[0])):
            summary = (r.summary or ("Prometheus metrics" if r.path == "/metrics" else r.name)).replace(
                "|", "/"
            )
            note = "" if r.include_in_schema else " (not in the OpenAPI schema)"
            out.append(f"| {sorted(r.methods or [])[0]} | `{r.path}` | {access(r)} | {summary}{note} |")
        out.append("")
    out += [
        "## Streaming events",
        "",
        "Streaming endpoints (`POST /api/v1/chat`, chat session messages, quest code) send Server-Sent Events:",
        "",
        "| Event | Data |",
        "|---|---|",
        "| `token` | a text chunk of the answer |",
        "| `usage` | tokens used (and cost if prices are configured) |",
        "| `error` | a safe message; the stream then ends |",
        "| `done` | always the last event |",
        "",
        "## Error codes",
        "",
        'Every error body is `{"error": {"code", "message", "request_id", "details?"}}`. Branch on `code`, not on the message.',
        "",
        "| Code | HTTP | Typical message |",
        "|---|---|---|",
    ]
    out += [f"| `{c}` | {s} | {m} |" for c, s, m in error_codes()]
    return "\n".join(out) + "\n"


def render_openapi() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    targets = {
        ROOT / "docs" / "12-api-reference.md": render_markdown(),
        ROOT / "docs" / "openapi.json": render_openapi(),
    }
    if "--check" in (argv if argv is not None else sys.argv[1:]):
        stale = [p.name for p, text in targets.items() if not p.exists() or p.read_text() != text]
        for name in stale:
            print(f"out of date: docs/{name} (run python -m scripts.export_openapi)")
        return 1 if stale else 0
    for p, text in targets.items():
        p.write_text(text)
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
