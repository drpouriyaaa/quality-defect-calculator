import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dashboard import render_dashboard
from main import build_report, load_inspection_log


class TestDashboard(unittest.TestCase):
    def test_renders_persian_rtl_dashboard(self):
        rows = load_inspection_log(
            os.path.join(os.path.dirname(__file__), "..", "inspection_log.csv")
        )
        overall, line_rows, pareto_rows = build_report(rows)
        doc = render_dashboard(rows, overall, line_rows, pareto_rows)
        self.assertIn('dir="rtl"', doc)
        self.assertIn("داشبورد تضمین و کنترل کیفیت", doc)
        self.assertIn("تزریق پلاستیک", doc)
        self.assertIn("کسری تزریق", doc)
        self.assertIn("ماشین‌حساب نمونه‌برداری AQL", doc)
        self.assertIn("20,460", doc)  # overall PPM


if __name__ == "__main__":
    unittest.main()
