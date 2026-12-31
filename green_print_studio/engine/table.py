"""The free Table block: rows, columns, merged cells, borders, colours, codes and images, like a table in a word processor.

Data: cw = column widths in %, rows = [{h, each, hd, c: [cell, ...]}]. Every row has one cell per column; a cell that lies
under a merged one stays in the list and is not printed. A row with `each` is printed once for every line of the voucher.
"""

import re

from frappe.utils import cint, cstr, flt

MAX_ROWS, MAX_COLS = 60, 20
IMAGES = ("logo", "qr", "item")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
FILE = re.compile(r"^/files/[^<>\"'\\]+$")


def color(value):
	return value.lower() if COLOR.match(cstr(value)) else ""


def clean_image(value):
	value = cstr(value)
	return value if value in IMAGES or (FILE.match(value) and ".." not in value) else ""


FAMILIES = {
	"calibri": ("Calibri", "'GPS calibri','GPS Arabic','GPS SAR',Calibri,Carlito"),
	"arial": ("Arial", "'GPS arial','GPS Arabic','GPS SAR',Arial,'Liberation Sans'"),
	"times": ("Times New Roman", "'GPS times','GPS Arabic','GPS SAR','Times New Roman','Liberation Serif'"),
	"courier": ("Courier New", "'GPS courier','GPS Arabic','GPS SAR','Courier New','Liberation Mono'"),
}


def family(key):
	return f"font-family:{FAMILIES[key][1]},sans-serif"


def clean_look(raw):
	"""ff font, sz size in px, fg text color, bg fill, bd 1 = bold / 2 = not bold, it, un."""
	raw = raw if isinstance(raw, dict) else {}
	out = {}
	if raw.get("ff") in FAMILIES:
		out["ff"] = raw["ff"]
	if cint(raw.get("sz")):
		out["sz"] = min(max(cint(raw["sz"]), 5), 90)
	for key in ("fg", "bg"):
		if color(raw.get(key)):
			out[key] = color(raw[key])
	if cint(raw.get("bd")) in (1, 2):
		out["bd"] = cint(raw["bd"])
	for key in ("it", "un"):
		if cint(raw.get(key)):
			out[key] = 1
	return out


def look_css(look):
	rules = []
	if look.get("ff"):
		rules.append(family(look["ff"]))
	for key, rule in (("sz", "font-size:{}px"), ("fg", "color:{}"), ("bg", "background:{}")):
		if look.get(key):
			rules.append(rule.format(look[key]))
	if look.get("bd"):
		rules.append(f"font-weight:{700 if look['bd'] == 1 else 400}")
	if look.get("it"):
		rules.append("font-style:italic")
	if look.get("un"):
		rules.append("text-decoration:underline")
	return rules


def _cell(raw):
	raw = raw if isinstance(raw, dict) else {}
	cell = {}
	if raw.get("x"):
		cell["x"] = cstr(raw["x"])[:2000]
	if raw.get("al") in ("center", "right"):
		cell["al"] = raw["al"]
	if raw.get("va") in ("middle", "bottom"):
		cell["va"] = raw["va"]
	cell.update(clean_look(raw))
	hidden = "".join(s for s in "trbl" if s in cstr(raw.get("nb")))
	if hidden:
		cell["nb"] = hidden
	if clean_image(raw.get("img")):
		cell["img"] = clean_image(raw["img"])
		cell["ih"] = min(max(cint(raw.get("ih")) or 40, 8), 400)
	for key in ("cs", "rs"):
		if cint(raw.get(key)) > 1:
			cell[key] = cint(raw[key])
	return cell


def clean_table(raw):
	source = [r for r in (raw.get("rows") if isinstance(raw.get("rows"), list) else []) if isinstance(r, dict)][:MAX_ROWS]
	widths = [flt(w) for w in (raw.get("cw") if isinstance(raw.get("cw"), list) else [])][:MAX_COLS]
	widths = [w if 0 < w <= 100 else 10 for w in widths] or [25.0] * 4
	total = sum(widths)
	widths = [round(w * 100 / total, 3) for w in widths]
	rows, heading = [], True
	for r in source or [{}, {}, {}]:
		given = r.get("c") if isinstance(r.get("c"), list) else []
		row = {"h": min(max(flt(r.get("h")) or 24, 6), 1500), "c": [_cell(given[i] if i < len(given) else None) for i in range(len(widths))]}
		if cint(r.get("each")):
			row["each"] = 1
		# heading rows can only be the first rows of the table
		heading = heading and bool(cint(r.get("hd"))) and "each" not in row
		if heading:
			row["hd"] = 1
		rows.append(row)
	# a merged cell stays inside the table, inside the heading and out of a repeating row
	kind = [("each", i) if r.get("each") else "hd" if r.get("hd") else "" for i, r in enumerate(rows)]
	taken = set()
	for i, row in enumerate(rows):
		for j, cell in enumerate(row["c"]):
			if (i, j) in taken:
				cell.pop("cs", None)
				cell.pop("rs", None)
				continue
			cs, rs = min(cell.pop("cs", 1), len(widths) - j), min(cell.pop("rs", 1), len(rows) - i)
			while any(kind[k] != kind[i] for k in range(i, i + rs)):
				rs -= 1
			while any((i, k) in taken for k in range(j, j + cs)):
				cs -= 1
			if cs > 1:
				cell["cs"] = cs
			if rs > 1:
				cell["rs"] = rs
			taken |= {(a, b) for a in range(i, i + rs) for b in range(j, j + cs)}
	return {
		"cw": widths,
		"rows": rows,
		"bw": min(max(flt(raw.get("bw", 1)), 0), 6),
		"bc": "transparent" if raw.get("bc") == "transparent" else color(raw.get("bc")),
		"pad": min(max(cint(raw.get("pad", 4)), 0), 40),
	}


def covered(rows):
	"""Places that lie under a merged cell."""
	out = set()
	for i, row in enumerate(rows):
		for j, cell in enumerate(row["c"]):
			if (i, j) not in out and (cell.get("cs") or cell.get("rs")):
				out |= {(a, b) for a in range(i, i + cell.get("rs", 1)) for b in range(j, j + cell.get("cs", 1))} - {(i, j)}
	return out


def texts(block):
	hidden = covered(block["rows"])
	return [(i, j, cell) for i, row in enumerate(block["rows"]) for j, cell in enumerate(row["c"]) if (i, j) not in hidden]


def render(block, fill, image, lines, line_color, edit=False, repeat=None):
	"""fill(text, line) -> safe html, image(cell, line) -> <img> or '', repeat(html) -> loop around a repeating row."""
	hidden = covered(block["rows"])
	border = f"{block['bw']:g}px solid {block['bc'] or line_color}" if block["bw"] else ""
	head, body = [], []

	def line_of(i, row, line=None):
		cells = []
		for j, cell in enumerate(row["c"]):
			if (i, j) in hidden:
				continue
			css = [f"padding:{block['pad']}px", f"text-align:{cell.get('al') or 'left'}", f"vertical-align:{cell.get('va') or 'top'}", "word-wrap:break-word"]
			if not cell.get("rs"):
				css.append(f"height:{row['h']:g}px")
			for side, name in (("t", "top"), ("r", "right"), ("b", "bottom"), ("l", "left")):
				css.append(f"border-{name}:{'0 hidden' if side in cell.get('nb', '') else border or '0'}")
			css += look_css(cell)
			span = "".join(f' {name}="{cell[key]}"' for key, name in (("cs", "colspan"), ("rs", "rowspan")) if cell.get(key))
			mark = f' data-r="{i}" data-k="{j}"' if edit else ""
			text = fill(cell["x"], line) if cell.get("x") else ""
			picture = image(cell, line) if cell.get("img") else ""
			style = ";".join(f"{c}!important" for c in css)
			cells.append(f'<td{span}{mark} style="{style}">{picture}{"<br>" if picture and text else ""}{text or ("" if picture else "&nbsp;")}</td>')
		return f"<tr>{''.join(cells)}</tr>"

	for i, row in enumerate(block["rows"]):
		if row.get("each") and repeat:
			body.append(repeat(line_of(i, row, "row")))
		elif row.get("each"):
			body += [line_of(i, row, line) for line in lines]
			if edit and not lines:
				body.append(line_of(i, row, None))
		else:
			(head if row.get("hd") else body).append(line_of(i, row))
	cols = "".join(f'<col style="width:{w:g}%!important">' for w in block["cw"])
	return f'<table class="tb"><colgroup>{cols}</colgroup>{f"<thead>{chr(10).join(head)}</thead>" if head else ""}<tbody>{"".join(body)}</tbody></table>'
