"""All printed words in English, Arabic and Urdu, and what each document looks like by default."""

LABELS = {
	"number": ("Number", "الرقم", "نمبر"),
	"date": ("Date", "التاريخ", "تاریخ"),
	"due_date": ("Due Date", "تاريخ الاستحقاق", "آخری تاریخ"),
	"valid_till": ("Valid Till", "صالح حتى", "میعاد"),
	"delivery_date": ("Delivery Date", "تاريخ التسليم", "ترسیل کی تاریخ"),
	"schedule_date": ("Required By", "مطلوب بتاريخ", "مطلوبہ تاریخ"),
	"po_no": ("Customer PO", "أمر شراء العميل", "پرچیز آرڈر نمبر"),
	"bill_no": ("Supplier Invoice", "فاتورة المورد", "سپلائر انوائس"),
	"bill_date": ("Supplier Invoice Date", "تاريخ فاتورة المورد", "سپلائر انوائس تاریخ"),
	"mode_of_payment": ("Mode of Payment", "طريقة الدفع", "ادائیگی کا طریقہ"),
	"reference_no": ("Cheque / Ref No", "رقم الشيك / المرجع", "چیک / حوالہ نمبر"),
	"reference_date": ("Reference Date", "تاريخ المرجع", "حوالہ تاریخ"),
	"voucher_type": ("Voucher Type", "نوع القيد", "واؤچر کی قسم"),
	"vehicle_no": ("Vehicle No", "رقم المركبة", "گاڑی نمبر"),
	"buyer": ("Buyer", "المشتري", "خریدار"),
	"customer": ("Customer", "العميل", "گاہک"),
	"supplier": ("Supplier", "المورد", "سپلائر"),
	"deliver_to": ("Deliver To", "التسليم إلى", "وصول کنندہ"),
	"received_from": ("Received From", "استلمنا من", "وصول از"),
	"paid_to": ("Paid To", "دفعنا إلى", "ادائیگی بنام"),
	"party": ("Party", "الطرف", "پارٹی"),
	"remarks": ("Remarks", "ملاحظات", "تفصیل"),
	"vat_no": ("VAT No", "الرقم الضريبي", "ٹیکس نمبر"),
	"tax_no": ("Tax No", "الرقم الضريبي", "ٹیکس نمبر"),
	"ntn": ("NTN", "الرقم الضريبي", "این ٹی این"),
	"cr_no": ("CR No", "السجل التجاري", "رجسٹریشن نمبر"),
	"item": ("Item", "الصنف", "آئٹم"),
	"qty": ("Qty", "الكمية", "مقدار"),
	"uom": ("UOM", "الوحدة", "یونٹ"),
	"rate": ("Rate", "السعر", "ریٹ"),
	"amount": ("Amount", "المبلغ", "رقم"),
	"net_amount": ("Net Amount", "الصافي", "خالص رقم"),
	"discount": ("Discount", "الخصم", "رعایت"),
	"vat": ("VAT", "الضريبة", "ٹیکس"),
	"tax": ("Tax", "الضريبة", "ٹیکس"),
	"sales_tax": ("Sales Tax", "الضريبة", "سیلز ٹیکس"),
	"vat_rate": ("VAT %", "نسبة الضريبة", "ٹیکس %"),
	"total_incl": ("Total", "الإجمالي", "کل"),
	"warehouse": ("Warehouse", "المستودع", "گودام"),
	"batch_no": ("Batch No", "رقم الدفعة", "بیچ نمبر"),
	"serial_no": ("Serial No", "الرقم التسلسلي", "سیریل نمبر"),
	"item_code": ("Item Code", "رمز الصنف", "آئٹم کوڈ"),
	"account": ("Account", "الحساب", "اکاؤنٹ"),
	"description": ("Description", "البيان", "تفصیل"),
	"debit": ("Debit", "مدين", "ڈیبٹ"),
	"credit": ("Credit", "دائن", "کریڈٹ"),
	"total": ("Total", "الإجمالي", "کل"),
	"net_total": ("Net Total", "الإجمالي قبل الضريبة", "ٹیکس سے پہلے"),
	"grand_total": ("Total", "الإجمالي المستحق", "کل رقم"),
	"rounding": ("Rounding", "التقريب", "راؤنڈنگ"),
	"paid": ("Paid", "المدفوع", "ادا شدہ"),
	"balance": ("Balance Due", "المتبقي", "بقایا"),
	"total_qty": ("Total Quantity", "إجمالي الكمية", "کل مقدار"),
	"words": ("Amount in Words", "المبلغ كتابة", "رقم الفاظ میں"),
	"bank": ("Bank Details", "تفاصيل البنك", "بینک کی تفصیل"),
	"account_no": ("Account No", "رقم الحساب", "اکاؤنٹ نمبر"),
	"iban": ("IBAN", "الآيبان", "آئی بین"),
	"terms": ("Terms", "الشروط", "شرائط"),
	"against": ("Against", "مقابل", "بمقابلہ"),
	"invoice_total": ("Invoice Total", "إجمالي الفاتورة", "انوائس کی رقم"),
	"allocated": ("Amount Paid", "المبلغ المدفوع", "ادا شدہ رقم"),
	"issued_by": ("Issued by", "أصدره", "جاری کنندہ"),
	"checked_by": ("Checked by", "راجعه", "جانچ"),
	"approved_by": ("Approved by", "اعتمده", "منظور کنندہ"),
	"received_by": ("Received by", "استلمه", "وصول کنندہ"),
	"draft": ("DRAFT", "مسودة", "مسودہ"),
	"cancelled": ("CANCELLED", "ملغاة", "منسوخ"),
	"page": ("Page", "صفحة", "صفحہ"),
}

TITLES = {
	"Quotation": ("Quotation", "عرض سعر", "کوٹیشن"),
	"Sales Order": ("Sales Order", "أمر بيع", "سیلز آرڈر"),
	"Delivery Note": ("Delivery Note", "إشعار تسليم", "ڈیلیوری نوٹ"),
	"Sales Invoice": ("Tax Invoice", "فاتورة ضريبية", "ٹیکس انوائس"),
	"POS Invoice": ("Tax Invoice", "فاتورة ضريبية", "ٹیکس انوائس"),
	"Request for Quotation": ("Request for Quotation", "طلب عرض سعر", "کوٹیشن کی درخواست"),
	"Supplier Quotation": ("Supplier Quotation", "عرض سعر المورد", "سپلائر کوٹیشن"),
	"Purchase Order": ("Purchase Order", "أمر شراء", "پرچیز آرڈر"),
	"Purchase Receipt": ("Goods Received Note", "إشعار استلام بضاعة", "مال وصولی نوٹ"),
	"Purchase Invoice": ("Purchase Invoice", "فاتورة مشتريات", "پرچیز انوائس"),
	"Payment Entry": ("Payment Voucher", "سند صرف", "ادائیگی واؤچر"),
	"Journal Entry": ("Journal Voucher", "قيد يومية", "جرنل واؤچر"),
	# variants
	"invoice": ("Invoice", "فاتورة", "انوائس"),
	"simplified": ("Simplified Tax Invoice", "فاتورة ضريبية مبسطة", "ٹیکس انوائس"),
	"credit_note": ("Credit Note", "إشعار دائن", "کریڈٹ نوٹ"),
	"debit_note": ("Debit Note", "إشعار مدين", "ڈیبٹ نوٹ"),
	"sales_return": ("Sales Return", "مرتجع مبيعات", "سیلز ریٹرن"),
	"purchase_return": ("Purchase Return", "مرتجع مشتريات", "پرچیز ریٹرن"),
	"receipt": ("Receipt Voucher", "سند قبض", "رسید"),
	"transfer": ("Internal Transfer", "تحويل داخلي", "اندرونی منتقلی"),
}

# kind: items = priced item table, qty = item table without prices, payment, journal
# side: which party the document belongs to
PROFILES = {
	"Quotation": dict(kind="items", side="Customer", party="customer", date="transaction_date", meta=["valid_till"]),
	"Sales Order": dict(kind="items", side="Customer", party="customer", date="transaction_date", meta=["delivery_date", "po_no"]),
	"Delivery Note": dict(kind="qty", side="Customer", party="deliver_to", date="posting_date", meta=["po_no", "vehicle_no"]),
	"Sales Invoice": dict(kind="items", side="Customer", party="buyer", date="posting_date", meta=["due_date", "po_no"]),
	"POS Invoice": dict(kind="items", side="Customer", party="buyer", date="posting_date", meta=[]),
	"Request for Quotation": dict(kind="qty", side="Supplier", party="supplier", date="transaction_date", meta=["schedule_date"]),
	"Supplier Quotation": dict(kind="items", side="Supplier", party="supplier", date="transaction_date", meta=["valid_till"]),
	"Purchase Order": dict(kind="items", side="Supplier", party="supplier", date="transaction_date", meta=["schedule_date"]),
	"Purchase Receipt": dict(kind="qty", side="Supplier", party="supplier", date="posting_date", meta=[]),
	"Purchase Invoice": dict(kind="items", side="Supplier", party="supplier", date="posting_date", meta=["bill_no", "bill_date", "due_date"]),
	"Payment Entry": dict(kind="payment", side="", party="party", date="posting_date", meta=["mode_of_payment", "reference_no", "reference_date"]),
	"Journal Entry": dict(kind="journal", side="", party="remarks", date="posting_date", meta=["voucher_type"]),
}

LANGS = {"": None, "ar": 1, "ur": 2}


def label(key, lang="", br=False, suffix=""):
	"""Bilingual label as safe HTML."""
	return bilingual(LABELS.get(key) or (key, "", ""), lang, br, suffix)


def bilingual(words, lang="", br=False, suffix=""):
	from frappe.utils import escape_html

	text = escape_html(words[0]) + escape_html(suffix)
	pos = LANGS.get(lang)
	if pos and words[pos]:
		text += ("<br>" if br else " ") + f'<span class="ar" dir="rtl">{escape_html(words[pos])}</span>&lrm;'
	return text
