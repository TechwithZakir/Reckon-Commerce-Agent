"""Content check on a draft reply (SDD section 8). Pure: no database, no model.

Blocks any price or stock claim that does not match this turn's tool results, and availability words
that contradict them. It is deliberately strict: a figure the tools did not return is not allowed,
whoever wrote it. It cannot judge tone or meaning; that is what the review set and owner approval are for.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_BANGLA_DIGITS = {ord(c): str(i) for i, c in enumerate("০১২৩৪৫৬৭৮৯")}
_NUM = r"\d[\d,]*(?:\.\d+)?"
_CURRENCY = r"(?:৳|tk\.?|bdt|taka|টাকা|usd|\$|inr|rs\.?)"
_STOCK_WORD = r"(?:pcs?|pieces?|units?|items?|left|in stock|available|টি|টা|পিস|পিছ|স্টকে)"
MONEY_RE = re.compile(rf"(?:{_CURRENCY}\s*({_NUM}))|(?:({_NUM})\s*{_CURRENCY})", re.I)
STOCK_RE = re.compile(rf"({_NUM})\s*{_STOCK_WORD}", re.I)

POSITIVE = ("in stock", "available", "স্টকে আছে", "পাওয়া যাচ্ছে", "পাওয়া যাবে")
NEGATIVE = ("out of stock", "sold out", "not available", "unavailable", "স্টকে নেই", "স্টক শেষ", "স্টক নেই")


@dataclass
class CheckResult:
    ok: bool
    problems: list[str] = field(default_factory=list)


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").translate(_BANGLA_DIGITS).casefold()


def _to_float(raw: str) -> float:
    return float(raw.replace(",", ""))


def figures(pattern: re.Pattern, text: str) -> list[float]:
    found = []
    for m in pattern.finditer(_norm(text)):
        raw = next(g for g in m.groups() if g)
        found.append(_to_float(raw))
    return found


def fact_numbers(obj) -> set[float]:
    """Every number in the tool results (prices, quantities, totals)."""
    out: set[float] = set()
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(round(float(obj), 2))
    elif isinstance(obj, dict):
        for v in obj.values():
            out |= fact_numbers(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out |= fact_numbers(v)
    return out


def _availabilities(obj) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, dict):
        if isinstance(obj.get("availability"), str):
            found.add(obj["availability"])
        for v in obj.values():
            found |= _availabilities(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            found |= _availabilities(v)
    return found


def check(draft: str, facts: list[dict]) -> CheckResult:
    """``facts`` is the list of ``{"tool": name, "result": ...}`` collected during the turn."""
    problems: list[str] = []
    results = [f["result"] for f in facts]
    allowed = fact_numbers(results)
    states = _availabilities(results)
    text = _norm(draft)

    for amount in figures(MONEY_RE, draft):
        if round(amount, 2) not in allowed:
            problems.append(f"The amount {amount:g} is not in the tool results.")
    for qty in figures(STOCK_RE, draft):
        if round(qty, 2) not in allowed:
            problems.append(f"The quantity {qty:g} is not in the tool results.")

    if any(p in text for p in POSITIVE) and not any(
        p in text for p in NEGATIVE if p in ("not available", "unavailable")
    ):
        if "in_stock" not in states:
            problems.append("The reply says an item is available but no tool result says so.")
    if any(p in text for p in NEGATIVE) and not states & {"out_of_stock", "no_stock_record"}:
        problems.append("The reply says an item is unavailable but no tool result says so.")
    return CheckResult(not problems, problems)
