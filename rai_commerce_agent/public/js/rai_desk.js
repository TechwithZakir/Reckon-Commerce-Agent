// Shared helpers for the eCommerce Agent desk pages (Home, Dashboard, Integrations).
window.rai_desk = (() => {
	const e = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const ICONS = {
		inbox: '<path d="M4 13l2-8h12l2 8"/><path d="M4 13v6h16v-6h-5l-1 2h-4l-1-2z"/>',
		package: '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
		plug: '<path d="M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0z"/><path d="M12 18v4"/>',
		settings: '<circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3 1a7 7 0 0 0-2-1.2L14 3h-4l-.6 2.7a7 7 0 0 0-2 1.2l-2.3-1-2 3.4 2 1.5a7 7 0 0 0 0 2.4l-2 1.5 2 3.4 2.3-1a7 7 0 0 0 2 1.2L10 21h4l.6-2.7a7 7 0 0 0 2-1.2l2.3 1 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"/>',
		users: '<circle cx="9" cy="8" r="3.5"/><path d="M2 20a7 7 0 0 1 14 0M16 4.5a3.5 3.5 0 0 1 0 7M22 20a7 7 0 0 0-4-6.3"/>',
		chart: '<path d="M4 20V4M4 20h16"/><path d="M8 16v-5M13 16V8M18 16v-8"/>',
		whatsapp: '<path d="M3 21l1.6-4.6A8.5 8.5 0 1 1 8 19.6z"/><path d="M9 9.5c.3 2 2.5 4.2 4.5 4.5l1-1.2 2 .9c-.3 1.2-1.4 1.8-2.6 1.6-3-.6-5.4-3-6-6-.2-1.2.4-2.3 1.6-2.6l.9 2z"/>',
		chat: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 10h8M8 13h5"/>',
		store: '<path d="M3 9l1.5-5h15L21 9"/><path d="M4 9v11h16V9M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/>',
		file: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/>',
		truck: '<path d="M2 6h12v10H2zM14 9h4l3 3v4h-7z"/><circle cx="7" cy="18" r="1.8"/><circle cx="17" cy="18" r="1.8"/>',
		cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
		search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
		close: '<path d="M6 6l12 12M18 6 6 18"/>',
		alert: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17.5v.5"/>',
	};
	const icon = (name, size = 20) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor"
		stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.chat}</svg>`;

	// A vendor user (Administrator, platform staff) has no shop of their own and picks one.
	const company = () => localStorage.getItem("rai_company") || undefined;
	const call = (method, args = {}) =>
		frappe.xcall("rai_commerce_agent.platform_api." + method, company() ? { ...args, company: company() } : args);

	// Company picker for vendor users; empty string for a shop user.
	function picker(companies) {
		if (!companies || !companies.length) return "";
		const current = companies.some((c) => c.name === company()) ? company() : companies[0].name;
		return `<select class="form-control input-xs rd-company" style="width:auto;display:inline-block">${companies.map((c) =>
			`<option value="${e(c.name)}" ${c.name === current ? "selected" : ""}>${e(c.company_name)}</option>`).join("")}</select>`;
	}
	function bindPicker($root, reload) {
		$root.on("change", ".rd-company", function () {
			localStorage.setItem("rai_company", this.value);
			reload();
		});
	}
	const money = (micro) => (Number(micro || 0) / 1e6).toFixed(2);
	return { e, icon, call, picker, bindPicker, money, ICONS };
})();
