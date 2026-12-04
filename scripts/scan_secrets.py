"""Minimal secret scanner: python -m scripts.scan_secrets [paths...]. Exit 1 if anything looks like a secret.
A pre-commit hook (gitleaks) covers git history; this guards the working tree and built bundles."""

import re
import sys
from pathlib import Path

RULES = {
    "anthropic-key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "aws-key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private-key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "assigned-secret": re.compile(
        r"(?i)(api[_-]?key|secret|token|passw(?:or)?d)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]"
    ),
}
SKIP = {"node_modules", ".git", "__pycache__", ".venv", ".mypy_cache", ".ruff_cache", ".pytest_cache"}


def scan(paths: list[Path]) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    for root in paths:
        files = [root] if root.is_file() else [f for f in root.rglob("*") if f.is_file()]
        for f in files:
            if SKIP & set(f.parts) or f.suffix in {".db", ".png", ".zip", ".woff2"}:
                continue
            try:
                lines = f.read_text(errors="ignore").splitlines()
            except OSError:
                continue
            for n, line in enumerate(lines, 1):
                hits += [(str(f), n, name) for name, rx in RULES.items() if rx.search(line)]
    return hits


if __name__ == "__main__":
    found = scan([Path(p) for p in sys.argv[1:]] or [Path(".")])
    for path, n, rule in found:
        print(f"{path}:{n}: {rule}")
    sys.exit(1 if found else 0)
