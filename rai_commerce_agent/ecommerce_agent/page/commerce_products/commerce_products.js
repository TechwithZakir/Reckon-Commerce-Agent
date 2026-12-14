// Products and stock: what the assistant can sell, with live price and stock. Read only, except the admin's
// CSV import. Wrapped in a closure: Desk evaluates page scripts in the global scope.
(() => {
	frappe.pages["commerce-products"].on_page_load = function (wrapper) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Products and stock"), single_column: true });
		page.add_inner_button(__("Stores and couriers"), () => { window.location.href = "/desk/sales-agent/sales-channels"; });
		wrapper.products = new Products(page);
	};
	frappe.pages["commerce-products"].on_page_show = (wrapper) => wrapper.products && wrapper.products.load();

	const R = () => window.rai_desk;
	const PAGE = 20;
	const STOCK = { in_stock: [__("In stock"), "ok"], out_of_stock: [__("Out of stock"), "bad"], no_stock_record: [__("No stock record"), "bad"] };

	class Products {
		constructor(page) {
			this.page = page;
			this.q = "";
			this.start = 0;
			this.$root = $('<div class="rd"></div>').appendTo(page.main);
			this.$root.on("input", ".rd-q", frappe.utils.debounce((ev) => { this.q = ev.target.value.trim(); this.start = 0; this.fetch(); }, 250));
			this.$root.on("click", "[data-page]", (ev) => { this.start = Math.max(0, this.start + Number($(ev.currentTarget).data("page")) * PAGE); this.fetch(); });
			this.$root.on("click", ".rd-import", () => this.$root.find(".rd-file").trigger("click"));
			this.$root.on("change", ".rd-file", (ev) => this.pick(ev.target));
		}

		async load() {
			try {
				this.o = await R().call("products.overview");
				this.render();
			} catch (err) {
				this.$root.html(`<div class="rd-note">${__("You do not have access to the Commerce Agent.")}</div>`);
			}
		}

		render() {
			const o = this.o, e = R().e, l = o.last_sync;
			this.$root.html(`
				<div class="rd-hero"><div><h2>${__("Products and stock")}</h2>
					<p>${__("Price and stock are read live. Nothing here changes your shop.")}</p>
					<p class="rd-muted">${l ? __("Last sync: {0} {1} ({2}) {3}", [e(l.object), e(l.count), e(l.status), e((l.started_at || "").slice(0, 16))]) : __("Not synced yet")}</p></div>
					<div class="rd-stats"><div class="rd-stat"><b>${e(o.products)}</b><span>${__("Products")}</span></div></div></div>
				<div class="rd-toolbar"><label class="rd-search">${R().icon("search", 16)}<input class="rd-q" placeholder="${__("Search name or code")}" value="${e(this.q)}"></label>
					${o.is_admin ? `<span><button class="btn btn-primary btn-sm rd-import">${__("Import CSV")}</button><input type="file" class="rd-file" accept=".csv,text/csv" hidden></span>` : ""}</div>
				<div class="rd-card rd-list"></div><div class="rd-pager"></div>`);
			this.fetch();
		}

		async fetch() {
			const $list = this.$root.find(".rd-list");
			try {
				const [rows, total] = await Promise.all([
					R().call("products.list_products", { q: this.q, start: this.start, limit: PAGE }),
					R().call("products.count_products", { q: this.q }),
				]);
				$list.html(this.table(rows));
				const last = Math.min(total, this.start + PAGE);
				this.$root.find(".rd-pager").html(total ? `<span class="rd-muted">${this.start + 1}-${last} / ${total}</span>
					<button class="btn btn-default btn-xs" data-page="-1" ${this.start ? "" : "disabled"}>${__("Previous")}</button>
					<button class="btn btn-default btn-xs" data-page="1" ${last < total ? "" : "disabled"}>${__("Next")}</button>` : "");
			} catch (err) {
				$list.html(`<div class="rd-note">${__("Could not load.")}</div>`);
			}
		}

		table(rows) {
			const e = R().e;
			if (!rows.length) return `<div class="rd-empty">${this.q ? __("Nothing matches.") : __("No products yet. Import a CSV file or connect a store.")} <a href="/desk/sales-agent/sales-channels">${__("Open Stores and couriers")}</a></div>`;
			return `<div class="rd-scroll"><table class="rd-table"><thead><tr><th>${__("Product")}</th><th>${__("Price")}</th><th>${__("Stock")}</th></tr></thead><tbody>${rows.map((r) => {
				const [label, tone] = STOCK[r.availability] || STOCK.out_of_stock;
				return `<tr><td><b>${e(r.item_name)}</b><br><span class="rd-muted">${e(r.item_code)}${r.item_group ? " · " + e(r.item_group) : ""}</span></td>
					<td>${r.price == null ? "" : e(r.price) + " " + e(r.currency || "")}</td>
					<td><span class="rd-badge ${tone === "ok" ? "" : "high"}">${e(label)}</span>${r.available_qty == null ? "" : ` <span class="rd-muted">${e(r.available_qty)}</span>`}</td></tr>`;
			}).join("")}</tbody></table></div>`;
		}

		// CSV import: a dry run first, so the owner sees what would happen before anything is saved.
		pick(input) {
			const file = input.files && input.files[0];
			input.value = "";
			if (!file) return;
			const reader = new FileReader();
			reader.onload = async () => {
				const csv = String(reader.result || "");
				try {
					const r = await R().call("products.import_products_csv", { csv_text: csv, dry_run: 1 });
					const e = R().e, bad = r.problems.slice(0, 10).map((p) => `<li>${__("Row {0}", [e(p.row)])}: ${e(p.problem)}</li>`).join("");
					frappe.confirm(`${__("{0} to create, {1} to update, {2} rejected. Import now?", [r.created, r.updated, r.rejected])}${bad ? `<ul>${bad}</ul>` : ""}`, async () => {
						const done = await R().call("products.import_products_csv", { csv_text: csv, dry_run: 0 });
						frappe.show_alert({ message: __("{0} created, {1} updated", [done.created, done.updated]), indicator: "green" });
						this.load();
					});
				} catch (err) { /* frappe shows the message */ }
			};
			reader.readAsText(file);
		}
	}
})();
