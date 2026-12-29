# Ledgerleaf · Demo guide

[Project overview](../README.md) · [One-page overview (PDF)](Ledgerleaf.pdf) · [中文说明](zh-CN.md) · [Download the example workbook](../samples/sample-review.xlsx)

An accounts team receives both searchable PDFs and scanned paperwork. The aim of this demonstration is to reduce retyping while keeping a person in control of questionable entries.

## Open a batch

Extract the Windows portable archive and launch Ledgerleaf, or use the [source setup](../README.md#run-it) with 64-bit Python 3.12. Leave the terminal open. The app reads five fictional invoices, including an image-only PDF. Local OCR may take a few seconds.

### 1. Trace a value to its source

Select **Harbor Fabrication** and click **Total**. The line for **1,490.40** is highlighted on the invoice. Zoom in with **+**, return to **Fit**, or open the extracted text using the scan icon. On a phone, switch between **Documents**, **Original** and **Review**.

### 2. Resolve an OCR omission

Select **Morrow Studio → Line items**. Compare the second row, Proofing, with the original. In the reference run the OCR engine omitted the quantity. The printed row shows **1 × 120.00 = 120.00**. If the quantity is already present on your machine, verify it visually. Otherwise type **1** in Qty. Confirm after comparing the remaining fields.

![The image-only invoice with a missing quantity in its Proofing row](invoice-scan.jpg)

The document should move to Ready and add **GBP 864.00** as a separate currency. Reset restores the original reading. OCR outputs may differ by runtime or image quality.

### 3. Keep questionable invoices out

- **Orbit Survey** has an intentionally wrong printed total. The subtotal of EUR 500.00 plus EUR 95.00 tax gives EUR 595.00. The issuer printed EUR 695.00. Leave it on hold for clarification. For testing only, entering 595.00 demonstrates how edits require confirmation and appear in the audit trail.
- The **Harbor reissue** has different file bytes but the same supplier and invoice number as the first record. **View first copy** jumps to that record. Renaming an identical PDF is also caught.
- **Atelier Axis** uses European punctuation. Check that 1.200,00 was read as EUR 1,200.00.

### 4. Review the workbook

Choose **Export Excel → Export workbook**. Open the five tabs. Ledger contains only ready records. Review gives the reasons for holds. Line items includes both groups so it can be filtered by status. Audit trail compares the original header fields with current values. Overview reports totals separately for each currency. There is no exchange rate conversion.

At first load, expect two ready invoices, two needing review and one duplicate. The ready totals should be USD 1,490.40 and EUR 1,200.00. Confirming only Morrow adds GBP 864.00.

## Suggested presentation

> Here is a scanned invoice with no selectable text. Ledgerleaf runs OCR locally. When a quantity is missing I can click the exact line, verify the original and correct it. A wrong total and a duplicate stay out of the ledger, while the reviewer can still inspect them in Excel.

## Use your own files

Choose **Import files** and confirm that the samples can be replaced. Use one invoice per file. Excel exports are the durable copy of this review. Refreshing the tab clears the batch. The app cannot validate a supplier’s legitimacy, a tax treatment or a payment request. Check unfamiliar layouts carefully.
