"""Pilot gate report for one shop and a date range (vendor only).

Answers the Phase 1 gate questions from the data the product already keeps: how many drafts the owner
approved without editing, why the agent handed over, what the AI cost per conversation, and which drafts
contain a number so a person can check each against the tool facts used. ``compute`` is pure so it is
tested without a site; ``collect`` reads one company's rows (always filtered by company).

Run (vendor, on the server):
    bench --site <site> execute rai_commerce_agent.agents.review_report.cli --kwargs \
        '{"company": "<Company>", "start": "2026-12-07", "end": "2026-12-10"}'
It prints the summary and writes ``rai_review_<company>_<start>_<end>.md`` and ``.csv`` to the site's private files.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter

import frappe

from rai_commerce_agent.constants import AGENT_ACTION, AGENT_RUN, MESSAGE

HANDOVER_KIND = "request_handover"
FACTS_SHOWN = 600  # characters of tool facts per draft in the spot-check list


def _has_figure(text: str) -> bool:
    return any(ch.isdigit() for ch in text or "")  # also Bangla digits


def compute(drafts: list[dict], handovers: list[str], runs: list[dict]) -> dict:
    """Numbers for the gate. ``drafts`` are AI draft rows (status draft, approved or rejected)."""
    count = Counter()
    for d in drafts:
        if d["status"] == "approved":
            count["approved_edited" if d.get("draft_edited") else "approved_unedited"] += 1
        else:
            count[d["status"]] += 1
    decided = count["approved_unedited"] + count["approved_edited"] + count["rejected"]
    approved = count["approved_unedited"] + count["approved_edited"]
    conversations = {r["conversation"] for r in runs if r.get("conversation")}
    cost = sum(int(r.get("cost_micro") or 0) for r in runs)
    return {
        "drafts_shown": len(drafts),
        "drafts_waiting": count["draft"],
        "approved_unedited": count["approved_unedited"],
        "approved_edited": count["approved_edited"],
        "rejected": count["rejected"],
        "decided": decided,
        # The gate asks for "approved without edit": the share of reviewed drafts accepted exactly as written.
        "approval_rate_without_edit": round(count["approved_unedited"] / decided, 3) if decided else None,
        "approval_rate_any": round(approved / decided, 3) if decided else None,
        "handovers_by_reason": dict(sorted(Counter(handovers).items())),
        "content_check_blocks": Counter(handovers)["content_check_failed"],
        "model_calls": len(runs),
        "model_errors": sum(1 for r in runs if r.get("outcome") == "error"),
        "blocked_budget": sum(1 for r in runs if r.get("outcome") == "blocked_budget"),
        "conversations_with_ai": len(conversations),
        "cost_micro_total": cost,
        "cost_micro_per_conversation": round(cost / len(conversations)) if conversations else None,
    }


def spot_check(drafts: list[dict], traces: dict[str, str | None]) -> list[dict]:
    """Drafts that contain a figure, with the tool facts stored for the run that produced them."""
    rows = []
    for d in drafts:
        if not _has_figure(d.get("text")):
            continue
        facts = traces.get(d.get("agent_run") or "") or ""
        rows.append(
            {
                "draft": d["name"],
                "conversation": d["conversation"],
                "status": d["status"],
                "edited": int(bool(d.get("draft_edited"))),
                "draft_text": d["text"],
                "tool_facts": re.sub(r"\s+", " ", facts)[:FACTS_SHOWN] or "(none stored: no tool was called)",
                "checked_by": "",  # the reviewer fills in: ok / wrong
            }
        )
    return rows


def collect(company: str, start: str, end: str) -> dict:
    """Read one company's rows for ``start`` to ``end`` (inclusive dates) and compute the report."""
    if not company:
        frappe.throw("company is required")
    first = frappe.utils.get_datetime(start)
    last = frappe.utils.add_days(frappe.utils.get_datetime(end), 1)  # exclusive upper bound
    window = {"creation": ("between", (first, last))}

    drafts = frappe.get_all(
        MESSAGE,
        filters={
            "company": company,
            "direction": "outbound",
            "sent_by": "ai",
            "status": ("in", ("draft", "approved", "rejected")),
            **window,
        },
        fields=["name", "conversation", "status", "draft_edited", "text", "agent_run"],
        order_by="creation asc",
        limit_page_length=0,
    )
    actions = frappe.get_all(
        AGENT_ACTION,
        filters={"company": company, "kind": HANDOVER_KIND, "status": "executed", **window},
        fields=["payload"],
        limit_page_length=0,
    )
    reasons = []
    for a in actions:
        try:
            reasons.append(json.loads(a.payload or "{}").get("reason") or "unknown")
        except ValueError:
            reasons.append("unknown")
    runs = frappe.get_all(
        AGENT_RUN,
        filters={"company": company, **window},
        fields=["conversation", "cost_micro", "outcome"],
        limit_page_length=0,
    )
    run_names = [d["agent_run"] for d in drafts if d.get("agent_run")]
    traces = {}
    if run_names:
        traces = {
            r.name: r.trace
            for r in frappe.get_all(
                AGENT_RUN,
                filters={"company": company, "name": ("in", run_names)},
                fields=["name", "trace"],
                limit_page_length=0,
            )
        }
    return {
        "company": company,
        "start": str(start),
        "end": str(end),
        "summary": compute(drafts, reasons, runs),
        "spot_check": spot_check(drafts, traces),
    }


def to_markdown(report: dict) -> str:
    s = report["summary"]
    pct = lambda v: "n/a" if v is None else f"{v * 100:.1f}%"  # noqa: E731
    lines = [
        f"# Pilot review: {report['company']}, {report['start']} to {report['end']}",
        "",
        f"- Drafts shown: {s['drafts_shown']} (still waiting: {s['drafts_waiting']})",
        f"- Approved without edit: {s['approved_unedited']}; approved with edit: {s['approved_edited']}; rejected: {s['rejected']}",
        f"- **Approval rate without edit: {pct(s['approval_rate_without_edit'])}** of {s['decided']} reviewed (any approval: {pct(s['approval_rate_any'])}). Gate target: above 80%, or the gap understood.",
        f"- Handovers: {sum(s['handovers_by_reason'].values())} "
        + (
            "(" + ", ".join(f"{k} {v}" for k, v in s["handovers_by_reason"].items()) + ")"
            if s["handovers_by_reason"]
            else ""
        ),
        f"- Content check blocked a reply (handover): {s['content_check_blocks']}. Rewrites that passed on the second try are not recorded.",
        f"- Model calls: {s['model_calls']}; errors: {s['model_errors']}; blocked by budget: {s['blocked_budget']}",
        f"- Cost: {s['cost_micro_total']} micro-units total; per conversation: {s['cost_micro_per_conversation'] if s['cost_micro_per_conversation'] is not None else 'n/a'} (1,000,000 micro-units = 1 currency unit)",
        f"- Drafts with a figure to check by hand: {len(report['spot_check'])} (see the CSV; mark each ok or wrong; the gate needs zero invented price or stock)",
        "",
    ]
    return "\n".join(lines)


def to_csv(rows: list[dict]) -> str:
    out = io.StringIO()
    fields = ["draft", "conversation", "status", "edited", "draft_text", "tool_facts", "checked_by"]
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def _write(report: dict) -> tuple[str, str]:
    stem = re.sub(
        r"[^A-Za-z0-9_-]+", "_", f"rai_review_{report['company']}_{report['start']}_{report['end']}"
    )
    base = frappe.get_site_path("private", "files", stem)
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(to_markdown(report))
    with open(base + ".csv", "w", encoding="utf-8-sig", newline="") as f:  # BOM so Excel reads Bangla
        f.write(to_csv(report["spot_check"]))
    return base + ".md", base + ".csv"


def _vendor_only() -> None:
    from reckon_saas_platform.tenant_security import user_can_bypass_tenant

    if frappe.session.user == "Guest" or not user_can_bypass_tenant():
        frappe.throw("Only the platform vendor can run the pilot review.", frappe.PermissionError)


@frappe.whitelist()
def review_report(company: str, start: str, end: str) -> dict:
    """Vendor only. Returns the report; a shop owner or tenant user is refused."""
    _vendor_only()
    return collect(company, start, end)


def cli(company: str, start: str, end: str) -> dict:
    """``bench execute`` entry point: runs as the command line's Administrator, writes the files, prints the summary."""
    report = collect(company, start, end)
    md, csv_path = _write(report)
    print(to_markdown(report))  # noqa: T201
    print(f"Files: {md}\n       {csv_path}")  # noqa: T201
    return report["summary"]
