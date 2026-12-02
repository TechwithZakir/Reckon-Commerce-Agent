"""Fakes for tests. The fake Graph client stands in for Meta; nothing here touches the network."""

from __future__ import annotations


class FakeGraphClient:
    """Records what would have been sent and returns a fake provider message id."""

    def __init__(self, fail_with: Exception | None = None):
        self.sent: list[dict] = []
        self.fail_with = fail_with

    def send(self, **kwargs) -> str:
        if self.fail_with:
            raise self.fail_with
        self.sent.append(kwargs)
        return f"wamid.FAKE{len(self.sent)}"
