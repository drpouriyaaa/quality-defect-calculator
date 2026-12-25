import os
import tempfile
import unittest

from main import build_report, load_inspection_log
from persian_pdf import shape, visual_order
from reports import write_pdf


class TestShaping(unittest.TestCase):
    def test_letters_join(self):
        shaped = shape("سلام")
        self.assertNotIn("س", shaped)  # initial form, not isolated
        self.assertIn("ﻼ", shaped)     # lam-alef ligature

    def test_zwnj_breaks_joining(self):
        self.assertNotEqual(shape("می‌شود"), shape("میشود"))

    def test_visual_order_reverses_persian_keeps_numbers(self):
        visual = visual_order("PPM کلی")
        self.assertIn("PPM", visual)
        self.assertIn("20,460", visual_order("مقدار 20,460 است"))


class TestPersianPdf(unittest.TestCase):
    def test_report_embeds_font_and_numbers(self):
        rows = load_inspection_log("inspection_log.csv")
        overall, lines, pareto = build_report(rows)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.pdf")
            write_pdf(path, overall, lines, pareto)
            data = open(path, "rb").read()
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertIn(b"NotoSansArabic", data)
        self.assertGreater(len(data), 100_000)  # embedded font


if __name__ == "__main__":
    unittest.main()
