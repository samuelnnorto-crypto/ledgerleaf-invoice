"""Bounded PDF and image reading. A document is processed in memory, one page at a time."""

from __future__ import annotations

import base64
import math
import re
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from threading import Lock

import pypdfium2 as pdfium
from extract import parse
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 12 * 1024 * 1024
MAX_PAGES = 6
MAX_PIXELS = 18_000_000
# PDFium does not support concurrent calls. Reuse one local inference session.
READER = Lock()


class DocumentError(ValueError):
    pass


def _preview(image):
    image = image.copy()
    image.thumbnail((1050, 1360), Image.Resampling.LANCZOS)
    out = BytesIO()
    image.save(out, format="JPEG", quality=84)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def _box(x0, y0, x1, y1, w, h):
    return [round(min(1, max(0, v)), 5) for v in (x0 / w, y0 / h, x1 / w, y1 / h)]


def _text_rows(page, width, height):
    """Use indexed boxes in PDF coordinates. Keep source order across columns."""
    text = page.get_textpage()
    try:
        count = text.count_chars()
        if count > 36000:
            raise DocumentError("Too much text on one page. Split or simplify the document.")
        raw = text.get_text_range(0, count, errors="replace") if count else ""
        if len(re.findall(r"\w", raw)) < 28 or raw.count("\ufffd") > len(raw) / 8:
            return []
        rows = []
        for m in re.finditer(r"[^\r\n]+", raw):
            value = m[0].strip()
            if not value:
                continue
            coords = []
            for idx in range(m.start(), min(m.end(), count)):
                if raw[idx].isspace():
                    continue
                try:
                    l, b, r, t = text.get_charbox(idx)
                    if r > l and t > b:
                        coords.append((l, b, r, t))
                except (ValueError, IndexError, pdfium.PdfiumError):
                    pass
            box = None
            if coords:
                xs, ys, rs, ts = zip(*coords)
                box = _box(min(xs), height - max(ts), max(rs), height - min(ys), width, height)
            rows.append({"text": value[:1500], "box": box, "score": None})
        return rows
    finally:
        text.close()


@lru_cache(maxsize=1)
def _engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)


def _ocr(image):
    import numpy as np

    try:
        output, _ = _engine()(np.ascontiguousarray(np.asarray(image)[:, :, ::-1]))
    except (ImportError, RuntimeError, OSError) as ex:
        raise DocumentError("OCR could not start. Check the bundled CPU dependencies.") from ex
    words = []
    for corners, value, score in output or []:
        xs, ys = zip(*corners)
        box = _box(min(xs), min(ys), max(xs), max(ys), *image.size)
        words.append((box, str(value).strip(), float(score)))
    # Group short tokens on the same baseline, even across wide invoice columns.
    groups = []
    for box, value, score in sorted(words, key=lambda w: (w[0][1] + w[0][3]) / 2):
        center = (box[1] + box[3]) / 2
        height = box[3] - box[1]
        if not groups or abs(center - groups[-1][0]) > max(
            0.002, min(height, groups[-1][1]) * 0.56
        ):
            groups.append((center, height, []))
        groups[-1][2].append((box, value, score))
    rows = []
    for _, _, words in groups:
        words.sort(key=lambda w: w[0][0])
        rects, values, scores = zip(*words)
        a, b, c, d = zip(*rects)
        rows.append(
            {
                "text": " ".join(values)[:1500],
                "box": [min(a), min(b), max(c), max(d)],
                "score": round(min(scores), 4),
            }
        )
    return rows


def _page(image, text_rows, page):
    via = "Text" if text_rows else "OCR"
    rows = text_rows or _ocr(image)
    for row in rows:
        row["page"] = page
    return rows, {
        "via": via,
        "image": _preview(image),
        "width": image.width,
        "height": image.height,
    }


def _read_pdf(raw):
    rows, pages = [], []
    try:
        doc = pdfium.PdfDocument(raw)
    except pdfium.PdfiumError as exc:
        raise DocumentError(
            "This PDF is damaged or password protected. Supply an unlocked copy."
        ) from exc
    try:
        if not 1 <= len(doc) <= MAX_PAGES:
            raise DocumentError(f"Use 1–{MAX_PAGES} pages per invoice. Split longer PDFs first.")
        for i in range(len(doc)):
            page = doc[i]
            try:
                width, height = page.get_size()
                if (
                    min(width, height) < 24
                    or max(width, height) > 12000
                    or not math.isfinite(width + height)
                ):
                    raise DocumentError("Invalid or unsupported PDF page size.")
                rows_on_page = _text_rows(page, width, height) if not page.get_rotation() else []
                scale = min(
                    2.0 if rows_on_page else 2.5,
                    (1380 if rows_on_page else 1850) / max(width, height),
                )
                bitmap = page.render(scale=scale)
                try:
                    image = bitmap.to_pil().convert("RGB")
                finally:
                    bitmap.close()
                try:
                    page_rows, info = _page(image, rows_on_page, i)
                    rows.extend(page_rows)
                    pages.append(info)
                finally:
                    image.close()
            finally:
                page.close()
    finally:
        doc.close()
    return rows, pages


def _read_photo(raw):
    try:
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG"]) as src:
            if src.width * src.height > MAX_PIXELS or max(src.size) > 12000 or min(src.size) < 40:
                raise DocumentError("Use a PNG or JPEG up to 18 megapixels and 12,000 px per side.")
            image = ImageOps.exif_transpose(src)
            image.thumbnail((1850, 1850), Image.Resampling.LANCZOS)
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            rows, info = _page(image.convert("RGB"), [], 0)
            return rows, [info]
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise DocumentError("Use an unlocked PDF or a readable JPEG or PNG.") from exc


def read_document(raw, name):
    if not raw or len(raw) > MAX_BYTES:
        raise DocumentError("Choose a non-empty document of 12 MB or less.")
    with READER:
        try:
            if b"%PDF-" in raw[:512]:
                rows, pages = _read_pdf(raw)
            else:
                rows, pages = _read_photo(raw)
        except pdfium.PdfiumError as exc:
            raise DocumentError("PDF rendering failed. Try a fresh export or an image.") from exc
    if not rows:
        raise DocumentError("No readable text. Check the page orientation or use a clearer scan.")
    if len(rows) > 1800 or sum(len(r["text"]) for r in rows) > 90000:
        raise DocumentError("Too many rows to review. Split this document.")
    fields, evidence, items, notes = parse(rows)
    return dict(
        file=re.split(r"[/\\]", name)[-1][:160],
        digest=sha256(raw).hexdigest(),
        fields=fields,
        evidence=evidence,
        items=items,
        pages=pages,
        notes=notes,
        text="\n".join(r["text"] for r in rows)[:28000],
        method="OCR" if any(p["via"] == "OCR" for p in pages) else "Text",
    )
