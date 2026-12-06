from rai_commerce_agent.agents import review_report as rr


def draft(status="approved", edited=0, text="hello", run="R1", name="D"):
    return {
        "name": name,
        "conversation": "C",
        "status": status,
        "draft_edited": edited,
        "text": text,
        "agent_run": run,
    }


def test_rates_split_edited_from_unedited():
    drafts = [draft(), draft(), draft(edited=1), draft("rejected"), draft("draft")]
    s = rr.compute(drafts, [], [])
    assert (s["approved_unedited"], s["approved_edited"], s["rejected"], s["drafts_waiting"]) == (2, 1, 1, 1)
    assert s["decided"] == 4
    assert s["approval_rate_without_edit"] == 0.5 and s["approval_rate_any"] == 0.75


def test_no_reviewed_drafts_means_no_rate_not_zero():
    s = rr.compute([draft("draft")], [], [])
    assert s["approval_rate_without_edit"] is None and s["approval_rate_any"] is None


def test_handovers_by_reason_and_content_check_blocks():
    s = rr.compute([], ["complaint", "content_check_failed", "complaint"], [])
    assert s["handovers_by_reason"] == {"complaint": 2, "content_check_failed": 1}
    assert s["content_check_blocks"] == 1


def test_cost_per_conversation_counts_each_conversation_once():
    runs = [
        {"conversation": "A", "cost_micro": 100, "outcome": "ok"},
        {"conversation": "A", "cost_micro": 50, "outcome": "ok"},
        {"conversation": "B", "cost_micro": 150, "outcome": "error"},
        {"conversation": None, "cost_micro": None, "outcome": "blocked_budget"},
    ]
    s = rr.compute([], [], runs)
    assert (s["cost_micro_total"], s["conversations_with_ai"], s["cost_micro_per_conversation"]) == (
        300,
        2,
        150,
    )
    assert (s["model_calls"], s["model_errors"], s["blocked_budget"]) == (4, 1, 1)


def test_spot_check_lists_only_drafts_with_figures_and_their_facts():
    drafts = [
        draft(text="The shirt is Tk 1200.", run="R1", name="D1"),
        draft(text="Let me check with the shop.", name="D2"),
        draft(text="দাম ১২০০ টাকা", run="R2", name="D3"),
    ]
    rows = rr.spot_check(drafts, {"R1": '[{"tool": "search_products", "result": {"price": 1200}}]'})
    assert [r["draft"] for r in rows] == ["D1", "D3"]
    assert "1200" in rows[0]["tool_facts"]
    assert rows[1]["tool_facts"].startswith("(none stored")


def test_markdown_and_csv_render():
    report = {"company": "Acme", "start": "2026-12-07", "end": "2026-12-10",
              "summary": rr.compute([draft()], ["complaint"], []),
              "spot_check": rr.spot_check([draft(text="Tk 5")], {})}  # fmt: skip
    md = rr.to_markdown(report)
    assert "Approval rate without edit: 100.0%" in md and "complaint 1" in md
    assert rr.to_csv(report["spot_check"]).splitlines()[0].startswith("draft,conversation")
