"""Structural checks for generated engine code. These catch broken output, not subtle logic bugs."""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

FENCE = re.compile(r"```(\w*)\n(.*?)```", re.S)
PAIRS = {")": "(", "]": "[", "}": "{"}


def extract_code(markdown: str) -> str:
    return "\n\n".join(m.group(2).rstrip() for m in FENCE.finditer(markdown))


def balanced(code: str) -> bool:
    """Brackets balance, ignoring strings and line comments (a rough scan, not a parser)."""
    code = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', "", code)
    code = re.sub(r"//.*|#.*", "", code)
    stack: list[str] = []
    for ch in code:
        if ch in "([{":
            stack.append(ch)
        elif ch in PAIRS and (not stack or stack.pop() != PAIRS[ch]):
            return False
    return not stack


def js_syntax_ok(code: str) -> bool | None:
    """Real syntax check with `node --check`; None if node is unavailable."""
    node = shutil.which("node")
    if not node:
        return None
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "q.js"
        f.write_text(code)
        return subprocess.run([node, "--check", str(f)], capture_output=True, timeout=20).returncode == 0


def _mentions(code: str, text: str, ident: str | None = None) -> bool:
    low = code.lower()
    if ident and ident.lower() in low:
        return True
    return any(w in low for w in re.findall(r"[a-z]{5,}", text.lower())[:6])


def check_code(engine: str, quest: dict[str, Any], markdown: str) -> dict[str, bool | None]:
    code = extract_code(markdown)
    return {
        "has_code_block": bool(code.strip()),
        "balanced": balanced(code) if code else False,
        "syntax_ok": js_syntax_ok(code) if engine == "JavaScript" and code else None,
        "objectives_covered": bool(code)
        and all(_mentions(code, o["text"], o["id"]) for o in quest["objectives"]),
        "branches_handled": bool(code)
        and all(_mentions(code, b["if"] + " " + b["then"]) for b in quest["branches"]),
    }
