"""Versioned prompt files: app/prompts/<name>.<version>.md (select with QF_PROMPT_VERSION)."""

from functools import lru_cache
from pathlib import Path

from ..config import get_settings

DIR = Path(__file__).resolve().parent.parent / "prompts"
DEMO_CHAT = (
    "Demo mode (no API key). Example:\n```gdscript\nfunc _on_hit(dmg):\n"
    "    hp = max(hp - dmg, 0)\n    if hp == 0: die()\n```"
)


@lru_cache
def get_prompt(name: str, version: str | None = None) -> str:
    v = version or get_settings().prompt_version
    path = DIR / f"{name}.{v}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Prompt not found: {path.name}")
    return path.read_text().strip()
