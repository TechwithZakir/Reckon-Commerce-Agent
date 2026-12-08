// Integrations: every channel and service the assistant uses, as a gallery of tiles. A tile shows the state
// at a glance; opening it slides in a panel with the details. Connections that route messages are set by
// Reckon, so the shop owner sees their state, never a secret.
// Wrapped in a closure: Desk evaluates page scripts in the global scope.
(() => {
	frappe.pages["commerce-ai-integrations"].on_page_load = function (wrapper) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Integrations"), single_column: true });
		page.add_inner_button(__("Products"), () => frappe.set_route("commerce-ai-products"));
		wrapper.hub = new Hub(page);
	};
	frappe.pages["commerce-ai-integrations"].on_page_show = (wrapper) => wrapper.hub && wrapper.hub.load();

	const R = () => window.rai_desk;
	const CATEGORIES = [["all", __("All")], ["messaging", __("Messaging")], ["store", __("Online stores")], ["courier", __("Delivery")], ["ai", __("AI")]];
	const STATE_LABEL = { on: __("Connected"), warn: __("Needs attention"), off: __("Not connected"), na: __("Coming later") };

	// Plain words for what to ask the shop's IT person; nothing here claims how a provider's API works.
	const IT = {
		whatsapp: [__("A WhatsApp Business account with a phone number that is not used on the normal WhatsApp app"), __("Access to the company's Facebook Business account to approve the connection")],
		messenger: [__("Admin access to the Facebook Page"), __("Someone who can sign in to Facebook and approve the connection")],
		instagram: [__("An Instagram professional account linked to a Facebook Page"), __("Admin access to that Facebook Page")],
		shopify: [__("Admin access to the Shopify shop and its Dev Dashboard"), __("An app with read access to products, inventory and orders, installed on the store: its Client ID and secret")],
		woocommerce: [__("Admin access to the WordPress site that runs WooCommerce"), __("Someone who can create a read-only access key")],
		bigcommerce: [__("Admin access to the BigCommerce store"), __("Someone who can create a read-only access token")],
		pathao: [__("Your Pathao merchant account email and password"), __("The Pathao client id and client secret (merchant.pathao.com developer API page)")],
		redx: [__("Your RedX merchant account"), __("The RedX API token (RedX Developer API page, Request token)")],
		steadfast: [__("Your Steadfast merchant account"), __("The Steadfast API key and secret key")],
	};

	const shopState = (c) => !c ? ["off", __("Press Connect and enter the read-only keys")] : c.state === "error" ? ["warn", c.last_error || __("Last sync failed")] : ["on", c.last_sync_at ? __("Synced {0}", [c.last_sync_at.slice(0, 16)]) : __("Connected, not synced yet")];
	const courierState = (c) => !c ? ["off", __("Press Connect and enter your keys")] : c.last_error ? ["warn", c.last_error] : ["on", __("Connected")];

	// Key forms. Keys are write-only: the page never shows a saved key, it only says one is saved.
	const FORMS = {
		shopify: { kind: "store", id: "shopify", fields: [["address", __("Store address (your-shop.myshopify.com)"), "text"], ["key", __("Client ID (leave blank for an access token)"), "text"], ["secret", __("Client secret, or the access token"), "password"]],
			help: __("Create an app in your own Shopify Dev Dashboard, give it read access to products, inventory and orders, install it on your store, then paste its Client ID and secret. The app and the store must be in the same Shopify organization.") },
		woocommerce: { kind: "store", id: "woo", fields: [["address", __("Store address (https://...)"), "text"], ["key", __("Consumer key"), "password"], ["secret", __("Consumer secret"), "password"]],
			help: __("In WooCommerce: Settings > Advanced > REST API > Add key, with Read access.") },
		bigcommerce: { kind: "store", id: "bigcommerce", fields: [["address", __("Store hash"), "text"], ["secret", __("API token"), "password"]],
			help: __("In BigCommerce: Settings > Store-level API accounts, with read-only Orders and Products.") },
		redx: { kind: "courier", id: "redx", fields: [["api_key", __("RedX token"), "password"], ["environment", __("Environment"), "select"]],
			help: __("RedX Developer API page: Request token. Use sandbox first if you can.") },
		pathao: { kind: "courier", id: "pathao", fields: [["api_key", __("Client ID"), "text"], ["secret_key", __("Client secret"), "password"], ["account_email", __("Your Pathao email"), "text"], ["account_password", __("Your Pathao password"), "password"]],
			help: __("Limited and unofficial: parcels show Pathao's own answer as text. Your email and password are saved encrypted and used only to sign in to Pathao.") },
		steadfast: { kind: "courier", id: "steadfast", fields: [["api_key", __("API key"), "password"], ["secret_key", __("Secret key"), "password"]],
			help: __("From your Steadfast merchant API settings.") },
	};
	const MODEL_FIELDS = [["llm_provider", __("Provider"), "provider"], ["openai_compatible_base_url", __("OpenAI-compatible base URL"), "text"],
		["small_model", __("Small model name"), "text"], ["small_input_price", __("Small: input price per million tokens"), "number"], ["small_output_price", __("Small: output price per million tokens"), "number"],
		["large_model", __("Large model name"), "text"], ["large_input_price", __("Large: input price per million tokens"), "number"], ["large_output_price", __("Large: output price per million tokens"), "number"]];
	const KEY_LABELS = { anthropic_api_key: "Anthropic API key", openai_api_key: "OpenAI API key", openai_compatible_api_key: "OpenAI-compatible API key" };

	const TILES = [
		{ key: "whatsapp", cat: "messaging", name: "WhatsApp", glyph: "whatsapp", color: "#16a34a", desc: __("Customers write to your WhatsApp Business number (Meta Cloud API)"),
			state: (d) => !d.whatsapp.configured ? ["off", __("Press Connect to link your number")] : d.whatsapp.status === "connected" ? (d.whatsapp.webhook_subscribed ? ["on", d.whatsapp.display_name || __("Connected")] : ["warn", __("Messages are not arriving yet")]) : ["warn", d.whatsapp.last_error || __("Not connected")] },
		{ key: "messenger", cat: "messaging", name: __("Messenger"), mark: "f", color: "#0084ff", desc: __("Facebook Page chats"),
			state: (d) => d.messenger.connected ? ["on", d.messenger.accounts.join(", ") + " · " + __("replies coming later")] : ["off", __("Press Connect to link your Page")] },
		{ key: "instagram", cat: "messaging", name: "Instagram", mark: "ig", color: "#c13584", desc: __("Instagram messages"),
			state: (d) => d.instagram.connected ? ["on", d.instagram.accounts.join(", ") + " · " + __("replies coming later")] : ["off", __("Connects with your Facebook Page")] },
		{ key: "erpnext", cat: "store", name: __("Your products"), glyph: "package", color: "#2563eb", desc: __("Items from your books, or a CSV file you upload"),
			state: (d) => d.store.products > 0 ? ["on", __("{0} products", [d.store.products])] : ["off", __("No products yet")] },
		{ key: "shopify", cat: "store", name: "Shopify", mark: "S", color: "#5e8e3e", desc: __("Read products and orders from a Shopify shop"), state: (d) => shopState(d.shops.stores.shopify) },
		{ key: "woocommerce", cat: "store", name: "WooCommerce", mark: "woo", color: "#7f54b3", desc: __("Read products and orders from WooCommerce"), state: (d) => shopState(d.shops.stores.woo) },
		{ key: "bigcommerce", cat: "store", name: "BigCommerce", mark: "bc", color: "#34313f", desc: __("Read products and orders from BigCommerce"), state: (d) => shopState(d.shops.stores.bigcommerce) },
		{ key: "redx", cat: "courier", name: "RedX", glyph: "truck", color: "#e11d48", desc: __("Parcel status for customers who ask where their order is"), state: (d) => courierState(d.shops.couriers.redx) },
		{ key: "steadfast", cat: "courier", name: "Steadfast", glyph: "truck", color: "#0f766e", desc: __("Parcel status for customers who ask where their order is"), state: (d) => courierState(d.shops.couriers.steadfast) },
		{ key: "pathao", cat: "courier", name: "Pathao", glyph: "truck", color: "#dc2626", desc: __("Parcel status for customers (limited: Pathao's own status text, unofficial)"), state: (d) => courierState(d.shops.couriers.pathao) },
		{ key: "ai", cat: "ai", name: __("AI model"), glyph: "cpu", color: "#7c3aed", desc: __("The AI behind the assistant, chosen by Reckon"),
			state: (d) => d.ai.provider ? ["on", `${d.ai.provider}${d.ai.model ? " · " + d.ai.model : ""}`] : ["off", __("Not set by Reckon yet")] },
	];

	class Hub {
		constructor(page) {
			this.page = page;
			this.cat = "all";
			this.q = "";
			this.$root = $('<div class="rd"></div>').appendTo(page.main);
			this.$drawer = $('<div class="rd-drawer"><div class="rd-scrim"></div><div class="rd-panel"></div></div>').appendTo(document.body);
			this.$root.on("click", "[data-cat]", (ev) => { this.cat = $(ev.currentTarget).data("cat"); this.render(); });
			this.$root.on("input", ".rd-q", frappe.utils.debounce((ev) => { this.q = ev.target.value.toLowerCase(); this.renderTiles(); }, 150));
			this.$root.on("click", "[data-tile]", (ev) => this.open($(ev.currentTarget).data("tile")));
			this.$drawer.on("click", ".rd-scrim, .rd-close", () => this.close());
			this.$drawer.on("click", ".rd-connect", (ev) => this.connect($(ev.currentTarget).data("kind")));
			this.$drawer.on("click", ".rd-disconnect", (ev) => this.disconnect($(ev.currentTarget).data("channel")));
			this.$drawer.on("click", ".rd-save", (ev) => this.saveKeys($(ev.currentTarget).data("tile")));
			this.$drawer.on("click", ".rd-test", (ev) => this.testStore($(ev.currentTarget).data("tile")));
			this.$drawer.on("click", ".rd-sync", (ev) => this.syncNow($(ev.currentTarget).data("tile")));
			this.$drawer.on("click", ".rd-unlink", (ev) => this.unlink($(ev.currentTarget).data("tile")));
			this.$drawer.on("click", ".rd-webhook", () => this.webhook());
			this.$drawer.on("click", ".rd-follow", (ev) => this.follow($(ev.currentTarget).data("tile")));
			this.$drawer.on("click", ".rd-model-save", () => this.saveModels());
			this.$drawer.on("click", ".rd-model-test", () => this.testModel());
			this.$drawer.on("click", ".rd-copy", (ev) => { frappe.utils.copy_to_clipboard($(ev.currentTarget).data("text")); });
		}

		async load() {
			try {
				const [d] = await Promise.all([
					R().call("integrations.list_integrations"),
				]);
				this.d = d;
				this.render();
				this.report();
			} catch (err) {
				this.$root.html(`<div class="rd-note">${__("You do not have access to the Commerce Agent.")}</div>`);
			}
		}

		visible() {
			return TILES.filter((t) => (this.cat === "all" || t.cat === this.cat) && (!this.q || (t.name + " " + t.desc).toLowerCase().includes(this.q)));
		}

		logo(t) {
			return `<span class="rd-logo" style="--c:${t.color}">${t.mark ? `<b>${R().e(t.mark)}</b>` : R().icon(t.glyph, 22)}</span>`;
		}

		render() {
			const states = TILES.map((t) => t.state(this.d)[0]);
			const count = (s) => states.filter((x) => x === s).length;
			this.$root.html(`
				<div class="rd-hero"><div><h2>${__("Connections")}</h2>
					<p>${__("Where customers reach you and where your products come from.")}</p></div>
					<div class="rd-stats"><div class="rd-stat"><b>${count("on")}</b><span>${__("Connected")}</span></div>
						<div class="rd-stat ${count("warn") ? "warn" : ""}"><b>${count("warn")}</b><span>${__("Need attention")}</span></div>
						<div class="rd-stat"><b>${count("na")}</b><span>${__("Coming later")}</span></div></div></div>
				<div class="rd-toolbar"><div class="rd-seg" role="tablist">${CATEGORIES.map(([k, l]) => `<button data-cat="${k}" class="${k === this.cat ? "on" : ""}">${R().e(l)}</button>`).join("")}</div>
					<label class="rd-search">${R().icon("search", 16)}<input class="rd-q" placeholder="${__("Search")}" value="${R().e(this.q)}"></label></div>
				<div class="rd-tiles"></div>`);
			this.renderTiles();
		}

		renderTiles() {
			const tiles = this.visible();
			this.$root.find(".rd-tiles").html(tiles.length ? tiles.map((t) => {
				const [s, text] = t.state(this.d);
				return `<button class="rd-tile ${s}" data-tile="${t.key}">${this.logo(t)}
					<span class="rd-tile-body"><b>${R().e(t.name)}</b><span>${R().e(t.desc)}</span></span>
					<span class="rd-tile-foot"><span class="rd-state ${s}"><i></i>${R().e(STATE_LABEL[s])}</span><span class="rd-state-text">${R().e(text)}</span></span></button>`;
			}).join("") : `<div class="rd-empty">${__("Nothing matches.")}</div>`);
		}

		details(t) {
			const d = this.d, e = R().e, row = (k, v) => (v == null || v === "" ? "" : `<dt>${e(k)}</dt><dd>${e(v)}</dd>`);
			if (t.key === "whatsapp") {
				const w = d.whatsapp;
				return `<dl>${row(__("Number name"), w.display_name)}${row(__("Status"), w.status)}${row(__("Messages arriving"), w.configured ? (w.webhook_subscribed ? __("Yes") : __("Not yet")) : "")}
					${row(__("Connected on"), w.connected_on)}${row(__("Last problem"), w.last_error)}${d.is_admin ? row(__("Phone number id"), w.phone_number_id) + row(__("Callback address"), w.callback_url) : ""}</dl>
					<p class="rd-muted">${__("Each shop connects its own number. The number decides which shop a message belongs to.")}</p>`;
			}
			if (t.key === "messenger" || t.key === "instagram") {
				const g = d[t.key];
				return `<dl>${row(__("Connected"), g.accounts.join(", "))}</dl>
					<p class="rd-muted">${__("Connecting links your Facebook Page and the Instagram account on it. The assistant does not answer these chats yet: your messages here are recorded for when it does.")}</p>`;
			}
			if (t.key === "erpnext") {
				const s = d.store, l = s.last_sync;
				return `<dl>${row(__("Products the assistant can sell"), s.products)}${row(__("Selling price list"), s.price_list)}
					${l ? row(__("Last import"), `${l.object}: ${l.count} (${l.status}) ${l.started_at || ""}`) : ""}</dl>
					<p><a class="btn btn-sm btn-primary" href="/desk/commerce-ai-products">${__("Open Products")}</a></p>
					<p class="rd-muted">${__("The assistant only reads products and stock. It never creates orders or changes stock.")}</p>`;
			}
			if (t.key === "ai") {
				const a = d.ai;
				return `<dl>${row(__("Provider"), a.provider)}${row(__("Model"), a.model)}${row(__("Mode"), a.mode)}
					${row(__("Spent today"), R().money(a.spent_micro))}${row(__("Daily budget"), R().money(a.budget_micro))}</dl>
					<p class="rd-muted">${__("Chosen and limited by Reckon. Ask your Reckon contact to change it.")}</p>`;
			}
			if (FORMS[t.key]) {
				const c = FORMS[t.key].kind === "store" ? d.shops.stores[FORMS[t.key].id] : d.shops.couriers[FORMS[t.key].id];
				return `<dl>${row(__("Connected"), c ? __("Yes") : __("No"))}${c ? row(__("Last synced"), c.last_sync_at) + row(__("Last problem"), c.last_error) : ""}${row(__("Parcels followed"), FORMS[t.key].kind === "courier" ? d.shops.parcels : "")}</dl>
					<p class="rd-muted">${__("Read only: the assistant reads orders and parcel status. It never creates or changes an order, parcel or payment.")}</p>`;
			}
			return `<p>${__("This connection is not available yet. It will be read-only: the assistant will only read data, never change your shop.")}</p>`;
		}

		it(t) {
			const list = IT[t.key];
			if (!list) return "";
			const msg = [__("Hello,"), "", __("We are connecting “{0}” to our Reckon eCommerce Agent ({1}). Could you please arrange the following?", [t.name, window.location.origin]), "",
				...list.map((x) => "- " + x), "", __("Please send the values to me by a safe channel (not in a group chat). Thank you.")].join("\n");
			return `<div class="rd-it"><b>${__("Ask your IT person for")}</b><ul>${list.map((x) => `<li>${R().e(x)}</li>`).join("")}</ul>
				<button class="btn btn-default btn-xs rd-copy" data-text="${R().e(msg)}">${__("Copy a message for your IT person")}</button></div>`;
		}

		input(f, kind) {
			const [name, label, type] = f, e = R().e;
			if (type === "select") return `<label>${e(label)}<select class="form-control input-sm" data-f="${name}"><option value="production">${__("Production")}</option><option value="sandbox">${__("Sandbox")}</option></select></label>`;
			return `<label>${e(label)}<input class="form-control input-sm" data-f="${name}" type="${type}" autocomplete="${type === "password" ? "new-password" : "off"}" data-lpignore="true" data-1p-ignore></label>`;
		}

		keyForm(t) {
			const F = FORMS[t.key];
			if (!F || !this.d.is_admin) return "";
			const connected = t.state(this.d)[0] !== "off";
			const store = F.kind === "store";
			const follow = F.kind === "courier" && connected ? `<div class="rd-it" style="border-style:solid"><b>${__("Follow a parcel")}</b>
				<label>${__("Tracking reference")}<input class="form-control input-sm" data-g="reference"></label>
				${t.key === "steadfast" ? `<label>${__("Reference is a")}<select class="form-control input-sm" data-g="kind"><option value="cid">${__("Consignment id")}</option><option value="invoice">${__("Invoice")}</option></select></label>` : ""}
				<button class="btn btn-default btn-sm rd-follow" data-tile="${t.key}">${__("Follow")}</button></div>` : "";
			const hook = t.key === "redx" && connected ? `<div class="rd-it" style="border-style:solid"><b>${__("Status updates from RedX")}</b>
				<p class="rd-muted">${this.d.shops.couriers.redx.webhook_set ? __("A callback address is set. Make a new one to replace it.") : __("RedX can tell us when a parcel changes. Make an address and paste it in the RedX developer page.")}</p>
				<button class="btn btn-default btn-sm rd-webhook">${this.d.shops.couriers.redx.webhook_set ? __("Make a new address") : __("Make callback address")}</button><div class="rd-webhook-box" style="margin-top:8px"></div></div>` : "";
			return `${hook}<div class="rd-it" style="border-style:solid"><b>${connected ? __("Replace the saved keys") : __("Connect")}</b>
				${F.fields.map((f) => this.input(f)).join("")}
				<p class="rd-muted" style="margin:6px 0">${R().e(F.help)} ${__("Keys are saved encrypted and never shown again.")}</p>
				<button class="btn btn-primary btn-sm rd-save" data-tile="${t.key}">${__("Test and save")}</button>
				${connected && store ? `<button class="btn btn-default btn-sm rd-test" data-tile="${t.key}">${__("Test connection")}</button><button class="btn btn-default btn-sm rd-sync" data-tile="${t.key}">${__("Sync now")}</button>` : ""}
				${connected ? `<button class="btn btn-default btn-sm rd-unlink" data-tile="${t.key}">${__("Disconnect")}</button>` : ""}</div>${follow}`;
		}

		values(scope) {
			const out = {};
			this.$drawer.find(`[data-${scope}]`).each((i, el) => { out[$(el).data(scope)] = el.value; });
			return out;
		}

		reload(key, message) {
			return R().call("integrations.list_integrations").then((d) => { this.d = d; this.render(); this.open(key); if (message) this.say(message); });
		}

		saveKeys(key) {
			const F = FORMS[key], v = this.values("f");
			const call = F.kind === "store"
				? R().call("connections.connect_store", { platform: F.id, address: v.address, key: v.key || "", secret: v.secret })
				: R().call("connections.connect_courier", { courier: F.id, api_key: v.api_key, secret_key: v.secret_key || "", environment: v.environment || "production", account_email: v.account_email || "", account_password: v.account_password || "" });
			call.then(() => this.reload(key, __("Connected"))).catch(() => {});
		}

		testStore(key) {
			R().call("connections.test_store", { platform: FORMS[key].id }).then((r) => this.say(r.message, r.ok ? "green" : "orange"));
		}

		syncNow(key) {
			this.say(__("Reading your store..."), "blue");
			R().call("connections.sync_store_now", { platform: FORMS[key].id }).then((r) =>
				this.reload(key, r.ok ? __("{0} orders, {1} products read", [r.orders, r.products]) : r.error)).catch(() => {});
		}

		unlink(key) {
			const F = FORMS[key];
			frappe.confirm(__("Disconnect? The saved keys are removed. Orders already read stay."), () => R().call(
				F.kind === "store" ? "connections.disconnect_store" : "connections.disconnect_courier",
				F.kind === "store" ? { platform: F.id } : { courier: F.id }).then(() => this.reload(key, __("Disconnected"))));
		}

		webhook() {
			R().call("connections.create_redx_webhook").then((r) => {
				this.$drawer.find(".rd-webhook-box").html(`<p class="rd-muted">${__("Paste this address in the RedX developer page as your callback URL. It is shown only once.")}</p>
					<input class="form-control input-sm" readonly value="${R().e(r.url)}" onclick="this.select()">
					<button class="btn btn-default btn-xs rd-copy" data-text="${R().e(r.url)}" style="margin-top:6px">${__("Copy")}</button>`);
				this.reload_state();
			}).catch(() => {});
		}

		reload_state() { return R().call("integrations.list_integrations").then((d) => { this.d = d; this.renderTiles(); }); }

		follow(key) {
			const v = this.values("g");
			R().call("connections.link_parcel", { courier: FORMS[key].id, reference: v.reference, kind: v.kind || "tracking" })
				.then(() => this.reload(key, __("Following this parcel"))).catch(() => {});
		}

		// AI model settings: platform team only. Keys are write-only; a blank key keeps the saved one.
		modelBox() {
			if (!this.d.is_vendor) return "";
			const m = this.model || {}, e = R().e;
			const row = ([name, label, type]) => type === "provider"
				? `<label>${e(label)}<select class="form-control input-sm" data-m="${name}">${["anthropic", "openai", "openai_compatible"].map((p) => `<option ${m[name] === p ? "selected" : ""}>${p}</option>`).join("")}</select></label>`
				: `<label>${e(label)}<input class="form-control input-sm" data-m="${name}" type="${type}" step="any" value="${e(m[name] == null ? "" : m[name])}"></label>`;
			const keys = Object.entries(KEY_LABELS).map(([k, label]) => `<label>${e(label)} ${m.keys_set && m.keys_set[k] ? `<span class="rd-muted">(${__("saved")})</span>` : ""}
				<input class="form-control input-sm" data-k="${k}" type="password" autocomplete="off" placeholder="${__("leave blank to keep")}"></label>`).join("");
			return `<div class="rd-it" style="border-style:solid"><b>${__("Model settings (platform team)")}</b>${MODEL_FIELDS.map(row).join("")}${keys}
				<button class="btn btn-primary btn-sm rd-model-save">${__("Save")}</button>
				<button class="btn btn-default btn-sm rd-model-test" data-tier="small">${__("Test connection")}</button>
				<p class="rd-muted rd-model-result" style="margin:8px 0 0">${__("The test sends one tiny message through the gateway and is recorded in the usage ledger.")}</p></div>`;
		}

		saveModels() {
			const values = this.values("m"), keys = this.values("k");
			R().call("connections.save_model_settings", { values: JSON.stringify(values), keys: JSON.stringify(keys) })
				.then((m) => { this.model = m; this.reload("ai", __("Saved")); }).catch(() => {});
		}

		testModel() {
			const $out = this.$drawer.find(".rd-model-result").text(__("Testing..."));
			R().call("connections.test_model", { tier: "small" }).then((r) => $out.text(r.ok
				? __("Works. Reply: {0}. Tokens in/out: {1}/{2}. Cost: {3}", [r.reply, r.input_tokens, r.output_tokens, R().money(r.cost_micro)])
				: r.message)).catch(() => $out.text(__("The test failed.")));
		}

		// Connect / disconnect buttons: shop admins only. Meta's windows open from here; no token reaches the browser.
		connectBox(t) {
			const d = this.d, kind = { whatsapp: "wa", messenger: "fb", instagram: "fb" }[t.key];
			if (!kind || !d.is_admin) return "";
			const connected = t.state(d)[0] === "on" || (t.key === "whatsapp" && d.whatsapp.configured && d.whatsapp.status !== "disconnected");
			const label = t.key === "whatsapp" ? __("Connect WhatsApp with Facebook") : __("Connect Facebook Page");
			return `<div class="rd-it" style="border-style:solid">
				${d.meta_ready ? "" : `<p class="rd-muted">${__("Reckon has not set up the Meta app yet. Ask your Reckon contact.")}</p>`}
				<button class="btn btn-primary btn-sm rd-connect" data-kind="${kind}" ${d.meta_ready ? "" : "disabled"}>${R().e(connected ? __("Reconnect") : label)}</button>
				${connected ? `<button class="btn btn-default btn-sm rd-disconnect" data-channel="${t.key}">${__("Disconnect")}</button>` : ""}
				<p class="rd-muted" style="margin:8px 0 0">${t.key === "whatsapp"
					? __("Sign in with Facebook, then pick or create your number in Meta.")
					: __("Sign in with Facebook and choose the Page you manage. The Instagram account linked to it connects too.")}</p></div>`;
		}

		connect(kind) {
			if (kind === "fb") {
				R().call("integrations.facebook_connect").then((url) => { window.location.href = url; });
			} else {
				this.wa_signup();
			}
		}

		disconnect(channel) {
			frappe.confirm(__("Disconnect this channel? The assistant stops using it and the saved access is removed."), () =>
				R().call("integrations.disconnect", { channel }).then((d) => { this.d = d; this.render(); this.open(channel); this.say(__("Disconnected")); }));
		}

		say(message, indicator = "green") { frappe.show_alert({ message, indicator }); }

		// Back from Facebook's sign-in: the address carries what happened.
		report() {
			const params = new URLSearchParams(window.location.search);
			if (params.get("connect_error")) frappe.msgprint({ title: __("Not connected"), message: R().e(params.get("connect_error")), indicator: "orange" });
			else if (params.get("connected")) this.say(__("{0} connected", [params.get("connected")]));
			if (params.get("connected") || params.get("connect_error")) window.history.replaceState(null, "", window.location.pathname);
		}

		load_fb(cfg) {
			return new Promise((resolve) => {
				const init = () => { window.FB.init({ appId: cfg.app_id, autoLogAppEvents: true, xfbml: false, version: cfg.version }); resolve(); };
				if (window.FB) return init();
				window.fbAsyncInit = init;
				$.getScript("https://connect.facebook.net/en_US/sdk.js");
				return null;
			});
		}

		// WhatsApp Embedded Signup. Meta sends the code and the account and number ids separately, in either order,
		// so the connect runs once all three are in. Only messages from facebook.com are trusted.
		wa_signup() {
			const pending = { code: null, waba: null, phone: null, busy: false };
			const onMessage = (event) => {
				try { if (!/(^|\.)facebook\.com$/.test(new URL(event.origin).hostname)) return; } catch (err) { return; }
				let data = event.data;
				if (typeof data === "string") { try { data = JSON.parse(data); } catch (err) { return; } }
				if (!data || data.type !== "WA_EMBEDDED_SIGNUP" || data.event !== "FINISH") return;
				pending.waba = data.data.waba_id;
				pending.phone = data.data.phone_number_id;
				finish();
			};
			const finish = () => {
				if (pending.busy || !pending.code || !pending.waba || !pending.phone) return;
				pending.busy = true;
				window.removeEventListener("message", onMessage);
				R().call("integrations.whatsapp_signup_finish", { code: pending.code, waba_id: pending.waba, phone_number_id: pending.phone })
					.then((d) => { this.d = d; this.render(); this.open("whatsapp"); this.say(__("WhatsApp connected")); })
					.catch(() => { pending.busy = false; });
			};
			window.addEventListener("message", onMessage);
			R().call("integrations.whatsapp_signup_setup").then((cfg) => this.load_fb(cfg).then(() => {
				window.FB.login((response) => {
					if (response.authResponse && response.authResponse.code) { pending.code = response.authResponse.code; finish(); }
					else window.removeEventListener("message", onMessage);
				}, { config_id: cfg.config_id, response_type: "code", override_default_response_type: true,
					extras: { setup: {}, featureType: "", sessionInfoVersion: "3" } });
			})).catch(() => window.removeEventListener("message", onMessage));
		}

		open(key) {
			if (key === "ai" && this.d.is_vendor && !this.model) {
				return R().call("connections.model_settings").then((m) => { this.model = m; this.open(key); });
			}
			const t = TILES.find((x) => x.key === key), [s, text] = t.state(this.d);
			this.$drawer.find(".rd-panel").html(`<div style="display:flex;gap:12px;align-items:center">${this.logo(t)}
				<div style="flex:1"><h3>${R().e(t.name)}</h3><span class="rd-state ${s}"><i></i>${R().e(STATE_LABEL[s])}</span> <span class="rd-muted">${R().e(text)}</span></div>
				<button class="btn btn-default btn-xs rd-close" aria-label="${__("Close")}">${R().icon("close", 14)}</button></div>
				<p class="rd-muted">${R().e(t.desc)}</p>${this.details(t)}${this.connectBox(t)}${this.keyForm(t)}${t.key === "ai" ? this.modelBox() : ""}${this.it(t)}`);
			this.$drawer.addClass("open");
		}

		close() { this.$drawer.removeClass("open"); }
	}
})();
