"""Run with python -m pytest. All inputs and OCR models are local."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from io import BytesIO

import pypdfium2 as pdfium
import pytest
from app import SAMPLES, create_app
from audit import result
from extract import money, parse
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfWriter
from reader import DocumentError, read_document
from workbook import ledger_xlsx

H = {"X-Local-App": "ledgerleaf"}


def minimal(d):
    return {k: deepcopy(d[k]) for k in ["method", "digest", "notes", "fields", "items", "file"]}


@pytest.fixture(scope="module")
def documents():
    return [read_document(f.read_bytes(), f.name) for f in SAMPLES]


@pytest.fixture()
def batch(documents):
    return [minimal(d) for d in documents]


def test_ocr_has_no_text_layer(documents):
    doc = pdfium.PdfDocument(SAMPLES[1].read_bytes())
    page = doc[0]
    text = page.get_textpage()
    assert text.count_chars() == 0
    text.close()
    page.close()
    doc.close()
    row = documents[1]
    assert row["method"] == "OCR"
    assert row["fields"] == dict(
        vendor="Morrow Studio",
        number="MS-2917",
        date="2026-11-08",
        currency="GBP",
        net="720.00",
        tax="144.00",
        total="864.00",
    )
    assert row["evidence"]["total"]["box"] is not None
    assert row["pages"][0]["image"].startswith("data:image/jpeg;base64,")


def test_samples_and_separate_currencies(batch):
    assert batch[0]["fields"] == dict(
        vendor="Harbor Fabrication",
        number="HF-1042",
        date="2026-11-03",
        currency="USD",
        net="1380.00",
        tax="110.40",
        total="1490.40",
    )
    assert batch[4]["fields"]["total"] == "1200.00"
    assert batch[4]["fields"]["date"] == "2026-11-14"
    summary = result(batch)
    assert [d["state"] for d in summary["records"]] == [
        "ready",
        "review",
        "review",
        "duplicate",
        "ready",
    ]
    assert summary["totals"] == {
        "USD": {"count": 1, "net": "1380.00", "tax": "110.40", "total": "1490.40"},
        "EUR": {"count": 1, "net": "1000.00", "tax": "200.00", "total": "1200.00"},
    }
    assert "100.00" in summary["records"][2]["errors"][0]
    assert summary["records"][3]["duplicate"] == 0
    assert batch[3]["digest"] != batch[0]["digest"]


def test_review_requires_valid_math(batch):
    row = batch[2]
    row["reviewed"] = True
    assert result([row])["records"][0]["state"] == "review"
    row["original"] = row["fields"].copy()
    row["fields"]["total"] = "595.00"
    row["reviewed"] = False
    assert result([row])["records"][0]["state"] == "review"
    row["reviewed"] = True
    assert result([row])["records"][0]["state"] == "ready"
    row["items"][0]["rate"] = "150.00"
    assert "quantity" in result([row])["records"][0]["errors"][0]


def test_scan_correction_and_export(batch):
    scan = batch[1]
    scan["items"][1]["qty"] = "1"
    scan["reviewed"] = True
    assert result(batch)["totals"]["GBP"]["total"] == "864.00"
    book = load_workbook(BytesIO(ledger_xlsx(batch)))
    assert book.sheetnames == ["Overview", "Ledger", "Review", "Line items", "Audit trail"]
    assert book["Ledger"].max_row == 7
    assert book["Ledger"]["G6"].value == 864 and book["Ledger"]["G6"].data_type == "n"
    assert isinstance(book["Ledger"]["C5"].value, datetime)
    assert book["Review"].max_row == 6
    assert book["Line items"].max_row == 14
    assert book["Audit trail"].max_row == 39


def test_hash_and_business_keys(batch):
    first = batch[0]
    second = deepcopy(first)
    second["file"] = "renamed.pdf"
    second["fields"]["number"] = "Other"
    hit = result([first, second])
    assert "Identical" in hit["records"][1]["notes"][0]
    second["digest"] = sha256(b"simulated second export").hexdigest()
    second["fields"].update(vendor=" HARBOR FABRICATION ", number="hf 1042")
    assert "Same supplier" in result([first, second])["records"][1]["notes"][0]
    second["fields"]["currency"] = "GBP"
    assert not result([first, second])["totals"]
    second["fields"]["vendor"] = "Different supplier"
    assert len(result([first, second])["totals"]) == 2


def test_cell_content_is_literal(batch):
    batch[0]["fields"]["vendor"] = "=1+2"
    batch[0]["file"] = "https://example.org/dummy"
    batch[0]["items"][0]["description"] = "+SUM(A1:A2)"
    book = load_workbook(BytesIO(ledger_xlsx(batch[:1])))
    assert book["Ledger"]["A5"].data_type == "s"
    assert book["Ledger"]["J5"].hyperlink is None
    assert book["Line items"]["E5"].data_type == "s"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.240,90", "1240.90"),
        ("1,240.90", "1240.90"),
        ("3 475,06", "3475.06"),
        ("(125.60)", "-125.60"),
        ("-$12.50", "-12.50"),
        ("£900", "900"),
        ("nan", ""),
        ("abc", ""),
        ("1,234,567", "1234567"),
        ("1.234.567", "1234567"),
    ],
)
def test_number_conventions(raw, expected):
    assert money(raw) == expected


def plain(lines):
    return parse([{"text": t, "page": 0, "box": None, "score": None} for t in lines])


def test_new_layout_and_ambiguous_date():
    data, _, _, notes = plain(
        [
            "INVOICE",
            "Supplier: Archway Ltd",
            "Invoice # 007A",
            "Date: 03/04/2026",
            "Currency: CAD",
            "Sub-total CAD 1,000.00",
            "GST 5% CAD 50.00",
            "Grand Total CAD 1,050.00",
            "Balance due CAD 200.00",
        ]
    )
    assert data == dict(
        vendor="Archway Ltd",
        number="007A",
        date="2026-04-03",
        currency="CAD",
        net="1000.00",
        tax="50.00",
        total="1050.00",
    )
    assert any("Ambiguous" in n for n in notes)


def test_invalid_pdf_and_malformed_images():
    for blob in [b"", b"%PDF-1.3\ntruncated", b"plain text", b"x" * (12 * 1024**2 + 1)]:
        with pytest.raises(DocumentError):
            read_document(blob, "invoice.pdf")
    img = Image.new("RGB", (100, 100), "white")
    jpg = BytesIO()
    img.save(jpg, format="JPEG")
    with pytest.raises(DocumentError):
        read_document(jpg.getvalue(), "blank.jpg")


def test_too_many_pages():
    out = BytesIO()
    writer = PdfWriter()
    for _ in range(7):
        writer.add_blank_page(width=595, height=842)
    writer.write(out)
    with pytest.raises(DocumentError, match="6"):
        read_document(out.getvalue(), "long.pdf")


def test_parallel_reads_are_serialized():
    with ThreadPoolExecutor(max_workers=3) as pool:
        answers = list(
            pool.map(
                lambda i: read_document(SAMPLES[i].read_bytes(), "renamed.pdf")["fields"]["number"],
                [0, 2, 4],
            )
        )
    assert answers == ["HF-1042", "OS-507", "AX-776"]


def test_http_boundary_and_download(batch):
    c = create_app().test_client()
    assert c.get("/").status_code == 200
    assert c.get("/samples/40").status_code == 404
    assert c.post("/api/check", json={"records": []}).status_code == 403
    assert c.post("/api/read", headers=H, json={"sample": True}).status_code == 400
    assert (
        c.post("/api/read", headers=H, data={"file": (BytesIO(b"Bad"), "bad.png")}).status_code
        == 422
    )
    assert c.post("/api/check", headers=H, json={"records": [{}] * 25}).status_code == 422
    assert c.post("/api/export", headers=H, json={"records": []}).status_code == 422
    raw = SAMPLES[0].read_bytes()
    rec = c.post("/api/read", headers=H, data={"file": (BytesIO(raw), "test.pdf")}).json
    assert rec["digest"] == sha256(raw).hexdigest()
    docs = {"records": batch}
    preview = c.post("/api/check", headers=H, json=docs).json
    assert preview["totals"]["USD"]["total"] == "1490.40"
    r = c.post("/api/export", headers=H, json=docs)
    assert r.status_code == 200 and r.data[:2] == b"PK"
    assert len(list(load_workbook(BytesIO(r.data))["Ledger"].values)) == 6
