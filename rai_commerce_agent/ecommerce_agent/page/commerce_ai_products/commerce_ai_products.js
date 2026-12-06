frappe.pages["commerce-ai-products"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Products"), single_column: true });
	page.add_inner_button(__("Open full screen"), () => window.open("/ai/products", "_blank"));

	// The owner's screen is a Vue app on the same site (/ai), so it shares this session.
	$(page.main).css({ padding: 0 });
	$(wrapper).find(".layout-main-section").css({ padding: 0 });
	const $frame = $('<iframe src="/ai/products" title="Products" style="width:100%;border:0;display:block"></iframe>').appendTo(page.main);
	const fit = () => $frame.css("height", Math.max(480, window.innerHeight - $frame.offset().top - 8) + "px");
	fit();
	$(window).on("resize.commerce_ai_products", fit);
	$(wrapper).on("hide", () => $(window).off("resize.commerce_ai_products"));
};
