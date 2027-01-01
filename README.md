# Green Print Studio

![License: MIT](https://img.shields.io/badge/License-MIT-green) ![ERPNext](https://img.shields.io/badge/ERPNext-v15%20%7C%20v16-blue) ![Frappe](https://img.shields.io/badge/Frappe-Framework-0b6b52) ![Languages](https://img.shields.io/badge/Print-English%20%7C%20Arabic%20%7C%20Urdu-8a1c33) ![Free Forever](https://img.shields.io/badge/Free-Forever-brightgreen) ![PRs welcome](https://img.shields.io/badge/PRs-welcome-orange)

Drag and drop print designer for ERPNext. Start from a ready design, move the blocks where you want them, publish, and print from ERPNext's own Print screen.

![Studio](assets/01-studio.png)

| Double-click and write | Table with codes |
|---|---|
| ![Write anywhere](assets/05-write-anywhere.png) | ![Table](assets/06-table.png) |

## Features

- **Free placement**: drag company, title, party, items, totals, words, bank, QR, barcode, signatures, own text or any field to any place on the paper; dropped on another block the two swap, everything else stays where it is
- **Free size**: pull the corners of any block, or type width and height in mm
- **Write anywhere**: double-click any text on the paper and change it; font, size, color, fill, bold, italic and underline for one text or for the whole block
- **Table like in a word processor**: any number of rows and columns, merge and split, borders (also transparent), fonts, colors, row heights and column widths by mouse, text or codes in every cell, images, logo and QR in a cell, paste from Excel, one row that repeats for every item, headings on every page
- **Back, Save, Forward, Save As and Reset**: nothing changes until you save, Save As keeps the original and makes a new print format, and Reset brings the original design back
- **Full Page**: the Studio over the whole window; the tools stay beside the paper while you scroll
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
- Your designs are yours: when the app is removed, every design stays in ERPNext as a complete Print Format of its own and keeps printing; install the app again and they open in the Studio again

## Installation

```bash
cd ~/frappe-bench
bench get-app https://github.com/greendigitize/green_print_studio.git
bench --site your-site install-app green_print_studio
bench --site your-site migrate
bench --site your-site clear-cache
bench restart
```

Give the role **Print Studio Manager** to the users who may design prints. Everybody else only prints.

## Codes

Codes go into any text on the paper and into table cells. The **Code List** tab shows all of them for the open document, custom fields included.

| Text | Code |
|---|---|
| Customer / Supplier name | `{{ party_name }}` |
| Company VAT / Tax No | `{{ company_vat }}` |
| Voucher number | `{{ doc.name }}` |
| Any voucher field | `{{ doc.fieldname }}` |
| Field of the item line (Items Table, or a Table row that repeats) | `{{ item.batch_no }}` |
| First line of another table | `{{ taxes[0].rate }}` |
| Company or party record | `{{ company.phone_no }}` `{{ party.tax_id }}` |
| Total before VAT, VAT, final total | `{{ total_before_vat }}` `{{ vat_total }}` `{{ grand_total }}` |
| Amount in words | `{{ amount_in_words }}` `{{ amount_in_words_ar }}` |

In a Letter Head or your own Print Format the ready-made codes work as `{{ green_value(doc, "vat_total") }}`.

## Contact

greendigitize@gmail.com by HAFIZ SAQIB.

Made with 💝 from Pakistan
