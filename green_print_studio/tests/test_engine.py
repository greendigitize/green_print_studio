import json
import unittest

import frappe

from green_print_studio.engine import codes, layout, native, qr
from green_print_studio.engine.context import Data, arabic_words
from green_print_studio.engine.labels import PROFILES
from green_print_studio.engine.render import page
from green_print_studio.engine.sample_doc import make
from green_print_studio.engine.tax import item_tax


class TestEngine(unittest.TestCase):
	def test_every_document_and_design_renders(self):
		for doctype in PROFILES:
			for design in layout.DESIGNS:
				for lang in ("", "ar", "ur"):
					html = page(layout.sample(doctype, design, lang=lang), make(doctype))
					self.assertIn("SAMPLE-0001", html)
			self.assertIn("SAMPLE-0001", page(layout.sample(doctype, paper="80mm"), make(doctype)))

	def test_tax_v15_text_shared_between_same_items(self):
		doc = {
			"conversion_rate": 2,
			"items": [{"name": "a", "item_code": "X", "net_amount": 100}, {"name": "b", "item_code": "X", "net_amount": 300}],
			"taxes": [{"name": "t", "charge_type": "On Net Total", "rate": 15, "item_wise_tax_detail": json.dumps({"X": [15, 120]})}],
		}
		self.assertEqual({k: v[1] for k, v in item_tax(doc).items()}, {"a": 15, "b": 45})

	def test_tax_v16_table(self):
		doc = {
			"conversion_rate": 1,
			"items": [{"name": "a", "item_code": "X", "net_amount": 100}],
			"taxes": [{"name": "t", "charge_type": "On Net Total", "rate": 15}],
			"item_wise_tax_details": [{"item_row": "a", "tax_row": "t", "rate": 15, "amount": 15}],
		}
		self.assertEqual(item_tax(doc), {"a": (15, 15)})

	def test_codes_are_look_ups_only(self):
		data = Data(make("Sales Invoice"))
		self.assertEqual(codes.fill("{{ party_name }}", data), "Sample Customer Est.")
		self.assertEqual(codes.fill("{{ doc.taxes[0].rate }}", data), codes.fill("{{ taxes[0].rate }}", data))
		self.assertIn("frappe.db", codes.fill('{{ frappe.db.sql("select 1") }}', data))
		self.assertNotIn("<script", codes.fill("<script>{{ doc.name }}", data))
		self.assertIn("{{ nothing_here }}", codes.fill("{{ nothing_here }}", data))

	def test_bad_layout_is_cleaned(self):
		out = layout.clean({"color": "red;}", "design": "x", "blocks": [{"t": "logo", "url": "/files/../../x.png"}, {"t": "bad"}, {"t": "field", "f": "a b"}]}, "Quotation")
		self.assertEqual((out["color"], out["design"], len(out["blocks"])), (layout.DEFAULT_COLOR, "compact", 2))
		self.assertEqual(out["blocks"][0]["url"], "")

	def test_words_and_codes(self):
		self.assertIn("هللة", arabic_words(10.25, "SAR"))
		self.assertTrue(qr.barcode_uri("ACC-SINV-2026-00001").startswith("data:image/png"))
		self.assertIsNone(qr.barcode_uri("فاتورة"))
		self.assertTrue(frappe.db.exists("Role", "Print Studio Manager"))

	def test_places_are_all_or_nothing(self):
		place = {"x": 60, "y": 10, "w": 80, "h": 20}
		out = layout.clean({"blocks": [{"t": "line", "g": place}, {"t": "gap", "g": {"x": 0, "y": 40, "w": 50, "h": 9}}]}, "Quotation")
		self.assertEqual(out["blocks"][0]["g"], {"x": 20, "y": 10, "w": 80, "h": 20})
		out = layout.clean({"blocks": [{"t": "line", "g": place}, {"t": "gap"}]}, "Quotation")
		self.assertFalse(layout.is_free(out))

	def test_table_block(self):
		cells = [{"x": "{{ item.line_no }}: {{ item.item_name }}", "cs": 9}, {}]
		block = {"t": "table", "cw": [30, 30], "rows": [{"c": [{"x": "Head"}], "hd": 1}, {"c": cells, "each": 1}, {"c": [{"img": "javascript:x"}, {"bg": "red"}], "hd": 1}]}
		out = layout.clean({"blocks": [block]}, "Sales Invoice")
		table = out["blocks"][0]
		self.assertEqual((table["cw"], table["rows"][1]["c"][0]["cs"]), ([50, 50], 2))
		self.assertEqual((table["rows"][2]["c"], table["rows"][2].get("hd")), ([{}, {}], None))
		html = page(out, make("Sales Invoice"))
		self.assertIn("1: Steel Pipe 2 inch", html)
		self.assertIn("5: Pipe Clamp 2 inch", html)

	def test_designs_live_without_the_app(self):
		from frappe.utils.jinja import validate_template

		for doctype in PROFILES:
			html = native.template(doctype, layout.sample(doctype))
			validate_template(html)
			self.assertNotIn("green_print(", html)
		packed = native.pack("<p>x</p>", {"doctype": "Quotation", "layouts": []})
		self.assertEqual(native.unpack(packed)["doctype"], "Quotation")
		self.assertIsNone(native.unpack(packed + "changed"))

	def test_typed_text_never_becomes_code(self):
		block = {"t": "text", "x": "{% set a = 1 %}{{ frappe.db.sql(1) }}{# note #}", "lbl": "{{ 1 }}"}
		html = native.template("Quotation", layout.clean({"blocks": [block, {"t": "terms", "lbl": "{{ frappe.session }}"}]}, "Quotation"))
		body = html.split("</style>")[0]
		self.assertNotIn("{{ frappe.db.sql(1) }}<", body)
		self.assertIn('{{ "{{ frappe.session }}" }}', body)

	def test_own_words_and_look(self):
		tx = {"name": {"x": "Own {{ doc.name }}", "ff": "times", "sz": 20, "fg": "#aa0000", "bd": 2}, "vat": {"x": ""}, "vat_l": {"x": ""}, "bad key": {"x": "1"}, "cr": {"ff": "nofont"}}
		raw = {"blocks": [{"t": "co", "tx": tx, "st": {"ff": "calibri", "bg": "#eeeeee"}}, {"t": "table", "bc": "transparent"}]}
		out = layout.clean(raw, "Quotation")
		self.assertEqual(set(out["blocks"][0]["tx"]), {"name", "vat", "vat_l"})
		self.assertEqual(layout.fonts_used(out), ("calibri", "times"))
		for html in (page(out, make("Quotation")), native.template("Quotation", out)):
			self.assertIn("font-size:20px", html)
			self.assertIn("transparent", html)
		self.assertIn("Own SAMPLE-0001", page(out, make("Quotation")))
		self.assertNotIn("300000000000003", page(out, make("Quotation")))

	def test_arabic_words_get_their_own_font(self):
		from green_print_studio.engine.render import arabic

		self.assertEqual(arabic('<b title="شركة">A شركة مصنع 12</b>'), '<b title="شركة">A <span class="az">شركة مصنع</span> 12</b>')

	def test_freight_is_not_vat(self):
		doc = make("Sales Invoice")
		doc["taxes"] = [*doc["taxes"], frappe._dict(charge_type="Actual", description="Freight", tax_amount=20, rate=0)]
		data = Data(doc, "ar")
		self.assertAlmostEqual(data.total_tax - data.vat_total, 20)
		self.assertEqual(codes.lookup("total_before_vat", data), data.money(doc["net_total"] + 20))
