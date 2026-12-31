"""Install, migrate and uninstall. Creates only what is missing and never replaces another app's default print."""

import json

import frappe

from green_print_studio.engine import layout as layouts
from green_print_studio.engine.labels import PROFILES
from green_print_studio.studio import DT, ROLE, ensure_print_format, make_default, publish_doc

THERMAL = ("Sales Invoice", "POS Invoice")
OLD_DEFAULTS = "green_print_studio_old_defaults"
WORKSPACE = "Print Studio"


def after_install():
	ensure_role()
	ensure_sidebar()
	old = {}
	for doctype in PROFILES:
		if not frappe.db.exists("DocType", doctype):
			continue
		main = seed(doctype, "A4")
		if doctype in THERMAL:
			seed(doctype, "80mm")
		if main:
			choose_default(doctype, main, old)
	frappe.db.set_default(OLD_DEFAULTS, json.dumps(old))


def after_migrate():
	ensure_role()
	ensure_sidebar()
	for name in frappe.get_all(DT, filters={"published": ["is", "set"], "only_company": ["is", "not set"]}, pluck="name"):
		doc = frappe.get_doc(DT, name)
		try:
			if ensure_print_format(doc) != doc.print_format:
				doc.db_set("print_format", name, update_modified=False)
		except frappe.ValidationError:
			frappe.log_error(title=f"Green Print Studio: {name}")


def ensure_role():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(ignore_permissions=True)


def ensure_sidebar():
	"""v15 only: the entry in the left list, next to Expenses / Assets, for people who may design prints."""
	if int(frappe.__version__.split(".")[0]) >= 16 or frappe.db.exists("Workspace", WORKSPACE):
		return
	place = 0
	for neighbour in ("Expenses", "Assets", "Stock"):
		place = place or frappe.db.get_value("Workspace", {"title": neighbour, "public": 1}, "sequence_id") or 0
	doc = frappe.new_doc("Workspace")
	doc.update(
		{
			"name": WORKSPACE,
			"label": WORKSPACE,
			"title": WORKSPACE,
			"module": "Green Print Studio",
			"icon": "green-print-studio",
			"public": 1,
			"sequence_id": place + 0.01,
			"content": json.dumps(
				[{"id": f"gps{i}", "type": "shortcut", "data": {"shortcut_name": n, "col": 4}} for i, n in enumerate(("Open Studio", "All Layouts"))]
			),
		}
	)
	doc.append("roles", {"role": ROLE})
	doc.append("shortcuts", {"type": "Page", "link_to": "green-print-studio", "label": "Open Studio"})
	doc.append("shortcuts", {"type": "DocType", "link_to": DT, "label": "All Layouts", "doc_view": "List"})
	doc.insert(ignore_permissions=True)


def seed(doctype, paper):
	name = f"Green {doctype}" + (" 80mm" if paper == "80mm" else "")
	if frappe.db.exists(DT, name) or frappe.db.exists("Print Format", name):
		return None
	doc = frappe.new_doc(DT)
	doc.update({"title": name, "document_type": doctype, "is_standard": 1, "paper": paper})
	doc.draft = json.dumps(layouts.sample(doctype, "compact", paper))
	doc.insert(ignore_permissions=True)
	publish_doc(doc)
	return name


def choose_default(doctype, print_format, old):
	"""Becomes the default only where nothing, or ERPNext's own stock format, is the default now."""
	current = frappe.get_meta(doctype).default_print_format
	if current and current != "Standard":
		row = frappe.db.get_value("Print Format", current, ["standard", "module"], as_dict=True)
		if row and current != print_format and not (row.standard == "Yes" and row.module and frappe.db.get_value("Module Def", row.module, "app_name") in ("erpnext", "frappe")):
			return
	old[doctype] = current if current and current != print_format and frappe.db.exists("Print Format", current) else ""
	make_default(doctype, print_format)


def before_uninstall():
	"""Hands the Print screen back exactly as it was."""
	old = json.loads(frappe.db.get_default(OLD_DEFAULTS) or "{}")
	for row in frappe.get_all(DT, fields=["name", "document_type", "print_format"]):
		if row.print_format:
			frappe.db.delete("Property Setter", {"doc_type": row.document_type, "property": "default_print_format", "value": row.print_format})
			frappe.clear_cache(doctype=row.document_type)
	for doctype, print_format in old.items():
		if print_format and frappe.db.exists("Print Format", print_format) and not frappe.get_meta(doctype).default_print_format:
			make_default(doctype, print_format)
	if frappe.db.get_value("Workspace", WORKSPACE, "module") == "Green Print Studio":
		frappe.delete_doc("Workspace", WORKSPACE, ignore_permissions=True, force=True)
	frappe.db.delete("DefaultValue", {"defkey": OLD_DEFAULTS})
	for name in frappe.get_all("Print Format", filters={"module": "Green Print Studio"}, pluck="name"):
		frappe.delete_doc("Print Format", name, ignore_permissions=True, force=True)
