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

    class ValidationError(Exception):
        pass

    class DoesNotExistError(ValidationError):
        pass

    class DuplicateEntryError(ValidationError):
        pass

    class UniqueValidationError(ValidationError):
        pass

    fake.PermissionError = PermissionError
    fake.ValidationError = ValidationError
    fake.DoesNotExistError = DoesNotExistError
    fake.DuplicateEntryError = DuplicateEntryError
    fake.UniqueValidationError = UniqueValidationError

    def _whitelist(*args, **kwargs):
        if args and callable(args[0]):
            return args[0]
        return lambda fn: fn

    fake.whitelist = _whitelist
    fake.logger = lambda *a, **k: types.SimpleNamespace(
        info=lambda *x, **y: None, warning=lambda *x, **y: None, error=lambda *x, **y: None
    )
    fake.log_error = lambda *a, **k: None

    def _throw(msg, exc=None):
        raise (exc or ValidationError)(msg)

    fake.throw = _throw
    fake.local = types.SimpleNamespace()
    fake.session = types.SimpleNamespace(user="Guest")
    fake.db = types.SimpleNamespace(exists=lambda doctype, name=None: True)
    fake.enqueue = lambda method, **kw: ("queued", method, kw)
    fake._ = lambda text: text
    sys.modules["frappe"] = fake
