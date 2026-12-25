import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from spc import build_subgroups, p_chart, summarize
from spc_report import render_spc_html


def subgroup(date, inspected, defective):
    return {"date": date, "inspected": inspected, "defective": defective}


class TestSubgroups(unittest.TestCase):
    def test_aggregate_by_line_and_date(self):
        rows = [
            {"line": "Injection", "date": "2026-11-20", "inspected": 500, "defective": 10},
            {"line": "Injection", "date": "2026-11-20", "inspected": 300, "defective": 6},
            {"line": "Assembly", "date": "2026-11-20", "inspected": 400, "defective": 4},
        ]
        groups = build_subgroups(rows)
        self.assertEqual(groups["Injection"],
                         [{"date": "2026-11-20", "inspected": 800, "defective": 16}])


class TestPChart(unittest.TestCase):
    def test_center_and_limits(self):
        points = p_chart([subgroup("d1", 1000, 20), subgroup("d2", 1000, 30)])
        self.assertAlmostEqual(points[0]["center"], 0.025)
        self.assertGreater(points[0]["ucl"], points[0]["center"])
        self.assertLess(points[0]["lcl"], points[0]["center"])

    def test_rule1_beyond_3sigma(self):
        subs = [subgroup(f"d{i}", 1000, 20) for i in range(10)]
        subs.append(subgroup("bad", 1000, 80))
        points = p_chart(subs)
        self.assertIn("R1_BEYOND_3SIGMA", points[-1]["violations"])

    def test_rule4_eight_same_side(self):
        subs = [subgroup(f"d{i}", 1000, 30) for i in range(8)]
        subs += [subgroup(f"e{i}", 1000, 10) for i in range(8)]
        points = p_chart(subs)
        self.assertIn("R4_8_SAME_SIDE", points[7]["violations"])

    def test_rule5_trend(self):
        subs = [subgroup(f"d{i}", 10000, 100 + 10 * i) for i in range(6)]
        subs += [subgroup(f"e{i}", 10000, 100) for i in range(6)]
        points = p_chart(subs)
        self.assertIn("R5_TREND_6", points[5]["violations"])

    def test_stable_process_in_control(self):
        subs = [subgroup(f"d{i}", 1000, 20 + (i % 3)) for i in range(12)]
        summary = summarize(p_chart(subs))
        self.assertTrue(summary["in_control"])


class TestReport(unittest.TestCase):
    def test_html_contains_chart(self):
        rows = [
            {"line": "Injection", "date": "2026-11-20", "inspected": 500, "defective": 10},
            {"line": "Injection", "date": "2026-11-21", "inspected": 520, "defective": 14},
        ]
        html_doc = render_spc_html(rows)
        self.assertIn("p-chart", html_doc)
        self.assertIn("<svg", html_doc)


if __name__ == "__main__":
    unittest.main()
