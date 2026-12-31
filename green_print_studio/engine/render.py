"""Turns a layout and a voucher into HTML."""

import base64
import html as html_lib
import mimetypes
import os
import re

import frappe
from frappe.utils import cint, cstr, flt, strip_html

from green_print_studio.engine import codes, qr, style, table
from green_print_studio.engine.context import Data, format_value, lines, number
from green_print_studio.engine.labels import LABELS, bilingual, label
from green_print_studio.engine.layout import BLOCKS, fonts_used, is_free
from green_print_studio.engine.tax import uniform_rate

HEAD = {"co", "title", "logo"}
PARTY = {"party", "meta"}
BESIDE_HEAD = HEAD | {"qr", "bar", "field", "text", "gap"}
PICTURES = {"qr", "logo", "bar"}
BOX_SPACE = {"boxed": 20, "capsule": 28}  # padding and lines of .box, above and below together


class Renderer:
	def __init__(self, layout, doc, edit=False, letter_head=""):
		self.layout = layout
		self.lang = layout["lang"]
		self.data = Data(doc, self.lang)
		self.doc = doc
		self.edit = edit
		self.thermal = layout["paper"] == "80mm"
		self.letter_head = bool(letter_head)

	def when(self, blocks, html):
		"""Around something that is printed only when one of `blocks` is. Here that is already known."""
		return html

	def L(self, key, br=False, suffix=""):
		return label(key, self.lang, br, suffix)

	# ---- body --------------------------------------------------------------------------------
	def body(self):
		return arabic(f'<div class="gps"><div class="fw">{self.free() if is_free(self.layout) else self.flow()}</div></div>')

	def flow(self):
		"""Blocks one after the other, two halves side by side."""
		out, blocks, i = [], self.layout["blocks"], 0
		groups = []
		while i < len(blocks):
			pair = [blocks[i]]
			if not self.thermal and blocks[i]["w"] == "half" and i + 1 < len(blocks) and blocks[i + 1]["w"] == "half":
				pair.append(blocks[i + 1])
			groups.append(pair)
			i += len(pair)
		for n, group in enumerate(groups):
			kinds = {b["t"] for b in group}
			css = "hd" if kinds <= HEAD else "pty" if kinds <= PARTY else ""
			if css == "hd" and n + 1 < len(groups) and {b["t"] for b in groups[n + 1]} <= HEAD and self.layout["design"] != "band":
				css = ""
			html = [self.block(b) for b in group]
			if not self.edit and not any(html):
				continue
			if group[0]["w"] == "half" and not self.thermal:
				second = html[1] if len(html) > 1 else ""
				out.append(self.when(group, f'<table class="gr {css}"><tbody><tr><td class="half"><div class="cell">{html[0]}</div></td><td class="half half2"><div class="cell">{second}</div></td></tr></tbody></table>'))
			else:
				out.append(self.when(group, f'<div class="gr {css}"><div class="cell">{html[0]}</div></div>'))
		return "".join(out)

	# ---- free places -------------------------------------------------------------------------
	# Every block has a place (g). The page is cut into rows, a row into columns, a column into rows again, and the
	# distances become padding. So the print looks like the screen, and a long items table still pushes down what is
	# below it and continues on the next page.
	def free(self):
		blocks = self.layout["blocks"]
		groups = _rows(blocks)
		kinds = [{b["t"] for b in g} for g in groups]
		start = next((n for n, k in enumerate(kinds) if k & HEAD), None)
		end = start
		if start is not None:
			while end < len(groups) and kinds[end] & HEAD and kinds[end] <= BESIDE_HEAD:
				end += 1
		if not start and end:
			head = [b for g in groups[:end] for b in g]
			inner = self.stack(groups[:end], 0, 100, 0)
			html = self.when(head, f'<div class="fhd"><div class="ov"></div>{inner}</div>') if inner else ""
			return html + self.stack(groups[end:], 0, 100, _bottom(head))
		return self.stack(groups, 0, 100, 0)

	def stack(self, groups, x0, x1, bottom):
		out = []
		for group in groups:
			html = self.group(group, x0, x1)
			if html:
				space = max(min(b["g"]["y"] for b in group) - bottom, 0)
				out.append(self.when(group, f'<div style="padding-top:{space:.1f}px!important">{html}</div>'))
			bottom = max(bottom, _bottom(group))
		return "".join(out)

	def group(self, group, x0, x1):
		if len(group) == 1:
			return self.free_block(group[0], x0, x1)
		columns = _columns(group)
		if len(columns) == 1:
			return self.crossed(group, x0, x1)
		top = min(b["g"]["y"] for b in group)
		boxes = all(len(c) == 1 and c[0]["t"] in PARTY and c[0]["g"]["y"] - top < 2.5 for c in columns)
		width, at, cells, some = x1 - x0, x0, [], False
		for column in columns:
			left, right = min(b["g"]["x"] for b in column), max(b["g"]["x"] + b["g"]["w"] for b in column)
			left = max(left, at)
			if left - at > 0.05:
				cells.append(f'<td style="width:{(left - at) / width * 100:.3f}%!important"></td>')
			html = self.block(column[0], "fb", self.min_height(column[0], BOX_SPACE.get(self.layout["design"], 0))) if boxes else self.stack(_rows(column), left, right, top)
			some = some or bool(html)
			css = f' class="box{" nb" if cells and left - at <= 0.05 else ""}"' if boxes and html else ""
			cells.append(f'<td{css} style="width:{(right - left) / width * 100:.3f}%!important">{html}</td>')
			at = right
		if x1 - at > 0.05:
			cells.append(f'<td style="width:{(x1 - at) / width * 100:.3f}%!important"></td>')
		return f'<table class="gx"><tbody><tr style="page-break-inside:auto!important">{"".join(cells)}</tr></tbody></table>' if some else ""

	def crossed(self, group, x0, x1):
		"""Blocks that lie across each other, so no clean cut is possible: every block gets its exact place. The one that
		can grow (items) stays in the normal flow; what starts below it hangs on the lower edge and moves down with it."""
		top, end = min(b["g"]["y"] for b in group), _bottom(group)

		def grows(b):
			return 2 if b["t"] == "items" or (b["t"] == "table" and any(r.get("each") for r in b["rows"])) else 1 if b["t"] == "table" else 0

		main = max(group, key=lambda b: (grows(b), b["g"]["h"]))
		floor = main["g"]["y"] + main["g"]["h"]
		out = []
		for b in group:
			if b is main:
				continue
			html = self.block(b, _free_class(b), self.min_height(b))
			if html:
				g = b["g"]
				edge = f"bottom:{end - g['y'] - g['h']:.1f}px" if g["y"] >= floor - 2.5 else f"top:{g['y'] - top:.1f}px"
				out.append(f'<div style="position:absolute!important;{edge}!important;left:{(g["x"] - x0) / (x1 - x0) * 100:.3f}%!important;width:{g["w"] / (x1 - x0) * 100:.3f}%!important">{html}</div>')
		html = self.free_block(main, x0, x1)
		if not html:
			html = f'<div style="height:{main["g"]["h"]:.1f}px!important"></div>'
		return f'<div style="position:relative!important;padding:{main["g"]["y"] - top:.1f}px 0 {max(end - floor, 0):.1f}px 0!important">{html}{"".join(out)}</div>'

	def free_block(self, b, x0, x1):
		left, width = (b["g"]["x"] - x0) / (x1 - x0) * 100, b["g"]["w"] / (x1 - x0) * 100
		place = "" if left < 0.05 and width > 99.9 else f"margin-left:{max(left, 0):.3f}%!important;width:{min(width, 100):.3f}%!important;"
		return self.block(b, _free_class(b), place + self.min_height(b))

	def min_height(self, b, less=0):
		return f"min-height:{max(b['g']['h'] - less, 0):.1f}px!important;" if b.get("fh") and b["t"] not in PICTURES | {"gap", "table"} else ""

	def block(self, b, css="", place=""):
		html = getattr(self, "b_" + b["t"])(b)
		if not html and not self.edit:
			return ""
		if not html:
			html = f'<span class="none">{escape_html(frappe._("{0}: empty on this voucher").format(frappe._(BLOCKS[b["t"]])))}</span>'
		return self.wrap(b, html, css, place)

	def wrap(self, b, html, css="", place=""):
		classes = " ".join(c for c in (css, f"sz-{b['sz']}" if b["sz"] else "", "bold" if b.get("bd") else "", f"u{b['id']}" if b.get("st") else "") if c)
		align = b["al"]
		if "g" in b and b["t"] in PICTURES and b["g"]["w"] < 45:
			# the frame is as wide as the picture: stay flush with the nearer side
			align = "right" if b["g"]["x"] + b["g"]["w"] > 99 else align if b["t"] == "bar" else ""
		if align:
			place += f"text-align:{align}!important"
		style_ = f' style="{place}"' if place else ""
		edit = f' data-i="{b["id"]}" data-f="{_free_class(b)}"' if self.edit else ""
		return f'<div class="{classes}"{style_}{edit}>{html}</div>'

	# ---- pieces ------------------------------------------------------------------------------
	# Every text inside a block can get its own words and look: b["tx"][key]. `src` is what the Studio shows for editing.
	def filled(self, text, row=None):
		return codes.fill(text, self.data, row)

	def fixed(self, html):
		return html

	def written(self, b, key):
		return "x" in (b.get("tx") or {}).get(key, {})

	def gone(self, b, *keys):
		"""All of these were emptied by the user: the line is left out."""
		return not self.edit and all((b.get("tx") or {}).get(k, {}).get("x") == "" for k in keys)

	def piece(self, b, key, html, src=None, row=None):
		own = (b.get("tx") or {}).get(key) or {}
		text = self.filled(own["x"], row) if "x" in own else html
		css = ";".join(f"{rule}!important" for rule in table.look_css(own))
		if self.edit:
			shown = own["x"] if "x" in own else plain(html) if src is None else src
			base = plain(html) if src is None else src
			text = text or "&nbsp;&nbsp;&nbsp;"
			return f'<span class="{"pc" if css else ""}" data-p="{key}" data-e="{escape_code(shown)}" data-o="{escape_code(base)}" style="{css}">{text}</span>'
		return f'<span class="pc" style="{css}">{text}</span>' if css and text else text

	def caption(self, b, key, suffix=""):
		html = self.filled(b["lbl"]) if b.get("lbl") else self.L(key, suffix=suffix)
		return self.piece(b, "lbl", html, b.get("lbl") or None)

	# ---- blocks ------------------------------------------------------------------------------
	def b_co(self, b):
		c, show = self.data.company, b["show"]
		P = lambda key, html, src=None: self.piece(b, key, html, src)  # noqa: E731
		vat, cr = self.L(self.data.vat_label[1]), self.L("cr_no")
		has = lambda key, value: show[key] and (value or self.written(b, key)) and not self.gone(b, key)  # noqa: E731
		rows = []
		if self.letter_head and not self.edit:
			# the letter head already carries name and address; the tax numbers must stay on the invoice
			if has("vat", c.vat):
				rows.append(f'<span class="lb">{P("vat_l", vat)}</span> {P("vat", escape_html(c.vat))}')
			if has("cr", c.cr):
				rows.append(f'<span class="lb">{P("cr_l", cr)}</span> {P("cr", escape_html(c.cr))}')
			return "<br>".join(rows)
		html = "" if self.gone(b, "name") else f'<div class="co">{P("name", escape_html(c.name), "{{ company_name }}")}</div>'
		if show["arabic"] and self.lang == "ar" and (c.arabic or self.written(b, "arabic")) and not self.gone(b, "arabic"):
			html += f'<div class="co2 ar" dir="rtl" style="text-align:{b["al"] or "left"}!important">{P("arabic", escape_html(c.arabic), "{{ company_name_ar }}")}</div>'
		if has("address", c.address):
			rows.append(P("address", "<br>".join(escape_html(x) for x in c.address), "{{ company_address }}"))
		for key, field in (("phone", "phone_no"), ("email", "email"), ("website", "website")):
			if has(key, c[key]):
				rows.append(P(key, escape_html(c[key]), f"{{{{ company.{field} }}}}"))
		if has("vat", c.vat):
			rows.append(f'{P("vat_l", vat)} {P("vat", escape_html(c.vat), "{{ company_vat }}")}')
		if has("cr", c.cr):
			rows.append(f'{P("cr_l", cr)} {P("cr", escape_html(c.cr), "{{ company_cr }}")}')
		return html + f'<div class="lb">{"<br>".join(rows)}</div>'

	def b_logo(self, b):
		url = b.get("url") or self.data.company.logo
		return f'<img src="{escape_html(inline_image(url))}" style="height:{b["h"]}px!important" alt="">' if url else ""

	def b_title(self, b):
		mark = ""
		if cint(self.doc.get("docstatus")) == 2:
			mark = f'<div><span class="mark">{self.L("cancelled")}</span></div>'
		elif cint(self.doc.get("docstatus")) == 0 and not self.doc.get("_sample"):
			mark = f'<div><span class="mark">{self.L("draft")}</span></div>'
		if b.get("x"):
			text = codes.fill(b["x"], self.data)
		else:
			text = bilingual(self.data.title, self.lang)
		text = self.piece(b, "x", text, b.get("x") or ("{{ title }} {{ title_second }}" if self.lang else "{{ title }}"))
		return f'{mark}<div class="ti"><span class="tt">{text}</span></div>'

	def b_party(self, b):
		P = lambda key, html, src=None: self.piece(b, key, html, src)  # noqa: E731
		if self.data.kind == "journal":
			text = self.data.remarks
			return f'<span class="lb">{self.caption(b, "remarks")}</span><br>{P("remark", _text(text), "{{ doc.user_remark }}")}' if text or self.written(b, "remark") else ""
		p, show = self.data.party, b["show"]
		if not p.name:
			return ""
		has = lambda key: show[key] and (p[key] or self.written(b, key)) and not self.gone(b, key)  # noqa: E731
		rows = [] if self.gone(b, "name") else [f'<b>{P("name", escape_html(p.name), "{{ party_name }}")}</b>']
		if has("contact"):
			rows.append(P("contact", escape_html(p.contact), "{{ doc.contact_display }}"))
		if has("address"):
			rows.append(P("address", "<br>".join(escape_html(x) for x in p.address), "{{ party_address }}"))
		if has("phone"):
			rows.append(P("phone", escape_html(p.phone), "{{ party_phone }}"))
		if has("email"):
			rows.append(P("email", escape_html(p.email), "{{ doc.contact_email }}"))
		if has("vat"):
			rows.append(f'<span class="lb">{P("vat_l", self.L(self.data.vat_label[1]))}</span> {P("vat", escape_html(p.vat), "{{ party_vat }}")}')
		if has("shipping"):
			rows.append(f'<span class="lb">{P("ship_l", self.L("deliver_to"))}</span>')
			rows.append(P("shipping", "<br>".join(escape_html(x) for x in p.shipping), "{{ doc.shipping_address_display }}"))
		return f'<span class="lb">{self.caption(b, self.data.party_label)}</span><br>{"<br>".join(rows)}'

	def b_meta(self, b):
		data, doc = self.data, self.doc
		fields = b["fields"] if b["own"] else [{"f": "name"}, {"f": data.profile["date"]}] + [{"f": f} for f in data.profile["meta"]]
		rows = []
		for f, key, col in keyed(fields):
			df = _df(doc, f)
			written = self.written(b, f"v_{key}")
			if self.gone(b, f"v_{key}") and self.gone(b, f"l_{key}"):
				continue
			value = codes.fill(col.get("x"), data) if f == "_text" else _text(format_value(df, doc.get(f), data))
			if not value and not self.edit and not written:
				continue
			if not value and not b["own"] and not written:
				continue
			if col.get("l"):
				name = escape_html(col["l"])
			elif f == "name":
				name = self.L("number")
			elif f == data.profile["date"]:
				name = self.L("date")
			elif f in LABELS:
				name = self.L(f)
			else:
				name = escape_html(frappe._(df.label) if df and df.label else f)
			value = self.piece(b, f"v_{key}", value, col.get("x") if f == "_text" else f"{{{{ doc.{f} }}}}")
			rows.append(f'<tr><td class="lb">{self.piece(b, f"l_{key}", name)}</td><td class="v">{value}</td></tr>')
		return f'<table class="kv"><tbody>{"".join(rows)}</tbody></table>' if rows else ""

	def b_items(self, b):
		data = self.data
		rows = data.rows()
		table = self.thermal_items(rows, b) if self.thermal and data.kind in ("items", "qty") else self.table(rows, b)
		if data.doctype == "Payment Entry" and b["show"]["refs"] and self.doc.get("references"):
			table += self.references()
		return table

	def table(self, rows, b):
		data, cols = self.data, b["cols"]
		meta = _child_meta(self.doc, data.kind)
		vat_key = data.vat_label[0]
		rate = uniform_rate(data.item_tax) if data.kind == "items" else None
		rate_text = f" {rate:g}%" if rate else ""
		names = {
			"_idx": lambda: "#",
			"_item": lambda: self.L("item", True),
			"_vat": lambda: self.L(vat_key, True, rate_text),
			"_vat_rate": lambda: self.L("vat_rate", True),
			"_total": lambda: self.L("total_incl", True),
		}
		head, kinds = [], []
		places = [key for _f, key, _col in keyed(cols)]
		for n, col in enumerate(cols):
			f = col["f"]
			df = meta.get_field(f) if meta and not f.startswith("_") else None
			numeric = f in ("_vat", "_vat_rate", "_total", "debit", "credit") or (df and df.fieldtype in ("Currency", "Float", "Int", "Percent"))
			kinds.append((f, df, numeric))
			if col.get("l"):
				name = escape_html(col["l"])
			elif f in names:
				name = names[f]()
			elif f in LABELS:
				name = self.L(f, True)
			else:
				name = escape_html(frappe._(df.label) if df and df.label else "" if f == "_text" else f)
			css = " ".join(x for x in ("r" if numeric else "", "first" if not n else "", "last" if n == len(cols) - 1 else "") if x)
			width = f' style="width:{col["w"]:g}%!important"' if col.get("w") else ' style="width:26px!important"' if f == "_idx" else ""
			head.append(f'<th class="{css}"{width}>{self.piece(b, f"h_{places[n]}", name)}</th>')
		body = []
		for i, row in enumerate(rows, start=1):
			cells = []
			for key, col, (f, df, numeric) in zip(places, cols, kinds):
				value = self.piece(b, f"c_{key}", self.cell(row, i, f, df, col, b), cell_code(f, col), row)
				cells.append(f'<td class="{"r n" if numeric else ""}">{value}</td>')
			body.append(f'<tr class="{"alt" if i % 2 == 0 else ""}">{"".join(cells)}</tr>')
		return f'<table class="it"><thead><tr>{"".join(head)}</tr></thead><tbody>{"".join(body)}</tbody></table>'

	def cell(self, row, i, f, df, col, b):
		data = self.data
		if f == "_idx":
			return str(i)
		if f == "_text":
			return codes.fill(col.get("x"), data, row)
		if f == "_item":
			html = escape_html(cstr(row.get("item_name") or row.get("item_code")))
			if b["show"]["code"] and row.get("item_code") and row.get("item_code") != row.get("item_name"):
				html = f'<span class="ds">{escape_html(row.get("item_code"))}</span><br>{html}'
			if b["show"]["image"] and row.get("image"):
				html = f'<img src="{escape_html(inline_image(row.get("image")))}" style="height:34px!important;float:left;margin-right:7px" alt="">{html}'
			desc = "\n".join(lines(row.get("description")))
			if b["show"]["desc"] and desc and desc != cstr(row.get("item_name")).strip() and desc != cstr(row.get("item_code")).strip():
				html += f'<br><span class="ds">{_text(desc)}</span>'
			return html
		if f in ("_vat", "_vat_rate", "_total"):
			rate, amount = data.item_tax.get(row.get("name") or row.get("idx"), (0, 0))
			if f == "_vat_rate":
				return f"{rate:g}%"
			return data.money(amount if f == "_vat" else flt(row.get("net_amount")) + amount)
		value = row.get(f)
		if f in ("debit", "credit"):
			return data.money(value) if flt(value) else ""
		if df and df.fieldtype == "Attach Image" and value:
			return f'<img src="{escape_html(inline_image(value))}" style="height:34px!important" alt="">'
		return _text(format_value(df, value, data) if df else cstr(value))

	def thermal_items(self, rows, b):
		data, out = self.data, []
		priced = data.kind == "items"
		for row in rows:
			name = escape_html(cstr(row.get("item_name") or row.get("item_code")))
			line = f"{number(row.get('qty'))} {escape_html(cstr(row.get('uom')))}"
			if priced:
				line += f" x {data.money(row.get('rate'))}"
			out.append(f'<tr><td>{name}<br>{line}</td><td class="r n">{"<br>" + data.money(row.get("amount")) if priced else ""}</td></tr>')
		return f'<table class="it"><tbody>{"".join(out)}</tbody></table>'

	def references(self):
		data = self.data
		rows = "".join(
			f'<tr class="{"alt" if i % 2 else ""}"><td>{escape_html(cstr(r.get("reference_name")))}</td><td class="r n">{data.money(r.get("total_amount"))}</td><td class="r n">{data.money(r.get("allocated_amount"))}</td></tr>'
			for i, r in enumerate(self.doc.get("references"))
		)
		return (
			f'<table class="it" style="margin-top:10px!important"><thead><tr><th class="first">{self.L("against", True)}</th><th class="r">{self.L("invoice_total", True)}</th>'
			f'<th class="r last">{self.L("allocated", True)}</th></tr></thead><tbody>{rows}</tbody></table>'
		)

	def b_totals(self, b):
		rows = self.data.totals(show_paid=b["show"]["paid"])
		if not b["show"]["breakup"] and self.data.doctype not in ("Sales Invoice", "POS Invoice"):
			rows = [r for r in rows if r[2]]
		out, taxes = [], 0
		for key, amount, css in rows:
			src = None
			if isinstance(key, tuple):
				name = self.L(key[0], suffix=key[1]) if len(key) > 1 else escape_html(key[0])
				key, code = f"tax{taxes}", f"{{{{ taxes[{taxes}].tax_amount }}}}"
				taxes += 1
			else:
				name = self.L(key, suffix=f" {self.data.currency}" if key == "grand_total" else "")
				src = plain(self.L(key, suffix=" {{ currency }}")) if key == "grand_total" else None
				code = TOTAL_CODES[key]
			if self.gone(b, f"l_{key}", f"v_{key}"):
				continue
			out.append(f'<tr class="{css}"><td class="first">{self.piece(b, f"l_{key}", name, src)}</td><td class="r n last">{self.piece(b, f"v_{key}", amount, code)}</td></tr>')
		return f'<table class="to"><tbody>{"".join(out)}</tbody></table>'

	def b_words(self, b):
		if self.data.kind == "qty":
			return ""
		english, second = self.data.words()
		parts = []
		if b["show"]["english"] and english:
			parts.append(self.piece(b, "en", escape_html(english), "{{ amount_in_words }}"))
		if b["show"]["second"] and second:
			parts.append(f'<span class="ar" dir="rtl">{self.piece(b, "ar", escape_html(second), "{{ amount_in_words_ar }}")}</span>')
		return f'<span class="lb">{self.caption(b, "words")}</span><br>{"<br>".join(parts)}' if parts else ""

	def b_bank(self, b):
		bank = self.data.bank
		if not bank:
			return ""
		P = lambda key, html, src=None: self.piece(b, key, html, src)  # noqa: E731
		rows = [f'<b>{P("bank", escape_html(cstr(bank.get("bank"))), "{{ bank_name }}")}</b>']
		if bank.get("account_name") and not self.gone(b, "title"):
			rows.append(P("title", escape_html(cstr(bank.get("account_name"))), "{{ bank_account_name }}"))
		if bank.get("bank_account_no") and not self.gone(b, "no_l", "no"):
			rows.append(f'<span class="lb">{P("no_l", self.L("account_no"))}</span> {P("no", escape_html(bank.get("bank_account_no")), "{{ bank_account_no }}")}')
		if bank.get("iban") and not self.gone(b, "iban_l", "iban"):
			rows.append(f'<span class="lb">{P("iban_l", self.L("iban"))}</span> {P("iban", escape_html(bank.get("iban")), "{{ iban }}")}')
		return f'<span class="lb">{self.caption(b, "bank")}</span><br>{"<br>".join(r for r in rows if r)}'

	def b_qr(self, b):
		value = self.data.qr(b.get("f"))
		size = b.get("px") or {"s": 80, "": 104, "l": 140}[b["sz"]]
		if not value:
			return f'<span class="none">{escape_html(frappe._("QR appears here when Green ZATCA / FBR has issued it"))}</span>' if self.edit else ""
		if value.startswith(("/files/", "/private/files/", "data:image/")):
			src = inline_image(value)
		else:
			try:
				src = qr.qr_print_uri(value, scale=6)
			except ValueError:
				return ""
		return f'<img src="{escape_html(src)}" style="width:{size}px!important;height:{size}px!important;max-width:none!important" alt="QR">'

	def b_field(self, b):
		f = b.get("f")
		if not f:
			return ""
		df = _df(self.doc, f)
		value = _text(format_value(df, self.doc.get(f), self.data))
		if not value:
			return ""
		if b.get("lbl"):
			name = self.filled(b["lbl"])
		elif f in LABELS:
			name = self.L(f)
		else:
			name = escape_html(frappe._(df.label) if df and df.label else f)
		return f'<span class="lb">{self.piece(b, "lbl", name, b.get("lbl") or None)}</span><br>{self.piece(b, "v", value, f"{{{{ doc.{f} }}}}")}'

	def b_text(self, b):
		return self.piece(b, "x", codes.fill(b.get("x"), self.data), b.get("x") or "") if b.get("x") or self.edit else ""

	def b_terms(self, b):
		if b.get("x"):
			html = codes.fill(b["x"], self.data)
		else:
			html = _text("\n".join(lines(self.doc.get("terms"))))
		return f'<span class="lb">{self.caption(b, "terms")}</span><br>{self.piece(b, "x", html, b.get("x") or "{{ doc.terms }}")}' if html else ""

	def b_sign(self, b):
		cells = []
		for n, name in enumerate(b["names"]):
			who = self.piece(b, "who", escape_html(self.data.user), "{{ issued_by }}") if not n and b["show"]["user"] and name == "issued_by" else ""
			text = self.L(name) if name in LABELS else escape_html(name)
			cells.append(f'<td><div class="who">{who or "&nbsp;"}</div><div class="ln">{self.piece(b, f"s{n}", text)}</div></td>')
		return f'<table class="sg"><tbody><tr>{"".join(cells)}</tr></tbody></table>'

	def b_bar(self, b):
		value = cstr(self.doc.get(b.get("f") or "name"))
		src = qr.barcode_uri(value)
		size = f"height:{b['px']}px!important;width:100%!important" if b.get("px") and "g" in b else "height:34px!important;max-width:240px!important"
		return f'<img src="{src}" style="{size}" alt=""><div class="lb">{escape_html(value)}</div>' if src else ""

	def b_line(self, b):
		return '<div class="hr"></div>'

	def b_gap(self, b):
		height = b["g"]["h"] if "g" in b else 22
		return f'<div style="height:{height:g}px!important;font-size:1px!important;line-height:1px!important">&nbsp;</div>'

	def b_table(self, b):
		def image(cell, line):
			url = cell["img"]
			if url == "qr":
				value = self.data.qr()
				if not value:
					return '<span class="none">QR</span>' if self.edit else ""
				url = value if value.startswith(("/files/", "/private/files/", "data:image/")) else qr.qr_print_uri(value, scale=6)
			elif url == "logo":
				url = self.data.company.logo
			elif url == "item":
				url = line.get("image") if line else ""
			if not url:
				return f'<span class="none">{escape_html(frappe._("Image"))}</span>' if self.edit else ""
			return f'<img src="{escape_html(inline_image(url))}" style="height:{cell["ih"]}px!important" alt="">'

		color = "#000000" if self.thermal else "#111111" if self.layout["design"] == "mono" else self.layout["color"]
		return table.render(b, lambda text, line: codes.fill(text, self.data, line), image, self.data.rows(), color, self.edit)


def _bottom(blocks):
	return max((b["g"]["y"] + b["g"]["h"] for b in blocks), default=0)


def _cut(blocks, start, size, slack):
	"""Groups with a clear line between them."""
	out, end = [], None
	for b in sorted(blocks, key=lambda b: (b["g"][start], b["g"]["x"])):
		if end is None or b["g"][start] >= end - slack:
			out.append([])
			end = 0
		out[-1].append(b)
		end = max(end, b["g"][start] + b["g"][size])
	return out


def _rows(blocks):
	return _cut(blocks, "y", "h", 2.5)


def _columns(blocks):
	return _cut(blocks, "x", "w", 0.4)


def _free_class(b):
	return "fb fh" if b["t"] in HEAD else "fb box" if b["t"] in PARTY else "fb grow" if b["t"] in ("items", "table", "terms", "text") else "fb"


def page(layout, doc, letter_head="", footer="", no_letterhead=False, print_settings=None):
	"""Complete print: style, letter head, body and footer."""
	settings = print_settings or {}
	if cint(no_letterhead) or layout["paper"] == "80mm":
		letter_head = footer = ""
	repeat = cint(settings.get("repeat_header_footer")) and layout["paper"] != "80mm"
	renderer = Renderer(layout, doc, letter_head=letter_head)
	body = renderer.body()
	placed = max((b["g"]["y"] + b["g"]["h"] for b in layout["blocks"]), default=0) * 0.2646 if is_free(layout) else 0
	height = 45 + placed + body.count("<br>") * 4 + body.count("<tr") * 5 + body.count('class="gr ') * 3 + body.count("<img") * 28
	out = [f"{style.font_link(fonts_used(layout))}<style>{style.css(layout)}\n{style.page_css(layout, bool(repeat and letter_head), height)}</style>"]
	if letter_head:
		head = f'<div class="letter-head">{letter_head}</div>'
		out.append(f'<div id="header-html" class="hidden-pdf">{head}</div>' if repeat else head)
	out.append(body)
	if layout["paper"] != "80mm":
		foot = f'<div class="letter-head-footer">{footer}</div>' if footer else ""
		number_ = label("page", layout["lang"])
		pages = f'<p class="text-center small page-number visible-pdf">{number_} <span class="page"></span> / <span class="topage"></span></p>'
		if repeat:
			out.append(f'<div id="footer-html" class="visible-pdf">{foot}{pages}</div>')
		else:
			out.append(foot)
	return "".join(out)


def escape_html(value):
	"""ERPNext stores some names already escaped (A &amp; B), so undo that once before escaping."""
	return html_lib.escape(html_lib.unescape(cstr(value)))


ARABIC = re.compile(r"[\u0600-\u08ff\ufb50-\ufdff\ufe70-\ufefc]+(?:[ \u200c-\u200f]+[\u0600-\u08ff\ufb50-\ufdff\ufe70-\ufefc]+)*")


def arabic(html):
	"""Gives Arabic words their own font. The PDF tool only uses the first font of a list, so the list alone is not enough."""
	parts = re.split(r"(<[^>]*>)", html)
	return "".join(p if p.startswith("<") else ARABIC.sub(r'<span class="az">\g<0></span>', p) for p in parts)


def escape_code(value):
	return html_lib.escape(cstr(value), quote=True).replace("\n", "&#10;")


def plain(html):
	"""Visible text of a label, for editing."""
	return strip_html(html.replace("<br>", "\n").replace("&lrm;", "")).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&#x27;", "'").replace("&quot;", '"')


def keyed(cols):
	"""(field, key, column): the key stays with the column when columns are moved."""
	seen, out = {}, []
	for col in cols:
		f = col["f"]
		seen[f] = seen.get(f, 0) + 1
		out.append((f, f if seen[f] == 1 else f"{f}__{seen[f]}", col))
	return out


def cell_code(f, col):
	if f == "_text":
		return col.get("x") or ""
	return f"{{{{ item.{ {'_idx': 'line_no', '_item': 'item_name', '_vat': 'vat_amount', '_vat_rate': 'vat_percent', '_total': 'total_with_vat'}.get(f, f)} }}}}"


TOTAL_CODES = {
	"total": "{{ doc.total }}", "discount": "{{ doc.discount_amount }}", "net_total": "{{ net_total }}", "rounding": "{{ doc.rounding_adjustment }}",
	"grand_total": "{{ grand_total }}", "paid": "{{ paid }}", "balance": "{{ balance }}", "total_qty": "{{ total_qty }}",
}  # fmt: skip


def _text(value):
	return escape_html(value).replace("\n", "<br>")


def _df(doc, fieldname):
	if not frappe.db.exists("DocType", doc.get("doctype")):
		return None
	return frappe.get_meta(doc.get("doctype")).get_field(fieldname)


def _child_meta(doc, kind):
	field = {"payment": None, "journal": "accounts"}.get(kind, "items")
	df = field and frappe.get_meta(doc.get("doctype")).get_field(field)
	return frappe.get_meta(df.options) if df else None


def inline_image(url):
	"""Public files are put into the page itself, so a PDF never has to fetch them over the network."""
	url = cstr(url)
	if not url.startswith("/files/"):
		return url
	path = os.path.realpath(frappe.get_site_path("public", url.lstrip("/").split("?")[0]))
	root = os.path.realpath(frappe.get_site_path("public", "files"))
	mime = mimetypes.guess_type(path)[0] or ""
	if not path.startswith(root + os.sep) or not mime.startswith("image/") or not os.path.isfile(path):
		return url
	if os.path.getsize(path) > 4 * 1024 * 1024:
		return url
	with open(path, "rb") as f:
		return f"data:{mime};base64,{base64.b64encode(f.read()).decode('ascii')}"


