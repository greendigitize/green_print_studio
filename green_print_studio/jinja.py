"""Jinja methods used by the Print Format records this app creates."""

import frappe
from markupsafe import Markup


def green_print(doc, layout, letter_head=None, footer=None, no_letterhead=0, print_settings=None):
	"""Body of every Green print format."""
	from green_print_studio.engine.render import page
	from green_print_studio.studio import published_layout

	data = published_layout(layout, doc)
	if not data:
		return Markup(f"<p>{frappe._('This Green Print layout is not published yet.')}</p>")
	return Markup(page(data, doc, letter_head or "", footer or "", no_letterhead, print_settings))


def green_value(doc, name):
	"""One ready-made code, for Letter Heads and other print formats: {{ green_value(doc, "total_tax") }}"""
	from frappe.utils import escape_html

	from green_print_studio.engine.codes import SPECIAL, special
	from green_print_studio.engine.context import Data
	from green_print_studio.engine.labels import PROFILES

	if name not in SPECIAL or doc.get("doctype") not in PROFILES:
		return ""
	return Markup(escape_html(special(name, Data(doc)) or "").replace("\n", "<br>"))
