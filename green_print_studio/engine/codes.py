"""Codes (placeholders) such as {{ doc.customer_name }}.

Text blocks accept only plain look-ups, never real Jinja, so a layout can not run code or read other tables.
The same module builds the Code List: which code prints which text, and where it can be used.
"""

import html
import re

import frappe
from frappe.utils import cint, cstr, flt, formatdate, now_datetime

from green_print_studio.engine.context import format_value
from green_print_studio.engine.labels import LABELS, LANGS, PROFILES
from green_print_studio.engine.layout import BLOCKS
from green_print_studio.engine.table import texts


def escape_html(value):
	return html.escape(html.unescape(cstr(value)))


CODE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*(?:\[\d{1,3}\])?(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)\s*\}\}")
PART = re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)(?:\[(\d+)\])?(?:\.([a-zA-Z_][a-zA-Z0-9_]*))?$")
DOC_CHILD = re.compile(r"\{\{\s*doc\.([a-zA-Z_][a-zA-Z0-9_]*)\[(\d{1,3})\]\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")

NO_VALUE = {
	"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Image", "Fold", "Heading",
	"Table", "Table MultiSelect", "Password", "Signature", "Geolocation", "JSON", "Code",
}  # fmt: skip

# never printable, whatever the field type: keys and tokens other apps keep on Company
SECRET = re.compile(r"secret|token|passw|private|certificate|csid|_key$|^key$|csr|otp|pin_code_hash", re.I)

SPECIAL = {
	"title": ("Document title", "Title of the print, for example Tax Invoice"),
	"title_second": ("Document title in the second language", ""),
	"company_name": ("Company name", ""),
	"company_name_ar": ("Company name in Arabic", ""),
	"company_address": ("Company address", ""),
	"company_vat": ("Company VAT / Tax No", ""),
	"company_cr": ("Company CR No", ""),
	"party_name": ("Customer / Supplier name", ""),
	"party_address": ("Customer / Supplier address", ""),
	"party_vat": ("Customer / Supplier VAT / Tax No", ""),
	"party_phone": ("Customer / Supplier mobile", ""),
	"net_total": ("Total before tax", ""),
	"total_before_vat": ("Total before VAT, with freight and other charges", ""),
	"vat_total": ("Total VAT / Tax", ""),
	"total_tax": ("All taxes and charges, with freight", ""),
	"grand_total": ("Final total", ""),
	"paid": ("Paid so far", ""),
	"balance": ("Balance due", ""),
	"currency": ("Currency", ""),
	"amount_in_words": ("Amount in words (English)", ""),
	"amount_in_words_ar": ("Amount in words (Arabic)", ""),
	"total_qty": ("Total quantity", ""),
	"items_count": ("Number of items", ""),
	"bank_name": ("Bank name", ""),
	"bank_account_name": ("Bank account name", ""),
	"bank_account_no": ("Bank account no", ""),
	"iban": ("IBAN", ""),
	"issued_by": ("User who made the voucher", ""),
	"today": ("Today's date", ""),
	"now": ("Date and time of printing", ""),
}

# worked out per line, for a Table row that repeats for every item and for Text columns
LINE = {
	"line_no": "Line number",
	"vat_percent": "VAT / Tax %",
	"vat_amount": "VAT / Tax amount",
	"total_with_vat": "Total with tax",
}
LEDGER = {"account": "Account", "description": "Description", "debit": "Debit", "credit": "Credit"}


def line_value(name, data, row):
	if name == "line_no":
		return cstr(next((n for n, r in enumerate(data.rows(), start=1) if r is row), row.get("idx") or ""))
	if data.kind in ("payment", "journal"):
		if name in ("debit", "credit"):
			return data.money(row.get(name)) if flt(row.get(name)) else ""
		return cstr(row.get(name)) if name in LEDGER else None
	if name in LINE:
		rate, amount = data.item_tax.get(row.get("name") or row.get("idx"), (0, 0))
		if name == "vat_percent":
			return f"{rate:g}%"
		return data.money(amount if name == "vat_amount" else flt(row.get("net_amount")) + amount)
	if not row.get("doctype") and isinstance(row.get(name), (int, float)):  # the made-up sample voucher
		return data.money(row.get(name)) if name in ("rate", "amount", "net_rate", "net_amount") else format_value(frappe._dict(fieldtype="Float"), row.get(name), data)
	return None


def special(name, data):
	doc = data.doc
	if name == "title":
		return data.title[0]
	if name == "title_second":
		pos = LANGS.get(data.lang)
		return data.title[pos] if pos else ""
	if name in ("company_name", "company_name_ar", "company_address", "company_vat", "company_cr"):
		key = {"company_name": "name", "company_name_ar": "arabic"}.get(name, name.replace("company_", ""))
		value = data.company[key]
		return "\n".join(value) if isinstance(value, list) else value
	if name.startswith("party_"):
		value = data.party[name[6:]]
		return "\n".join(value) if isinstance(value, list) else value
	if name == "net_total":
		return data.money(doc.get("net_total"))
	if name == "vat_total":
		return data.money(data.vat_total)
	if name == "total_before_vat":
		return data.money(flt(doc.get("net_total")) + data.total_tax - data.vat_total)
	if name == "total_tax":
		return data.money(data.total_tax)
	if name == "grand_total":
		return data.money(data.grand)
	if name in ("balance", "paid"):
		order = data.doctype == "Sales Order"
		left = data.grand - flt(doc.get("advance_paid")) if order else flt(doc.get("outstanding_amount"))
		return data.money(left if name == "balance" else data.grand - left)
	if name == "currency":
		return data.currency
	if name == "amount_in_words":
		return data.words()[0]
	if name == "amount_in_words_ar":
		from green_print_studio.engine.context import arabic_words

		return arabic_words(data.grand, data.currency) if data.grand else ""
	if name == "total_qty":
		return data.totals()[0][1] if data.kind == "qty" else format_value(frappe._dict(fieldtype="Float"), doc.get("total_qty"), data)
	if name == "items_count":
		return cstr(len(data.rows()))
	if name in ("bank_name", "bank_account_name", "bank_account_no", "iban"):
		return cstr((data.bank or {}).get({"bank_name": "bank", "bank_account_name": "account_name"}.get(name, name)))
	if name == "issued_by":
		return data.user
	if name == "today":
		return formatdate()
	if name == "now":
		return frappe.utils.format_datetime(now_datetime())
	return None


def lookup(path, data, row=None):
	"""Plain text for one code, or None when the code does not exist."""
	match = PART.match(path)
	if not match:
		return None
	root, index, field = match.groups()
	if not field:
		if root in SPECIAL:
			return special(root, data)
		return _read(data.doc, root, data)
	if index is not None:  # a child table row: taxes[0].rate
		rows = data.doc.get(root) or []
		return _read(rows[cint(index)], field, data) if isinstance(rows, list) and cint(index) < len(rows) else ""
	if root == "doc":
		return _read(data.doc, field, data)
	if root in ("item", "row"):
		if row is None:
			return ""
		ready = line_value(field, data, row)
		return _read(row, field, data) if ready is None else ready
	if root == "company":
		return _read(data.company_doc, field, data)
	if root in ("party", "customer", "supplier"):
		return _read(data.party_doc, field, data)
	return None


def _read(source, field, data):
	doctype = source.get("doctype")
	df = None
	if doctype:
		meta = frappe.get_meta(doctype)
		df = meta.get_field(field)
		if (df and df.fieldtype in NO_VALUE) or SECRET.search(field):
			return None
		if not df and field not in ("name", "owner", "creation", "modified", "idx", "docstatus"):
			return None
		if field in ("creation", "modified"):
			df = frappe._dict(fieldtype="Datetime")
	value = source.get(field)
	return None if isinstance(value, (list, dict)) else format_value(df, value, data)


def fill(text, data, row=None):
	"""Replaces the codes in `text` and returns safe HTML. An unknown code stays visible so the mistake is seen."""
	text = DOC_CHILD.sub(r"{{ \1[\2].\3 }}", cstr(text))
	out, last = [], 0
	for match in CODE.finditer(text):
		out.append(escape_html(text[last : match.start()]))
		value = lookup(match.group(1), data, row)
		out.append(escape_html(match.group(0) if value is None else cstr(value)))
		last = match.end()
	out.append(escape_html(text[last:]))
	return "".join(out).replace("\n", "<br>")


# ---- Code List ---------------------------------------------------------------------------------


def _fields(doctype):
	"""(fieldname, label, type) of every field that can be printed, custom fields included."""
	for df in frappe.get_meta(doctype).fields:
		if df.fieldtype in NO_VALUE or not df.label:
			continue
		if df.permlevel or SECRET.search(df.fieldname) or cint(df.get("print_hide")) and df.fieldtype == "Check":
			continue
		yield df


def code_list(doctype, data=None):
	"""Groups for the Code List screen: [{key, title, where, rows: [{label, code, native, type, value, custom}]}]"""
	doc = data.doc if data else None
	profile = PROFILES[doctype]

	def value_of(path, row=None):
		if not data:
			return ""
		try:
			return cstr(lookup(path, data, row) or "")[:120]
		except Exception:
			return ""

	groups = [
		{
			"key": "ready",
			"title": "Ready-made codes",
			"where": "Text, Terms and Title blocks. Worked out by Green Print Studio",
			"rows": [
				_entry(label, name, f'{{{{ green_value(doc, "{name}") }}}}', "Ready", value_of(name), help=note)
				for name, (label, note) in SPECIAL.items()
				if not (profile["kind"] in ("payment", "journal") and name in ("net_total", "total_tax", "vat_total", "total_before_vat", "balance", "paid", "total_qty"))
				and not (profile["kind"] == "journal" and name.startswith("party_"))
			],
		},
		{
			"key": "doc",
			"title": doctype,
			"where": "Any Field, Number and Dates, Text, Terms and Title blocks",
			"rows": [_entry(f"{doctype} number", "doc.name", "{{ doc.name }}", "Data", value_of("doc.name"), field="name")]
			+ [
				_entry(df.label, f"doc.{df.fieldname}", f"{{{{ {_native('doc', df)} }}}}", df.fieldtype, value_of(f"doc.{df.fieldname}"), df)
				for df in _fields(doctype)
			],
		},
	]

	main = {"items": "items", "qty": "items", "journal": "accounts"}.get(profile["kind"])
	for table in frappe.get_meta(doctype).get_table_fields():
		if table.fieldtype != "Table" or (cint(table.hidden) and table.fieldname != "item_wise_tax_details"):
			continue
		rows = (doc.get(table.fieldname) or []) if doc else []
		first = rows[0] if rows else None
		is_main = table.fieldname == main
		entries = []
		for df in _fields(table.options):
			value = ""
			if first is not None:
				value = cstr(format_value(df, first.get(df.fieldname), data))[:120]
			entries.append(
				_entry(
					df.label,
					f"item.{df.fieldname}" if is_main else f"{table.fieldname}[0].{df.fieldname}",
					f"{{{{ {_native('row', df)} }}}}",
					df.fieldtype,
					value,
					df,
				)
			)
		groups.append(
			{
				"key": table.fieldname,
				"title": f"{table.label or table.fieldname} (table)",
				"where": "Items Table block, or a Table row that repeats for every item"
				if is_main
				else "Text, Terms and Title blocks. [0] is the first line, [1] the second",
				"loop": f"{{% for row in doc.{table.fieldname} %}} ... {{% endfor %}}",
				"main": is_main,
				"rows": entries,
			}
		)

	names = LEDGER if profile["kind"] in ("payment", "journal") else LINE if profile["kind"] == "items" else {}
	first = (data.rows() or [None])[0] if data else None
	groups.insert(
		1,
		{
			"key": "line",
			"title": "Every line, ready-made",
			"where": "Table block: a row that repeats for every item",
			"line": True,
			"rows": [_entry(text, f"item.{name}", "", "Ready", value_of(f"item.{name}", first)) for name, text in {"line_no": "Line number", **names}.items()],
		},
	)
	groups.append(_linked("company", "Company", "Company", value_of))
	if profile["side"] or doctype == "Payment Entry":
		kind = data.party_link[0] if data and data.party_link[0] else profile["side"] or "Customer"
		groups.append(_linked("party", kind, kind, value_of))
	return groups


def _linked(root, title, doctype, value_of):
	link = {"Company": 'doc.company'}.get(doctype, "doc.party" if doctype not in ("Customer", "Supplier") else f"doc.{doctype.lower()}")
	return {
		"key": root,
		"title": f"{title} record",
		"where": "Text, Terms and Title blocks",
		"rows": [
			_entry(
				df.label,
				f"{root}.{df.fieldname}",
				f'{{{{ frappe.db.get_value("{doctype}", {link}, "{df.fieldname}") }}}}',
				df.fieldtype,
				value_of(f"{root}.{df.fieldname}"),
				df,
			)
			for df in _fields(doctype)
		],
	}


def _native(root, df):
	if df.fieldtype in ("Currency", "Date", "Datetime", "Float", "Percent"):
		return f'{root}.get_formatted("{df.fieldname}"{", doc" if root == "row" else ""})'
	return f"{root}.{df.fieldname}"


def _entry(label, path, native, kind, value, df=None, field=None, help=""):
	return {
		"label": frappe._(label),
		"code": f"{{{{ {path} }}}}",
		"native": native,
		"type": kind,
		"value": value,
		"field": df.fieldname if df else field or path,
		"custom": 1 if df and cint(df.get("is_custom_field")) else 0,
		"help": help,
	}


def place_list(renderer):
	"""What is printed where in the open layout: block by block, with the code behind every text."""
	data, out = renderer.data, []
	doctype, kind = data.doctype, data.kind
	child = {"journal": "accounts"}.get(kind, "items")

	def add(block, text, code, value=""):
		out.append({"id": block["id"], "place": BLOCKS[block["t"]], "text": text, "code": code, "value": cstr(value)[:120]})

	def field_label(source, f):
		df = frappe.get_meta(source).get_field(f) if source else None
		return frappe._(df.label) if df and df.label else f

	for b in renderer.layout["blocks"]:
		t = b["t"]
		if t == "co":
			for f, text in (("company_name", "Company name"), ("company_name_ar", "Company name in Arabic"), ("company_address", "Address"), ("company_vat", "VAT / Tax No"), ("company_cr", "CR No")):
				add(b, text, f"{{{{ {f} }}}}", special(f, data))
		elif t == "logo":
			add(b, "Company logo", "{{ company.company_logo }}", b.get("url") or data.company.logo)
		elif t == "title":
			add(b, "Title", b.get("x") or "{{ title }}", data.title[0])
		elif t == "party" and kind != "journal":
			for f, text in (("party_name", "Name"), ("party_address", "Address"), ("party_vat", "VAT / Tax No"), ("party_phone", "Mobile")):
				add(b, text, f"{{{{ {f} }}}}", special(f, data))
		elif t == "party":
			add(b, "Remarks", "{{ doc.user_remark }}", data.remarks)
		elif t == "meta":
			fields = b["fields"] if b["own"] else [{"f": "name"}, {"f": data.profile["date"]}] + [{"f": f} for f in data.profile["meta"]]
			for c in fields:
				if c["f"] == "_text":
					add(b, c.get("l") or "Text", c.get("x") or "")
				else:
					add(b, c.get("l") or ("Number" if c["f"] == "name" else field_label(doctype, c["f"])), f"{{{{ doc.{c['f']} }}}}", lookup(f"doc.{c['f']}", data) or "")
		elif t == "items":
			meta = frappe.get_meta(doctype).get_field(child)
			names = {"_idx": ("Line number", "{{ item.idx }}"), "_item": ("Item name and detail", "{{ item.item_name }}"), "_vat": ("VAT / Tax amount", "ready column"), "_vat_rate": ("VAT / Tax %", "ready column"), "_total": ("Total with tax", "ready column")}
			row = (data.rows() or [None])[0]
			for c in b["cols"]:
				if c["f"] == "_text":
					add(b, c.get("l") or "Text column", c.get("x") or "")
				elif c["f"] in names:
					add(b, c.get("l") or names[c["f"]][0], names[c["f"]][1], row.get("item_name") if row and c["f"] == "_item" else "")
				elif c["f"] in ("account", "description", "debit", "credit"):
					value = row.get(c["f"]) if row else ""
					value = data.money(value) if c["f"] in ("debit", "credit") and value else value or ""
					add(b, c.get("l") or LABELS[c["f"]][0], f"{{{{ item.{c['f']} }}}}", value)
				else:
					value = format_value(frappe.get_meta(meta.options).get_field(c["f"]), row.get(c["f"]), data) if row and meta else ""
					add(b, c.get("l") or field_label(meta.options if meta else None, c["f"]), f"{{{{ item.{c['f']} }}}}", value)
		elif t == "totals":
			codes_ = {"total": "{{ doc.total }}", "discount": "{{ doc.discount_amount }}", "net_total": "{{ net_total }}", "grand_total": "{{ grand_total }}", "rounding": "{{ doc.rounding_adjustment }}", "balance": "{{ balance }}", "total_qty": "{{ total_qty }}"}
			taxes = 0
			for key, amount, _css in data.totals(b["show"]["paid"]):
				if isinstance(key, tuple):
					add(b, key[0].upper() + (key[1] if len(key) > 1 else "") if len(key) > 1 else key[0], f"{{{{ taxes[{taxes}].tax_amount }}}}", amount)
					taxes += 1
				else:
					add(b, key.replace("_", " ").capitalize(), codes_.get(key, "ready line"), amount)
		elif t == "words" and kind != "qty":
			english, second = data.words()
			add(b, "English", "{{ amount_in_words }}", english)
			if second:
				add(b, "Arabic", "{{ amount_in_words_ar }}", second)
		elif t == "bank":
			for f, text in (("bank_name", "Bank"), ("bank_account_no", "Account no"), ("iban", "IBAN")):
				add(b, text, f"{{{{ {f} }}}}", special(f, data))
		elif t == "qr":
			field = b.get("f") or next((f for f in ("green_zatca_qr", "fbr_invoice_number") if data.doc.get(f)), "green_zatca_qr / fbr_invoice_number")
			add(b, "QR", f"{{{{ doc.{field} }}}}" if "/" not in field else field, "QR" if data.qr(b.get("f")) else "")
		elif t == "field" and b.get("f"):
			add(b, b.get("lbl") or field_label(doctype, b["f"]), f"{{{{ doc.{b['f']} }}}}", lookup(f"doc.{b['f']}", data) or "")
		elif t == "table":
			first = (data.rows() or [None])[0]
			for i, j, cell in texts(b):
				if cell.get("x"):
					line = first if b["rows"][i].get("each") else None
					add(b, f"Row {i + 1}, column {j + 1}", cell["x"], html.unescape(fill(cell["x"], data, line).replace("<br>", " ")))
				if cell.get("img"):
					add(b, f"Row {i + 1}, column {j + 1}", f"Image: {cell['img']}")
		elif t == "text":
			add(b, "Your text", b.get("x") or "")
		elif t == "terms":
			add(b, "Terms", b.get("x") or "{{ doc.terms }}", lookup("doc.terms", data) or "")
		elif t == "sign":
			add(b, "Issued by", "{{ issued_by }}", data.user)
		elif t == "bar":
			add(b, "Barcode", f"{{{{ doc.{b.get('f') or 'name'} }}}}", data.doc.get(b.get("f") or "name"))
	return out

