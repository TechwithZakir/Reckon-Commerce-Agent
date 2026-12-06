"""Phone number matching. Pure."""

from __future__ import annotations


def digits_tail(phone: str | None, n: int = 10) -> str:
    """The last ``n`` digits of a phone number, or '' when it has too few digits to compare."""
    d = "".join(c for c in (phone or "") if c.isdigit())
    return d[-n:] if len(d) >= 7 else ""
