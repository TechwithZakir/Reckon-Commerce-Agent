"""Unit tests need no Frappe site. When ``frappe`` is not installed, a tiny stand-in is used."""

from __future__ import annotations

import sys
import types

try:  # pragma: no cover - depends on the environment
    import frappe  # noqa: F401
except ImportError:
    fake = types.ModuleType("frappe")

    class PermissionError(Exception):  # noqa: A001
        pass

    fake.PermissionError = PermissionError
    fake.local = types.SimpleNamespace()
    fake.session = types.SimpleNamespace(user="Guest")
    fake.db = types.SimpleNamespace(exists=lambda doctype, name=None: True)
    fake.enqueue = lambda method, **kw: ("queued", method, kw)
    fake._ = lambda text: text
    sys.modules["frappe"] = fake
