# Ledgerleaf · Local invoice review / 本地发票复核

Ledgerleaf processes batches of PDF invoices and scans on your computer. Compare extracted values with the original page, correct fields, flag duplicates and spot inconsistent totals before exporting an Excel workbook. Extraction and validation run on the local CPU without a cloud account.

Ledgerleaf 可在本机批量处理 PDF 发票和扫描件。你可以对照原件核查并修正识别结果，找出重复发票和金额不符的记录，再将复核结果导出为 Excel 工作簿。识别和校验均可在本机 CPU 上完成，无需云端账号。

[One-page overview (PDF)](docs/Ledgerleaf.pdf) · [English demo guide](docs/en.md) · [Sample Excel output](samples/sample-review.xlsx) · [Sample invoices](samples) · [Mobile view](docs/invoice-mobile.jpg)<br>
[单页英文介绍（PDF）](docs/Ledgerleaf.pdf) · [中文演示说明](docs/zh-CN.md) · [示例工作簿](samples/sample-review.xlsx) · [示例发票](samples) · [手机版界面](docs/invoice-mobile.jpg)

![Five invoices, a highlighted source amount and editable fields / 五张示例发票、原件中高亮的金额和可编辑的字段](docs/invoice-main.jpg)

<a name="run-it"></a>

## Run it · 本地运行

Tested on 64-bit Windows with Python 3.12. Open PowerShell in the project directory and run the following commands.

已在 64 位 Windows 和 Python 3.12 环境下测试。请在项目根目录打开 PowerShell，依次运行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --open
```

If your browser does not open automatically, visit [127.0.0.1:5842](http://127.0.0.1:5842/). Add `--port 0` to the launch command to choose an available port and use the address printed in the terminal.

若浏览器没有自动打开，请访问 [127.0.0.1:5842](http://127.0.0.1:5842/)。在启动命令末尾加上 `--port 0` 可自动选择可用端口，此时请使用终端显示的地址。

The app opens with five sample invoices. To start with an empty workspace on the default port, open [/?empty](http://127.0.0.1:5842/?empty). Choose **Import files** or drag a PDF, PNG or JPEG into the workspace.

应用默认加载五张示例发票。使用默认端口时，访问 [/?empty](http://127.0.0.1:5842/?empty) 即可打开空白工作区。点击 **Import files**（导入文件），或直接将 PDF、PNG 或 JPEG 文件拖入工作区。

<a name="reproduce-the-example"></a>

## Reproduce the example · 复现示例

| Document<br>示例发票 | What to check<br>核对内容 | Expected on first read<br>首次读取的预期结果 |
| --- | --- | --- |
| [Harbor Fabrication](samples/01-harbor.pdf) | Select **Total** to highlight the amount on the original page.<br>点击 **Total**（总额），查看原件中高亮的金额。 | **Ready** · USD 1,490.40<br>通过校验 · 1,490.40 美元 |
| [Morrow Studio](samples/02-morrow-scan.pdf) | This PDF contains a single image. Check the quantity on the second line against the scan.<br>整份 PDF 只有一张扫描图。请对照原图核实第二行明细的数量。 | **Review** · GBP 864.00<br>待复核 · 864.00 英镑 |
| [Orbit Survey](samples/03-orbit-check.pdf) | The subtotal and tax add up to 500.00 + 95.00 = 595.00. The invoice shows 695.00.<br>小计 500.00 加税额 95.00 应为 595.00，票面总额却是 695.00。 | **Review** · EUR 100.00 discrepancy<br>待复核 · 相差 100.00 欧元 |
| [Harbor reissue](samples/04-harbor-reissue.pdf) | The file bytes differ, but the normalized supplier name and invoice number match the first invoice.<br>重开发票的文件内容有变化，规范化后的供应商名称和发票号码与第一张相同。 | **Duplicate**<br>重复发票 |
| [Atelier Axis](samples/05-atelier-eu.pdf) | Check that the European format `1.200,00` is read as `1,200.00`.<br>检查系统能否将使用逗号作小数点的 `1.200,00` 正确识别为 `1,200.00`。 | **Ready** · EUR 1,200.00<br>通过校验 · 1,200.00 欧元 |

The initial **Ledger** contains **two invoices**. Totals are grouped by currency. All five documents are fictional. The app runs OCR on the scanned PDF each time it loads, so recognition can vary by environment.

初始 **Ledger**（台账）中有 **两张发票**，金额按币种分别汇总。五张发票均为虚构示例。每次加载扫描版 PDF 时，应用都会重新运行 OCR，识别结果可能因运行环境而异。

![An incorrect printed total next to its review warning / 票面总额与复核警告并排显示](docs/invoice-issue.jpg)

<a name="how-it-works"></a>

## How it works · 工作原理

- **Text and scans** use different reading paths. PDFium extracts embedded text and its position. For scanned pages and images, [RapidOCR](https://github.com/RapidAI/RapidOCR) runs local [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) models through ONNX Runtime. No language model or API key is required.<br>
  **文字版与扫描版单据**采用不同的读取方式。PDFium 提取 PDF 内嵌文字及其位置。对于扫描页和图片，RapidOCR 通过 ONNX Runtime 在本机运行 PaddleOCR 模型。无需语言模型或 API 密钥。
- **Field extraction** uses labels and table layouts to identify seven header fields and simple line items. Select a field to locate its source. Each correction triggers a new check and requires confirmation.<br>
  系统依据标签和表格布局**提取字段**，识别七个发票基本信息字段和简单的明细行。点击字段即可定位原文。修改后系统会重新校验，并要求用户确认。
- **Amount checks** use decimal arithmetic to verify invoice totals, quantity times unit price and the sum of line amounts. **Duplicate checks** flag records in the same batch if their file fingerprints match or if both the supplier name and the invoice number match after normalization.<br>
  **金额校验**使用十进制运算，核对发票总额、数量与单价的乘积以及各行金额之和。**批次内查重**会标记文件指纹相同的发票，也会标记经规范化后供应商名称和发票号码均一致的记录。
- **Excel export** uses the same checks as the on-screen review. The five sheets are **Overview**, **Ledger**, **Review**, **Line items** and **Audit trail**. Automatic conversion of text to formulas and hyperlinks is disabled.<br>
  **Excel 导出**与界面复核使用相同的校验规则。工作簿包含 **Overview**（概览）、**Ledger**（台账）、**Review**（待复核）、**Line items**（发票明细）和 **Audit trail**（修改记录）五张表。导出时不会自动将文本转换为公式或超链接。
- **Session data** stays in the current browser tab. The local server processes uploads without maintaining an invoice database. Export your corrections before refreshing. Use only documents you are authorized to process.<br>
  **会话数据**保留在当前浏览器标签页中。本机服务处理上传的文件，不建立发票数据库。刷新前请导出修改结果，并仅使用你有权处理的单据。

<a name="scope-and-tests"></a>

## Scope and tests · 适用范围与测试

Use one English-language invoice per file and up to 24 files per batch. Each file can be up to 12 MiB. A PDF can contain up to six pages and an image can contain up to 18 megapixels.

每个文件应仅包含一张英文发票，每批最多 24 个文件。单个文件最大 12 MiB，PDF 最多 6 页，单张图片最多 1,800 万像素。

The checks work best when subtotal plus tax equals the total. Review irregular tables, partial payments, shipping adjustments and combined invoices manually. **Ready** means the record passed the implemented checks. Payment still requires separate approval.

这套校验规则最适合“小计加税额等于总额”的发票。遇到不规则表格、部分付款、运费调整或合并发票时，请人工核对。**Ready** 仅表示记录通过了程序的校验，付款仍需单独审批。

Run the tests and rebuild the example workbook from the project root.

在项目根目录运行测试并重新生成示例工作簿。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools\export_samples.py
```

`tools/make_samples.py` recreates the five sample invoices. Tests cover image-only OCR, field extraction, ambiguous dates, number formats, duplicate detection, edits, concurrent requests, input limits and Excel cell types. See [browser asset notices](licenses/README.md).

`tools/make_samples.py` 可重新生成五张示例发票。测试涵盖纯图片 PDF 的 OCR 识别、字段提取、歧义日期、数字格式、查重、记录编辑、并发请求、输入限制和 Excel 单元格类型。另见[前端资源与许可说明](licenses/README.md)。
