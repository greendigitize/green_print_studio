"""Tax per item line, the same way on ERPNext v15 and v16.

v15 keeps a JSON text on every tax row (item_wise_tax_detail), v16 keeps a child table on the voucher
(item_wise_tax_details). Both hold company currency. If neither is there, it is worked out from the rates.
"""

import json

from frappe.utils import cint, flt


def item_tax(doc):
	"""{item row name (or idx): (rate, tax amount in voucher currency)}"""
	items = doc.get("items") or []
	taxes = [t for t in (doc.get("taxes") or []) if t.get("charge_type") != "Actual" and _counts(t)]
	if not items or not taxes:
		return {}
	conversion = flt(doc.get("conversion_rate")) or 1
	result = {}

	details = doc.get("item_wise_tax_details")
	if details:
		wanted = {t.get("name"): _sign(t) for t in taxes}
		for d in details:
			if d.get("tax_row") in wanted:
				_add(result, d.get("item_row"), flt(d.get("rate")), flt(d.get("amount")) / conversion)
		if result:
			return result

	for tax in taxes:
		stored = _json(tax.get("item_wise_tax_detail"))
		for key, rows in _by_item(items).items():
			value = stored.get(key)
			if isinstance(value, (list, tuple)) and len(value) > 1:
				rate, amount = flt(value[0]), flt(value[1]) / conversion * _sign(tax)
				# v15 stores one figure per item code: share it between the lines of that item
				base = sum(flt(r.get("net_amount")) for r in rows)
				for r in rows:
					share = flt(r.get("net_amount")) / base if base else 1 / len(rows)
					_add(result, _key(r), rate, amount * share)
			else:
				for r in rows:
					rate = _rate(r, tax)
					_add(result, _key(r), rate, flt(r.get("net_amount")) * rate / 100 * _sign(tax))
	return result


def uniform_rate(tax_map):
	rates = {round(v[0], 4) for v in tax_map.values()}
	return rates.pop() if len(rates) == 1 else None


def _add(result, key, rate, amount):
	old = result.get(key, (0, 0))
	result[key] = (old[0] + rate, old[1] + amount)


def _key(row):
	return row.get("name") or row.get("idx")


def _by_item(items):
	groups = {}
	for row in items:
		groups.setdefault(row.get("item_code") or row.get("item_name"), []).append(row)
	return groups


def _rate(row, tax):
	own = _json(row.get("item_tax_rate"))
	value = own.get(tax.get("account_head"))
	return flt(tax.get("rate")) if value is None else flt(value)


def _counts(tax):
	return tax.get("category") != "Valuation" and not cint(tax.get("is_tax_withholding_account"))


def _sign(tax):
	return -1 if tax.get("add_deduct_tax") == "Deduct" else 1


def _json(value):
	if isinstance(value, dict):
		return value
	try:
		value = json.loads(value or "{}")
	except (TypeError, ValueError):
		return {}
	return value if isinstance(value, dict) else {}
