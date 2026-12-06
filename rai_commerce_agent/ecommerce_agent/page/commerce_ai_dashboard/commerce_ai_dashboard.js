frappe.pages["commerce-ai-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Dashboard"), single_column: true });
	page.set_primary_action(__("Open Inbox"), () => frappe.set_route("commerce-ai-inbox"), "inbox");
	page.add_inner_button(__("Refresh"), () => load());
	const $body = $('<div class="rai-dash" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;padding:12px"></div>').appendTo(page.main);
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	// A vendor user picks a company inside the app; the same choice is used here.
	const company = () => localStorage.getItem("rai_company") || undefined;

	function tile(label, value, route, hint) {
		return `<a href="${route}" class="card" style="display:block;padding:14px;border:1px solid var(--border-color);border-radius:10px;text-decoration:none;background:#fff;color:#111">
			<div class="text-muted" style="font-size:12px;color:#555">${esc(label)}</div>
			<div style="font-size:26px;font-weight:600">${esc(value)}</div>
			<div class="text-muted" style="font-size:11px;color:#666">${esc(hint || "")}</div></a>`;
	}

	function load() {
		frappe.call({
			method: "rai_commerce_agent.platform_api.approvals.command_center",
			args: { company: company() },
			callback: ({ message: d }) => {
				if (!d) return;
				const rate = d.draft_approval_rate == null ? "-" : Math.round(d.draft_approval_rate * 100) + "%";
				$body.html([
					tile(__("Waiting for approval"), d.pending_actions, "/desk/commerce-ai", __("Needs the owner")),
					tile(__("Drafts waiting"), d.drafts_waiting, "/desk/commerce-ai-inbox", __("Suggested replies to review")),
					tile(__("AI handling"), d.conversations_ai, "/desk/commerce-ai-inbox", __("Conversations")),
					tile(__("With staff"), d.conversations_human, "/desk/commerce-ai-inbox", __("Taken over")),
					tile(__("Handovers today"), d.handovers_today, "/desk/commerce-ai", ""),
					tile(__("Draft approval rate"), rate, "/desk/commerce-ai-inbox", __("Last 7 days")),
					tile(__("AI cost today"), ((d.ai_cost_today_micro || 0) / 1e6).toFixed(2), "/desk/commerce-ai", ""),
				].join(""));
			},
		});
	}
	load();
};
