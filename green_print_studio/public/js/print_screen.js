// Adds "Open in Green Print Studio" to the menu of ERPNext's own Print screen.
(function () {
	const View = window.frappe && frappe.ui && frappe.ui.form && frappe.ui.form.PrintView;
	if (!View || View.prototype.__green_print_studio) return;
	View.prototype.__green_print_studio = true;
	const original = View.prototype.setup_toolbar;
	View.prototype.setup_toolbar = function () {
		const result = original.apply(this, arguments);
		if (frappe.user.has_role("Print Studio Manager")) {
			this.page.add_menu_item(__("Open in Green Print Studio"), () => {
				const format = this.print_format_selector && this.print_format_selector.val();
				frappe.route_options = { doctype: this.frm.doctype, docname: this.frm.docname || this.frm.doc.name, layout: format };
				frappe.set_route("green-print-studio");
			});
		}
		return result;
	};
})();
