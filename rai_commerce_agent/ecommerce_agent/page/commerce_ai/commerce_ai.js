// Home: what needs the owner now, the setup checklist and the way to every screen.
// Wrapped in a closure: Desk evaluates page scripts in the global scope.
(() => {
	frappe.pages["commerce-ai"].on_page_load = function (wrapper) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Home"), single_column: true });
		page.add_inner_button(__("Open Inbox"), () => frappe.set_route("commerce-ai-inbox"));
		page.add_inner_button(__("Open full app"), () => window.open("/ai", "_blank"));
		wrapper.home = new Home(page);
	};
	frappe.pages["commerce-ai"].on_page_show = (wrapper) => wrapper.home && wrapper.home.load();

	const R = () => window.rai_desk;
	const STEPS = {
		whatsapp_connected: [__("WhatsApp number connected"), "commerce-ai-integrations"],
		webhook_subscribed: [__("Messages from customers reach us"), "commerce-ai-integrations"],
		products_loaded: [__("Products loaded"), "commerce-ai-products"],
		price_list: [__("Selling price list chosen"), "commerce-ai-settings"],
		policies: [__("Return, delivery and payment policies written"), "commerce-ai-settings"],
		owner_phone: [__("Your phone number saved"), "commerce-ai-settings"],
		budget: [__("Daily AI budget set"), null],
		queue_worker: [__("Background worker running"), null],
	};

	class Home {
		constructor(page) {
			this.page = page;
			this.$root = $('<div class="rd"></div>').appendTo(page.main);
			R().bindPicker(this.$root, () => this.load());
			this.$root.on("click", "[data-act]", (ev) => this.decide(ev));
		}

		async load() {
			const [companies, center, info, actions] = await Promise.all([
				frappe.xcall("rai_commerce_agent.platform_api.app.vendor_companies").catch(() => []),
				R().call("approvals.command_center").catch((err) => ({ error: err })),
				R().call("integrations.list_integrations").catch(() => null),
				R().call("approvals.list_pending_actions").catch(() => []),
			]);
			this.companies = companies;
			this.center = center;
			this.admin = Boolean(info && info.is_admin);
			this.actions = actions || [];
			this.setup = this.admin ? await R().call("setup.setup_status").catch(() => null) : null;
			this.render();
		}

		render() {
			const R_ = R(), e = R_.e, c = this.center || {};
			const stat = (label, value, route, warn) =>
				`<a class="rd-stat ${warn ? "warn" : ""}" href="/desk/${route}"><b>${e(value ?? 0)}</b><span>${e(label)}</span></a>`;
			const s = this.setup;
			const todo = s ? s.items.filter((i) => !i.done) : [];
			this.$root.html(`
				<div class="rd-hero"><div><h2>${__("Your shop assistant")}</h2>
					<p>${__("What needs you now, and the way to everything else.")} ${R_.picker(this.companies)}</p></div>
					<div class="rd-stats">
						${stat(__("Waiting for approval"), c.pending_actions, "commerce-ai", c.pending_actions > 0)}
						${stat(__("Drafts waiting"), c.drafts_waiting, "commerce-ai-inbox", c.drafts_waiting > 0)}
						${stat(__("AI handling"), c.conversations_ai, "commerce-ai-inbox")}
						${stat(__("With staff"), c.conversations_human, "commerce-ai-inbox")}
					</div></div>
				${c.error ? `<div class="rd-note">${R_.icon("alert", 16)}<span>${__("You do not have access to the Commerce Agent.")}</span></div>` : ""}
				${s && todo.length ? `<div class="rd-card"><h3>${__("Finish setting up ({0} of {1} done)", [s.done, s.total])}</h3>
					<div class="rd-bar"><div style="width:${Math.round((s.done / s.total) * 100)}%"></div></div>
					<ul class="rd-check">${s.items.map((i) => {
						const [label, route] = STEPS[i.key] || [i.key, null];
						const text = route && !i.done ? `<a href="/desk/${route}">${e(label)}</a>` : e(label);
						return `<li class="${i.done ? "done" : ""}"><i></i><span>${text}</span></li>`;
					}).join("")}</ul></div>` : ""}
				<div class="rd-card"><h3>${__("Needs your approval")}</h3>${this.approvals()}</div>
				<div class="rd-quick">
					<a href="/desk/commerce-ai-inbox">${R_.icon("inbox")}${__("Inbox")}</a>
					<a href="/desk/commerce-ai-dashboard">${R_.icon("chart")}${__("Dashboard")}</a>
					<a href="/desk/commerce-ai-products">${R_.icon("package")}${__("Products")}</a>
					<a href="/desk/commerce-ai-orders">${R_.icon("truck")}${__("Orders")}</a>
					<a href="/desk/commerce-ai-integrations">${R_.icon("plug")}${__("Integrations")}</a>
					<a href="/desk/commerce-ai-subscription">${R_.icon("users")}${__("Subscription and team")}</a>
					<a href="/desk/commerce-ai-settings">${R_.icon("settings")}${__("Settings")}</a>
				</div>`);
		}

		approvals() {
			const e = R().e;
			if (!this.actions.length) return `<p class="rd-muted">${__("Nothing needs your approval right now.")}</p>`;
			return this.actions.map((a) => `<div class="rd-act"><div><span class="rd-badge ${a.risk === "high" ? "high" : ""}">${e(a.risk)}</span>
				<b style="margin-left:6px">${e(a.summary)}</b>
				<div class="rd-muted">${e(a.kind)}${a.expires_at ? " · " + __("expires {0}", [frappe.datetime.prettyDate(a.expires_at)]) : ""}</div></div>
				${this.admin ? `<div><button class="btn btn-xs btn-primary" data-act="approve_action" data-name="${e(a.name)}">${__("Approve")}</button>
				<button class="btn btn-xs btn-default" data-act="reject_action" data-name="${e(a.name)}">${__("Reject")}</button></div>`
					: `<span class="rd-muted">${__("An admin has to decide this.")}</span>`}</div>`).join("");
		}

		async decide(ev) {
			const $b = $(ev.currentTarget);
			$b.prop("disabled", true);
			try {
				await R().call("approvals." + $b.data("act"), { name: $b.data("name") });
			} catch (err) {
				// An expired or already decided action: the refreshed list below shows the truth.
			}
			this.load();
		}
	}
})();
