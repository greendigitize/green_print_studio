"""A layout is a small JSON: design, colour, language, paper and a list of blocks.

`clean()` is the only way a layout enters the database or the engine, so nothing outside this list can get in.
"""

import json
import re

from frappe.utils import cint, cstr, flt

from green_print_studio.engine.labels import LANGS, PROFILES
from green_print_studio.engine.table import clean_look, clean_table, texts

DESIGNS = {
	"compact": "Compact",
	"classic": "Classic",
	"band": "Band",
	"boxed": "Boxed",
	"sidebar": "Sidebar",
	"executive": "Executive",
	"capsule": "Capsule",
	"mono": "Mono",
}
DEFAULT_COLOR = "#0b6b52"
PAPERS = ("A4", "80mm")

BLOCKS = {
	"co": "Company",
	"logo": "Logo / Image",
	"title": "Document Title",
	"party": "Customer / Party",
	"meta": "Number and Dates",
	"items": "Items Table",
	"table": "Table",
	"totals": "Totals",
	"words": "Amount in Words",
	"bank": "Bank Details",
	"qr": "QR Code",
	"field": "Any Field",
	"text": "Text with Codes",
	"terms": "Terms",
	"sign": "Signatures",
	"bar": "Barcode",
	"line": "Line",
	"gap": "Empty Space",
}

FIELDNAME = re.compile(r"^_?[a-zA-Z][a-zA-Z0-9_]*$")
FLAGS = {
	"co": {"address": 1, "vat": 1, "cr": 1, "phone": 0, "email": 0, "website": 0, "arabic": 1},
	"party": {"address": 1, "vat": 1, "phone": 0, "email": 0, "contact": 0, "shipping": 0},
	"items": {"desc": 1, "code": 0, "image": 0, "refs": 1},
	"totals": {"paid": 0, "breakup": 1},
	"words": {"english": 1, "second": 1},
	"sign": {"user": 1},
}


def default_columns(doctype):
	kind = PROFILES[doctype]["kind"]
	if kind == "qty":
		return [{"f": "_idx"}, {"f": "_item"}, {"f": "qty"}, {"f": "uom"}]
	if kind == "items":
		return [{"f": f} for f in ("_idx", "_item", "qty", "uom", "rate", "_vat", "amount")]
	return [{"f": f} for f in ("account", "description", "debit", "credit")]


def default_blocks(doctype, design="compact", paper="A4"):
	kind = PROFILES[doctype]["kind"]
	sales_invoice = doctype in ("Sales Invoice", "POS Invoice")
	items = {"t": "items", "cols": default_columns(doctype)}

	if paper == "80mm":
		blocks = [{"t": "co", "al": "center"}, {"t": "title", "al": "center"}, {"t": "meta"}, {"t": "party"}, items, {"t": "totals"}]
		if sales_invoice:
			blocks.append({"t": "qr", "al": "center"})
		return blocks

	if design == "executive":
		head = [{"t": "co", "al": "center"}, {"t": "title", "al": "center"}]
	elif design == "capsule":
		head = [{"t": "logo", "w": "half"}, {"t": "title", "w": "half", "al": "right"}, {"t": "co"}]
	else:
		head = [{"t": "co", "w": "half"}, {"t": "title", "w": "half", "al": "right"}]
	blocks = [*head, {"t": "party", "w": "half"}, {"t": "meta", "w": "half"}, items]
	if kind == "qty":
		blocks += [{"t": "terms", "w": "half"}, {"t": "totals", "w": "half"}]
	else:
		blocks += [{"t": "words", "w": "half"}, {"t": "totals", "w": "half"}]
		if kind == "items":
			blocks.append({"t": "bank" if PROFILES[doctype]["side"] == "Customer" else "terms", "w": "half"})
	if sales_invoice:
		blocks.append({"t": "qr", "w": "half", "al": "right"})
	names = ["issued_by", "checked_by", "received_by"]
	if doctype in ("Purchase Order", "Purchase Invoice", "Journal Entry", "Supplier Quotation"):
		names[2] = "approved_by"
	if doctype == "Payment Entry":
		names = ["issued_by", "approved_by", "received_by"]
	blocks.append({"t": "sign", "names": names})
	return blocks


def sample(doctype, design="compact", paper="A4", color=DEFAULT_COLOR, lang="ar"):
	return clean(
		{"design": design, "color": color, "lang": lang, "paper": paper, "blocks": default_blocks(doctype, design, paper)},
		doctype,
	)


def clean(data, doctype):
	"""Validated copy of `data` (JSON text or dict)."""
	if isinstance(data, str):
		data = json.loads(data or "{}")
	data = data if isinstance(data, dict) else {}
	margins = data.get("margins") if isinstance(data.get("margins"), dict) else {}
	paper = data.get("paper") if data.get("paper") in PAPERS else "A4"
	out = {
		"v": 1,
		"design": data.get("design") if data.get("design") in DESIGNS else "compact",
		"color": data["color"].lower() if re.match(r"^#[0-9a-fA-F]{6}$", cstr(data.get("color"))) else DEFAULT_COLOR,
		"lang": data.get("lang") if data.get("lang") in LANGS else "",
		"paper": paper,
		"margins": {
			side: min(max(flt(margins.get(side, 3 if paper == "80mm" else 8)), 0), 60) for side in ("top", "right", "bottom", "left")
		},
		"blocks": [],
	}
	used = set()
	for raw in (data.get("blocks") or [])[:80]:
		block = _clean_block(raw, doctype)
		if not block:
			continue
		if block["id"] in used:
			block["id"] = max(used) + 1
		used.add(block["id"])
		out["blocks"].append(block)
	# every block has its own place on the paper, or (layouts made before 1.1) the blocks simply follow each other
	if not all("g" in b for b in out["blocks"]):
		for block in out["blocks"]:
			block.pop("g", None)
	return out


def is_free(layout):
	return bool(layout["blocks"]) and "g" in layout["blocks"][0]


def _place(raw):
	"""x and w in % of the printable width, y and h in pixels from its top."""
	try:
		x, y, w, h = (flt(raw[k], 3) for k in ("x", "y", "w", "h"))
	except (KeyError, TypeError):
		return None
	w = min(max(w, 1), 100)
	return {"x": min(max(x, 0), round(100 - w, 3)), "y": min(max(y, 0), 30000), "w": w, "h": min(max(h, 0), 30000)}


def _clean_block(raw, doctype):
	if not isinstance(raw, dict) or raw.get("t") not in BLOCKS:
		return None
	kind = raw["t"]
	block = {
		"id": min(max(cint(raw.get("id")), 1), 10**6),
		"t": kind,
		"w": "half" if raw.get("w") == "half" else "full",
		"al": raw.get("al") if raw.get("al") in ("center", "right") else "",
		"sz": raw.get("sz") if raw.get("sz") in ("s", "l") else "",
	}
	if cint(raw.get("bd")):
		block["bd"] = 1
	look = clean_look(raw.get("st"))
	if look:
		block["st"] = look
	pieces = _pieces(raw.get("tx"))
	if pieces:
		block["tx"] = pieces
	place = _place(raw.get("g"))
	if place:
		block["g"] = place
		if cint(raw.get("fh")):  # height chosen by hand: the block is never lower than g.h
			block["fh"] = 1
	if kind in ("qr", "bar") and cint(raw.get("px")):
		block["px"] = min(max(cint(raw["px"]), 14 if kind == "bar" else 40), 400)
	if kind in ("title", "text", "terms"):
		block["x"] = cstr(raw.get("x"))[:4000]
	if kind in ("field", "qr", "bar"):
		block["f"] = raw.get("f") if _field(raw.get("f")) else ""
	if raw.get("lbl"):
		block["lbl"] = cstr(raw["lbl"])[:500]
	if kind == "logo":
		block["url"] = raw.get("url") if re.match(r"^/files/[^<>\"'\\]+$", cstr(raw.get("url"))) and ".." not in raw["url"] else ""
		block["h"] = min(max(cint(raw.get("h")) or 60, 16), 400)
	if kind == "items":
		block["cols"] = _columns(raw.get("cols")) or default_columns(doctype)
	if kind == "table":
		block.update(clean_table(raw))
	if kind == "meta":
		block["fields"] = _columns(raw.get("fields"))
		block["own"] = 1 if cint(raw.get("own")) else 0
	if kind == "sign":
		names = [cstr(n)[:60] for n in (raw.get("names") or []) if cstr(n).strip()][:4]
		block["names"] = names or ["issued_by", "checked_by", "received_by"]
	if kind in FLAGS:
		given = raw.get("show") if isinstance(raw.get("show"), dict) else {}
		block["show"] = {k: cint(given.get(k, default)) and 1 for k, default in FLAGS[kind].items()}
	return block


def _pieces(value):
	"""{piece: own text and look} of single words inside a block, for example the VAT number of the company."""
	out = {}
	for key, raw in list(value.items())[:80] if isinstance(value, dict) else []:
		if not re.match(r"^[a-zA-Z0-9_]{1,140}$", cstr(key)) or not isinstance(raw, dict):
			continue
		piece = clean_look(raw)
		if raw.get("x") is not None:
			piece["x"] = cstr(raw["x"])[:2000]
		if piece:
			out[key] = piece
	return out


def fonts_used(layout):
	"""Fonts besides the standard one, so that only these travel inside the print."""
	out = set()
	for b in layout["blocks"]:
		looks = [b.get("st") or {}, *(b.get("tx") or {}).values(), *(c for r in b.get("rows") or [] for c in r["c"])]
		out |= {look["ff"] for look in looks if look.get("ff")}
	return tuple(sorted(out))


def _columns(value):
	out = []
	for col in (value or [])[:20]:
		if not isinstance(col, dict) or not (_field(col.get("f")) or col.get("f") == "_text"):
			continue
		item = {"f": col["f"]}
		if col.get("l"):
			item["l"] = cstr(col["l"])[:60]
		if flt(col.get("w")):
			item["w"] = min(max(flt(col["w"]), 3), 80)
		if col["f"] == "_text":
			item["x"] = cstr(col.get("x"))[:500]
		out.append(item)
	return out


def _field(value):
	return isinstance(value, str) and bool(FIELDNAME.match(value))


def missing_for_tax(layout, doctype):
	"""Things a tax invoice normally must show but this layout does not. Used for a warning before publishing."""
	if doctype not in ("Sales Invoice", "POS Invoice"):
		return []
	kinds = {b["t"] for b in layout["blocks"]}
	written = ""
	for b in layout["blocks"]:
		if b["t"] == "table":
			cells = [c for _i, _j, c in texts(b)]
			written += " ".join(c.get("x", "") for c in cells)
			kinds |= {"qr"} if any(c.get("img") == "qr" for c in cells) else set()
			kinds |= {"items"} if any(r.get("each") for r in b["rows"]) else set()
		elif b["t"] in ("text", "terms"):
			written += b.get("x", "")
		written += " ".join(p.get("x", "") for p in (b.get("tx") or {}).values())
	for code, kind in (("company_name", "co"), ("title", "title"), ("doc.name", "meta"), ("grand_total", "totals")):
		if re.search(r"\{\{\s*" + re.escape(code) + r"\s*\}\}", written):
			kinds.add(kind)
	out = [BLOCKS[k] for k in ("co", "title", "meta", "items", "totals", "qr") if k not in kinds]
	for b in layout["blocks"]:
		if b["t"] == "co" and not b["show"]["vat"] and "company_vat" not in written:
			out.append("Company VAT / Tax No")
	return out
