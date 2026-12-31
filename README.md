# Green Print Studio

![License: MIT](https://img.shields.io/badge/License-MIT-green) ![ERPNext](https://img.shields.io/badge/ERPNext-v15%20%7C%20v16-blue) ![Frappe](https://img.shields.io/badge/Frappe-Framework-0b6b52) ![Languages](https://img.shields.io/badge/Print-English%20%7C%20Arabic%20%7C%20Urdu-8a1c33) ![Free Forever](https://img.shields.io/badge/Free-Forever-brightgreen) ![PRs welcome](https://img.shields.io/badge/PRs-welcome-orange)

Drag and drop print designer for ERPNext. Start from a ready design, move the blocks where you want them, publish, and print from ERPNext's own Print screen.

![Studio](assets/01-studio.png)

## Features

- **Drag and drop**: company, title, party, items table, totals, words, bank, QR, barcode, signatures, own text and any field, full or half width, with undo and redo
- **8 ready designs**: Compact, Classic, Band, Boxed, Sidebar, Executive, Capsule and Mono, in any color, plus 80mm thermal receipt
- **12 documents**: Quotation, Sales Order, Delivery Note, Sales Invoice, POS Invoice, Request for Quotation, Supplier Quotation, Purchase Order, Purchase Receipt, Purchase Invoice, Payment Entry and Journal Entry
- **English, English + Arabic, English + Urdu**, with the amount in Arabic words
- **Correct tax on both versions**: VAT per line on v15 and v16, discounts, tax included in price, credit and debit notes
- **Real QR only**: prints the QR of [Green E-Invoicing KSA](https://github.com/greendigitize/green_einvoicing_ksa) or [Green E-Invoicing FBR](https://github.com/greendigitize/green_einvoicing_fbr) when the invoice has one
- **Code List**: every place on the print, its text and the code behind it, with search, copy, CSV and print
- **Draft and Publish**: running prints change only when you publish, and older versions can be brought back
- **One company, own design**: a layout can be made for a single company and is then used automatically

## Benefits

- Works with your Letter Head, language and permissions; no fields are added to your vouchers
- Another app's default print (for example Green ZATCA) is left as it is
- Long invoices repeat the table heading on every page
- Fonts travel inside the print, so Arabic and Urdu look right in every PDF
- Uninstalling gives your earlier default prints back

## Installation

```bash
cd ~/frappe-bench
bench get-app https://github.com/greendigitize/green_print_studio.git
bench --site your-site install-app green_print_studio
bench restart
```

Give the role **Print Studio Manager** to the users who may design prints. Everybody else only prints.

## Codes

Codes go into the Text, Terms and Title blocks. The **Code List** tab shows all of them for the open document, custom fields included.

| Text | Code |
|---|---|
| Customer / Supplier name | `{{ party_name }}` |
| Company VAT / Tax No | `{{ company_vat }}` |
| Voucher number | `{{ doc.name }}` |
| Any voucher field | `{{ doc.fieldname }}` |
| Field of the item line (Text column of the Items Table) | `{{ item.batch_no }}` |
| First line of another table | `{{ taxes[0].rate }}` |
| Company or party record | `{{ company.phone_no }}` `{{ party.tax_id }}` |
| Total VAT, final total | `{{ total_tax }}` `{{ grand_total }}` |
| Amount in words | `{{ amount_in_words }}` `{{ amount_in_words_ar }}` |

In a Letter Head or your own Print Format the ready-made codes work as `{{ green_value(doc, "total_tax") }}`.

## Contact

greendigitize@gmail.com by HAFIZ SAQIB. The idea of a large ready-made print library comes from [ERPNext Print Pack](https://github.com/ERPNEXT-PAKISTAN/ERPNext-Print-Pack) (MIT); this app is written from the start with its own engine.

Made with 💝 from Pakistan
