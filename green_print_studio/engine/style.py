"""CSS of the designs. Only tables, plain borders and pixels, so wkhtmltopdf, Chrome and the browser agree."""

import base64
import functools
import os
import re

from green_print_studio.engine.table import look_css

FONTS = (
	("GPS Sans", 400, "inter-400.woff", "woff"),
	("GPS Sans", 700, "inter-700.woff", "woff"),
	("GPS Arabic", 400, "arabic-400.woff", "woff"),
	("GPS Arabic", 700, "arabic-700.woff", "woff"),
	("GPS SAR", 400, "sar-400.ttf", "truetype"),
	("GPS SAR", 700, "sar-700.ttf", "truetype"),
)


@functools.lru_cache(maxsize=32)
def font_css(extra=()):
	"""Fonts travel inside the page. A PDF therefore never needs the site name to resolve on the server."""
	folder = os.path.join(os.path.dirname(os.path.dirname(__file__)), "public", "fonts")
	out = []
	more = [(f"GPS {key}", weight, f"{key}-{weight}.woff", "woff") for key in extra for weight in (400, 700)]
	for family, weight, file, kind in [*FONTS, *more]:
		with open(os.path.join(folder, file), "rb") as f:
			data = base64.b64encode(f.read()).decode("ascii")
		mime = "font/ttf" if kind == "truetype" else "font/woff"
		out.append(f"@font-face{{font-family:'{family}';font-weight:{weight};font-style:normal;src:url(data:{mime};base64,{data}) format('{kind}')}}")
	return "\n".join(out)


@functools.lru_cache(maxsize=32)
def font_link(extra=()):
	"""The same fonts as a <link>, so Frappe does not run its CSS parser over 200 KB of font data for every PDF."""
	data = base64.b64encode(font_css(extra).encode()).decode("ascii")
	return f'<link rel="stylesheet" href="data:text/css;base64,{data}">'


def tint(color, part):
	return "#" + "".join(f"{round(255 - (255 - int(color[i : i + 2], 16)) * part):02x}" for i in (1, 3, 5))


def ink_on(color):
	def channel(i):
		v = int(color[i : i + 2], 16) / 255
		return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

	return "#111111" if 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5) > 0.36 else "#ffffff"


BASE = """
.gps{font-family:'GPS Sans','GPS Arabic','GPS SAR',Arial,sans-serif;font-size:12px;line-height:1.42;color:#1b2422;text-align:left;direction:ltr}
.gps *{box-sizing:border-box}
.gps table{width:100%;border-collapse:collapse;margin:0;border:0;font-size:inherit;background:none}
.gps td,.gps th{padding:0;text-align:left;vertical-align:top;border:0;background:none;color:inherit;font-size:inherit;line-height:inherit;font-weight:400}
.gps thead{display:table-header-group}
.gps tr{page-break-inside:avoid}
.gps img{max-width:100%;width:auto}
.gps .gr{margin-bottom:12px}
.gps table.gr{table-layout:fixed}
.gps td.half{width:50%}
.gps td.half2{padding-left:18px}
.gps .ar{font-family:'GPS Arabic','GPS Sans';unicode-bidi:embed;direction:rtl}
.gps b{font-weight:700}
.gps .r,.gps th.r{text-align:right}
.gps .n{white-space:nowrap}
.gps .co{font-size:19px;font-weight:700;line-height:1.25}
.gps .co2{font-size:15px;font-weight:700;line-height:1.5}
.gps .ti{font-size:22px;font-weight:700;color:$A;line-height:1.3}
.gps .hd{border-bottom:2px solid $A;padding-bottom:10px}
.gps .lb{color:#5d6b67;font-size:11px}
.gps .kv td{padding:2px 0}
.gps .kv td.v{text-align:right;font-weight:700}
.gps .it th{background:$T;color:#12201c;padding:7px 7px;font-size:11px;font-weight:700;border-bottom:1px solid $A}
.gps .it td{padding:7px 7px;border-bottom:1px solid #dde4e1}
.gps .ds{color:#5f6c68;font-size:10.5px}
.gps .to td{padding:5px 8px}
.gps .to .g td{background:$A;color:$O;font-weight:700;font-size:14px;padding:8px}
.gps .to .b td{font-weight:700}
.gps .sg{margin-top:34px;table-layout:fixed}
.gps .sg td{padding-right:24px;vertical-align:bottom}
.gps .sg .who{min-height:18px}
.gps .sg .ln{border-top:1px solid #6c7874;padding-top:4px;font-size:11px}
.gps .hr{border-top:1.5px solid $A;height:0;margin:6px 0}
.gps .mark{display:inline-block;border:1.5px solid #b93420;color:#b93420;font-size:11px;font-weight:700;padding:1px 8px;margin-bottom:4px}
.gps .none{color:#8a9692;font-size:11px;border:1px dashed #aab5b1;padding:10px;text-align:center;display:inline-block}
.gps .sz-s{font-size:.86em}.gps .sz-l{font-size:1.18em}
.gps .sz-s .co,.gps .sz-s .ti{font-size:16px}.gps .sz-l .co,.gps .sz-l .ti{font-size:27px}
.gps .bold{font-weight:700}
.gps .fw,.gps .fb,.gps .fhd{position:relative}
.gps .fb:before,.gps .fb:after{content:"";display:table}
.gps table.gx{table-layout:fixed;border-collapse:separate;border-spacing:0}
.gps table.tb{table-layout:fixed;border-collapse:collapse}
.gps .pc{-webkit-box-decoration-break:clone;box-decoration-break:clone}
.gps .fh{padding-bottom:12px}
.gps .fb,.gps .fhd{page-break-inside:avoid}
.gps .grow{page-break-inside:auto}
.gps .ov{position:absolute;top:0;right:0;bottom:0;left:0;border-bottom:2px solid $A;pointer-events:none}
"""

DESIGN = {
	"classic": "",
	"compact": """
.gps{font-size:10.5px;line-height:1.3}
.gps .gr{margin-bottom:7px}
.gps .co{font-size:15px}.gps .co2{font-size:13px}.gps .ti{font-size:17px}
.gps .hd{padding-bottom:7px}
.gps .lb{font-size:9.5px}
.gps .it td,.gps .it th{padding:3px 5px;font-size:10px}
.gps .it tbody tr.alt td{background:$T}
.gps .ds{font-size:9px}
.gps .to td{padding:3px 6px}
.gps .to .g td{font-size:12px;padding:5px 6px}
.gps .sg{margin-top:26px}.gps .sg .ln{font-size:9.5px}
.gps .fh{padding-bottom:9px}
""",
	"band": """
.gps .hd{background:$A;color:$O;border:0;padding:0}
.gps .hd .lb,.gps .hd .ti{color:$O}
.gps .hd .cell{padding:16px 18px}
.gps .fhd{background:$A;color:$O}
.gps .fhd .lb,.gps .fhd .ti{color:$O}
.gps .fh{padding:16px 18px}
.gps .ov{border:0}
.gps .it th{background:$A;color:$O}
""",
	"boxed": """
.gps .hd{border:1px solid $A;padding:0}
.gps .hd .cell{padding:11px 12px}
.gps table.pty td.half{border:1px solid $A;padding:9px 11px}
.gps .fh{padding:12px 13px}
.gps .ov{border:1px solid $A}
.gps .box{border:1px solid $A;padding:9px 11px}
.gps td.box.nb{border-left:0}
.gps .it td,.gps .it th,.gps .to td{border:1px solid $A}
""",
	"sidebar": """
.gps{border-left:20px solid $A;padding-left:20px}
.gps .hd{border:0}
.gps .fh{padding-bottom:10px}
.gps .ov{border:0}
.gps .it th{background:none;color:$A}
""",
	"executive": """
.gps{font-family:Georgia,'Times New Roman','Liberation Serif','GPS Arabic','GPS SAR',serif}
.gps .hd{border-bottom:4px double $A}
.gps .ov{border-bottom:4px double $A}
.gps .ti{font-weight:400;font-size:25px}
.gps .it th{background:none;border-top:1px solid $A}
.gps .to .g td{background:none;color:$A;border-top:4px double $A}
""",
	"capsule": """
.gps .hd{border:0}
.gps .fh{padding-bottom:10px}
.gps .ov{border:0}
.gps .box{background:$T;padding:11px 15px;border:3px solid #ffffff;border-radius:14px}
.gps .tt{display:inline-block;background:$A;color:$O;border-radius:20px;padding:6px 20px;font-size:17px}
.gps table.pty td.half{background:$T;padding:11px 15px;border:3px solid #ffffff;border-radius:14px}
.gps .it th{background:$A;color:$O;border:0}
.gps .to,.gps .it{border-collapse:separate;border-spacing:0}
.gps .it th.first,.gps .to .g td.first{border-radius:15px 0 0 15px;padding-left:12px}
.gps .it th.last,.gps .to .g td.last{border-radius:0 15px 15px 0;padding-right:12px}
""",
	"mono": """
.gps .it th{border-top:1px solid #111}
.gps .to .g td{background:none;color:#111;border-top:2px solid #111;border-bottom:2px solid #111}
""",
}

THERMAL = """
.gps{font-size:11px;line-height:1.35;color:#000}
.gps .gr{margin-bottom:7px}
.gps .co{font-size:15px}.gps .co2{font-size:13px}.gps .ti{font-size:14px}
.gps .hd{border-bottom:1px dashed #000;padding-bottom:6px}
.gps .fh{padding-bottom:7px}
.gps .ov{border-bottom:1px dashed #000}
.gps .lb,.gps .ds{color:#000;font-size:10px}
.gps .it td,.gps .it th{padding:3px 0;border-bottom:1px dashed #888;background:none;color:#000}
.gps .to td{padding:2px 0}
.gps .to .g td{background:none;color:#000;font-size:14px;border-top:1px solid #000;border-bottom:1px solid #000;padding:4px 0}
.gps .sg td{padding-right:8px}
"""


def _important(css):
	"""Frappe's own print CSS uses !important, so this one has to as well."""
	return re.sub(r"([^{};]+:[^{};]+)(?=[;}])", lambda m: m.group(1) + " !important", css)


def css(layout):
	thermal = layout["paper"] == "80mm"
	color = "#000000" if thermal else "#111111" if layout["design"] == "mono" else layout["color"]
	text = BASE + (THERMAL if thermal else DESIGN[layout["design"]])
	light = "#ffffff" if thermal or layout["design"] == "mono" else tint(color, 0.1)
	return _important(text.replace("$A", color).replace("$T", light).replace("$O", ink_on(color)) + _own(layout))


def _own(layout):
	"""Look of whole blocks (.u<id>) and, stronger, of single pieces (.pc)."""
	out = []
	for b in layout["blocks"]:
		look = dict(b.get("st") or {})
		fill = look.pop("bg", None)
		rules = ";".join(look_css(look))
		if rules:
			out.append(f".gps .u{b['id']},.gps .u{b['id']} *{{{rules}}}")
		if fill:
			out.append(f".gps .u{b['id']}{{background:{fill}}}")
	out.append(".gps .fw .pc *{color:inherit;font-size:inherit;font-family:inherit;font-weight:inherit;font-style:inherit}")
	out.append(".gps .fw span.az{font-family:'GPS Arabic','GPS Sans',sans-serif}")
	return "\n".join(out) + "\n"


def page_css(layout, repeat_header=False, height=None):
	"""Paper size and margins for browser print, preview and PDF."""
	m = layout["margins"]
	top, right, bottom, left = (f"{m[s]:g}mm" for s in ("top", "right", "bottom", "left"))
	thermal = layout["paper"] == "80mm"
	pdf = [f"margin-left:{left}", f"margin-right:{right}"]
	if not repeat_header:  # with a repeated letter head the space on top is measured by the PDF tool itself
		pdf += [f"margin-top:{top}", f"margin-bottom:{bottom}"]
	if thermal:
		pdf += ["page-width:80mm", f"page-height:{int(height or 250)}mm"]
	size = "80mm auto" if thermal else "A4"
	width = "80mm" if thermal else "210mm"
	return (
		f".print-format{{{';'.join(pdf)}}}\n"
		f"@page{{size:{size};margin:{top} {right} {bottom} {left}}}\n"
		"@media print{.action-banner,.print-hide{display:none!important}.print-format{margin:0!important;padding:0!important;max-width:none!important;-webkit-print-color-adjust:exact;print-color-adjust:exact}}\n"
		f"@media screen{{.print-format{{margin:0 auto!important;padding:{top} {right} {bottom} {left}!important;max-width:{width}!important;min-height:0!important;box-sizing:border-box}}}}"
	)
