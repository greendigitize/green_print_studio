"""Turns a layout into a complete ERPNext Print Format that needs nothing from this app.

The result is plain Jinja with ERPNext's own functions only. Print formats therefore stay, and keep printing the real
vouchers, after Green Print Studio is removed from the site. The layout itself travels along in a comment, so that the
Studio can open the design again when the app is installed later.
"""

import base64
import hashlib
import json
import os
import re

import frappe
from frappe.utils import cstr

from green_print_studio.engine import codes, qr, style, table, words_ar
from green_print_studio.engine.context import UNITS_AR
from green_print_studio.engine.labels import LABELS, LANGS, PROFILES, TITLES
from green_print_studio.engine.labels import bilingual as _bilingual
from green_print_studio.engine.labels import label as _label
from green_print_studio.engine.layout import fonts_used, is_free
from green_print_studio.engine.render import Renderer, arabic, escape_html, inline_image, keyed

MARK = re.compile(r"^\{#GREEN-PRINT-STUDIO ([A-Za-z0-9+/=]+) ([0-9a-f]{40})#\}")
TEXT_KINDS = ("Text Editor", "HTML Editor", "Small Text", "Text", "Long Text")


def label(*args):
	return arabic(_label(*args))


def bilingual(*args):
	return arabic(_bilingual(*args))


def q(value):
	"""A Jinja text literal."""
	return json.dumps(cstr(value), ensure_ascii=False)


def lit(html):
	"""Fixed HTML. Whatever looks like Jinja in it was typed by a user and must stay text."""
	html = arabic(html)
	return f"{{{{ {q(html)} }}}}" if re.search(r"\{[{%#]|[}%#]\}", html) else html


def constants():
	exp, log = qr._EXP[:255], qr._LOG
	fmt = qr._bch(0b01 << 3, 0x537, 15, 5) ^ 0x5412
	data = {
		"ecc": [[]] + [list(qr._ECC_L[v]) for v in range(1, 31)],
		"align": [[]] + [qr._ALIGN.get(v, []) for v in range(1, 31)],
		"exp": exp,
		"log": log,
		"xor": [a ^ b for a in range(16) for b in range(16)],
		"gen": {str(d): [log[g] for g in qr._rs_generator(d)[1:]] for d in sorted({v[0] for v in qr._ECC_L.values()})},
		"format": [fmt >> i & 1 for i in range(15)],
		"info": [[]] * 7 + [[qr._bch(v, 0x1F25, 18, 6) >> i & 1 for i in range(18)] for v in range(7, 31)],
	}
	arabic = {
		"u": words_ar.UNITS, "t": words_ar.TENS, "h": words_ar.HUNDREDS, "one": words_ar.SINGULAR, "two": words_ar.DUAL,
		"many": words_ar.PLURAL, "money": {k: list(v) for k, v in UNITS_AR.items()},
	}  # fmt: skip
	bars = {"ascii": "".join(chr(c) for c in range(32, 127)), "wide": list(qr._C128)}
	return data, arabic, bars


def _library():
	with open(os.path.join(os.path.dirname(__file__), "native.jinja"), encoding="utf-8") as f:
		return f.read()


class Native(Renderer):
	"""The same renderer, but every value is a piece of Jinja and every block is worked out once in front of the page."""

	def __init__(self, layout, doctype, prefix):
		super().__init__(layout, frappe._dict(doctype=doctype))
		self.doctype, self.prefix = doctype, prefix
		self.kind = self.data.kind
		self.profile = PROFILES[doctype]
		self.meta = frappe.get_meta(doctype)
		self.pre = []

	# ---- frame -------------------------------------------------------------------------------
	def body(self):
		# values are taken care of by the esc macro, fixed words by lit()
		return f'<div class="gps"><div class="fw">{self.free() if is_free(self.layout) else self.flow()}</div></div>'

	def L(self, key, br=False, suffix=""):
		return label(key, self.lang, br, suffix)

	def key(self, b):
		return f"{self.prefix}{b['id']}"

	def when(self, blocks, html):
		return f"{{% if {' or '.join(self.key(b) for b in blocks)} %}}{html}{{% endif %}}"

	def block(self, b, css="", place=""):
		key = self.key(b)
		html = getattr(self, "b_" + b["t"])(b)
		self.pre.append(f"{{%- set {key} -%}}{html}{{%- endset -%}}{{%- set {key} = {key}|trim -%}}{{%- if {key}[-4:] == '<br>' -%}}{{%- set {key} = {key}[:-4] -%}}{{%- endif -%}}\n")
		return self.when([b], self.wrap(b, f"{{{{ {key} }}}}", css, place))

	def filled(self, text, row=None):
		return self.fill(text, "row" if row else None)

	def tax_name(self, position):
		"""VAT / Tax / Sales Tax by the country of the company, chosen while printing."""
		names = {"pk": ("sales_tax", "ntn"), "vat": ("vat", "vat_no"), "tax": ("tax", "tax_no")}
		return {k: v[position] for k, v in names.items()}

	def by_country(self, position, br=False, mark=""):
		items = ", ".join(f"{q(k)}: {q(label(v, self.lang, br, mark))}" for k, v in self.tax_name(position).items())
		return f"{{{items}}}[LAND]"

	# ---- codes -------------------------------------------------------------------------------
	def source(self, field):
		df = self.meta.get_field(field)
		return f'fv(doc.get({q(field)}), {q(df.fieldtype if df else "")})'

	def code(self, path, row):
		"""Jinja expression of one code, or None when the code does not exist."""
		match = codes.PART.match(path)
		if not match:
			return None
		root, index, field = match.groups()
		if not field:
			return SPECIAL.get(root) or self.field_of("doc", self.doctype, root)
		if index is not None:
			df = self.meta.get_field(root)
			if not df or df.fieldtype != "Table":
				return '""'
			value = self.field_of("ROW", df.options, field)
			rows = f"(doc.get({q(root)}) or [])"
			return value and value.replace("ROW.get(", f"({rows}[{int(index)}] if {rows}|length > {int(index)} else {{}}).get(")
		if root == "doc":
			return self.field_of("doc", self.doctype, field)
		if root in ("item", "row"):
			return self.line(field) if row else '""'
		if root == "company":
			return self.field_of("CO", "Company", field)
		if root in ("party", "customer", "supplier"):
			side = "Customer" if root == "customer" else "Supplier" if root == "supplier" else self.profile["side"] or "Customer"
			return self.field_of("PARTY", side, field)
		return None

	def field_of(self, name, doctype, field):
		df = frappe.get_meta(doctype).get_field(field)
		if (df and df.fieldtype in codes.NO_VALUE) or codes.SECRET.search(field):
			return None
		if not df and field not in ("name", "owner", "creation", "modified", "idx", "docstatus"):
			return None
		kind = df.fieldtype if df else "Datetime" if field in ("creation", "modified") else ""
		return f"fv({name}.get({q(field)}), {q(kind)})"

	def line(self, field):
		if field == "line_no":
			return "loop.index"
		if self.kind in ("payment", "journal"):
			if field in ("debit", "credit"):
				return f"(mny(row.{field}) if row.{field} else '')"
			if field in codes.LEDGER:
				return f"txt(row.{field})"
			return self.field_of("row", "Journal Entry Account", field) if self.kind == "journal" else None
		if field in codes.LINE:
			return {"vat_percent": "pct(tx[0]) ~ '%'", "vat_amount": "mny(tx[1])", "total_with_vat": "mny((row.get('net_amount') or 0) + tx[1])"}[field]
		return self.field_of("row", self.meta.get_field("items").options, field)

	def fill(self, text, row=None):
		text = codes.DOC_CHILD.sub(r"{{ \1[\2].\3 }}", cstr(text))
		out, last = [], 0
		for match in codes.CODE.finditer(text):
			out.append(lit(escape_html(text[last : match.start()])))
			value = self.code(match.group(1), row)
			out.append(lit(escape_html(match.group(0))) if value is None else f"{{{{ {value} }}}}")
			last = match.end()
		out.append(lit(escape_html(text[last:])))
		return "".join(out).replace("\n", "<br>")

	# ---- blocks ------------------------------------------------------------------------------
	def shown(self, test, html):
		return f"{{% if {test} %}}{html}{{% endif %}}"

	def b_co(self, b):
		show, rows = b["show"], []
		P = lambda key, html: self.piece(b, key, html)  # noqa: E731
		vat, cr = P("vat_l", "{{ " + self.by_country(1) + " }}"), P("cr_l", self.L("cr_no"))
		test = lambda key: "true" if self.written(b, key) else f"C.{key}"  # noqa: E731
		on = lambda key: show[key] and not self.gone(b, key)  # noqa: E731
		if on("address"):
			rows.append(self.shown(test("address"), P("address", "{{ C.address }}") + "<br>"))
		for key in ("phone", "email", "website"):
			if on(key):
				rows.append(self.shown(test(key), P(key, f"{{{{ esc(C.{key}) }}}}") + "<br>"))
		if on("vat"):
			rows.append(self.shown(test("vat"), f"{vat} {P('vat', '{{ esc(C.vat) }}')}<br>"))
		if on("cr"):
			rows.append(self.shown(test("cr"), f"{cr} {P('cr', '{{ esc(C.cr) }}')}"))
		name = "" if self.gone(b, "name") else f'<div class="co">{P("name", "{{ esc(C.name) }}")}</div>'
		if show["arabic"] and self.lang == "ar" and not self.gone(b, "arabic"):
			name += self.shown(test("arabic"), f'<div class="co2 ar" dir="rtl" style="text-align:{b["al"] or "left"}!important">{P("arabic", "{{ esc(C.arabic) }}")}</div>')
		short = (self.shown(test("vat"), f'<span class="lb">{vat}</span> {P("vat", "{{ esc(C.vat) }}")}<br>') if on("vat") else "") + (
			self.shown(test("cr"), f'<span class="lb">{cr}</span> {P("cr", "{{ esc(C.cr) }}")}') if on("cr") else ""
		)
		return f'{{% if HEAD %}}{short}{{% else %}}{name}<div class="lb">{"".join(rows)}</div>{{% endif %}}'

	def b_logo(self, b):
		size = f'style="height:{b["h"]}px!important" alt=""'
		if b.get("url"):
			return f'<img src="{lit(escape_html(inline_image(b["url"])))}" {size}>'
		return self.shown("CO.get('company_logo')", f"<img src=\"{{{{ CO.get('company_logo')|e }}}}\" {size}>")

	def b_title(self, b):
		mark = "".join(
			f'{{% if doc.docstatus == {n} %}}<div><span class="mark">{self.L(k)}</span></div>{{% endif %}}' for n, k in ((2, "cancelled"), (0, "draft"))
		)
		return f'{mark}<div class="ti"><span class="tt">{self.piece(b, "x", self.fill(b["x"]) if b.get("x") else "{{ TITLE[1] }}")}</span></div>'

	def b_party(self, b):
		P = lambda key, html: self.piece(b, key, html)  # noqa: E731
		test = lambda key: "true" if self.written(b, key) else f"B.{key}"  # noqa: E731
		if self.kind == "journal":
			return self.shown("true" if self.written(b, "remark") else "REMARK", f'<span class="lb">{self.caption(b, "remarks")}</span><br>{P("remark", "{{ txt(REMARK) }}")}')
		show = b["show"]
		rows = [] if self.gone(b, "name") else [f'<b>{P("name", "{{ esc(B.name) }}")}</b><br>']
		for key in ("contact", "address", "phone", "email"):
			if show[key] and not self.gone(b, key):
				rows.append(self.shown(test(key), P(key, f"{{{{ {'B.address' if key == 'address' else f'esc(B.{key})'} }}}}") + "<br>"))
		if show["vat"] and not self.gone(b, "vat"):
			rows.append(self.shown(test("vat"), f'<span class="lb">{P("vat_l", "{{ " + self.by_country(1) + " }}")}</span> {P("vat", "{{ esc(B.vat) }}")}<br>'))
		if show["shipping"] and not self.gone(b, "shipping"):
			rows.append(self.shown(test("shipping"), f'<span class="lb">{P("ship_l", self.L("deliver_to"))}</span><br>{P("shipping", "{{ B.shipping }}")}'))
		if self.doctype == "Payment Entry" and not b.get("lbl"):
			head = "{% if doc.payment_type == 'Receive' %}" + self.L("received_from") + "{% elif doc.payment_type == 'Pay' %}" + self.L("paid_to") + "{% else %}" + self.L("party") + "{% endif %}"
			head = P("lbl", head)
		else:
			head = self.caption(b, self.profile["party"])
		return self.shown("B.name", f'<span class="lb">{head}</span><br>{"".join(rows)}')

	def b_meta(self, b):
		date = self.profile["date"]
		fields = b["fields"] if b["own"] else [{"f": "name"}, {"f": date}] + [{"f": f} for f in self.profile["meta"]]
		rows = []
		for f, key, col in keyed(fields):
			if self.gone(b, f"v_{key}") and self.gone(b, f"l_{key}"):
				continue
			df = self.meta.get_field(f)
			value = self.fill(col.get("x")) if f == "_text" else f"{{{{ {self.source(f)} }}}}"
			if col.get("l"):
				name = lit(escape_html(col["l"]))
			else:
				name = self.L("number") if f == "name" else self.L("date") if f == date else self.L(f) if f in LABELS else lit(escape_html(frappe._(df.label) if df and df.label else f))
			row = f'<tr><td class="lb">{self.piece(b, f"l_{key}", name)}</td><td class="v">{self.piece(b, f"v_{key}", value)}</td></tr>'
			rows.append(row if f == "_text" or self.written(b, f"v_{key}") else self.shown(f"doc.get({q(f)})", row))
		return f'<table class="kv"><tbody>{"".join(rows)}</tbody></table>' if rows else ""

	def b_items(self, b):
		if self.thermal and self.kind in ("items", "qty"):
			html = self.native_thermal()
		else:
			html = self.native_table(b)
		if self.doctype == "Payment Entry" and b["show"]["refs"]:
			html += self.shown("doc.get('references')", self.native_references())
		return html

	def loop(self, html):
		return f"{{% for row in ROWS %}}{{% set tx = TX.get(row.get('name') or row.get('idx'), [0, 0]) %}}{html}{{% endfor %}}"

	def native_table(self, b):
		cols = b["cols"]
		meta = frappe.get_meta(self.meta.get_field("items").options) if self.kind in ("items", "qty") else frappe.get_meta("Journal Entry Account") if self.kind == "journal" else None
		head, cells = [], []
		for n, (f, key, col) in enumerate(keyed(cols)):
			df = meta.get_field(f) if meta and not f.startswith("_") else None
			numeric = f in ("_vat", "_vat_rate", "_total", "debit", "credit") or (df and df.fieldtype in ("Currency", "Float", "Int", "Percent"))
			if col.get("l"):
				name = lit(escape_html(col["l"]))
			elif f == "_vat":
				name = "{{ " + self.by_country(0, True, "§") + "|replace('§', RATE) }}"
			elif f in ("_item", "_vat_rate", "_total"):
				name = self.L({"_item": "item", "_vat_rate": "vat_rate", "_total": "total_incl"}[f], True)
			elif f == "_idx":
				name = "#"
			elif f in LABELS:
				name = self.L(f, True)
			else:
				name = lit(escape_html(frappe._(df.label) if df and df.label else "" if f == "_text" else f))
			css = " ".join(x for x in ("r" if numeric else "", "first" if not n else "", "last" if n == len(cols) - 1 else "") if x)
			width = f' style="width:{col["w"]:g}%!important"' if col.get("w") else ' style="width:26px!important"' if f == "_idx" else ""
			head.append(f'<th class="{css}"{width}>{self.piece(b, f"h_{key}", name)}</th>')
			cells.append(f'<td class="{"r n" if numeric else ""}">{self.piece(b, f"c_{key}", self.native_cell(f, df, col, b), row="row")}</td>')
		body = self.loop(f"<tr class=\"{{{{ 'alt' if loop.index is even }}}}\">{''.join(cells)}</tr>")
		return f'<table class="it"><thead><tr>{"".join(head)}</tr></thead><tbody>{body}</tbody></table>'

	def native_cell(self, f, df, col, b):
		if f == "_text":
			return self.fill(col.get("x"), "row")
		if f == "_item":
			html = "{{ esc(row.get('item_name') or row.get('item_code')) }}"
			if b["show"]["code"]:
				html = "{% if row.get('item_code') and row.get('item_code') != row.get('item_name') %}<span class=\"ds\">{{ esc(row.get('item_code')) }}</span><br>{% endif %}" + html
			if b["show"]["image"]:
				html = "{% if row.get('image') %}<img src=\"{{ row.get('image')|e }}\" style=\"height:34px!important;float:left;margin-right:7px\" alt=\"\">{% endif %}" + html
			if b["show"]["desc"]:
				html += "{% set ds = lns(row.get('description')) %}{% if ds and ds != esc(row.get('item_name')) and ds != esc(row.get('item_code')) %}<br><span class=\"ds\">{{ ds }}</span>{% endif %}"
			return html
		if df and df.fieldtype == "Attach Image":
			return f"{{% if row.get({q(f)}) %}}<img src=\"{{{{ row.get({q(f)})|e }}}}\" style=\"height:34px!important\" alt=\"\">{{% endif %}}"
		name = {"_idx": "line_no", "_vat": "vat_amount", "_vat_rate": "vat_percent", "_total": "total_with_vat"}.get(f, f)
		return f"{{{{ {self.line(name) or q('')} }}}}"

	def native_thermal(self):
		price = " x {{ mny(row.get('rate')) }}" if self.kind == "items" else ""
		amount = "<br>{{ mny(row.get('amount')) }}" if self.kind == "items" else ""
		return '<table class="it"><tbody>' + self.loop(
			f"<tr><td>{{{{ esc(row.get('item_name') or row.get('item_code')) }}}}<br>{{{{ num(row.get('qty')) }}}} {{{{ esc(row.get('uom')) }}}}{price}</td><td class=\"r n\">{amount}</td></tr>"
		) + "</tbody></table>"

	def native_references(self):
		return (
			f'<table class="it" style="margin-top:10px!important"><thead><tr><th class="first">{self.L("against", True)}</th><th class="r">{self.L("invoice_total", True)}</th>'
			f'<th class="r last">{self.L("allocated", True)}</th></tr></thead><tbody>'
			"{% for r in doc.get('references') %}<tr class=\"{{ 'alt' if loop.index is even }}\"><td>{{ esc(r.reference_name) }}</td><td class=\"r n\">{{ mny(r.total_amount) }}</td><td class=\"r n\">{{ mny(r.allocated_amount) }}</td></tr>{% endfor %}"
			"</tbody></table>"
		)

	def b_totals(self, b):
		short = not b["show"]["breakup"] and self.doctype not in ("Sales Invoice", "POS Invoice")
		test = " if t[2]" if short else ""
		paid = "" if b["show"]["paid"] else (" and " if test else " if ") + "t[3] == 0"
		keys = {k[2:] for k in b.get("tx") or {} if k[:2] in ("l_", "v_")}
		gone = sorted(k for k in keys if self.gone(b, f"l_{k}", f"v_{k}"))
		if gone:
			paid += (" and " if test or paid else " if ") + f"t[4] not in {json.dumps(gone)}"

		def cell(side, n):
			own = [k for k in sorted(keys) if f"{side}_{k}" in b["tx"]]
			html = f"{{{{ t[{n}] }}}}"
			tests = "".join(f"{{% {'elif' if i else 'if'} t[4] == {q(k)} %}}{self.piece(b, f'{side}_{k}', html)}" for i, k in enumerate(own))
			return f"{tests}{{% else %}}{html}{{% endif %}}" if tests else html

		return (
			f"<table class=\"to\"><tbody>{{% for t in TOTALS{test}{paid} %}}<tr class=\"{{{{ t[2] }}}}\"><td class=\"first\">{cell('l', 0)}</td>"
			f'<td class="r n last">{cell("v", 1)}</td></tr>{{% endfor %}}</tbody></table>'
		)

	def b_words(self, b):
		if self.kind == "qty":
			return ""
		parts = []
		if b["show"]["english"]:
			parts.append(self.shown("WORDS", "<br>" + self.piece(b, "en", "{{ esc(WORDS) }}")))
		if b["show"]["second"] and self.lang == "ar":
			parts.append(self.shown("GRAND", f'<br><span class="ar" dir="rtl">{self.piece(b, "ar", "{{ arw(GRAND, CUR) }}")}</span>'))
		return self.shown("GRAND or WORDS", f'<span class="lb">{self.caption(b, "words")}</span>{"".join(parts)}') if parts else ""

	def b_bank(self, b):
		P = lambda key, html: self.piece(b, key, html)  # noqa: E731
		html = f'<span class="lb">{self.caption(b, "bank")}</span><br><b>{P("bank", "{{ esc(BANK.bank) }}")}</b>'
		if not self.gone(b, "title"):
			html += self.shown("BANK.account_name", "<br>" + P("title", "{{ esc(BANK.account_name) }}"))
		if not self.gone(b, "no_l", "no"):
			html += self.shown("BANK.bank_account_no", f'<br><span class="lb">{P("no_l", self.L("account_no"))}</span> {P("no", "{{ esc(BANK.bank_account_no) }}")}')
		if not self.gone(b, "iban_l", "iban"):
			html += self.shown("BANK.iban", f'<br><span class="lb">{P("iban_l", self.L("iban"))}</span> {P("iban", "{{ esc(BANK.iban) }}")}')
		return self.shown("BANK", html)

	def b_qr(self, b):
		size = b.get("px") or {"s": 80, "": 104, "l": 140}[b["sz"]]
		value = f"doc.get({q(b['f'])})" if b.get("f") else "QRV"
		return f"{{{{ qrv({value}, {size}) }}}}"

	def b_field(self, b):
		f = b.get("f")
		if not f:
			return ""
		df = self.meta.get_field(f)
		name = self.fill(b["lbl"]) if b.get("lbl") else self.L(f) if f in LABELS else lit(escape_html(frappe._(df.label) if df and df.label else f))
		return self.shown(f"doc.get({q(f)})", f'<span class="lb">{self.piece(b, "lbl", name)}</span><br>{self.piece(b, "v", f"{{{{ {self.source(f)} }}}}")}')

	def b_text(self, b):
		return self.piece(b, "x", self.fill(b["x"])) if b.get("x") else ""

	def b_terms(self, b):
		head = f'<span class="lb">{self.caption(b, "terms")}</span><br>'
		return head + self.piece(b, "x", self.fill(b["x"])) if b.get("x") else self.shown("lns(doc.get('terms'))", head + self.piece(b, "x", "{{ lns(doc.get('terms')) }}"))

	def b_sign(self, b):
		cells = []
		for n, name in enumerate(b["names"]):
			who = (self.piece(b, "who", "{{ esc(USER) }}") or "&nbsp;") if not n and b["show"]["user"] and name == "issued_by" else "&nbsp;"
			cells.append(f'<td><div class="who">{who}</div><div class="ln">{self.piece(b, f"s{n}", self.L(name) if name in LABELS else lit(escape_html(name)))}</div></td>')
		return f'<table class="sg"><tbody><tr>{"".join(cells)}</tr></tbody></table>'

	def b_bar(self, b):
		value = f"(doc.get({q(b.get('f') or 'name')}) or '')|string"
		size = f"display:block;height:{b['px']}px!important;width:100%!important" if b.get("px") and is_free(self.layout) else "display:inline-block;height:34px!important;width:230px!important;max-width:100%!important"
		return f"{{% set bc = bars({value}) %}}{{% if bc %}}{{{{ bc|replace('§', {q(size)}) }}}}<div class=\"lb\">{{{{ esc({value}) }}}}</div>{{% endif %}}"

	def b_table(self, b):
		def image(cell, line):
			url, size = cell["img"], f'style="height:{cell["ih"]}px!important" alt=""'
			if url == "qr":
				return f"{{{{ qrv(QRV, {cell['ih']}) }}}}"
			if url in ("logo", "item"):
				source = "CO.get('company_logo')" if url == "logo" else "row.get('image')" if line else "''"
				return f'{{% if {source} %}}<img src="{{{{ {source}|e }}}}" {size}>{{% endif %}}'
			return f'<img src="{lit(escape_html(inline_image(url)))}" {size}>'

		color = "#000000" if self.thermal else "#111111" if self.layout["design"] == "mono" else self.layout["color"]
		return table.render(b, lambda text, line: self.fill(text, line), image, [], color, repeat=self.loop)

	# ---- everything the blocks use -------------------------------------------------------------
	def data_part(self):
		lang, doctype, kind, side = self.lang, self.doctype, self.kind, self.profile["side"]
		title = lambda key: f"[{q(TITLES[key][0])}, {q(bilingual(TITLES[key], lang))}, {q(TITLES[key][LANGS[lang]] if LANGS.get(lang) else '')}]"  # noqa: E731
		if doctype in ("Sales Invoice", "POS Invoice"):
			titles = f"{title('credit_note')} if doc.is_return else {title('debit_note')} if doc.get('is_debit_note') else {title('invoice')} if not doc.taxes else {title('simplified')} if CO.get('country') == 'Saudi Arabia' and not B.vat else {title(doctype)}"
		elif doctype == "Payment Entry":
			titles = f"{title('receipt')} if doc.payment_type == 'Receive' else {title('transfer')} if doc.payment_type == 'Internal Transfer' else {title(doctype)}"
		elif doctype in ("Delivery Note", "Purchase Invoice", "Purchase Receipt"):
			back = {"Delivery Note": "sales_return", "Purchase Invoice": "debit_note"}.get(doctype, "purchase_return")
			titles = f"{title(back)} if doc.is_return else {title(doctype)}"
		else:
			titles = title(doctype)

		party = {
			"Payment Entry": ("doc.party_type", "doc.party"),
			"Quotation": ("(doc.quotation_to or 'Customer')", "doc.party_name"),
			"Request for Quotation": ("'Supplier'", "(doc.get('vendor') or (doc.suppliers[0].supplier if (doc.suppliers or [])|length == 1 else ''))"),
			"Journal Entry": ("''", "''"),
		}.get(doctype, (f"'{side}'", f"doc.{side.lower()}"))
		grand = {
			"Payment Entry": "(doc.received_amount if doc.payment_type == 'Pay' else doc.paid_amount)|float",
			"Journal Entry": "(doc.total_debit or 0)|float",
		}.get(doctype, "(doc.get('rounded_total') or doc.get('grand_total') or 0)|float")
		currency = {
			"Payment Entry": "(doc.paid_to_account_currency if doc.payment_type == 'Pay' else doc.paid_from_account_currency) or ''",
			"Journal Entry": "CO.get('default_currency') or ''",
		}.get(doctype, "doc.get('currency') or CO.get('default_currency') or ''")
		issued = doctype in ("Sales Invoice", "POS Invoice")
		more = "(p.get('customer_name') or p.get('supplier_name') or p.get('employee_name') or p.get('lead_name') or party)"
		first = "doc.get('customer_name') or doc.get('supplier_name') or " + ("doc.get('party_name') or " if doctype == "Payment Entry" else "")
		out = [
			"{%- set CO = (frappe.db.get_value('Company', doc.company, '*', as_dict=True) if doc.company) or {} -%}",
			f"{{%- set pt = {party[0]} -%}}{{%- set party = {party[1]} -%}}",
			"{%- set PARTY = (frappe.db.get_value(pt, party, '*', as_dict=True) if pt and party) or {} -%}{%- set p = PARTY -%}",
			# party details as they were when the invoice went to ZATCA
			"{%- set SNAP = json.loads(doc.get('green_party_snapshot')) if doc.docstatus == 1 and doc.get('green_party_snapshot') else {} -%}" if issued else "{%- set SNAP = {} -%}",
			"{%- set LAND = 'pk' if CO.get('country') == 'Pakistan' else 'vat' if CO.get('country') in ('Saudi Arabia', 'United Arab Emirates', 'Bahrain', 'Oman', 'Egypt', 'United Kingdom', '', none) else 'tax' -%}",
			"{%- set own = doc.get('company_address_display') or " + ("doc.get('billing_address_display') or " if side == "Supplier" else "") + "address_of('Company', doc.company) -%}",
			"{%- set C = {'name': SNAP.get('seller_name') or CO.get('company_name') or doc.company, 'arabic': SNAP.get('seller_name_ar') or CO.get('green_company_name_ar') or CO.get('company_name_in_arabic') or '',"
			" 'address': esc(SNAP.get('seller_address')) if SNAP.get('seller_address') else lns(own, 1), 'vat': SNAP.get('seller_vat') or doc.get('company_tax_id') or CO.get('green_vat_number') or CO.get('tax_id') or '',"
			" 'cr': SNAP.get('seller_crn') or CO.get('green_crn') or ((CO.get('registration_details') or '')|string|trim).split('\\n')[0], 'phone': CO.get('phone_no') or '', 'email': CO.get('email') or '', 'website': CO.get('website') or ''} -%}",
			"{%- set ship = doc.get('shipping_address') if '<' in (doc.get('shipping_address') or '') else doc.get('shipping_address_display') or doc.get('shipping_address') -%}",
			f"{{%- set B = {{'name': SNAP.get('buyer_name') or {first}{more} or '', 'address': esc(SNAP.get('buyer_address')) if SNAP.get('buyer_address') else lns(doc.get('address_display') or (address_of(pt, party) if pt in ('Customer', 'Supplier') else ''), 1),"
			" 'vat': SNAP.get('buyer_vat') or doc.get('tax_id') or p.get('green_vat_number') or p.get('tax_id') or '', 'phone': doc.get('contact_mobile') or p.get('mobile_no') or '',"
			" 'email': doc.get('contact_email') or p.get('email_id') or '', 'contact': doc.get('contact_display') or '', 'shipping': lns(ship, 1)} -%}",
		]
		if doctype == "Request for Quotation":
			out.append("{%- if not party -%}{%- set names = [] -%}{%- for s in doc.suppliers or [] -%}{%- set _x = names.append(s.supplier_name or s.supplier) -%}{%- endfor -%}{%- set _x = B.update({'name': names|join(', ')}) -%}{%- endif -%}")
		out += [
			f"{{%- set TITLE = {titles} -%}}{{%- set GRAND = {grand} -%}}{{%- set CUR = {currency} -%}}",
			"{%- set USER = frappe.get_fullname(doc.owner) if doc.owner else '' -%}",
			"{%- set QRV = doc.get('green_zatca_qr') or doc.get('fbr_invoice_number') or doc.get('custom_fbr_invoice_no') or doc.get('ksa_einv_qr') or '' -%}",
			"{%- set BANK = (frappe.get_all('Bank Account', filters={'is_company_account': 1, 'company': doc.company, 'disabled': 0}, fields=['account_name', 'bank', 'bank_account_no', 'iban'], order_by='is_default desc, creation asc', limit_page_length=1) or [none])[0] -%}",
			"{%- set remark = (doc.get('user_remark') or doc.get('remark') or doc.get('remarks') or '')|string|trim -%}{%- set REMARK = '' if remark|lower == 'no remarks' else remark -%}",
			"{%- set WORDS = " + ("" if kind in ("payment", "journal") else "doc.get('in_words') or ") + "(frappe.utils.money_in_words(GRAND, CUR) if GRAND else '') -%}",
		]
		out += self.tax_part() + self.rows_part() + self.totals_part()
		return "\n".join(out)

	def tax_part(self):
		if self.kind != "items":
			return ["{%- set TX = {} -%}{%- set RATE = '' -%}"]
		add = "{%- set was = TX.get({k}, [0, 0]) -%}{%- set _x = TX.update({ {k}: [was[0] + {r}, was[1] + {a}] }) -%}"
		put = lambda k, r, a: add.replace("{k}", k).replace("{r}", r).replace("{a}", a)  # noqa: E731
		return [
			"{%- set TX = {} -%}{%- set conv = doc.conversion_rate or 1 -%}{%- set taxes = [] -%}",
			"{%- for t in doc.taxes or [] -%}{%- if t.charge_type != 'Actual' and t.get('category') != 'Valuation' and not t.get('is_tax_withholding_account') -%}{%- set _x = taxes.append(t) -%}{%- endif -%}{%- endfor -%}",
			# v16 keeps the tax of every line in a table, v15 in a text on the tax row
			"{%- for d in doc.get('item_wise_tax_details') or [] -%}{%- for t in taxes -%}{%- if t.name == d.tax_row -%}{%- set sign = -1 if t.get('add_deduct_tax') == 'Deduct' else 1 -%}"
			+ put("d.item_row", "(d.rate or 0)", "(d.amount or 0) / conv")
			+ "{%- endif -%}{%- endfor -%}{%- endfor -%}",
			"{%- if not TX -%}{%- for t in taxes -%}{%- set sign = -1 if t.get('add_deduct_tax') == 'Deduct' else 1 -%}{%- set raw = t.get('item_wise_tax_detail') -%}{%- set stored = (json.loads(raw) if raw is string and raw else raw) or {} -%}",
			"{%- for row in doc.get('items') or [] -%}{%- set code = row.item_code or row.item_name -%}{%- set value = stored.get(code) -%}{%- set rk = row.name or row.idx -%}",
			"{%- if value is iterable and value is not string and value is not mapping and value|length > 1 -%}{%- set same = namespace(sum=0, n=0) -%}{%- for o in doc.get('items') -%}{%- if (o.item_code or o.item_name) == code -%}{%- set same.sum = same.sum + (o.net_amount or 0) -%}{%- set same.n = same.n + 1 -%}{%- endif -%}{%- endfor -%}"
			+ put("rk", "(value[0] or 0)|float", "(value[1] or 0)|float / conv * sign * ((row.net_amount or 0) / same.sum if same.sum else 1 / same.n)"),
			"{%- else -%}{%- set raw2 = row.get('item_tax_rate') -%}{%- set mine = (json.loads(raw2) if raw2 is string and raw2 else raw2) or {} -%}{%- set rate = (mine.get(t.account_head) if mine.get(t.account_head) is not none else t.rate or 0)|float -%}"
			+ put("rk", "rate", "(row.net_amount or 0) * rate / 100 * sign")
			+ "{%- endif -%}{%- endfor -%}{%- endfor -%}{%- endif -%}",
			"{%- set rates = [] -%}{%- for v in TX.values() -%}{%- if v[0]|round(4) not in rates -%}{%- set _x = rates.append(v[0]|round(4)) -%}{%- endif -%}{%- endfor -%}{%- set RATE = ' ' ~ pct(rates[0]) ~ '%' if rates|length == 1 and rates[0] else '' -%}",
		]

	def rows_part(self):
		if self.kind == "journal":
			return [
				"{%- set ROWS = [] -%}{%- for r in doc.accounts or [] -%}{%- set ref = ((r.reference_type or '') ~ ' ' ~ (r.reference_name or ''))|trim -%}{%- set about = [] -%}{%- if r.party -%}{%- set _x = about.append(r.party) -%}{%- endif -%}{%- if ref -%}{%- set _x = about.append(ref) -%}{%- endif -%}",
				"{%- set line = _dict(r.as_dict()) -%}{%- set _x = line.update({'account': account_of(r.account), 'description': (r.user_remark or '')|trim or about|join(' · '), 'debit': (r.debit or 0)|float, 'credit': (r.credit or 0)|float}) -%}{%- set _x = ROWS.append(line) -%}{%- endfor -%}",
			]
		if self.kind != "payment":
			return ["{%- set ROWS = doc.get('items') or [] -%}"]
		return [
			"{%- set who = doc.party_name or doc.party or '' -%}{%- set ROWS = [_dict({'account': account_of(doc.paid_to), 'description': who if doc.payment_type == 'Pay' else '', 'debit': (doc.base_received_amount or 0)|float, 'credit': 0}), _dict({'account': account_of(doc.paid_from), 'description': who if doc.payment_type == 'Receive' else '', 'debit': 0, 'credit': (doc.base_paid_amount or 0)|float})] -%}",
			"{%- for d in doc.deductions or [] -%}{%- set a = (d.amount or 0)|float -%}{%- set _x = ROWS.append(_dict({'account': account_of(d.account), 'description': d.description or '', 'debit': a if a > 0 else 0, 'credit': -a if a < 0 else 0})) -%}{%- endfor -%}",
			"{%- for t in doc.taxes or [] -%}{%- set a = (t.base_tax_amount or 0)|float * (-1 if t.add_deduct_tax == 'Deduct' else 1) -%}{%- if a -%}{%- set dr = (a > 0) == (doc.payment_type == 'Pay') -%}{%- set _x = ROWS.append(_dict({'account': account_of(t.account_head), 'description': (t.description or '')|striptags, 'debit': a|abs if dr else 0, 'credit': 0 if dr else a|abs})) -%}{%- endif -%}{%- endfor -%}",
		]

	def totals_part(self):
		"""TOTALS: [name, amount, style, 1 = only with "Paid and balance"]"""
		L = lambda key, suffix="": q(self.L(key, suffix=suffix))  # noqa: E731
		grand = f"{L('grand_total', ' §')}|replace('§', esc(CUR))"
		if self.kind == "qty":
			return [
				"{%- set qn = namespace(v=0) -%}{%- for r in ROWS -%}{%- set qn.v = qn.v + (r.qty or 0) -%}{%- endfor -%}{%- set NET = 0 -%}{%- set TAX = 0 -%}{%- set VATS = 0 -%}{%- set QTY = num(doc.get('total_qty') or qn.v) -%}",
				f"{{%- set TOTALS = [[{L('total_qty')}, QTY, 'g', 0, 'total_qty']] -%}}",
			]
		if self.kind in ("payment", "journal"):
			return [f"{{%- set NET = 0 -%}}{{%- set TAX = 0 -%}}{{%- set VATS = 0 -%}}{{%- set QTY = '' -%}}{{%- set TOTALS = [[{grand}, mny(GRAND), 'g', 0, 'grand_total']] -%}}"]
		paid = "doc.advance_paid is defined and doc.advance_paid is not none" if self.doctype == "Sales Order" else "doc.get('outstanding_amount') is not none"
		balance = "GRAND - (doc.advance_paid or 0)" if self.doctype == "Sales Order" else "(doc.get('outstanding_amount') or 0)"
		words = "any" if self.lang else ""
		tax_name = "esc(tt if '%' in tt else tt ~ ' ' ~ pct(t.rate) ~ '%')"
		if words:
			tax_name = f"({self.by_country(0, False, '§')}|replace('§', ' ' ~ pct(t.rate) ~ '%')) if 'further' not in tt|lower and ('vat' in tt|lower or 'sales tax' in tt|lower or 'gst' in tt|lower or 'ضريبة' in tt) else {tax_name}"
		return [
			"{%- set NET = doc.net_total -%}{%- set tn = namespace(sum=0, vat=0, some=false, inc=false) -%}{%- set QTY = fv(doc.get('total_qty'), 'Float') -%}{%- set lines = [] -%}",
			"{%- for t in doc.taxes or [] -%}{%- if t.get('category') != 'Valuation' -%}{%- set a = t.get('tax_amount_after_discount_amount') -%}{%- set a = (a if a is not none else t.tax_amount or 0)|float * (-1 if t.get('add_deduct_tax') == 'Deduct' else 1) -%}{%- set tn.sum = tn.sum + a -%}{%- if t.charge_type != 'Actual' and not t.get('is_tax_withholding_account') -%}{%- set tn.vat = tn.vat + a -%}{%- endif -%}",
			"{%- if a -%}{%- set tn.some = true -%}{%- if t.get('included_in_print_rate') -%}{%- set tn.inc = true -%}{%- endif -%}{%- set tt = (t.description or t.account_head or '')|striptags|trim -%}",
			f"{{%- set _x = lines.append([esc(tt) if t.charge_type == 'Actual' or not t.rate else {tax_name}, mny(a), '', 0, 'tax' ~ lines|length]) -%}}{{%- endif -%}}{{%- endif -%}}{{%- endfor -%}}",
			"{%- set TAX = tn.sum -%}{%- set VATS = tn.vat -%}{%- set TOTALS = [] -%}{%- set disc = (doc.discount_amount or 0)|float -%}",
			f"{{%- if disc and doc.apply_discount_on != 'Grand Total' and not tn.inc -%}}{{%- set _x = TOTALS.extend([[{L('total')}, mny(doc.total), '', 0, 'total'], [{L('discount')}, mny(-disc), '', 0, 'discount']]) -%}}{{%- endif -%}}",
			f"{{%- if tn.some or disc -%}}{{%- set _x = TOTALS.append([{L('net_total')}, mny(doc.net_total), '', 0, 'net_total']) -%}}{{%- endif -%}}{{%- set _x = TOTALS.extend(lines) -%}}",
			f"{{%- if doc.get('rounding_adjustment') and doc.get('rounded_total') -%}}{{%- set _x = TOTALS.append([{L('rounding')}, mny(doc.rounding_adjustment), '', 0, 'rounding']) -%}}{{%- endif -%}}",
			f"{{%- set _x = TOTALS.append([{grand}, mny(GRAND), 'g', 0, 'grand_total']) -%}}",
			f"{{%- if {paid} -%}}{{%- set left = {balance} -%}}{{%- set _x = TOTALS.extend([[{L('paid')}, mny(GRAND - left), '', 1, 'paid'], [{L('balance')}, mny(left), 'b', 1, 'balance']]) -%}}{{%- endif -%}}",
		]

	def page(self):
		body = self.body()
		layout, thermal = self.layout, self.thermal
		used = body + "".join(self.pre)
		raw = lambda css: f"{{% raw %}}{css}{{% endraw %}}"  # noqa: E731
		height = "{{ 60 + ROWS|length * 11 + " + str(int(max((b["g"]["y"] + b["g"]["h"] for b in layout["blocks"]), default=0) * 0.2646) if is_free(layout) else 90) + " }}"
		css = f"{{% if REPEAT and HEAD %}}{raw(style.page_css(layout, True, 987))}{{% else %}}{raw(style.page_css(layout, False, 987))}{{% endif %}}"
		if thermal:
			css = css.replace("page-height:987mm", "{% endraw %}page-height:" + height + "mm{% raw %}")
		out = [
			"{%- set HEAD = " + ("''" if thermal else "letter_head if letter_head and not (no_letterhead|int if no_letterhead is not none else 0) else ''") + " -%}",
			"{%- set REPEAT = " + ("false" if thermal else "(print_settings or {}).get('repeat_header_footer')") + " -%}",
			self.data_part(),
			"\n",
			*self.pre,
			f"<style>{raw(style.css(layout))}\n{css}</style>",
		]
		if not thermal:
			out.append('{% if HEAD %}{% if REPEAT %}<div id="header-html" class="hidden-pdf"><div class="letter-head">{{ HEAD }}</div></div>{% else %}<div class="letter-head">{{ HEAD }}</div>{% endif %}{% endif %}')
		out.append(body)
		if not thermal:
			foot = "{% if HEAD and footer %}<div class=\"letter-head-footer\">{{ footer }}</div>{% endif %}"
			pages = f'<p class="text-center small page-number visible-pdf">{label("page", self.lang)} <span class="page"></span> / <span class="topage"></span></p>'
			out.append(f'{{% if REPEAT %}}<div id="footer-html" class="visible-pdf">{foot}{pages}</div>{{% else %}}{foot}{{% endif %}}')
		return "".join(out), used


SPECIAL = {
	"title": "esc(TITLE[0])",
	"title_second": "esc(TITLE[2])",
	"company_name": "esc(C.name)",
	"company_name_ar": "esc(C.arabic)",
	"company_address": "C.address",
	"company_vat": "esc(C.vat)",
	"company_cr": "esc(C.cr)",
	"party_name": "esc(B.name)",
	"party_address": "B.address",
	"party_vat": "esc(B.vat)",
	"party_phone": "esc(B.phone)",
	"net_total": "mny(NET)",
	"total_tax": "mny(TAX)",
	"vat_total": "mny(VATS)",
	"total_before_vat": "mny((NET or 0) + TAX - VATS)",
	"grand_total": "mny(GRAND)",
	"paid": "mny(GRAND - (GRAND - (doc.get('advance_paid') or 0) if doc.doctype == 'Sales Order' else (doc.get('outstanding_amount') or 0)))",
	"balance": "mny(GRAND - (doc.get('advance_paid') or 0) if doc.doctype == 'Sales Order' else doc.get('outstanding_amount'))",
	"currency": "esc(CUR)",
	"amount_in_words": "esc(WORDS)",
	"amount_in_words_ar": "(esc(arw(GRAND, CUR)) if GRAND else '')",
	"total_qty": "QTY",
	"items_count": "ROWS|length",
	"bank_name": "esc((BANK or {}).get('bank'))",
	"bank_account_name": "esc((BANK or {}).get('account_name'))",
	"bank_account_no": "esc((BANK or {}).get('bank_account_no'))",
	"iban": "esc((BANK or {}).get('iban'))",
	"issued_by": "esc(USER)",
	"today": "frappe.utils.formatdate(frappe.utils.nowdate())",
	"now": "frappe.utils.format_datetime(frappe.utils.now_datetime())",
}


def template(doctype, general, companies=None):
	"""Jinja text for one document. `companies`: {company: layout} of layouts made for a single company."""
	branches = [(company, *Native(layout, doctype, f"c{n}_").page()) for n, (company, layout) in enumerate((companies or {}).items())]
	main = Native(general, doctype, "b").page() if general else ("", "")
	used = main[1] + "".join(b[2] for b in branches)
	data, arabic, bars = constants()
	library = _library()
	head = [
		"{%- set QR = " + (json.dumps(data, separators=(",", ":")) if "qrv(" in used else "{}") + " -%}",
		"{%- set AR = " + (json.dumps(arabic, ensure_ascii=False, separators=(",", ":")) if "arw(" in used else "{}") + " -%}",
		"{%- set B128 = " + (json.dumps(bars, separators=(",", ":")) if "bars(" in used else "{}") + " -%}",
	]
	# macros read P (decimals of the voucher), so it has to exist before them
	precise = "total_debit" if doctype == "Journal Entry" else "paid_amount" if doctype == "Payment Entry" else "grand_total"
	head.append(f"{{%- set P = doc.precision({q(precise)}) -%}}" if frappe.get_meta(doctype).get_field(precise) else "{%- set P = 2 -%}")
	body = main[0]
	if branches:
		body = "".join(f"{{% {'elif' if n else 'if'} doc.company == {q(c)} %}}{html}" for n, (c, html, _u) in enumerate(branches)) + f"{{% else %}}{body}{{% endif %}}"
	return "\n".join(head) + "\n" + library + style.font_link(tuple(sorted({f for x in [general, *(companies or {}).values()] if x for f in fonts_used(x)}))) + "\n" + body


def pack(html, info):
	"""Adds the comment from which the Studio can rebuild its layouts."""
	data = base64.b64encode(json.dumps(info).encode()).decode("ascii")
	return f"{{#GREEN-PRINT-STUDIO {data} {hashlib.sha1(html.encode()).hexdigest()}#}}\n{html}"


def unpack(html):
	"""What `pack` stored, or None when it is not ours or was changed by hand since."""
	match = MARK.match(cstr(html))
	if not match:
		return None
	body = html[match.end() :].lstrip("\n")
	if hashlib.sha1(body.encode()).hexdigest() != match.group(2):
		return None
	return json.loads(base64.b64decode(match.group(1)))
