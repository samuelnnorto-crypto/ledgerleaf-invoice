# Ledgerleaf · Local invoice review

A desktop-sized review workspace for PDF invoices and scans. Read a batch, compare extracted values against the original page, catch duplicate and inconsistent records, then export a reconciled Excel workbook. Runs on a local CPU with no cloud account.

这款工具可在本机批量处理 PDF 发票和扫描件。你可以对照原件核查并修正识别结果，找出重复发票和金额不符的记录，再将复核结果导出为 Excel 工作簿。识别和校验均可在本机 CPU 上完成，无需云端账号。

[One-page overview (PDF)](docs/Ledgerleaf.pdf) · [English demo guide](docs/en.md) · [中文演示说明](docs/zh-CN.md) · [Sample Excel output](samples/sample-review.xlsx) · [Sample invoices](samples) · [Mobile view](docs/invoice-mobile.jpg)

![Ledgerleaf with five fictional invoices, source highlight and editable fields](docs/invoice-main.jpg)

## Run it

Tested on 64-bit Windows with Python 3.12. Open PowerShell in the project directory.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --open
```

Open [127.0.0.1:5842](http://127.0.0.1:5842/) if your browser does not start. Add `--port 0` to use an available port. Opening the project reads five supplied sample documents. For an empty workspace, open [/?empty](http://127.0.0.1:5842/?empty). Use **Import files** or drag a PDF, PNG or JPEG into the app.

## Reproduce the example

| Document | What to check | Expected on first read |
| --- | --- | --- |
| [Harbor Fabrication](samples/01-harbor.pdf) | Select Total to highlight its source | Ready · USD 1,490.40 |
| [Morrow Studio](samples/02-morrow-scan.pdf) | The entire PDF is one image. Verify line 2 against the scan | Review · GBP 864.00 |
| [Orbit Survey](samples/03-orbit-check.pdf) | 500.00 + 95.00 differs from the printed 695.00 | Review · EUR 100.00 discrepancy |
| [Harbor reissue](samples/04-harbor-reissue.pdf) | Different PDF bytes, same normalized supplier and invoice number | Duplicate |
| [Atelier Axis](samples/05-atelier-eu.pdf) | European decimal commas | Ready · EUR 1,200.00 |

The initial ledger contains **two invoices**. Amounts stay grouped by currency. Each test document is fictional. The scan is processed by the real OCR pipeline on every load.

![The inconsistent printed total remains visible alongside its review warning](docs/invoice-issue.jpg)

## How it works

- PDFium extracts embedded text and bounding boxes. Raster pages and pictures use [RapidOCR](https://github.com/RapidAI/RapidOCR) with local [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) models and ONNX Runtime. No language model or API key is required.
- Label and table rules propose seven header fields and simple item rows. Select a field to locate its source. User corrections trigger a new check and require confirmation.
- Decimal arithmetic validates totals, line extensions and row sums. Duplicate detection checks exact file fingerprints and normalized supplier plus invoice number within the current batch.
- A single reconciliation function drives both the UI and the XLSX export. The workbook includes Overview, Ledger, Review, Line items and Audit trail. Automatic formula and URL detection are disabled.
- Browser data is transient. The local server processes uploads without maintaining an invoice database. Export corrections before a refresh. Use only documents you are authorized to process.

## Scope and tests

One English-language invoice per file, up to 24 files in a batch. Each file can be up to 12 MB, six PDF pages or an 18-megapixel picture. Best suited to invoices where subtotal plus tax equals total. Tables with irregular columns, partial payments, shipping adjustments and combined invoices need human review. Ready means the implemented checks pass. It never authorizes payment.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools\export_samples.py
```

`tools/make_samples.py` recreates the five fixtures. The test suite exercises image-only OCR, extraction, ambiguous dates, numerical conventions, duplicate rules, editable records, concurrency, input bounds and workbook cell types. [Browser asset notices](licenses/README.md).
