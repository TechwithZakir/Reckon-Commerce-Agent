"""The sender's checks, in order. ``evaluate`` is pure, so no site is needed."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from rai_commerce_agent.channels import sender as s

NOW = datetime(2026, 12, 2, 12, 0, 0)
OPEN = s.SendContext(
    kill_switch=False,
    opted_out=False,
    window_expires_at=NOW + timedelta(hours=1),
    now=NOW,
    kind="text",
    template_approved=False,
    content="hello",
    sent_last_minute=0,
    rate_limit=30,
)


def test_a_clean_send_is_allowed():
    assert s.evaluate(OPEN) is None


def test_kill_switch_refuses():
    assert s.evaluate(replace(OPEN, kill_switch=True)) == s.KILL_SWITCH


def test_opted_out_customer_is_refused():
    assert s.evaluate(replace(OPEN, opted_out=True)) == s.OPTED_OUT


def test_outside_the_window_a_text_is_refused():
    assert s.evaluate(replace(OPEN, window_expires_at=NOW - timedelta(seconds=1))) == s.OUTSIDE_WINDOW


def test_no_window_at_all_is_refused():
    assert s.evaluate(replace(OPEN, window_expires_at=None)) == s.OUTSIDE_WINDOW


def test_outside_the_window_an_unapproved_template_is_refused():
    ctx = replace(OPEN, window_expires_at=None, kind="template", template_approved=False)
    assert s.evaluate(ctx) == s.OUTSIDE_WINDOW


def test_outside_the_window_an_approved_template_may_go():
    ctx = replace(OPEN, window_expires_at=None, kind="template", template_approved=True)
    assert s.evaluate(ctx) is None


def test_empty_and_oversized_content_are_refused():
    assert s.evaluate(replace(OPEN, content="   ")) == s.EMPTY_CONTENT
    assert s.evaluate(replace(OPEN, content="x" * (s.MAX_TEXT_LENGTH + 1))) == s.CONTENT_TOO_LONG


def test_rate_limit_refuses():
    assert s.evaluate(replace(OPEN, sent_last_minute=30)) == s.RATE_LIMITED


def test_checks_run_in_the_documented_order():
    everything_wrong = replace(
        OPEN, kill_switch=True, opted_out=True, window_expires_at=None, content="", sent_last_minute=99
    )
    order = []
    ctx = everything_wrong
    order.append(s.evaluate(ctx))
    ctx = replace(ctx, kill_switch=False)
    order.append(s.evaluate(ctx))
    ctx = replace(ctx, opted_out=False)
    order.append(s.evaluate(ctx))
    ctx = replace(ctx, window_expires_at=NOW + timedelta(hours=1))
    order.append(s.evaluate(ctx))
    ctx = replace(ctx, content="hi")
    order.append(s.evaluate(ctx))
    assert order == [s.KILL_SWITCH, s.OPTED_OUT, s.OUTSIDE_WINDOW, s.EMPTY_CONTENT, s.RATE_LIMITED]


def test_kill_switch_beats_an_approved_template_outside_the_window():
    ctx = replace(OPEN, kill_switch=True, window_expires_at=None, kind="template", template_approved=True)
    assert s.evaluate(ctx) == s.KILL_SWITCH
