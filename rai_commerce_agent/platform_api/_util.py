"""Small helpers shared by the owner's API: paging and a safe LIKE pattern."""

from __future__ import annotations

PAGE = 20


def _page(limit, start) -> tuple[int, int]:
    return max(1, min(int(limit or PAGE), 100)), max(int(start or 0), 0)


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
