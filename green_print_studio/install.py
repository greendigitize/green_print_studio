"""Install, migrate and uninstall. Creates only what is missing and never replaces another app's default print.

Removing the app never removes a design: before it goes, every layout becomes a complete ERPNext Print Format of its own.
"""

import json

import frappe
from frappe.utils.jinja import validate_template

from green_print_studio.engine import layout as layouts
from green_print_studio.engine import native
from green_print_studio.engine.labels import PROFILES
from green_print_studio.studio import DT, ROLE, ensure_print_format, make_default, native_html, native_module, publish_doc

THERMAL = ("Sales Invoice", "POS Invoice")
OLD_DEFAULTS = "green_print_studio_old_defaults"  # written by versions before 1.1
WORKSPACE = "Print Studio"


def after_install():
	ensure_role()
	ensure_sidebar()
	take_back()
	for doctype in PROFILES:
		if not frappe.db.exists("DocType", doctype):
			continue
		main = seed(doctype, "A4")
		if doctype in THERMAL:
			seed(doctype, "80mm")
		if main:
			choose_default(doctype, main)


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


def choose_default(doctype, print_format):
	"""Becomes the default only where nothing, or ERPNext's own stock format, is the default now."""
	current = frappe.get_meta(doctype).default_print_format
	if current and current != "Standard":
		row = frappe.db.get_value("Print Format", current, ["standard", "module"], as_dict=True)
		if row and current != print_format and not (row.standard == "Yes" and row.module and frappe.db.get_value("Module Def", row.module, "app_name") in ("erpnext", "frappe")):
			return
	make_default(doctype, print_format)


def before_uninstall():
	"""Leaves every design behind as an ordinary Print Format with the same name, so users go on printing as before.

	Everything is prepared first. If one design could not be converted the removal stops and nothing is lost.
	"""
	keep = []
	for name in frappe.get_all(DT, filters={"only_company": ["is", "not set"]}, order_by="creation asc", pluck="name"):
		doc = frappe.get_doc(DT, name)
		keep.append((name, doc.document_type, native_html(doc), not doc.published))
	# a company's own layout is used inside the general one; it also gets a print format to choose by hand
	for name in frappe.get_all(DT, filters={"only_company": ["is", "set"]}, order_by="creation asc", pluck="name"):
		doc = frappe.get_doc(DT, name)
		keep.append((name, doc.document_type, native_html(doc), not doc.published))
	for _name, _doctype, html, _draft in keep:
		validate_template(html)

	for name, doctype, html, draft in keep:
		if frappe.db.exists("Print Format", name):
			pf = frappe.get_doc("Print Format", name)
			if pf.module != "Green Print Studio":
				name = f"{name} (Green Print Studio)"
				pf = frappe.get_doc("Print Format", name) if frappe.db.exists("Print Format", name) else frappe.new_doc("Print Format")
		else:
			pf = frappe.new_doc("Print Format")
		pf.update(
			{
				"doc_type": doctype,
				"module": native_module(doctype),
				"custom_format": 1,
				"print_format_type": "Jinja",
				"standard": "No",
				"disabled": 1 if draft else 0,
				"html": html,
			}
		)
		pf.insert(ignore_permissions=True, set_name=name) if pf.is_new() else pf.save(ignore_permissions=True)
		print(f"Green Print Studio: {name} stays as an ERPNext Print Format")

	if frappe.db.get_value("Workspace", WORKSPACE, "module") == "Green Print Studio":
		frappe.delete_doc("Workspace", WORKSPACE, ignore_permissions=True, force=True)
	frappe.db.delete("DefaultValue", {"defkey": OLD_DEFAULTS})


def take_back():
	"""After a new installation: designs left behind by an earlier removal open in the Studio again."""
	for name in frappe.get_all("Print Format", filters={"standard": "No", "custom_format": 1, "html": ["like", "{#GREEN-PRINT-STUDIO %"]}, order_by="creation asc", pluck="name"):
		pf = frappe.get_doc("Print Format", name)
		info = native.unpack(pf.html)
		if not info or info["doctype"] not in PROFILES:
			continue  # changed by hand since: it stays an ordinary print format
		for row in info["layouts"]:
			if frappe.db.exists(DT, row["title"]) or (row["company"] and not frappe.db.exists("Company", row["company"])):
				continue
			doc = frappe.new_doc(DT)
			doc.update(
				{
					"title": row["title"], "document_type": info["doctype"], "only_company": row["company"], "paper": row["paper"], "is_standard": row["standard"],
					"draft": row["draft"], "published": row["published"], "history": row["history"],
				}
			)  # fmt: skip
			if row["published"]:
				doc.published_on, doc.published_by = pf.modified, frappe.session.user
			doc.flags.taking_back = True
			doc.insert(ignore_permissions=True)
		first = info["layouts"][0]
		if first["company"] or not first["published"]:
			frappe.delete_doc("Print Format", name, ignore_permissions=True, force=True)
		elif first["title"] == name:
			pf.db_set("module", "Green Print Studio")
			frappe.db.set_value(DT, name, "print_format", ensure_print_format(frappe.get_doc(DT, name)))
