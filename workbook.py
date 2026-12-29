"""Write native dates and numbers. Never interpret invoice text as formulas or links."""

from datetime import date, datetime
from io import BytesIO

import xlsxwriter
from audit import KEYS, NAMES, decimal_value, reconcile


def ledger_xlsx(docs):
    rows, totals = reconcile(docs)
    if not rows:
        raise ValueError("Read an invoice before exporting.")
    out = BytesIO()
    options = {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}
    with xlsxwriter.Workbook(out, options) as wb:
        wb.set_properties({"title": "Invoice reconciliation", "author": "Ledgerleaf"})
        heading = wb.add_format(
            {
                "bold": True,
                "font_size": 17,
                "font_color": "#FFFFFF",
                "bg_color": "#29362E",
                "valign": "vcenter",
                "indent": 1,
            }
        )
        sub = wb.add_format(
            {
                "font_size": 10,
                "font_color": "#385446",
                "bg_color": "#E3F1E9",
                "valign": "vcenter",
                "indent": 1,
                "text_wrap": True,
            }
        )
        header = wb.add_format(
            {
                "bold": True,
                "font_color": "#FFFFFF",
                "bg_color": "#227556",
                "valign": "vcenter",
                "indent": 1,
            }
        )
        formats = []
        for color in ("#FFFFFF", "#F2F6F3"):
            base = {
                "bg_color": color,
                "font_color": "#172E27",
                "valign": "vcenter",
                "indent": 1,
                "font_size": 10,
            }
            formats.append(
                {
                    key: wb.add_format({**base, **spec})
                    for key, spec in {
                        "body": {"text_wrap": True},
                        "number": {"num_format": "#,##0.00;[Red](#,##0.00);0.00"},
                        "rate": {"num_format": "#,##0.00##"},
                        "date": {"num_format": "yyyy-mm-dd"},
                        "quantity": {"num_format": "#,##0.####"},
                        "ready": {"font_color": "#117552", "bold": True},
                        "review": {"font_color": "#9B520C", "bold": True},
                        "duplicate": {"font_color": "#AD3838", "bold": True},
                    }.items()
                }
            )

        def tab(name, title, note, columns, lines):
            ws = wb.add_worksheet(name)
            ws.hide_gridlines(2)
            ws.set_tab_color("#227556" if name in ("Overview", "Ledger") else "#CB8636")
            ws.set_landscape()
            ws.fit_to_pages(1, 0)
            ws.set_row(0, 41)
            ws.set_row(1, 37)
            ws.merge_range(0, 0, 0, len(columns) - 1, title, heading)
            ws.merge_range(1, 0, 1, len(columns) - 1, note, sub)
            ws.set_row(3, 26)
            for j, (col, width, *_) in enumerate(columns):
                ws.set_column(j, j, width)
                ws.write(3, j, col, header)
            for i, line in enumerate(lines):
                fmt = formats[i % 2]
                ws.set_row(i + 4, 65 if name == "Review" else (45 if name == "Audit trail" else 31))
                for j, (val, (_, _, *kind)) in enumerate(zip(line, columns)):
                    mode = kind[0] if kind else "body"
                    if mode == "date":
                        try:
                            val = datetime.combine(date.fromisoformat(val), datetime.min.time())
                        except (ValueError, TypeError):
                            mode = "body"
                    if mode in ("number", "rate", "quantity"):
                        if val is None:
                            val = ""
                        num = decimal_value(str(val), 4 if mode != "number" else 2)
                        if num is not None:
                            val = float(num)
                        else:
                            mode = "body"
                    if mode == "status":
                        mode = val.lower()
                    ws.write(i + 4, j, val, fmt[mode])
            if lines:
                ws.autofilter(3, 0, len(lines) + 3, len(columns) - 1)
            ws.freeze_panes(4, 1)
            ws.repeat_rows(0, 3)
            ws.set_footer("&LLedgerleaf  /  Local export&R&P of &N")

        held = [r for r in rows if r["state"] != "ready"]
        accepted = [r for r in rows if r["state"] == "ready"]
        tab(
            "Overview",
            "Ledgerleaf   /   Batch summary",
            f"{len(rows)} documents • {len(accepted)} ready • {len(held)} held. Only the ledger contributes to these totals. No currency conversion.",
            [
                ("Currency", 18),
                ("Invoices", 16),
                ("Subtotal", 22, "number"),
                ("Tax", 20, "number"),
                ("Gross", 24, "number"),
            ],
            [
                [c, *[group[k] for k in ("count", "net", "tax", "total")]]
                for c, group in sorted(totals.items())
            ],
        )
        cols = [
            ("Supplier", 30),
            ("Invoice no.", 21),
            ("Issue date", 17, "date"),
            ("Currency", 15),
            ("Subtotal", 18, "number"),
            ("Tax", 17, "number"),
            ("Total", 19, "number"),
        ]
        tab(
            "Ledger",
            "Ready invoices",
            "Reconciled records only. This workbook does not authorize payments.",
            cols + [("Method", 15), ("Confirmed", 15), ("File", 35)],
            [
                [
                    *[r["fields"][k] for k in KEYS],
                    r["method"],
                    "Yes" if r["reviewed"] else "No",
                    r["file"],
                ]
                for r in accepted
            ],
        )
        tab(
            "Review",
            "Held for review",
            "Duplicates and unresolved issues are excluded from the ledger. Document numbers follow the batch order.",
            [("Document", 14), ("Status", 16, "status"), ("Issue", 67)] + cols + [("File", 35)],
            [
                [
                    i,
                    r["state"].title(),
                    " ".join(r["errors"] + r["notes"])[:32000],
                    *[r["fields"][k] for k in KEYS],
                    r["file"],
                ]
                for i, r in enumerate(rows, 1)
                if r["state"] != "ready"
            ],
        )
        tab(
            "Line items",
            "Extracted lines",
            "This sheet includes held invoices for inspection. Filter Status to Ready for ledger entries.",
            [
                ("Document", 14),
                ("Status", 16, "status"),
                ("Supplier", 27),
                ("Invoice no.", 20),
                ("Description", 39),
                ("Quantity", 17, "quantity"),
                ("Rate", 18, "rate"),
                ("Amount", 19, "number"),
                ("Currency", 14),
            ],
            [
                [
                    i,
                    r["state"].title(),
                    r["fields"]["vendor"],
                    r["fields"]["number"],
                    it["description"],
                    it["qty"],
                    it["rate"],
                    it["amount"],
                    r["fields"]["currency"],
                ]
                for i, r in enumerate(rows, 1)
                for it in r["items"]
            ],
        )
        tab(
            "Audit trail",
            "Document fields   /   Read vs. reviewed",
            "One row per header field. The values here are stored as text to preserve the original characters. The fingerprint identifies the source bytes.",
            [
                ("Document", 14),
                ("File", 35),
                ("Status", 16, "status"),
                ("Field", 21),
                ("Extracted", 33),
                ("Current", 33),
                ("Changed", 14),
                ("Confirmed", 15),
                ("SHA-256", 70),
            ],
            [
                [
                    i,
                    r["file"],
                    r["state"].title(),
                    NAMES[k],
                    r["original"][k],
                    r["fields"][k],
                    "Yes" if r["original"][k] != r["fields"][k] else "No",
                    "Yes" if r["reviewed"] else "No",
                    r["digest"],
                ]
                for i, r in enumerate(rows, 1)
                for k in KEYS
            ],
        )
    return out.getvalue()
