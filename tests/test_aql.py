import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aql import code_letter, decide, sampling_plan


class TestCodeLetter(unittest.TestCase):
    def test_level_ii(self):
        self.assertEqual(code_letter(3000, "II"), "K")
        self.assertEqual(code_letter(500, "II"), "H")
        self.assertEqual(code_letter(100000, "II"), "N")

    def test_levels(self):
        self.assertEqual(code_letter(3000, "I"), "H")
        self.assertEqual(code_letter(3000, "III"), "L")
        self.assertEqual(code_letter(3000, "S-4"), "G")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            code_letter(1)
        with self.assertRaises(ValueError):
            code_letter(100, "IV")


class TestSamplingPlan(unittest.TestCase):
    def test_known_plan_k(self):
        # Lot 3000, Level II -> K, n=125; AQL 2.5 -> Ac 7 / Re 8
        plan = sampling_plan(3000, 2.5)
        self.assertEqual(plan["code_letter"], "K")
        self.assertEqual(plan["sample_size"], 125)
        self.assertEqual((plan["accept"], plan["reject"]), (7, 8))

    def test_known_plans(self):
        self.assertEqual(sampling_plan(5000, 1.0)["accept"], 5)   # L, n=200
        self.assertEqual(sampling_plan(1000, 4.0)["accept"], 7)   # J, n=80
        self.assertEqual(sampling_plan(400, 2.5)["accept"], 3)    # H, n=50

    def test_arrow_down_adopts_larger_sample(self):
        # Lot 100, Level II -> F (n=20); AQL 1.0 arrow down to... first
        # numeric below F in AQL 1.0 column is H (Ac 1, n=50)
        plan = sampling_plan(100, 1.0)
        self.assertEqual(plan["code_letter"], "F")
        self.assertEqual(plan["resolved_code_letter"], "H")
        self.assertEqual(plan["sample_size"], 50)
        self.assertEqual(plan["accept"], 1)

    def test_arrow_up_adopts_smaller_sample(self):
        # Lot 600000, Level II -> Q; AQL 6.5 arrow up to L (Ac 21, n=200)
        plan = sampling_plan(600000, 6.5)
        self.assertEqual(plan["resolved_code_letter"], "L")
        self.assertEqual(plan["sample_size"], 200)
        self.assertEqual(plan["accept"], 21)

    def test_inspect_all_when_sample_reaches_lot(self):
        plan = sampling_plan(10, 0.65)
        self.assertTrue(plan["inspect_all"])
        self.assertEqual(plan["sample_size"], 10)

    def test_invalid_aql(self):
        with self.assertRaises(ValueError):
            sampling_plan(1000, 3.0)

    def test_decide(self):
        plan = sampling_plan(3000, 2.5)
        self.assertEqual(decide(plan, 7), "ACCEPT")
        self.assertEqual(decide(plan, 8), "REJECT")


if __name__ == "__main__":
    unittest.main()
