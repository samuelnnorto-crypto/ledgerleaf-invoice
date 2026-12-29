"""Rebuild the demonstration spreadsheet from the actual local sample documents."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from audit import result
from reader import read_document
from workbook import ledger_xlsx

if __name__ == "__main__":
    docs = [read_document(f.read_bytes(), f.name) for f in sorted((ROOT / "samples").glob("*.pdf"))]
    path = ROOT / "samples" / "sample-review.xlsx"
    path.write_bytes(ledger_xlsx(docs))
    print(path.name, result(docs)["totals"])
