import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from store import Store


class TestStore(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")

    def tearDown(self):
        self.store.close()

    def test_inspection_round_trip_and_validation(self):
        self.store.add_inspection("2026-12-25", "Injection", "Bumper_Front",
                                  500, 10, "Short_Shot")
        rows = self.store.inspection_rows()
        self.assertEqual(rows[0]["inspected"], 500)
        with self.assertRaises(ValueError):
            self.store.add_inspection("2026-12-25", "Injection", "X",
                                      100, 101, "Scratch")

    def test_ncr_numbering_and_workflow(self):
        ncr = self.store.create_ncr("Paint_Shop", "Bumper_Front",
                                    "Orange_Peel", 40, "major",
                                    owner="Pouria", due_date="2026-12-30",
                                    date_="2026-12-25")
        self.assertEqual(ncr["number"], "NCR-2026-0001")
        # Cannot skip straight to verification.
        with self.assertRaises(ValueError):
            self.store.set_ncr_status(ncr["id"], "verification")
        self.store.set_ncr_status(ncr["id"], "under_review")
        self.store.set_ncr_status(ncr["id"], "capa_in_progress")
        action_id = self.store.add_capa_action(
            ncr["id"], "Adjust paint viscosity", "Pouria", "2026-12-28")
        self.store.set_ncr_status(ncr["id"], "verification")
        # Cannot close with open action / without root cause.
        with self.assertRaises(ValueError):
            self.store.set_ncr_status(ncr["id"], "closed",
                                      root_cause="Viscosity drift")
        self.store.complete_capa_action(action_id)
        closed = self.store.set_ncr_status(
            ncr["id"], "closed", root_cause="Viscosity drift",
            disposition="rework")
        self.assertEqual(closed["status"], "closed")
        self.assertIsNotNone(closed["closed_at"])

    def test_overdue_and_summary(self):
        self.store.create_ncr("Assembly", "Door_Trim", "Clip_Damage", 9,
                              "minor", due_date="2026-12-20",
                              date_="2026-12-15")
        self.assertEqual(len(self.store.overdue_ncrs("2026-12-25")), 1)
        summary = self.store.ncr_summary()
        self.assertEqual(summary["open"], 1)


if __name__ == "__main__":
    unittest.main()
