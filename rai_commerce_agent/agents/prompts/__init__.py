"""Persona and rules prompt files, English and Bangla."""

from __future__ import annotations

from pathlib import Path

_DIR = Path(__file__).parent
LANGUAGES = ("en", "bn")


def build_system_prompt(language: str, persona_name: str | None, shop_name: str) -> str:
    lang = language if language in LANGUAGES else "en"
    parts = []
    for kind in ("persona", "rules"):
        text = (_DIR / f"{kind}_{lang}.md").read_text(encoding="utf-8")
        parts.append(text.format(persona_name=persona_name or "Reckon", shop_name=shop_name))
    return "\n\n".join(parts)
