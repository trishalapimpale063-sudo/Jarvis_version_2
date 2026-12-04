import unittest
from dataclasses import replace
from importlib.util import find_spec
from io import BytesIO

from atlas import execute_task
from tests.test_agent import CTX, req


def pdf_bytes():
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    stream = BytesIO()
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 10 100 Td (Synthetic operating report) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    writer.write(stream)
    return stream.getvalue()


class DocumentTests(unittest.IsolatedAsyncioTestCase):
    async def analyze(self, tool, data, **inputs):
        return await execute_task(
            req(steps=[(tool, dict(file_id="sample", **inputs))]), replace(CTX, files={"sample": data})
        )

    async def test_csv_units_and_permissions(self):
        args = dict(sum_column="amount", currency="INR", currency_column="ccy")
        data = b"amount,ccy\n0.1,INR\n0.2,INR\n"
        r = await self.analyze("csv_analyzer", data, **args)
        self.assertEqual((r.status, r.calculations[0]["value"]), ("completed", "0.3"))
        r = await self.analyze("csv_analyzer", data + b"1,USD\n", **args)
        self.assertEqual(r.errors[0]["code"], "currency_mismatch")
        r = await execute_task(req(steps=[("csv_analyzer", {"file_id": "private"})]), CTX)
        self.assertEqual(r.status, "blocked")

    @unittest.skipUnless(find_spec("openpyxl") and find_spec("defusedxml"), "documents extra required")
    async def test_workbook_reads_literal_values(self):
        from openpyxl import Workbook

        book = Workbook()
        ws = book.active
        ws.append(["amount", "ccy"])
        ws.append([12.5, "USD"])
        buf = BytesIO()
        book.save(buf)
        args = dict(sum_column="amount", currency="USD", currency_column="ccy")
        r = await self.analyze("spreadsheet_analyzer", buf.getvalue(), **args)
        self.assertEqual(r.calculations[0]["value"], "12.5")
        ws.append(["=2+2", "USD"])
        buf = BytesIO()
        book.save(buf)
        r = await self.analyze("spreadsheet_analyzer", buf.getvalue(), **args)
        self.assertEqual(r.status, "needs_clarification")

    @unittest.skipUnless(find_spec("pypdf"), "documents extra required")
    async def test_pdf_page_provenance(self):
        r = await self.analyze("document_parser", pdf_bytes())
        self.assertEqual(r.status, "completed")
        self.assertIn("Page 1 excerpt: Synthetic operating report", r.findings[0]["text"])
        self.assertEqual(r.sources[0]["kind"], "approved_file")
        r = await self.analyze("document_parser", b"unreadable document")
        self.assertNotEqual(r.status, "completed")
