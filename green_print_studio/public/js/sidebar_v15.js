// v15: "Print Studio" in the left list opens the Studio itself, not a page with a link to it.
document.addEventListener(
	"click",
	(e) => {
		const link = e.target.closest && e.target.closest('a[href="/app/print-studio"]');
		if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
		// while the list is being rearranged a click must not leave the page
		if ([...document.querySelectorAll(".desk-sidebar .drag-handle")].some((h) => h.offsetParent)) return;
		e.preventDefault();
		e.stopImmediatePropagation();
		frappe.set_route("green-print-studio");
	},
	true
);
