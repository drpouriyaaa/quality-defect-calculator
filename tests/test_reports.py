import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from main import build_report, load_inspection_log
from reports import export_excel, write_pdf


class TestReports(unittest.TestCase):
    def setUp(self):
        self.rows = load_inspection_log(
            os.path.join(os.path.dirname(__file__), "..", "inspection_log.csv"))
        self.overall, self.line_rows, self.pareto_rows = build_report(self.rows)
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_excel_is_valid_workbook_with_persian_sheets(self):
        path = os.path.join(self.tmp.name, "report.xlsx")
        export_excel(path, self.rows, self.overall, self.line_rows,
                     self.pareto_rows)
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            self.assertIn("xl/workbook.xml", names)
            workbook = zf.read("xl/workbook.xml").decode("utf-8")
            self.assertIn("خلاصه", workbook)
            sheet1 = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn("20460", sheet1)  # overall PPM

    def test_pdf_structure_and_numbers(self):
        path = os.path.join(self.tmp.name, "report.pdf")
        write_pdf(path, self.overall, self.line_rows, self.pareto_rows,
                  period="Period: 2026-11-20 to 2026-11-21")
        data = open(path, "rb").read()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"NotoSansArabic", data)
        self.assertGreater(len(data), 100_000)
        self.assertIn(b"%%EOF", data)


if __name__ == "__main__":
    unittest.main()
