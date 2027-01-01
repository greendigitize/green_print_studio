"""Collects everything a print needs from the voucher. Templates never touch the database."""

import frappe
from frappe.utils import cint, cstr, flt, fmt_money, formatdate, format_datetime, get_fullname, money_in_words, strip_html

from green_print_studio.engine import tax as tax_engine
from green_print_studio.engine.labels import LABELS, PROFILES, TITLES
from green_print_studio.engine.words_ar import number_to_words


class Data:
	"""One voucher, ready to print. Parts are worked out only when a block asks for them."""

	def __init__(self, doc, lang=""):
		self.doc = doc
		self.lang = lang
		self.doctype = doc.get("doctype")
		self.profile = PROFILES[self.doctype]
		self.kind = self.profile["kind"]
		self._cache = {}

	def _get(self, key, make):
		if key not in self._cache:
			self._cache[key] = make()
		return self._cache[key]

	# ---- company -----------------------------------------------------------------------------
	@property
	def company_doc(self):
		def make():
			name = self.doc.get("company")
			if name and frappe.db.exists("Company", name):
				return frappe.get_cached_doc("Company", name)
			return self.doc.get("_company") or frappe._dict(company_name=name)

		return self._get("company_doc", make)

	@property
	def issued(self):
		"""Party details exactly as issued, kept by Green E-Invoicing KSA for invoices already sent to ZATCA."""

		def make():
			if self.doctype not in ("Sales Invoice", "POS Invoice") or not self.doc.get("green_party_snapshot"):
				return frappe._dict()
			try:
				from green_einvoicing_ksa.utils.print_ctx import green_print_context

				return green_print_context(self.doc) or frappe._dict()
			except Exception:
				frappe.log_error(title="Green Print Studio: ZATCA details not available")
				return frappe._dict()

		return self._get("issued", make)

	@property
	def company(self):
		def make():
			c, issued = self.company_doc, self.issued
			address = (
				self.doc.get("company_address_display")
				or (self.profile["side"] == "Supplier" and self.doc.get("billing_address_display"))
				or c.get("_address")
				or default_address("Company", self.doc.get("company"))
			)
			return frappe._dict(
				name=issued.seller_name or c.get("company_name") or self.doc.get("company") or "",
				arabic=issued.seller_name_ar or c.get("green_company_name_ar") or c.get("company_name_in_arabic") or "",
				address=[issued.seller_address] if issued.seller_address else short(address),
				vat=issued.seller_vat or self.doc.get("company_tax_id") or c.get("green_vat_number") or c.get("tax_id") or "",
				cr=issued.seller_crn or c.get("green_crn") or cstr(c.get("registration_details")).strip().split("\n")[0],
				phone=c.get("phone_no") or "",
				email=c.get("email") or "",
				website=c.get("website") or "",
				logo=c.get("company_logo") or "",
				country=c.get("country") or "",
			)

		return self._get("company", make)

	@property
	def vat_label(self):
		"""Name of the tax in this company's country: (header key, tax number key)"""
		country = self.company.country
		if country == "Pakistan":
			return "sales_tax", "ntn"
		if country in ("Saudi Arabia", "United Arab Emirates", "Bahrain", "Oman", "Egypt", "United Kingdom") or not country:
			return "vat", "vat_no"
		return "tax", "tax_no"

	# ---- party -------------------------------------------------------------------------------
	@property
	def party_link(self):
		doc, side = self.doc, self.profile["side"]
		if self.doctype == "Payment Entry":
			return doc.get("party_type"), doc.get("party")
		if self.doctype == "Quotation":
			return doc.get("quotation_to") or "Customer", doc.get("party_name")
		if self.doctype == "Request for Quotation":
			rows = doc.get("suppliers") or []
			return "Supplier", (doc.get("vendor") or (rows[0].get("supplier") if len(rows) == 1 else None))
		return (side, doc.get(side.lower())) if side else (None, None)

	@property
	def party_doc(self):
		def make():
			kind, name = self.party_link
			if kind and name and frappe.db.exists(kind, name):
				return frappe.get_cached_doc(kind, name)
			return self.doc.get("_party") or frappe._dict()

		return self._get("party_doc", make)

	@property
	def party(self):
		def make():
			doc, p, issued = self.doc, self.party_doc, self.issued
			kind, name = self.party_link
			title = (
				issued.buyer_name
				or doc.get("customer_name")
				or doc.get("supplier_name")
				or (self.doctype == "Payment Entry" and doc.get("party_name"))
				or p.get("customer_name")
				or p.get("supplier_name")
				or p.get("employee_name")
				or p.get("lead_name")
				or name
				or ""
			)
			if self.doctype == "Request for Quotation" and not name:
				title = ", ".join(cstr(r.get("supplier_name") or r.get("supplier")) for r in doc.get("suppliers") or [])
			address = doc.get("address_display") or p.get("_address")
			if not address and kind in ("Customer", "Supplier"):
				address = default_address(kind, name)
			return frappe._dict(
				name=title,
				address=[issued.buyer_address] if issued.buyer_address else short(address),
				vat=issued.buyer_vat or doc.get("tax_id") or p.get("green_vat_number") or p.get("tax_id") or "",
				phone=doc.get("contact_mobile") or p.get("mobile_no") or "",
				email=doc.get("contact_email") or p.get("email_id") or "",
				contact=doc.get("contact_display") or "",
				shipping=short(doc.get("shipping_address") if "<" in cstr(doc.get("shipping_address")) else doc.get("shipping_address_display") or doc.get("shipping_address")),
			)

		return self._get("party", make)

	@property
	def party_label(self):
		if self.doctype == "Payment Entry":
			return {"Receive": "received_from", "Pay": "paid_to"}.get(self.doc.get("payment_type"), "party")
		return self.profile["party"]

	@property
	def remarks(self):
		doc = self.doc
		text = cstr(doc.get("user_remark") or doc.get("remark") or doc.get("remarks")).strip()
		return "" if text.lower() == "no remarks" else text

	# ---- title -------------------------------------------------------------------------------
	@property
	def title(self):
		doc, kind = self.doc, self.doctype
		if kind in ("Sales Invoice", "POS Invoice"):
			if cint(doc.get("is_return")):
				return TITLES["credit_note"]
			if cint(doc.get("is_debit_note")):
				return TITLES["debit_note"]
			if not doc.get("taxes"):
				return TITLES["invoice"]
			if self.company.country == "Saudi Arabia" and not self.party.vat:
				return TITLES["simplified"]
		elif cint(doc.get("is_return")):
			return TITLES[{"Delivery Note": "sales_return", "Purchase Invoice": "debit_note"}.get(kind, "purchase_return")]
		elif kind == "Payment Entry":
			return TITLES[{"Receive": "receipt", "Internal Transfer": "transfer"}.get(doc.get("payment_type"), kind)]
		return TITLES[kind]

	# ---- money -------------------------------------------------------------------------------
	@property
	def precision(self):
		def make():
			try:
				return cint(self.doc.precision("grand_total" if self.kind in ("items", "qty") else "total_debit" if self.kind == "journal" else "paid_amount"))
			except Exception:
				return 2

		return self._get("precision", make)

	def money(self, value, precision=None):
		return fmt_money(flt(value), precision=self.precision if precision is None else precision)

	@property
	def currency(self):
		doc = self.doc
		if self.doctype == "Payment Entry":
			return doc.get("paid_to_account_currency" if doc.get("payment_type") == "Pay" else "paid_from_account_currency") or ""
		if self.doctype == "Journal Entry":
			return self.company_doc.get("default_currency") or ""
		return doc.get("currency") or self.company_doc.get("default_currency") or ""

	@property
	def grand(self):
		"""The one amount this voucher is about."""
		doc = self.doc
		if self.doctype == "Payment Entry":
			return flt(doc.get("received_amount" if doc.get("payment_type") == "Pay" else "paid_amount"))
		if self.doctype == "Journal Entry":
			return flt(doc.get("total_debit"))
		return flt(doc.get("rounded_total")) or flt(doc.get("grand_total"))

	@property
	def item_tax(self):
		return self._get("item_tax", lambda: tax_engine.item_tax(self.doc))

	@property
	def total_tax(self):
		return sum(self._tax_amount(t) for t in self.doc.get("taxes") or [] if t.get("category") != "Valuation")

	def _tax_amount(self, t):
		value = t.get("tax_amount_after_discount_amount")
		value = flt(t.get("tax_amount")) if value is None else flt(value)
		return -value if t.get("add_deduct_tax") == "Deduct" else value

	@property
	def vat_total(self):
		"""Tax worked out by rate. Freight and other fixed charges in the tax table are not VAT."""
		return sum(self._tax_amount(t) for t in self.doc.get("taxes") or [] if t.get("charge_type") != "Actual" and t.get("category") != "Valuation" and not t.get("is_tax_withholding_account"))

	def totals(self, show_paid=False):
		"""[(label key or (text,), amount or qty text, style)]"""
		doc, rows = self.doc, []
		if self.kind == "qty":
			return [("total_qty", number(doc.get("total_qty") or sum(flt(r.get("qty")) for r in doc.get("items") or [])), "g")]
		if self.kind in ("payment", "journal"):
			return [("grand_total", self.money(self.grand), "g")]
		taxes = [t for t in doc.get("taxes") or [] if t.get("category") != "Valuation" and self._tax_amount(t)]
		inclusive = any(cint(t.get("included_in_print_rate")) for t in taxes)
		discount = flt(doc.get("discount_amount"))
		if discount and doc.get("apply_discount_on") != "Grand Total" and not inclusive:
			rows += [("total", self.money(doc.get("total")), ""), ("discount", self.money(-discount), "")]
		if taxes or discount:
			rows.append(("net_total", self.money(doc.get("net_total")), ""))
		for t in taxes:
			rows.append((self._tax_name(t), self.money(self._tax_amount(t)), ""))
		if flt(doc.get("rounding_adjustment")) and flt(doc.get("rounded_total")):
			rows.append(("rounding", self.money(doc.get("rounding_adjustment")), ""))
		rows.append(("grand_total", self.money(self.grand), "g"))
		if show_paid and doc.get("outstanding_amount" if self.doctype != "Sales Order" else "advance_paid") is not None:
			balance = flt(doc.get("outstanding_amount")) if self.doctype != "Sales Order" else self.grand - flt(doc.get("advance_paid"))
			rows += [("paid", self.money(self.grand - balance), ""), ("balance", self.money(balance), "b")]
		return rows

	def _tax_name(self, t):
		"""VAT rows get the bilingual tax name with the rate; any other charge keeps its own description."""
		rate = flt(t.get("rate"))
		if t.get("charge_type") == "Actual" or not rate:
			return (strip_html(cstr(t.get("description") or t.get("account_head"))),)
		text = strip_html(cstr(t.get("description") or t.get("account_head"))).strip()
		key = self.vat_label[0]
		if self.lang and any(w in text.lower() for w in ("vat", "sales tax", "gst", "ضريبة")) and "further" not in text.lower():
			return (key, f" {rate:g}%")
		return (text if "%" in text else f"{text} {rate:g}%",)

	def words(self):
		"""(English sentence, second language sentence)"""
		currency = self.currency
		if self.doctype not in ("Payment Entry", "Journal Entry") and self.doc.get("in_words"):
			english = self.doc.get("in_words")
		else:
			english = money_in_words(self.grand, currency) if self.grand else ""
		return english, arabic_words(self.grand, currency) if self.lang == "ar" and self.grand else ""

	# ---- rows --------------------------------------------------------------------------------
	def rows(self):
		if self.doctype == "Payment Entry":
			return self._get("rows", self._payment_rows)
		if self.doctype == "Journal Entry":
			return self._get("rows", self._journal_rows)
		return self.doc.get("items") or []

	def _journal_rows(self):
		out = []
		for r in self.doc.get("accounts") or []:
			reference = " ".join(cstr(r.get(f)) for f in ("reference_type", "reference_name") if r.get(f))
			desc = cstr(r.get("user_remark")).strip() or " · ".join(p for p in (cstr(r.get("party")), reference) if p)
			out.append(_row(r, account=account_name(r.get("account")), description=desc, debit=flt(r.get("debit")), credit=flt(r.get("credit"))))
		return out

	def _payment_rows(self):
		"""Payment Entry as debit / credit, in company currency like the ledger."""
		doc = self.doc
		party = cstr(doc.get("party_name") or doc.get("party"))
		out = [
			frappe._dict(account=account_name(doc.get("paid_to")), description=party if doc.get("payment_type") == "Pay" else "", debit=flt(doc.get("base_received_amount")), credit=0),
			frappe._dict(account=account_name(doc.get("paid_from")), description=party if doc.get("payment_type") == "Receive" else "", debit=0, credit=flt(doc.get("base_paid_amount"))),
		]
		for d in doc.get("deductions") or []:
			amount = flt(d.get("amount"))
			out.append(frappe._dict(account=account_name(d.get("account")), description=cstr(d.get("description")), debit=max(amount, 0), credit=max(-amount, 0)))
		for t in doc.get("taxes") or []:
			amount = flt(t.get("base_tax_amount")) * (-1 if t.get("add_deduct_tax") == "Deduct" else 1)
			if amount:
				debit = (amount > 0) == (doc.get("payment_type") == "Pay")
				out.append(frappe._dict(account=account_name(t.get("account_head")), description=strip_html(cstr(t.get("description"))), debit=abs(amount) if debit else 0, credit=0 if debit else abs(amount)))
		return out

	# ---- bank, qr, people ----------------------------------------------------------------------
	@property
	def bank(self):
		def make():
			if self.doc.get("_bank"):
				return self.doc.get("_bank")
			company = self.doc.get("company")
			if not company:
				return None
			rows = frappe.get_all(
				"Bank Account",
				filters={"is_company_account": 1, "company": company, "disabled": 0},
				fields=["account_name", "bank", "bank_account_no", "iban", "branch_code"],
				order_by="is_default desc, creation asc",
				limit=1,
				ignore_permissions=True,
			)
			return rows[0] if rows else None

		return self._get("bank", make)

	def qr(self, fieldname=""):
		"""Text or image URL of the real QR. Never an invented one."""
		doc = self.doc
		if fieldname:
			return cstr(doc.get(fieldname))
		return cstr(doc.get("green_zatca_qr") or doc.get("fbr_invoice_number") or doc.get("custom_fbr_invoice_no") or doc.get("ksa_einv_qr"))

	@property
	def user(self):
		return get_fullname(self.doc.get("owner")) if self.doc.get("owner") else ""


def _row(source, **values):
	data = frappe._dict(source if isinstance(source, dict) else source.as_dict())
	data.update(values)
	return data


def account_name(account):
	"""`1310 - Debtors - ABC` -> `Debtors`"""
	if not account:
		return ""
	return frappe.db.get_value("Account", account, "account_name", cache=True) or cstr(account)


def default_address(doctype, name):
	if not name:
		return ""
	try:
		from frappe.contacts.doctype.address.address import get_address_display, get_default_address

		address = get_default_address(doctype, name)
		if not address:
			return ""
		return get_address_display(frappe.get_cached_doc("Address", address).as_dict())
	except Exception:
		return ""


def lines(value):
	"""HTML or text address -> list of plain lines."""
	import re

	text = re.sub(r"<br\s*/?>|</p>|</div>|\n", "\n", cstr(value))
	return [t for t in (strip_html(p).replace("&amp;", "&").strip(" ,\t\r") for p in text.split("\n")) if t]


def short(address):
	"""Street on the first line, city, postcode and country together on the second."""
	parts = lines(address)
	return parts if len(parts) < 3 else [parts[0], ", ".join(parts[1:])]


def number(value):
	"""12.0 -> 12, 1234.5 -> 1,234.5"""
	value = flt(value, 3)
	return f"{int(value):,}" if value == int(value) else f"{value:,.3f}".rstrip("0")


UNITS_AR = {
	"SAR": ("ريال", "هللة", 100), "AED": ("درهم", "فلس", 100), "QAR": ("ريال قطري", "درهم", 100), "EGP": ("جنيه", "قرش", 100),
	"BHD": ("دينار بحريني", "فلس", 1000), "KWD": ("دينار كويتي", "فلس", 1000), "OMR": ("ريال عماني", "بيسة", 1000),
	"USD": ("دولار أمريكي", "سنت", 100), "PKR": ("روبية باكستانية", "بيسة", 100),
}  # fmt: skip


def arabic_words(amount, currency):
	major, minor, parts = UNITS_AR.get(currency, (currency or "", "", 100))
	units = int(round(abs(flt(amount)) * parts))
	whole, fraction = divmod(units, parts)
	text = f"{number_to_words(whole)} {major}".strip()
	if fraction:
		text += f" و{number_to_words(fraction)} {minor}" if minor else f" و{fraction}/{parts}"
	return text + " فقط"


def format_value(df, value, data):
	"""Printable plain text of any field value."""
	if value in (None, ""):
		return ""
	kind = df.fieldtype if df else ""
	if kind in ("Currency",):
		return data.money(value)
	if kind in ("Float", "Int"):
		return number(value)
	if kind == "Percent":
		return f"{flt(value):g}%"
	if kind == "Date":
		return formatdate(value)
	if kind == "Datetime":
		return format_datetime(value)
	if kind == "Time":
		return cstr(value).split(".")[0]
	if kind == "Check":
		return "Yes" if cint(value) else "No"
	if kind in ("Text Editor", "HTML Editor", "Small Text", "Text", "Long Text"):
		return "\n".join(lines(value))
	return cstr(value)


assert set(k for p in PROFILES.values() for k in p["meta"]) <= set(LABELS)
