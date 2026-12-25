import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from quality_core import (
    defect_rate_pct,
    dpmo,
    first_pass_yield,
    p_chart_limits,
    pareto,
    ppm,
    ppm_status,
    process_capability,
    rolled_throughput_yield,
    sigma_level,
)


class TestRates(unittest.TestCase):
    def test_ppm(self):
        self.assertAlmostEqual(ppm(33, 1820), 18131.868, places=2)

    def test_defect_rate(self):
        self.assertAlmostEqual(defect_rate_pct(40, 980), 4.0816, places=3)

    def test_invalid_counts(self):
        with self.assertRaises(ValueError):
            ppm(10, 5)
        with self.assertRaises(ValueError):
            ppm(1, 0)
        with self.assertRaises(ValueError):
            defect_rate_pct(-1, 100)


class TestDpmoSigma(unittest.TestCase):
    def test_dpmo(self):
        # 89 defects, 4350 units, 1 opportunity each
        self.assertAlmostEqual(dpmo(89, 4350, 1), 20459.77, places=1)
        # 5 opportunities per unit divides DPMO by 5
        self.assertAlmostEqual(dpmo(89, 4350, 5), 4091.95, places=1)

    def test_sigma_six(self):
        self.assertAlmostEqual(sigma_level(3.4), 6.0, places=1)

    def test_sigma_three(self):
        self.assertAlmostEqual(sigma_level(66807), 3.0, places=1)

    def test_sigma_invalid(self):
        with self.assertRaises(ValueError):
            sigma_level(0)


class TestYield(unittest.TestCase):
    def test_fpy(self):
        self.assertAlmostEqual(first_pass_yield(89, 4350), 0.97954, places=4)

    def test_rty(self):
        self.assertAlmostEqual(
            rolled_throughput_yield([0.98, 0.95, 0.99]), 0.92169, places=4
        )


class TestCapability(unittest.TestCase):
    def test_cp_cpk_centered(self):
        result = process_capability(mean=10.0, std_dev=0.1, usl=10.3, lsl=9.7)
        self.assertAlmostEqual(result["cp"], 1.0, places=6)
        self.assertAlmostEqual(result["cpk"], 1.0, places=6)

    def test_cpk_off_center(self):
        result = process_capability(mean=10.1, std_dev=0.1, usl=10.3, lsl=9.7)
        self.assertAlmostEqual(result["cpk"], 0.6667, places=3)

    def test_one_sided(self):
        result = process_capability(mean=10.0, std_dev=0.1, usl=10.3)
        self.assertIsNone(result["cp"])
        self.assertAlmostEqual(result["cpk"], 1.0, places=6)


class TestPChart(unittest.TestCase):
    def test_limits(self):
        limits = p_chart_limits(89, 4350, 500)
        p_bar = 89 / 4350
        sigma = math.sqrt(p_bar * (1 - p_bar) / 500)
        self.assertAlmostEqual(limits["center"], p_bar)
        self.assertAlmostEqual(limits["ucl"], p_bar + 3 * sigma)
        self.assertAlmostEqual(limits["lcl"], max(0.0, p_bar - 3 * sigma))


class TestParetoAndStatus(unittest.TestCase):
    def test_pareto_order_and_cumulative(self):
        rows = pareto({"Scratch": 4, "Short_Shot": 27, "Dust": 18})
        self.assertEqual([r["defect"] for r in rows], ["Short_Shot", "Dust", "Scratch"])
        self.assertAlmostEqual(rows[-1]["cumulative_pct"], 100.0)

    def test_status(self):
        self.assertEqual(ppm_status(10000, 12000), "OK")
        self.assertEqual(ppm_status(18132, 15000), "WARNING")
        self.assertEqual(ppm_status(40816, 25000), "CRITICAL")


if __name__ == "__main__":
    unittest.main()
