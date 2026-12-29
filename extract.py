"""Transparent label, amount, date and table recognition on text or OCR rows."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

KEYS = ("vendor", "number", "date", "currency", "net", "tax", "total")
CURRENCIES = "USD GBP EUR CAD AUD NZD SGD HKD JPY CNY INR CHF SEK NOK DKK PLN ZAR AED MXN BRL TWD KRW".split()
CODE = re.compile(r"\b(" + "|".join(CURRENCIES) + r")\b", re.I)
NUMBER = re.compile(
    r"(?<!\w)(?:\(\s*)?[-−]?\s*[$€£¥₹]?\s*(?:\d{1,3}(?:[ '\u00a0]\d{3})+|\d+)(?:[.,]\d+)*(?:\s*\))?"
)
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE = re.compile(
    r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|\d{1,2}[\s-]+"
    + MONTH
    + r"[,. -]+\d{4}|"
    + MONTH
    + r"[\s-]+\d{1,2}[,. -]+\d{4})\b",
    re.I,
)
# Spacing is intentionally flexible. OCR sometimes joins a two-word label.
ID = re.compile(
    r"(?:\b(?:tax\s*)?inv(?:oice)?\.?\s*(?:number|no\.?|id|ref\.?|#|:)|发票号码)\s*[:#.-]?\s*([A-Z0-9][A-Z0-9_./-]{0,59})?",
    re.I,
)
DAY_LABEL = re.compile(
    r"\b(?:issue\s*date|invoice\s*date|date\s*of\s*issue|date\s*issued|issued|date)\b|开票日期",
    re.I,
)
BAD_ID = {
    "NO",
    "DATE",
    "TOTAL",
    "TO",
    "NUMBER",
    "FROM",
    "DUE",
    "ISSUED",
    "BILL",
    "INVOICE",
    "AMOUNT",
    "CURRENCY",
    "TAX",
    "VAT",
    "ID",
    "REF",
}
LABELS = [
    (
        "net",
        r"\b(?:sub[\s-]*total|net\s+(?:value|amount|total)|before\s+tax|taxable\s+amount|total\s+(?:excl\.?|excluding)\s*(?:tax|vat))\b|不含税金额",
    ),
    (
        "total",
        r"\b(?:grand\s*total|invoice\s*total|total\s*(?:due|incl(?:uding)?\.?\s*(?:vat|tax)|amount)|amount\s*(?:due|payable)|balance\s*due|total)\b|价税合计",
    ),
    ("tax", r"\b(?:sales\s*tax|tax(?:\s*amount)?|gst|vat|hst)\b|税额"),
]
LABELS = [(k, re.compile(v, re.I)) for k, v in LABELS]
TABLE = re.compile(
    r"(?:description|service|item|product|particulars).*(?:qty|quantity|rate|price|amount|total)",
    re.I,
)


def clean(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def money(value):
    """Return a plain decimal string. Retain signs and allow both grouping conventions."""
    v = re.sub(r"[$€£¥₹'\s]", "", str(value)).replace("−", "-")
    if v.startswith("(") and v.endswith(")"):
        v = "-" + v[1:-1]
    if not re.fullmatch(r"-?\d+(?:[,.]\d+)*", v) or len(v) > 22:
        return ""
    if re.fullmatch(r"-?\d{1,3}(?:,\d{3}){2,}", v) or re.fullmatch(r"-?\d{1,3}(?:\.\d{3}){2,}", v):
        return v.replace(",", "").replace(".", "")
    sep = "," if v.rfind(",") > v.rfind(".") else "."
    if sep in v:
        head, last = v.rsplit(sep, 1)
        if len(last) == 3 and len(head.lstrip("-")) <= 3 and head.lstrip("-") != "0":
            v = v.replace(sep, "")
        elif len(last) in (1, 2, 3, 4):
            v = head.replace(".", "").replace(",", "") + "." + last
        else:
            return ""
    try:
        num = Decimal(v)
    except InvalidOperation:
        return ""
    return format(num, "f")


def normalize_date(raw):
    cleaned = re.sub(r"[-,./ ]+", " ", raw.strip())
    for fmt in ("%Y %m %d", "%d %b %Y", "%b %d %Y", "%B %d %Y", "%d %B %Y", "%d %m %Y", "%m %d %Y"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
        if fmt in ("%d %m %Y", "%m %d %Y") and parsed.day <= 12 and parsed.day != parsed.month:
            return parsed.date().isoformat(), "Ambiguous date. Check the suggested day and month."
        return parsed.date().isoformat(), None
    return "", "A date on the page is invalid."


def row_amount(text):
    # A percentage in a tax label is not the tax amount.
    s = re.sub(r"\(?\s*\d+(?:[.,]\d+)?\s*%\s*\)?", " ", text)
    s = CODE.sub(" ", s)
    tokens = list(NUMBER.finditer(s))
    return money(tokens[-1][0]) if tokens else ""


def parse(rows):
    lines = [clean(row["text"]) for row in rows]
    data = {k: "" for k in KEYS}
    evidence = {}
    notes = []
    items = []
    priorities = {}
    ids = set()

    def put(key, value, i, priority=1):
        if value and priorities.get(key, -1) < priority:
            data[key] = value
            evidence[key] = rows[i]
            priorities[key] = priority

    for i, line in enumerate(lines):
        following = (
            lines[i + 1] if i + 1 < len(lines) and rows[i + 1]["page"] == rows[i]["page"] else ""
        )
        vendor = re.match(
            r"(?:supplier|sold\s*by|vendor|issued\s*by|from|company)\s*[:\-]?\s+(.+)$", line, re.I
        )
        if vendor:
            put("vendor", vendor[1].strip(), i, 5)
        elif (
            re.fullmatch(r"(?:supplier|sold by|vendor|issued by|from|company)\s*:?", line, re.I)
            and following
        ):
            put("vendor", following, i + 1, 4)
        m = ID.search(line)
        if m:
            found = (m[1] or "").rstrip("./-")
            target = i
            if not found and following and re.fullmatch(r"[\w./-]{1,60}", following):
                found = following
                target = i + 1
            if found.upper() not in BAD_ID and found:
                put("number", found, target, 4)
                ids.add(found.upper())
        else:
            alt = re.search(r"^invoice\s+([A-Z0-9./-]*\d[A-Z0-9./-]*)\s*$", line, re.I)
            if alt:
                put("number", alt[1], i, 2)
        marker = DAY_LABEL.search(line)
        if marker and not re.search(
            r"\b(?:due|payment|delivery|service|ship)\s*date|date\s*due",
            line[: marker.end() + 5],
            re.I,
        ):
            candidate = DATE.search(line, marker.end())
            target = i
            if not candidate and following:
                candidate = DATE.fullmatch(following)
                target = i + 1
            if candidate:
                normalized, warning = normalize_date(candidate[0])
                put("date", normalized, target, 4 if marker[0].lower() != "date" else 3)
                if warning:
                    notes.append(warning)
        if not data["date"] and (candidate := DATE.fullmatch(line)):
            normalized, _ = normalize_date(candidate[0])
            put("date", normalized, i, 1)
        for cur in CODE.finditer(line):
            put("currency", cur[0].upper(), i, 5 if "currency" in line.lower() else 2)
        for sym, code in [
            ("€", "EUR"),
            ("£", "GBP"),
            ("₹", "INR"),
            ("US$", "USD"),
            ("CA$", "CAD"),
            ("A$", "AUD"),
            ("$", "USD"),
            ("¥", "CNY"),
        ]:
            if sym in line:
                put("currency", code, i, 1)
                break

        if TABLE.search(line):
            continue
        for key, pattern in LABELS:
            m = pattern.search(line)
            if not m:
                continue
            tail = line[m.end() :]
            if key == "tax" and (
                re.search(r"(?:registration|tax\s*id|vat\s*(?:id|number|no\.?))", line, re.I)
                or not re.match(r"^\s*(?:[\d$€£¥₹:(\-]|[A-Z]{3}\b|$)", tail, re.I)
            ):
                continue
            if key == "total" and re.match(r"\s+(?:tax|vat|gst)\b", tail, re.I):
                continue
            if key == "total" and re.match(r"\s+(?:items|hours|quantity)\b", tail, re.I):
                continue
            amount = row_amount(tail)
            target = i
            if not amount and following and NUMBER.fullmatch(CODE.sub("", following).strip()):
                amount = row_amount(following)
                target = i + 1
            if not amount:
                continue
            priority = 3
            if key == "total":
                priority = (
                    1
                    if "due" in m[0].lower()
                    else (5 if re.search("grand|invoice|incl", m[0], re.I) else 4)
                )
            put(key, amount, target, priority)
            break

    if not data["vendor"]:
        for i, line in enumerate(lines[:10]):
            suggested = re.sub(r"\b(?:tax\s+)?invoice\s*$", "", line, flags=re.I).strip(" :|-")
            if len(suggested) < 3 or re.search(
                r"@|www\.|\b(?:invoice|date|issued|billed|bill\s+to|tax|phone|tel|payment|qty|total|account|receipt|due|address)\b",
                suggested,
                re.I,
            ):
                continue
            if not re.search(r"[^\W\d_]{2}", suggested, re.U) or DATE.fullmatch(suggested):
                continue
            put("vendor", suggested, i, 1)
            break
    # A table row must end in at least a unit price and an extended price.
    in_table = False
    for i, line in enumerate(lines):
        if TABLE.search(line):
            in_table = True
            continue
        if not in_table:
            continue
        if any(pattern.match(line) for key, pattern in LABELS):
            in_table = False
            continue
        pieces = CODE.sub("", line).split()
        nums = []
        while pieces and len(nums) < 3:
            token = money(pieces[-1])
            if not token:
                if pieces[-1] in ("$", "€", "£"):
                    pieces.pop()
                    continue
                break
            nums.insert(0, token)
            pieces.pop()
        if len(nums) >= 2 and pieces and len(items) < 100:
            if len(nums) == 2:
                nums.insert(0, "")
            items.append(
                dict(
                    description=" ".join(pieces)[:300],
                    qty=nums[0],
                    rate=nums[1],
                    amount=nums[2],
                    page=rows[i]["page"],
                    box=rows[i]["box"],
                )
            )
    if priorities.get("currency") == 1 and data["currency"] in ("USD", "CNY"):
        notes.append("Currency inferred from a symbol. Verify the currency code.")
    if priorities.get("date") == 1:
        notes.append("Date found without a label. Verify the issue date.")
    if len(ids) > 1:
        notes.append("More than one invoice number detected. Split combined invoices before use.")
    if any((r.get("score") or 1) < 0.88 for r in evidence.values()):
        notes.append("One or more source rows have low OCR confidence.")
    return data, evidence, items, list(dict.fromkeys(notes))
