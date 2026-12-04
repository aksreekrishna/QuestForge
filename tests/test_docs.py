"""The documentation must not lie: links resolve, commands exist, settings are real, generated files are current."""

import json
import re
from pathlib import Path

from scripts import export_openapi

ROOT = Path(__file__).resolve().parent.parent
MD_FILES = [
    ROOT / "README.md",
    ROOT / "SECURITY.md",
    ROOT / "CHANGELOG.md",
    *sorted((ROOT / "docs").glob("*.md")),
]
HUMAN_DOCS = [p for p in MD_FILES if p.name != "12-api-reference.md" and p.exists()]
THIRD_PARTY_MODULES = {"uvicorn", "pytest", "alembic", "venv", "pip"}
EXTRA_SETTINGS = {"QF_TEST_DATABASE_URL"}  # test-only variable


def text(p: Path) -> str:
    return p.read_text()


def test_markdown_links_resolve() -> None:
    for p in MD_FILES:
        if not p.exists():
            continue
        for target in re.findall(r"\]\(([^)\s#]+)(?:#[^)]*)?\)", text(p)):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            assert (p.parent / target).resolve().exists(), f"{p.name} links to missing file: {target}"


def test_every_doc_is_in_the_index() -> None:
    index = text(ROOT / "docs" / "README.md")
    for p in (ROOT / "docs").iterdir():
        if p.name != "README.md" and p.suffix in {".md", ".json"}:
            assert p.name in index, f"docs/{p.name} is not listed in docs/README.md"


def test_documented_make_targets_exist() -> None:
    makefile = text(ROOT / "Makefile")
    for p in HUMAN_DOCS:
        for target in re.findall(r"`make ([a-z][a-z-]*)`", text(p)):
            assert re.search(rf"^{re.escape(target)}:", makefile, re.M), (
                f"{p.name}: `make {target}` is not a Makefile target"
            )


def test_documented_python_modules_exist() -> None:
    for p in HUMAN_DOCS:
        for module in re.findall(r"python -m ([a-z_]+(?:\.[a-z_]+)*)", text(p)):
            if module.split(".")[0] in THIRD_PARTY_MODULES:
                continue
            assert (ROOT / (module.replace(".", "/") + ".py")).exists(), (
                f"{p.name}: python -m {module} does not exist"
            )


def test_documented_settings_are_real() -> None:
    known = {
        ln.split("=")[0]
        for ln in text(ROOT / ".env.example").splitlines()
        if re.match(r"^QF_[A-Z0-9_]+=", ln)
    } | EXTRA_SETTINGS
    for p in HUMAN_DOCS:
        for name in set(re.findall(r"\bQF_[A-Z][A-Z0-9_]*", text(p))):
            assert name in known, f"{p.name} mentions unknown setting {name}"


def test_no_stale_statements() -> None:
    stale = [
        "No authentication yet",
        "come in Layer",
        "comes in Layer",
        "Layer 6 adds",
        "Layer 9 adds",
        "Layer 9 automates",
    ]
    for p in HUMAN_DOCS:
        for phrase in stale:
            assert phrase not in text(p), f"{p.name} still says: {phrase!r}"


def test_checklist_is_complete() -> None:
    assert "- [ ]" not in text(ROOT / "docs" / "00-layer-checklist.md")


def test_generated_api_reference_is_current() -> None:
    assert export_openapi.main(["--check"]) == 0, "run: python -m scripts.export_openapi"
    schema = json.loads(text(ROOT / "docs" / "openapi.json"))
    assert {t["name"] for t in schema["tags"]} >= {"auth", "quests", "chat", "jobs", "admin", "system"}


def test_readme_quick_start_commands_are_consistent() -> None:
    readme = text(ROOT / "README.md")
    for needle in (
        "pip install -r requirements.txt",
        "uvicorn app.main:app",
        "npm ci",
        "docker compose up --build",
        "python -m scripts.seed",
    ):
        assert needle in readme
    assert (ROOT / "frontend" / "package-lock.json").exists() and (ROOT / "scripts" / "seed.py").exists()
    assert "demo@example.com" in text(
        ROOT / "scripts" / "seed.py"
    )  # the demo account the README names is the one the script creates
