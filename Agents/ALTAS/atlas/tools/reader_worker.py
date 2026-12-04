"""Fixed parser worker. Input is bytes on stdin, never a document-provided path."""

import csv
import hashlib
import io
import json
import sys
from decimal import Decimal, localcontext
from zipfile import ZipFile

from ..privacy import sensitive
from ..schemas import Status, TaskError
from .documents import MAX_BYTES
from .finance import check, display, finding, number


def excerpt(text):
    return " ".join(str(text).split())[:1200]


def profile(rows, args, ref, out):
    header = next(rows, ())
    headers = [str(h).strip() if h is not None else "" for h in header]
    if (
        not headers
        or len(headers) > 128
        or any(not s or len(s) > 120 for s in headers)
        or len(set(headers)) != len(headers)
    ):
        raise TaskError("headers", "Supply a table with up to 128 distinct, nonempty column names.")
    if sensitive(headers):
        raise TaskError(
            "sensitive_document", "Remove credential columns before analysis.", Status.BLOCKED
        )
    currency_rows = {"currency", "sum_column", "currency_column"}
    summing = bool(args.keys() & currency_rows)
    if summing:
        if not currency_rows <= args.keys() or not {args["sum_column"], args["currency_column"]} <= set(
            headers
        ):
            raise TaskError(
                "column_units",
                "Specify sum_column, currency and a matching currency_column in the table.",
            )
        amount, unit = [headers.index(args[k]) for k in ("sum_column", "currency_column")]
    count, total = 0, Decimal(0)
    for row in rows:
        if not row or all(x is None or x == "" for x in row):
            continue
        count += 1
        if count > 10000 or len(row) != len(headers):
            raise TaskError("table_shape", "Verify consistent row widths and the 10,000 data row limit.")
        if summing:
            if row[unit] != args["currency"]:
                raise TaskError(
                    "currency_mismatch",
                    "The selected currency column contains a different or missing currency.",
                )
            try:
                total += number(row[amount])
            except ArithmeticError:
                raise TaskError(
                    "amount", "The selected column needs a literal numeric amount in every row."
                )
    out["findings"].append(finding(f"{count} data rows. Columns: " + ", ".join(headers), [ref]))
    if summing and not count:
        raise TaskError("empty_column", "No data rows support a column total.")
    if summing:
        out["calculations"] = [
            {
                "name": "column_total",
                "value": display(total),
                "unit": args["currency"],
                "formula": "sum of all selected column values",
                "inputs": {**args, "rows": count},
                "source_ids": [ref],
                "basis": "user_supplied",
            }
        ]


def parse(kind, args, payload):
    digest = hashlib.sha256(payload).hexdigest()
    ref = "file-" + args["file_id"] + "-" + digest[:12]
    source = {
        "id": ref,
        "name": args["file_id"],
        "kind": "approved_file",
        "date": None,
        "url": None,
        "limitation": "Host-approved bytes. SHA-256 "
        + digest
        + ". Publication date and authenticity were not established.",
    }
    out = {
        "sources": [source],
        "findings": [],
        "verification": [check("file_snapshot", "passed", "Parsed the identified byte snapshot.")],
    }
    if kind == "csv":
        profile(
            csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True), args, ref, out
        )
    elif kind == "xlsx":
        from openpyxl import load_workbook
        from openpyxl.xml import DEFUSEDXML

        if not DEFUSEDXML:
            raise TaskError("xml_protection", "Enable defusedxml for XLSX analysis.", Status.BLOCKED)
        with ZipFile(io.BytesIO(payload)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(z.file_size for z in entries) > 24 * 1024**2:
                raise TaskError("archive_limit", "The expanded workbook exceeds the supported size.")
        book = load_workbook(io.BytesIO(payload), read_only=True, data_only=False, keep_links=False)
        try:
            sheet = book[args["sheet"]] if "sheet" in args else book.worksheets[0]
            if (sheet.max_column or 0) > 128 or (sheet.max_row or 0) > 10001:
                raise TaskError("sheet_size", "The selected sheet exceeds 128 columns or 10,001 rows.")
            sheet.reset_dimensions()
            profile(iter(sheet.values), args, ref, out)
            out["assumptions"] = [
                "Selected worksheet: " + sheet.title + ". Formula cells are never evaluated."
            ]
        finally:
            book.close()
    elif kind == "pdf":
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(payload), strict=True)
        if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 50:
            raise TaskError("pdf_limit", "Supply an unencrypted PDF of up to 50 pages.")
        for i, page in enumerate(pdf.pages, 1):
            text = excerpt(page.extract_text() or "")
            if text:
                if sensitive(text):
                    raise TaskError(
                        "sensitive_document",
                        "Remove credential fields from the document before analysis.",
                        Status.BLOCKED,
                    )
                out["findings"].append(finding(f"Page {i} excerpt: {text}", [ref]))
        if not out["findings"]:
            raise TaskError(
                "no_text", "No extractable text was found. Scanned pages require OCR.", Status.PARTIAL
            )
        out["limitations"] = [
            "Excerpts cover up to 1,200 characters per page. Text order, tables and completeness require review."
        ]
    else:
        raise ValueError
    return out


def main():
    try:
        kind, args = json.loads(sys.stdin.buffer.readline(4096))
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError
        with localcontext() as ctx:
            ctx.prec = 60
            result = parse(kind, args, data)
    except ImportError:
        result = {
            "error": "parser_dependency",
            "message": "Install the documents extra for this parser.",
            "status": "blocked",
        }
    except TaskError as exc:
        result = {"error": exc.code, "message": str(exc), "status": exc.status}
    except Exception:
        result = {
            "error": "document_invalid",
            "message": "Check the selected file format, worksheet and numeric values.",
            "status": "needs_clarification",
        }
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode("ascii"))


if __name__ == "__main__":
    main()
