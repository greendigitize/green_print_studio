import json
import re

import frappe
from frappe import _
from frappe.model.document import Document

from green_print_studio.engine.labels import PROFILES
from green_print_studio.engine.layout import clean


class GreenPrintLayout(Document):
	def validate(self):
		if not re.match(r"^[^\"'<>{}\\%/]{3,120}$", self.title or ""):
			frappe.throw(_("Please give the layout a name of 3 to 120 characters, without quotes, brackets, % or slashes."))
		if self.document_type not in PROFILES:
			frappe.throw(_("{0} is not available in Green Print Studio").format(self.document_type))
		if self.is_new() and not self.flags.taking_back and not self.only_company and frappe.db.exists("Print Format", self.title):
			frappe.throw(_("A Print Format named {0} already exists. Please choose another name.").format(frappe.bold(self.title)))
		for field in ("draft", "published"):
			if self.get(field):
				self.set(field, json.dumps(clean(self.get(field), self.document_type)))
		self.status = "Draft" if not self.published else "Published" if self.draft == self.published else "Published, with changes"

	def on_trash(self):
		if not self.print_format or not frappe.db.exists("Print Format", self.print_format):
			return
		if frappe.db.get_value("Print Format", self.print_format, "module") != "Green Print Studio":
			return
		frappe.db.delete("Property Setter", {"doc_type": self.document_type, "property": "default_print_format", "value": self.print_format})
		print_format, self.print_format = self.print_format, None
		self.db_set("print_format", None, update_modified=False)
		frappe.delete_doc("Print Format", print_format, ignore_permissions=True, force=True)
		frappe.clear_cache(doctype=self.document_type)
