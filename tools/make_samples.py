"""Generate entirely synthetic English invoices, including an image-only PDF.

python tools/make_samples.py
"""

from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

OUTPUT = Path(__file__).resolve().parents[1] / "samples"
W, H = A4
DOCS = [
    (
        "01-harbor.pdf",
        "Harbor Fabrication",
        "HF-1042",
        "2026-11-03",
        "USD",
        [("Custom steel brackets", 4, 245), ("Protective coating", 2, 200)],
        "8%",
        110.40,
        1490.40,
        "#1A5551",
    ),
    (
        "02-morrow-scan.pdf",
        "Morrow Studio",
        "MS-2917",
        "2026-11-08",
        "GBP",
        [("Layout design", 8, 75), ("Proofing", 1, 120)],
        "20%",
        144,
        864,
        "#234572",
    ),
    (
        "03-orbit-check.pdf",
        "Orbit Survey Co",
        "OS-507",
        "2026-11-13",
        "EUR",
        [("Site survey hours", 5, 92), ("Plotting", 1, 40)],
        "19%",
        95,
        695,
        "#93461D",
    ),
    (
        "04-harbor-reissue.pdf",
        "Harbor Fabrication",
        "HF-1042",
        "2026-11-03",
        "USD",
        [("Custom steel brackets", 4, 245), ("Protective coating", 2, 200)],
        "8%",
        110.40,
        1490.40,
        "#1A5551",
    ),
    (
        "05-atelier-eu.pdf",
        "Atelier Axis",
        "AX-776",
        "14 Nov 2026",
        "EUR",
        [("Drafting services", 5, 190), ("Materials", 2, 25)],
        "20%",
        200,
        1200,
        "#614774",
    ),
]


def draw(data):
    filename, vendor, inv, date, cur, rows, percent, tax, gross, color = data
    euro = "atelier" in filename

    def fmt(n):
        s = f"{n:,.2f}"
        return s.translate(str.maketrans(".,", ",.")) if euro else s

    out = BytesIO()
    pdf = Canvas(out, pagesize=A4, invariant=1)
    pdf.setTitle(f"Sample invoice {inv}")
    pdf.setAuthor("Ledgerleaf demo")
    ink, soft = "#141E2D", "#546173"

    def text(x, y, s, size=11, bold=False, fill=ink, right=False):
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.setFillColor(HexColor(fill))
        (pdf.drawRightString if right else pdf.drawString)(x, H - y, str(s))

    def rect(x, y, w, h, fill):
        pdf.setFillColor(HexColor(fill))
        pdf.rect(x, H - y - h, w, h, fill=1, stroke=0)

    rect(0, 0, W, 8, color)
    rect(43, 44, 28, 28, color)
    rect(49, 51, 16, 3, "#FFFFFF")
    rect(49, 58, 10, 3, "#FFFFFF")
    text(82, 65, vendor, 19, True, color)
    text(550, 66, "INVOICE", 26, True, ink, True)
    rect(44, 95, 506, 1, "#CAD0D5")
    text(44, 127, "BILLED TO", 10, True, soft)
    text(44, 154, "Grove Works", 15, True)
    text(44, 177, "Accounts team", 11, False, soft)
    text(44, 195, "accounts@example.com", 11, False, soft)
    for i, (label, value) in enumerate(
        [("Invoice no.", inv), ("Issue date", date), ("Currency", cur)]
    ):
        y = 132 + 32 * i
        text(326, y, label, 12, False, soft)
        text(550, y, value, 13, True, ink, True)
    rect(44, 235, 506, 38, color)
    for x, label in [(56, "Description"), (335, "Qty"), (432, "Rate"), (538, "Amount")]:
        text(x, 259, label, 11, True, "#FFFFFF", x != 56)
    for i, (name, qty, rate) in enumerate(rows):
        y = 308 + i * 53
        for x, t in [(56, name), (335, qty), (432, fmt(rate)), (538, fmt(qty * rate))]:
            text(x, y, t, 12, False, ink, x != 56)
        rect(44, y + 18, 506, 0.8, "#D5DADF")
    for i, (label, amount) in enumerate(
        [("Subtotal", sum(q * r for d, q, r in rows)), ("Tax (" + percent + ")", tax)]
    ):
        text(306, 431 + i * 35, label, 13, False, soft)
        text(538, 431 + i * 35, fmt(amount), 13, True, ink, True)
    rect(293, 491, 257, 48, "#EAF0F0")
    text(306, 522, "Total", 16, True, color)
    text(538, 522, fmt(gross), 17, True, color, True)
    text(44, 616, "Notes", 11, True, color)
    text(
        44,
        639,
        "Reissued copy for the records."
        if "reissue" in filename
        else "Thank you for working with our team.",
        11,
        False,
        soft,
    )
    text(44, 659, "This example has no payment instructions.", 11, False, soft)
    rect(44, 764, 506, 1, "#CAD0D5")
    text(44, 792, "SAMPLE  /  FOR DEMONSTRATION ONLY", 9, True, soft)
    text(550, 792, cur + "     01 / 01", 9, False, soft, True)
    pdf.showPage()
    pdf.save()
    if "scan" not in filename:
        return out.getvalue()
    # Print to a raster and put only the page image into a fresh PDF.
    doc = pdfium.PdfDocument(out.getvalue())
    page = doc[0]
    bitmap = page.render(scale=2.35)
    image = bitmap.to_pil().convert("L")
    photo = BytesIO()
    image.save(photo, format="JPEG", quality=86)
    photo.seek(0)
    bitmap.close()
    page.close()
    doc.close()
    raster = BytesIO()
    pdf = Canvas(raster, pagesize=A4, invariant=1)
    pdf.setTitle("Image-only demonstration invoice")
    pdf.setAuthor("Ledgerleaf demo")
    pdf.drawImage(ImageReader(photo), 0, 0, width=W, height=H)
    pdf.showPage()
    pdf.save()
    return raster.getvalue()


if __name__ == "__main__":
    OUTPUT.mkdir(exist_ok=True)
    for row in DOCS:
        (OUTPUT / row[0]).write_bytes(draw(row))
        print(row[0])
