"""Server side of the Studio screen."""

import json

import frappe
from frappe import _
from frappe.utils import cint, cstr, now_datetime

from green_print_studio.engine import codes
from green_print_studio.engine import layout as layouts
from green_print_studio.engine import native
from green_print_studio.engine import style
from green_print_studio.engine.labels import LABELS, PROFILES
from green_print_studio.engine.render import Renderer
from green_print_studio.engine.sample_doc import make as make_sample

ROLE = "Print Studio Manager"
DT = "Green Print Layout"
HISTORY = 10


def _guard():
	frappe.only_for(ROLE)


def has_app_permission():
	"""Shows the app icon only to people who may design prints."""
	return frappe.session.user == "Administrator" or ROLE in frappe.get_roles()


def _doctype(doctype):
	if doctype not in PROFILES or not frappe.db.exists("DocType", doctype):
		frappe.throw(_("{0} is not available in Green Print Studio").format(frappe.bold(cstr(doctype))))
	return doctype


# ---- printing ------------------------------------------------------------------------------------


def published_layout(name, doc):
	"""Published JSON for a print format. A layout made for the voucher's own company wins over the general one."""
	row = frappe.db.get_value(DT, name, ["published", "only_company", "document_type", "paper"], as_dict=True)
	if not row:
		return None
	data = row.published
	if not row.only_company and doc.get("company"):
		own = frappe.db.get_value(
			DT,
			{"document_type": row.document_type, "paper": row.paper, "only_company": doc.get("company"), "published": ["is", "set"]},
			"published",
			order_by="published_on desc",
		)
		data = own or data
	return layouts.clean(data, row.document_type) if data else None


# ---- opening the studio --------------------------------------------------------------------------


@frappe.whitelist()
def boot():
	_guard()
	return {
		"doctypes": [d for d in PROFILES if frappe.db.exists("DocType", d)],
		"designs": layouts.DESIGNS,
		"blocks": layouts.BLOCKS,
		"flags": layouts.FLAGS,
		"signers": {k: LABELS[k][0] for k in ("issued_by", "checked_by", "approved_by", "received_by")},
		"font_css": style.font_css(),
	}


@frappe.whitelist()
def get_layouts(doctype):
	_guard()
	_doctype(doctype)
	rows = frappe.get_all(
		DT,
		filters={"document_type": doctype},
		fields=["name", "only_company as company", "paper", "status", "published_on", "print_format"],
		order_by="is_standard desc, creation asc",
	)
	default = frappe.get_meta(doctype).default_print_format
	for row in rows:
		row.is_default = bool(row.print_format and row.print_format == default)
	return rows


@frappe.whitelist()
def get_layout(name):
	_guard()
	doc = frappe.get_doc(DT, name)
	return {
		"name": doc.name,
		"document_type": doc.document_type,
		"company": doc.only_company,
		"status": doc.status,
		"print_format": doc.print_format,
		"is_default": bool(doc.print_format) and frappe.get_meta(doc.document_type).default_print_format == doc.print_format,
		"layout": layouts.clean(doc.draft or doc.published, doc.document_type),
		"history": [{"on": h["on"], "by": h["by"]} for h in json.loads(doc.history or "[]")],
	}


@frappe.whitelist()
def get_sample(doctype, design="compact", paper="A4", color=None, lang="ar"):
	_guard()
	return layouts.sample(_doctype(doctype), design, paper, color or layouts.DEFAULT_COLOR, lang)


@frappe.whitelist()
def get_fields(doctype):
	"""Fields offered in the pickers: voucher fields and item columns."""
	_guard()
	_doctype(doctype)
	child = {"journal": "accounts", "payment": None}.get(PROFILES[doctype]["kind"], "items")
	table = child and frappe.get_meta(doctype).get_field(child)

	def pick(dt):
		return [{"f": df.fieldname, "l": _(df.label), "type": df.fieldtype} for df in codes._fields(dt)]

	columns = pick(table.options) if table else []
	if child is None:
		columns = [{"f": f, "l": LABELS[f][0], "type": "Data"} for f in ("account", "description", "debit", "credit")]
	elif child == "accounts":
		columns = [{"f": "description", "l": LABELS["description"][0], "type": "Data"}, *columns]
	return {"fields": [{"f": "name", "l": _("Number"), "type": "Data"}, *pick(doctype)], "columns": columns}


# ---- preview -------------------------------------------------------------------------------------


def _voucher(doctype, docname=None):
	"""The chosen voucher, else the newest one, else a made-up sample."""
	if not docname:
		rows = frappe.get_list(doctype, filters={"docstatus": ["<", 2]}, order_by="docstatus desc, creation desc", limit=1, pluck="name")
		docname = rows[0] if rows else None
	if not docname:
		return make_sample(doctype)
	doc = frappe.get_doc(doctype, docname)
	doc.check_permission("print")
	return doc


@frappe.whitelist()
def preview(doctype, layout, docname=None):
	_guard()
	doc = _voucher(_doctype(doctype), docname)
	data = layouts.clean(layout, doctype)
	return {
		"html": Renderer(data, doc, edit=True).body(),
		"css": style.css(data),
		"layout": data,
		"docname": None if doc.get("_sample") else doc.name,
		"missing": layouts.missing_for_tax(data, doctype),
	}


@frappe.whitelist()
def get_codes(doctype, layout=None, docname=None):
	"""Everything for the Code List tab."""
	_guard()
	doc = _voucher(_doctype(doctype), docname)
	data = layouts.clean(layout, doctype) if layout else layouts.sample(doctype)
	renderer = Renderer(data, doc)
	return {
		"docname": None if doc.get("_sample") else doc.name,
		"places": codes.place_list(renderer),
		"groups": codes.code_list(doctype, renderer.data),
	}


@frappe.whitelist(methods=["POST"])
def test_pdf(doctype, layout, docname=None):
	"""PDF of what is on the screen. Nothing is saved."""
	_guard()
	from frappe.utils.pdf import get_pdf

	from green_print_studio.engine.render import page

	doc = _voucher(_doctype(doctype), docname)
	html = page(layouts.clean(layout, doctype), doc, print_settings=frappe.get_cached_doc("Print Settings").as_dict())
	html = f'<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><div class="print-format">{html}</div></body></html>'
	frappe.local.response.filename = f"{frappe.scrub(doctype)}_test.pdf"
	frappe.local.response.filecontent = get_pdf(html)
	frappe.local.response.type = "pdf"


# ---- saving --------------------------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def create(doctype, title, layout, company=None):
	_guard()
	doc = frappe.new_doc(DT)
	doc.title = cstr(title).strip()
	doc.document_type = _doctype(doctype)
	doc.only_company = company or None
	data = layouts.clean(layout, doctype)
	doc.paper = data["paper"]
	doc.draft = json.dumps(data)
	doc.insert(ignore_permissions=True)
	return get_layout(doc.name)


@frappe.whitelist(methods=["POST"])
def save_draft(name, layout):
	_guard()
	doc = frappe.get_doc(DT, name)
	data = layouts.clean(layout, doc.document_type)
	doc.draft = json.dumps(data)
	doc.paper = data["paper"]
	doc.save(ignore_permissions=True)
	return get_layout(name)


@frappe.whitelist(methods=["POST"])
def publish(name, layout=None):
	_guard()
	doc = frappe.get_doc(DT, name)
	if layout:
		doc.draft = json.dumps(layouts.clean(layout, doc.document_type))
	publish_doc(doc)
	return get_layout(name)


def publish_doc(doc):
	data = layouts.clean(doc.draft or doc.published, doc.document_type)
	if not data["blocks"]:
		frappe.throw(_("The paper is empty. Add at least one block before publishing."))
	if doc.published and doc.published != json.dumps(data):
		history = json.loads(doc.history or "[]")
		history.insert(0, {"on": cstr(doc.published_on)[:19], "by": doc.published_by, "layout": json.loads(doc.published)})
		doc.history = json.dumps(history[:HISTORY])
	doc.paper = data["paper"]
	doc.draft = doc.published = json.dumps(data)
	doc.published_on = now_datetime()
	doc.published_by = frappe.session.user
	if not doc.only_company:
		doc.print_format = ensure_print_format(doc)
	doc.save(ignore_permissions=True)
	frappe.clear_cache(doctype=doc.document_type)


@frappe.whitelist()
def get_version(name, index):
	"""An older published version, to open on the screen. Nothing is saved here."""
	_guard()
	doc = frappe.get_doc(DT, name)
	history = json.loads(doc.history or "[]")
	if not 0 <= cint(index) < len(history):
		frappe.throw(_("This version no longer exists."))
	return layouts.clean(history[cint(index)]["layout"], doc.document_type)


@frappe.whitelist(methods=["POST"])
def delete(name):
	_guard()
	frappe.delete_doc(DT, name, ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def set_default(name):
	_guard()
	doc = frappe.get_doc(DT, name)
	if not doc.print_format:
		frappe.throw(_("Publish the layout first. Layouts made for one company are used automatically and can not be the default."))
	make_default(doc.document_type, doc.print_format)
	return get_layout(name)


# ---- native print format -------------------------------------------------------------------------


def native_html(doc):
	"""The layout as a complete ERPNext Print Format that works without this app. See engine/native.py"""
	rows = [doc]
	if not doc.only_company:
		rows += [
			frappe.get_doc(DT, name)
			for name in frappe.get_all(
				DT,
				filters={"document_type": doc.document_type, "paper": doc.paper, "only_company": ["is", "set"], "published": ["is", "set"]},
				order_by="published_on asc",
				pluck="name",
			)
		]
	companies = {r.only_company: layouts.clean(r.published, r.document_type) for r in rows[1:]}
	html = native.template(doc.document_type, layouts.clean(doc.published or doc.draft, doc.document_type), companies)
	return native.pack(
		html,
		{
			"doctype": doc.document_type,
			"layouts": [
				{"title": r.name, "company": r.only_company, "paper": r.paper, "standard": r.is_standard, "draft": r.draft, "published": r.published, "history": r.history}
				for r in rows
			],
		},
	)


def native_module(doctype):
	"""Module of the document itself: records of this app's own module go when the app goes."""
	return frappe.db.get_value("DocType", doctype, "module")


@frappe.whitelist(methods=["POST"])
def save_native(name, title):
	"""A copy of the published design as an ordinary ERPNext Print Format."""
	_guard()
	doc = frappe.get_doc(DT, name)
	title = cstr(title).strip()
	if not doc.published:
		frappe.throw(_("Publish the layout first."))
	if not title or frappe.db.exists("Print Format", title):
		frappe.throw(_("A Print Format named {0} already exists. Please choose another name.").format(frappe.bold(title)))
	pf = frappe.new_doc("Print Format")
	pf.update(
		{
			"doc_type": doc.document_type,
			"module": native_module(doc.document_type),
			"custom_format": 1,
			"print_format_type": "Jinja",
			"standard": "No",
			# a copy is only a print, not something the Studio opens again
			"html": native.MARK.sub("", native_html(doc)).lstrip("\n"),
		}
	)
	pf.insert(ignore_permissions=True, set_name=title)
	return pf.name


def ensure_print_format(doc):
	"""The one-line Print Format that shows the layout in ERPNext's own Print screen."""
	name = doc.name
	html = f'{{{{ green_print(doc, "{name}", letter_head, footer, no_letterhead, print_settings) }}}}'
	if frappe.db.exists("Print Format", name):
		pf = frappe.get_doc("Print Format", name)
		if pf.module != "Green Print Studio":
			frappe.throw(_("A Print Format named {0} already exists. Please choose another name.").format(frappe.bold(name)))
		if pf.html == html and pf.doc_type == doc.document_type and not pf.disabled:
			return name
	else:
		pf = frappe.new_doc("Print Format")
		pf.name = name
	pf.update(
		{
			"doc_type": doc.document_type,
			"module": "Green Print Studio",
			"custom_format": 1,
			"print_format_type": "Jinja",
			"standard": "No",
			"disabled": 0,
			"html": html,
		}
	)
	pf.save(ignore_permissions=True) if not pf.is_new() else pf.insert(ignore_permissions=True, set_name=name)
	return name


def make_default(doctype, print_format):
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(doctype, None, "default_print_format", print_format, "Data", for_doctype=True, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype=doctype)
