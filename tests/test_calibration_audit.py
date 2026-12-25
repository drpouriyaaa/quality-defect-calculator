import unittest

from store import Store, _add_months


class TestCalibration(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")

    def test_add_months_clamps_day(self):
        self.assertEqual(_add_months("2026-01-31", 1), "2026-02-28")
        self.assertEqual(_add_months("2026-12-25", 12), "2027-12-25")

    def test_instrument_due_date_and_alerts(self):
        self.store.add_instrument("CAL-01", "کولیس", "آزمایشگاه", 12,
                                  "2025-12-01")
        self.store.add_instrument("CAL-02", "میکرومتر", "خط تزریق", 6,
                                  "2026-12-20")
        alerts = self.store.calibration_alerts(today="2026-12-25")
        self.assertEqual([i["code"] for i in alerts["overdue"]], ["CAL-01"])
        self.assertEqual(alerts["due_soon"], [])

    def test_record_calibration_moves_due_and_fail_takes_out(self):
        iid = self.store.add_instrument("CAL-01", "کولیس", "", 12,
                                        "2025-12-01")
        self.store.record_calibration(iid, "2026-12-25", "pass", "CERT-9")
        inst = self.store.list_instruments()[0]
        self.assertEqual(inst["next_due"], "2027-12-25")
        self.assertEqual(inst["status"], "in_service")
        self.store.record_calibration(iid, "2027-01-10", "fail")
        inst = self.store.list_instruments()[0]
        self.assertEqual(inst["status"], "out_of_service")

    def test_duplicate_code_rejected(self):
        self.store.add_instrument("CAL-01", "کولیس")
        with self.assertRaises(ValueError):
            self.store.add_instrument("CAL-01", "دیگر")


class TestAudits(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")

    def test_audit_findings_lifecycle(self):
        aid = self.store.create_audit("ممیزی داخلی سالانه", "IATF 16949",
                                      "تزریق پلاستیک", "پوریا", "2027-01-15")
        fid = self.store.add_audit_finding(
            aid, "برچسب کالیبراسیون دو تجهیز گذشته است", "7.1.5",
            "major", "2027-02-01")
        audit = self.store.list_audits()[0]
        self.assertEqual(audit["open_findings"], 1)
        self.store.close_audit_finding(fid)
        self.assertEqual(self.store.list_audits()[0]["open_findings"], 0)
        self.store.set_audit_status(aid, "completed")
        self.assertEqual(self.store.list_audits()[0]["status"], "completed")

    def test_invalid_inputs_rejected(self):
        with self.assertRaises(ValueError):
            self.store.create_audit("")
        aid = self.store.create_audit("ممیزی")
        with self.assertRaises(ValueError):
            self.store.add_audit_finding(aid, "", severity="minor")
        with self.assertRaises(ValueError):
            self.store.set_audit_status(aid, "done")


if __name__ == "__main__":
    unittest.main()
