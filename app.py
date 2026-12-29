"""Ledgerleaf | local invoice extraction and Excel review."""

from io import BytesIO
from pathlib import Path

from audit import CURRENCIES, result
from flask import abort, jsonify, render_template, request, send_file
from local_app import make_app, serve_app
from reader import MAX_BYTES, DocumentError, read_document
from workbook import ledger_xlsx

ROOT = Path(__file__).resolve().parent
SAMPLES = sorted((ROOT / "samples").glob("*.pdf"))


def create_app():
    app = make_app("ledgerleaf", ROOT, 13)

    @app.get("/")
    def home():
        return render_template("index.html", currencies=CURRENCIES, samples=SAMPLES)

    @app.get("/samples/<int:item>")
    def example(item):
        if not 0 <= item < len(SAMPLES):
            abort(404)
        return send_file(SAMPLES[item], as_attachment=True)

    @app.post("/api/read")
    def read():
        if request.is_json:
            data = request.get_json(silent=True)
            idx = data.get("sample") if isinstance(data, dict) else None
            if type(idx) is not int or not 0 <= idx < len(SAMPLES):
                abort(400, "Unknown example.")
            raw, name = SAMPLES[idx].read_bytes(), SAMPLES[idx].name
        elif "file" in request.files:
            upload = request.files["file"]
            raw, name = upload.stream.read(MAX_BYTES + 1), upload.filename or "invoice"
        else:
            abort(400, "Attach a PDF, PNG or JPEG.")
        try:
            return jsonify(read_document(raw, name))
        except DocumentError as err:
            abort(422, str(err))

    def batch():
        raw = request.get_json(silent=True)
        if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
            abort(400, "A batch of records is required.")
        return raw["records"]

    @app.post("/api/check")
    def check():
        try:
            return jsonify(result(batch()))
        except ValueError as err:
            abort(422, str(err))

    @app.post("/api/export")
    def export():
        try:
            data = ledger_xlsx(batch())
        except ValueError as err:
            abort(422, str(err))
        return send_file(BytesIO(data), as_attachment=True, download_name="ledgerleaf.xlsx")

    return app


if __name__ == "__main__":
    serve_app(create_app(), 5842)
