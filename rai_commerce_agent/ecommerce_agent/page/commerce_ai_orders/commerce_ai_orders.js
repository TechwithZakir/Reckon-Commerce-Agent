// Orders and parcels the assistant answers from. Read only: nothing here changes a shop's orders or parcels.
// Wrapped in a closure: Desk evaluates page scripts in the global scope.
(() => {
	frappe.pages["commerce-ai-orders"].on_page_load = function (wrapper) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Orders"), single_column: true });
		page.add_inner_button(__("Integrations"), () => frappe.set_route("commerce-ai-integrations"));
		wrapper.orders = new Orders(page);
	};
	frappe.pages["commerce-ai-orders"].on_page_show = (wrapper) => wrapper.orders && wrapper.orders.load();

	const R = () => window.rai_desk;
	const PAGE = 20;
	const STATUS = { booked: __("Booked"), picked_up: __("Picked up"), in_transit: __("In transit"), out_for_delivery: __("Out for delivery"), delivered: __("Delivered"), failed_attempt: __("Delivery failed"), returned: __("Returned"), cancelled: __("Cancelled") };
	const parcelText = (p) => STATUS[p.status] || p.raw_status || p.last_event_text || __("Not checked yet");

	class Orders {
		constructor(page) {
			this.page = page;
			this.tab = "orders";
			this.q = "";
			this.status = "";
			this.start = 0;
			this.$root = $('<div class="rd"></div>').appendTo(page.main);
			this.$drawer = $('<div class="rd-drawer"><div class="rd-scrim"></div><div class="rd-panel"></div></div>').appendTo(document.body);
			R().bindPicker(this.$root, () => this.load());
			this.$root.on("click", "[data-tab]", (ev) => { this.tab = $(ev.currentTarget).data("tab"); this.start = 0; this.render(); });
			this.$root.on("input", ".rd-q", frappe.utils.debounce((ev) => { this.q = ev.target.value.trim(); this.start = 0; this.fetch(); }, 250));
			this.$root.on("change", ".rd-status", (ev) => { this.status = ev.target.value; this.start = 0; this.fetch(); });
			this.$root.on("click", "[data-page]", (ev) => { this.start = Math.max(0, this.start + Number($(ev.currentTarget).data("page")) * PAGE); this.fetch(); });
			this.$root.on("click", "[data-order]", (ev) => this.open($(ev.currentTarget).data("order")));
			this.$drawer.on("click", ".rd-scrim, .rd-close", () => this.$drawer.removeClass("open"));
			this.$drawer.on("click", ".rd-refresh", (ev) => this.refreshParcel($(ev.currentTarget).data("parcel")));
		}

		async load() {
			this.$root.css("opacity", 0.6);
			try {
				const [companies, o] = await Promise.all([
					frappe.xcall("rai_commerce_agent.platform_api.app.vendor_companies").catch(() => []),
					R().call("orders.overview"),
				]);
				this.companies = companies;
				this.o = o;
				this.render();
			} catch (err) {
				this.$root.html(`<div class="rd-note">${__("You do not have access to the Commerce Agent.")}</div>`);
			} finally {
				this.$root.css("opacity", 1);
			}
		}

		render() {
			const o = this.o, e = R().e, kpi = (label, value) => `<div class="rd-kpi"><span>${e(label)}</span><b>${e(value)}</b></div>`;
			const sync = o.stores.length ? o.stores.map((s) => `${e(s.platform)}: ${s.sync_state === "error" ? e(s.last_error || __("failed")) : e((s.last_sync_at || __("not synced yet")).slice(0, 16))}`).join(" · ") : "";
			this.$root.html(`
				<div class="rd-hero"><div><h2>${__("Orders and parcels")}</h2>
					<p>${__("Read from your stores and couriers. Nothing here changes an order.")} ${R().picker(this.companies)}</p>
					${sync ? `<p class="rd-muted">${sync}</p>` : ""}</div>
					<div class="rd-seg" role="group">${[["orders", __("Orders")], ["parcels", __("Parcels")]].map(([k, l]) => `<button data-tab="${k}" class="${k === this.tab ? "on" : ""}">${l}</button>`).join("")}</div></div>
				<div class="rd-kpis">${kpi(__("Orders read"), o.orders)}${kpi(__("Parcels followed"), o.parcels)}${kpi(__("Parcels on the way"), o.parcels_open)}${kpi(__("Delivered"), o.parcels_delivered)}</div>
				${this.tab === "orders" ? `<div class="rd-toolbar"><input class="form-control input-sm rd-q" placeholder="${__("Search number, name or tracking")}" value="${e(this.q)}" style="max-width:280px">
					<select class="form-control input-sm rd-status" style="width:auto"><option value="">${__("Any status")}</option>${o.statuses.map((s) => `<option ${s === this.status ? "selected" : ""}>${e(s)}</option>`).join("")}</select></div>` : ""}
				<div class="rd-card rd-list"></div><div class="rd-pager"></div>`);
			this.fetch();
		}

		async fetch() {
			const $list = this.$root.find(".rd-list");
			try {
				if (this.tab === "orders") {
					const [rows, total] = await Promise.all([
						R().call("orders.list_orders", { q: this.q, status: this.status, start: this.start, limit: PAGE }),
						R().call("orders.count_orders", { q: this.q, status: this.status }),
					]);
					$list.html(this.orderTable(rows));
					this.pager(total);
				} else {
					const rows = await R().call("orders.list_parcels", { start: this.start, limit: PAGE });
					$list.html(this.parcelTable(rows));
					this.pager(rows.length === PAGE ? this.start + PAGE + 1 : this.start + rows.length);
				}
			} catch (err) {
				$list.html(`<div class="rd-note">${__("Could not load.")}</div>`);
			}
		}

		pager(total) {
			const last = Math.min(total, this.start + PAGE);
			this.$root.find(".rd-pager").html(total ? `<span class="rd-muted">${this.start + 1}-${last} / ${total}</span>
				<button class="btn btn-default btn-xs" data-page="-1" ${this.start ? "" : "disabled"}>${__("Previous")}</button>
				<button class="btn btn-default btn-xs" data-page="1" ${last < total ? "" : "disabled"}>${__("Next")}</button>` : "");
		}

		orderTable(rows) {
			const e = R().e;
			if (!rows.length) return `<div class="rd-empty">${this.o.stores.length ? __("No orders yet. Press Sync now on the store in Integrations.") : __("No store is connected yet.")} <a href="/desk/commerce-ai-integrations">${__("Open Integrations")}</a></div>`;
			return `<div class="rd-scroll"><table class="rd-table"><thead><tr><th>${__("Order")}</th><th>${__("Status")}</th><th>${__("Total")}</th><th>${__("Customer")}</th><th>${__("Parcel")}</th><th>${__("Store")}</th></tr></thead><tbody>${rows.map((r) =>
				`<tr data-order="${e(r.name)}"><td><b>${e(r.number)}</b></td><td>${e(r.status)}</td><td>${r.total == null ? "" : e(r.total) + " " + e(r.currency || "")}</td>
				<td>${e(r.customer_name || "")} <span class="rd-muted">${e(r.phone || "")}</span></td>
				<td>${r.parcels.length ? r.parcels.map((p) => `${e(p.courier)} ${e(parcelText(p))}`).join("<br>") : (r.tracking_number ? `<span class="rd-muted">${e(r.courier_name || "")} ${e(r.tracking_number)}</span>` : "")}</td>
				<td>${e(r.store || "")}</td></tr>`).join("")}</tbody></table></div>`;
		}

		parcelTable(rows) {
			const e = R().e;
			if (!rows.length) return `<div class="rd-empty">${__("No parcels followed yet. Connect a courier in Integrations.")}</div>`;
			return `<div class="rd-scroll"><table class="rd-table"><thead><tr><th>${__("Courier")}</th><th>${__("Reference")}</th><th>${__("Order")}</th><th>${__("Status")}</th><th>${__("Last checked")}</th></tr></thead><tbody>${rows.map((p) =>
				`<tr><td>${e(p.courier)}</td><td>${e(p.reference)}</td><td>${e(p.order_number || "")}</td>
				<td>${e(parcelText(p))}${p.last_error ? ` <span class="rd-muted">${e(p.last_error)}</span>` : ""}</td><td>${e((p.checked_at || "").slice(0, 16))}</td></tr>`).join("")}</tbody></table></div>`;
		}

		async open(name) {
			const e = R().e;
			try {
				const d = await R().call("orders.order_detail", { name });
				const rows = (k, v) => (v == null || v === "" ? "" : `<dt>${e(k)}</dt><dd>${e(v)}</dd>`);
				this.$drawer.find(".rd-panel").html(`<div style="display:flex;gap:12px;align-items:center"><div style="flex:1"><h3>${__("Order {0}", [e(d.number)])}</h3><span class="rd-muted">${e(d.status)}</span></div>
					<button class="btn btn-default btn-xs rd-close" aria-label="${__("Close")}">${R().icon("close", 14)}</button></div>
					<dl>${rows(__("Total"), d.total == null ? "" : `${d.total} ${d.currency || ""}`)}${rows(__("Customer"), d.customer_name)}${rows(__("Phone"), d.phone)}${rows(__("Last read"), d.synced_at)}</dl>
					${d.items_text ? `<h4>${__("Items")}</h4><pre class="rd-muted" style="white-space:pre-wrap">${e(d.items_text)}</pre>` : ""}
					<h4>${__("Parcels")}</h4>${d.parcels.length ? d.parcels.map((p) => `<div class="rd-card"><b>${e(p.courier)} ${e(p.reference)}</b><br>${e(parcelText(p))}
						${p.last_event_text ? `<br><span class="rd-muted">${e(p.last_event_text)} ${e(p.last_event_at || "")}</span>` : ""}
						${p.last_error ? `<br><span class="rd-muted">${e(p.last_error)}</span>` : ""}
						<br><span class="rd-muted">${__("Checked")} ${e((p.checked_at || __("never")).slice(0, 16))}</span>
						${this.o.is_admin ? `<br><button class="btn btn-default btn-xs rd-refresh" data-parcel="${e(p.name)}" data-order="${e(name)}">${__("Refresh now")}</button>` : ""}</div>`).join("") : `<p class="rd-muted">${__("No parcel is followed for this order.")}</p>`}`);
				this.$drawer.addClass("open");
			} catch (err) { /* frappe shows the message */ }
		}

		refreshParcel(parcel) {
			const order = this.$drawer.find(`.rd-refresh[data-parcel="${parcel}"]`).data("order");
			R().call("orders.refresh_parcel", { name: parcel }).then(() => { frappe.show_alert({ message: __("Checked"), indicator: "green" }); this.open(order); this.fetch(); }).catch(() => {});
		}
	}
})();
