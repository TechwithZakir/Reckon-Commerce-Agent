"""Small helpers shared by the list endpoints of the owner screens."""

from __future__ import annotations

PAGE = 20


def page(limit, start) -> tuple[int, int]:
    """Clamp a requested page to sane bounds. Returns ``(limit, start)``."""
    return max(1, min(int(limit or PAGE), 100)), max(int(start or 0), 0)


def like(q: str) -> str:
    """A LIKE pattern that matches ``q`` literally anywhere."""
    return "%" + q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
