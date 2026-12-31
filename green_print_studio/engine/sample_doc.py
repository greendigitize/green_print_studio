"""A made-up voucher for the Studio while the site has no real one yet."""

import frappe
from frappe.utils import add_days, nowdate

from green_print_studio.engine.labels import PROFILES

LINES = [
	("ITEM-001", "Steel Pipe 2 inch", "GI, 6 meter", 40, 85.0),
	("ITEM-002", "Ball Valve 1 inch", "Brass, full bore", 25, 42.5),
	("ITEM-003", "PVC Elbow 90", "Pressure class 10", 200, 3.75),
	("ITEM-004", "Teflon Tape", "12 mm x 10 m", 100, 1.5),
	("ITEM-005", "Pipe Clamp 2 inch", "Zinc plated", 150, 4.2),
]


def make(doctype):
	profile = PROFILES[doctype]
	company = frappe._dict(
		doctype="Company", company_name="Sample Trading Co.", green_company_name_ar="شركة العينة التجارية", tax_id="300000000000003",
		registration_details="1010000000", default_currency="SAR", country="Saudi Arabia", _address="Olaya Street<br>Riyadh 12241",
	)  # fmt: skip
	party = frappe._dict(doctype=profile["side"] or "Customer", customer_name="Sample Customer Est.", tax_id="311111111100003", _address="King Fahd Road<br>Riyadh 12211")
	doc = frappe._dict(
		doctype=doctype, name="SAMPLE-0001", _sample=1, docstatus=1, _company=company, _party=party, currency="SAR", conversion_rate=1,
		posting_date=nowdate(), transaction_date=nowdate(), due_date=add_days(nowdate(), 30), valid_till=add_days(nowdate(), 30),
		delivery_date=add_days(nowdate(), 7), schedule_date=add_days(nowdate(), 7), po_no="PO-7781", bill_no="INV-559", owner="Administrator",
		terms="Payment within 30 days.", _bank=frappe._dict(bank="Sample Bank", account_name="Sample Trading Co.", bank_account_no="0000000000", iban="SA0000000000000000000000"),
	)  # fmt: skip
	if profile["kind"] in ("items", "qty"):
		doc["items"] = [
			frappe._dict(name=f"r{i}", idx=i, item_code=c, item_name=n, description=d, qty=q, uom="Nos", rate=r, amount=q * r, net_amount=q * r, net_rate=r, warehouse="Main Store")
			for i, (c, n, d, q, r) in enumerate(LINES, start=1)
		]
		net = sum(r.amount for r in doc["items"])
		vat = round(net * 0.15, 2)
		doc.update(total=net, net_total=net, total_qty=sum(r.qty for r in doc["items"]), grand_total=net + vat, outstanding_amount=net + vat)
		doc["taxes"] = [frappe._dict(name="t1", idx=1, charge_type="On Net Total", description="VAT 15%", account_head="VAT 15%", rate=15, tax_amount=vat)]
	elif profile["kind"] == "payment":
		doc.update(
			payment_type="Receive", party_type="Customer", party_name="Sample Customer Est.", paid_from="Debtors", paid_to="Bank Account", mode_of_payment="Bank Transfer",
			reference_no="REF-1001", reference_date=nowdate(), paid_amount=6891.38, received_amount=6891.38, base_paid_amount=6891.38, base_received_amount=6891.38,
			paid_from_account_currency="SAR", paid_to_account_currency="SAR",
			references=[frappe._dict(reference_name="SINV-0042", total_amount=6891.38, allocated_amount=6891.38)],
		)  # fmt: skip
	else:
		doc.update(
			voucher_type="Journal Entry", user_remark="Office expenses", total_debit=4620, total_credit=4620,
			accounts=[
				frappe._dict(account="Office Rent", debit=4000, credit=0, user_remark="Monthly rent"),
				frappe._dict(account="Electricity", debit=620, credit=0, user_remark="Electricity bill"),
				frappe._dict(account="Bank Account", debit=0, credit=4620, user_remark="Cheque 1001"),
			],
		)  # fmt: skip
	return doc
