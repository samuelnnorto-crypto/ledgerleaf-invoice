"""One reconciliation policy shared by the review UI and the workbook."""

import re
import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from extract import CURRENCIES, KEYS

MAX_FILES = 24
NAMES = {
    "vendor": "Supplier",
    "number": "Invoice number",
    "date": "Issue date",
    "currency": "Currency",
    "net": "Subtotal",
    "tax": "Tax",
    "total": "Total",
}
TWO = Decimal("0.01")


def decimal_value(text, scale=2):
    if not re.fullmatch(r"-?\d{1,12}(?:\.\d{1," + str(scale) + r"})?", text):
        return None
    return Decimal(text)


def text(value, limit=250):
    if not isinstance(value, str) or len(value) > limit or "\0" in value:
        raise ValueError("Unexpected field type or length. Try reloading the document.")
    return value.strip()


def canonical(value):
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())


def clean_record(record):
    if not isinstance(record, dict):
        raise ValueError("Invalid document record.")
    source = record.get("fields")
    original = record.get("original", source)
    if not isinstance(source, dict) or not isinstance(original, dict):
        raise ValueError("Invoice fields are missing.")
    current = {k: text(source.get(k, ""), 400) for k in KEYS}
    current["currency"] = current["currency"].upper()
    before = {k: text(original.get(k, ""), 400) for k in KEYS}
    notes, items = record.get("notes", []), record.get("items", [])
    if (
        not isinstance(notes, list)
        or len(notes) > 20
        or not isinstance(items, list)
        or len(items) > 100
    ):
        raise ValueError("Use up to 100 lines per document.")
    if not all(isinstance(item, dict) for item in items):
        raise ValueError("Check the item table.")
    details = [
        {k: text(it.get(k, ""), 300) for k in ("description", "qty", "rate", "amount")}
        for it in items
    ]
    digest = text(record.get("digest", ""), 64)
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Missing file fingerprint. Read the file again.")
    method = record.get("method")
    if method not in ("Text", "OCR"):
        raise ValueError("Unknown reading method.")
    return dict(
        fields=current,
        original=before,
        items=details,
        file=text(record.get("file"), 160),
        digest=digest,
        notes=[text(v) for v in notes],
        method=method,
        reviewed=record.get("reviewed") is True,
        edited=record.get("edited") is True or current != before,
    )


def inspect(record):
    f = record["fields"]
    errors = []
    notes = record["notes"].copy()
    if not canonical(f["vendor"]):
        errors.append("Supplier is missing.")
    if not canonical(f["number"]):
        errors.append("Invoice number is missing.")
    try:
        if (
            not re.fullmatch(r"\d{4}-\d{2}-\d{2}", f["date"])
            or date.fromisoformat(f["date"]).year < 1900
        ):
            raise ValueError
    except ValueError:
        errors.append("Check the issue date. Use YYYY-MM-DD.")
    if f["currency"] not in CURRENCIES:
        errors.append("Choose a supported currency.")
    nums = {}
    for k in ("net", "tax", "total"):
        val = decimal_value(f[k])
        if val is None:
            errors.append(f"{NAMES[k]} needs a number with up to two decimal places.")
        nums[k] = val
    if None not in nums.values():
        expected = nums["net"] + nums["tax"]
        if expected != nums["total"]:
            errors.append(
                f"Subtotal plus tax is {expected:,.2f}. The total differs by "
                f"{abs(expected - nums['total']):,.2f}."
            )
    if record["items"]:
        item_total = Decimal(0)
        complete = True
        for i, item in enumerate(record["items"], 1):
            qty, rate, amount = [
                decimal_value(item[k], scale=2 if k == "amount" else 4)
                for k in ("qty", "rate", "amount")
            ]
            if not item["description"] or None in (qty, rate, amount):
                errors.append(
                    f"Line {i} is incomplete. Check description, quantity, rate and amount."
                )
            if (
                None not in (qty, rate, amount)
                and (qty * rate).quantize(TWO, rounding=ROUND_HALF_UP) != amount
            ):
                errors.append(f"Line {i} does not match quantity × rate.")
            if amount is None:
                complete = False
            else:
                item_total += amount
        if complete and nums["net"] is not None and item_total != nums["net"]:
            errors.append(
                f"Line amounts add up to {item_total:,.2f}, which does not match the subtotal."
            )
    else:
        notes.append("No detail rows captured. Check the source before confirming.")
    if record["method"] == "OCR":
        notes.append("Image recognition used. Compare with the document.")
    if record["edited"]:
        notes.append("Fields edited. Confirm the updated record.")
    if nums["total"] is not None and nums["total"] < 0:
        notes.append("Negative total. Check whether this is a credit note.")
    return errors, notes


def reconcile(raw):
    if not isinstance(raw, list) or len(raw) > MAX_FILES:
        raise ValueError(f"Use up to {MAX_FILES} documents per batch.")
    records = [clean_record(r) for r in raw]
    seen_hash = {}
    seen_id = {}
    totals = {}
    for idx, row in enumerate(records):
        f = row["fields"]
        errors, notes = inspect(row)
        key = (canonical(f["vendor"]), canonical(f["number"]))
        duplicate = None
        reason = ""
        if row["digest"] in seen_hash:
            duplicate = seen_hash[row["digest"]]
            reason = "Identical file"
        elif all(key) and key in seen_id:
            duplicate = seen_id[key]
            reason = "Same supplier and invoice number"
        seen_hash.setdefault(row["digest"], idx)
        if all(key):
            seen_id.setdefault(key, idx)
        if duplicate is not None:
            notes.insert(
                0,
                f"{reason} as document {duplicate + 1}. Only the first copy can enter the ledger.",
            )
            other = records[duplicate]
            original = other["fields"]
            if f["currency"] != original["currency"] or decimal_value(f["total"]) != decimal_value(
                original["total"]
            ):
                discrepancy = "Copies disagree on currency or total. Verify the first copy."
                if discrepancy not in other["notes"]:
                    other["notes"].append(discrepancy)
                if not other["reviewed"] and other["state"] == "ready":
                    other["state"] = "review"
            state = "duplicate"
        elif errors or (notes and not row["reviewed"]):
            state = "review"
        else:
            state = "ready"
        row.update(notes=notes, errors=errors, state=state, duplicate=duplicate)
    for row in records:
        if row["state"] != "ready":
            continue
        f = row["fields"]
        group = totals.setdefault(
            f["currency"], dict(count=0, net=Decimal(), tax=Decimal(), total=Decimal())
        )
        group["count"] += 1
        for key in ("net", "tax", "total"):
            group[key] += decimal_value(f[key])
    return records, {
        c: {k: (v if k == "count" else format(v, ".2f")) for k, v in cols.items()}
        for c, cols in totals.items()
    }


def result(raw):
    rows, totals = reconcile(raw)
    return dict(
        records=[{k: r[k] for k in ("state", "duplicate", "errors", "notes")} for r in rows],
        totals=totals,
    )
