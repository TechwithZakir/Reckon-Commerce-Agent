// Dashboard: how the assistant is doing over a period. One API call; charts drawn here as plain SVG.
// Wrapped in a closure: Desk evaluates page scripts in the global scope.
(() => {
	frappe.pages["commerce-ai-dashboard"].on_page_load = function (wrapper) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Dashboard"), single_column: true });
		page.add_inner_button(__("Open Inbox"), () => frappe.set_route("commerce-ai-inbox"));
		wrapper.dash = new Dashboard(page);
	};
	frappe.pages["commerce-ai-dashboard"].on_page_show = (wrapper) => wrapper.dash && wrapper.dash.load();

	const R = () => window.rai_desk;
	const num = (v) => Number(v || 0).toLocaleString();
	const SERIES = [["customer", __("Customers"), "--s1"], ["ai", __("AI"), "--s2"], ["human", __("Staff"), "--s3"]];

	class Dashboard {
		constructor(page) {
			this.page = page;
			this.days = 30;
			this.$root = $('<div class="rd"></div>').appendTo(page.main);
			this.$tip = $('<div class="rd-tip"></div>').appendTo(document.body);
			R().bindPicker(this.$root, () => this.load());
			this.$root.on("click", "[data-days]", (ev) => { this.days = Number($(ev.currentTarget).data("days")); this.load(); });
			this.$root.on("mousemove", "[data-tip]", (ev) => this.$tip.text($(ev.currentTarget).data("tip")).css({ display: "block", left: ev.clientX + 12, top: ev.clientY + 12 }));
			this.$root.on("mouseleave", "[data-tip]", () => this.$tip.hide());
		}

		async load() {
			this.$root.css("opacity", 0.6);
			try {
				const [companies, d] = await Promise.all([
					frappe.xcall("rai_commerce_agent.platform_api.app.vendor_companies").catch(() => []),
					R().call("dashboard.dashboard", { days: this.days }),
				]);
				this.companies = companies;
				this.data = d;
				this.render();
			} catch (err) {
				this.$root.html(`<div class="rd-note">${__("You do not have access to the Commerce Agent.")}</div>`);
			} finally {
				this.$root.css("opacity", 1);
			}
		}

		color(v) { return getComputedStyle(this.$root[0]).getPropertyValue(v).trim(); }

		// Stacked bars per day. `series` is [[key, label, cssVar]].
		bars(rows, series) {
			const W = 640, H = 190, L = 28, B = 22, T = 8;
			const max = Math.max(1, ...rows.map((r) => series.reduce((a, [k]) => a + (r[k] || 0), 0)));
			const step = (W - L) / rows.length, bw = Math.max(2, step * 0.7);
			let out = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${__("Chart")}">`;
			(max < 2 ? [0, 1] : [0, 0.5, 1]).forEach((f) => {
				const y = T + (H - B - T) * (1 - f);
				out += `<line x1="${L}" x2="${W}" y1="${y}" y2="${y}" stroke="${this.color("--rd-line")}"/><text x="0" y="${y + 3}">${Math.round(max * f)}</text>`;
			});
			rows.forEach((r, i) => {
				let y = H - B;
				const x = L + i * step + (step - bw) / 2;
				const tip = [r.day, ...series.map(([k, label]) => `${label}: ${r[k] || 0}`)].join(" · ");
				series.forEach(([k, , v]) => {
					const h = ((r[k] || 0) / max) * (H - B - T);
					if (h > 0) { y -= h; out += `<rect x="${x}" y="${y}" width="${bw}" height="${h}" rx="1.5" fill="${this.color(v)}" data-tip="${R().e(tip)}"/>`; }
				});
				if (rows.length <= 31 ? i % 5 === 0 : i % 30 === 0) out += `<text x="${x}" y="${H - 6}">${r.day.slice(5)}</text>`;
			});
			return out + "</svg>";
		}

		legend(series) {
			return `<div class="rd-legend">${series.map(([, label, v]) => `<span><i style="background:${this.color(v)}"></i>${R().e(label)}</span>`).join("")}</div>`;
		}

		render() {
			const d = this.data, e = R().e;
			const total = (key) => d.messages.reduce((a, r) => a + (r[key] || 0), 0);
			const handovers = d.handovers.reduce((a, r) => a + r.handovers, 0);
			const kpi = (label, value) => `<div class="rd-kpi"><span>${e(label)}</span><b>${e(value)}</b></div>`;
			const rate = d.approval_rate == null ? "-" : Math.round(d.approval_rate * 100) + "%";
			this.$root.html(`
				<div class="rd-hero"><div><h2>${__("How your assistant is doing")}</h2>
					<p>${__("Last {0} days.", [d.days])} ${R().picker(this.companies)}</p></div>
					<div class="rd-seg" role="group" aria-label="${__("Period")}">${[7, 30, 90].map((n) =>
						`<button data-days="${n}" class="${n === d.days ? "on" : ""}">${__("{0} days", [n])}</button>`).join("")}</div></div>
				<div class="rd-kpis">
					${kpi(__("New conversations"), num(d.new_conversations))}
					${kpi(__("Customer messages"), num(total("customer")))}
					${kpi(__("Sent by the AI"), num(total("ai")))}
					${kpi(__("Sent by staff"), num(total("human")))}
					${kpi(__("Handovers"), num(handovers))}
					${kpi(__("Drafts approved"), rate)}
				</div>
				<div class="rd-grid"><div class="rd-card rd-chart"><h3>${__("Messages per day")}</h3>${this.bars(d.messages, SERIES)}${this.legend(SERIES)}</div>
					<div class="rd-card"><h3>${__("Conversations now")}</h3>
						<p>${__("AI handling")}: <b>${num(d.conversations.ai)}</b></p>
						<p>${__("With staff")}: <b>${num(d.conversations.human)}</b></p>
						<p>${__("Closed")}: <b>${num(d.conversations.closed)}</b></p>
						<h3 style="margin-top:14px">${__("Drafts")}</h3>
						<p class="rd-muted">${__("Approved")} ${num(d.drafts.approved)} · ${__("Rejected")} ${num(d.drafts.rejected)} · ${__("Waiting")} ${num(d.drafts.draft)}</p></div></div>
				<div class="rd-grid even" style="margin-top:12px"><div class="rd-card rd-chart"><h3>${__("Handovers per day")}</h3>${this.bars(d.handovers, [["handovers", __("Handovers"), "--s4"]])}</div></div>`);
		}
	}
})();
