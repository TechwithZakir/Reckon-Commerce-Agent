// Subscription and team: the plan at a glance, with links to the Reckon account pages where plans, invoices,
// card payment and people are managed (the same pages ReckonBooks uses). Nothing is changed from here.
// Wrapped in a closure: Desk evaluates page scripts in the global scope.
(() => {
	frappe.pages["commerce-ai-subscription"].on_page_load = function (wrapper) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Subscription and team"), single_column: true });
		wrapper.view = new View(page);
	};
	frappe.pages["commerce-ai-subscription"].on_page_show = (wrapper) => wrapper.view && wrapper.view.load();

	const R = () => window.rai_desk;

	class View {
		constructor(page) {
			this.$root = $('<div class="rd"></div>').appendTo(page.main);
			R().bindPicker(this.$root, () => this.load());
		}

		async load() {
			try {
				const [companies, d] = await Promise.all([
					frappe.xcall("rai_commerce_agent.platform_api.app.vendor_companies"),
					R().call("subscription.subscription_info"),
				]);
				this.companies = companies;
				this.render(d);
			} catch (err) {
				this.$root.html(`<div class="rd-note">${__("You do not have access to the Commerce Agent.")}</div>`);
			}
		}

		render(d) {
			const e = R().e, s = d.subscription;
			const row = (label, value) => value ? `<dt>${e(label)}</dt><dd>${e(value)}</dd>` : "";
			const price = s && s.price ? `${s.currency || ""} ${s.price}`.trim() : "";
			const plan = s
				? `<dl class="rd-dl">${row(__("Plan"), s.plan)}${row(__("Status"), s.status)}${row(__("Price"), price)}${row(__("Paid until"), s.end_date ? frappe.datetime.str_to_user(s.end_date) : "")}</dl>`
				: `<p class="rd-muted">${__("The plan could not be read here. Open your Reckon account to see it.")}</p>`;
			const tile = (href, icon, title, text) => `<a class="rd-tile" href="${e(href)}" target="_blank" rel="noopener">
				<span class="rd-logo" style="--c:var(--rd-accent)">${R().icon(icon)}</span>
				<span class="rd-tile-body"><b>${e(title)}</b><span>${e(text)}</span></span></a>`;
			this.$root.html(`
				<div class="rd-hero"><div><h2>${__("Subscription and team")}</h2>
					<p>${__("Your plan, payments and people are managed on your Reckon account.")} ${R().picker(this.companies)}</p></div></div>
				<div class="rd-card"><h3>${__("Your plan")}</h3>${plan}</div>
				<div class="rd-tiles">
					${tile(d.subscription_url, "file", __("Subscription and payment"), __("Plans, invoices and paying by card"))}
					${d.can_manage_team ? tile(d.team_url, "users", __("Team"), __("Add or remove people and choose their roles")) : ""}
				</div>`);
		}
	}
})();
