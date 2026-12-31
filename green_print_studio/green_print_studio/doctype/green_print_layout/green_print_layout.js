frappe.ui.form.on("Green Print Layout", {
	refresh(frm) {
		frm.disable_save();
		if (!frm.is_new() && frappe.user.has_role("Print Studio Manager")) {
			frm.add_custom_button(__("Open in Studio"), () => {
				frappe.route_options = { layout: frm.doc.name, doctype: frm.doc.document_type };
				frappe.set_route("green-print-studio");
			}).addClass("btn-primary");
		}
	},
});
