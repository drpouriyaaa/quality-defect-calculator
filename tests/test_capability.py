import unittest

from store import Store


class TestCapability(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.cid = self.store.add_characteristic(
            "Mirror_Housing", "ضخامت دیواره", "mm", usl=2.7, lsl=2.3,
            target=2.5)

    def test_capability_values(self):
        # Mean 2.5, sample std of this symmetric set known approx 0.058.
        values = [2.42, 2.46, 2.48, 2.50, 2.50, 2.52, 2.54, 2.58] * 5
        self.store.add_measurements(self.cid, values)
        cap = self.store.list_characteristics()[0]["capability"]
        self.assertEqual(cap["n"], 40)
        self.assertAlmostEqual(cap["mean"], 2.5, places=6)
        self.assertGreater(cap["cpk"], 1.0)
        self.assertEqual(cap["out_of_spec_pct"], 0.0)

    def test_out_of_spec_and_verdict(self):
        self.store.add_measurements(self.cid, [2.5, 2.9, 2.1, 2.5])
        cap = self.store.list_characteristics()[0]["capability"]
        self.assertEqual(cap["out_of_spec_pct"], 50.0)
        self.assertEqual(cap["verdict"], "ناکافی")

    def test_one_sided_spec(self):
        cid = self.store.add_characteristic(
            "Bumper_Front", "ضخامت رنگ", "µm", lsl=30)
        self.store.add_measurements(cid, [38, 40, 42, 39, 41] * 6)
        cap = [c for c in self.store.list_characteristics()
               if c["id"] == cid][0]["capability"]
        self.assertIsNone(cap["cp"])
        self.assertIsNotNone(cap["cpk"])

    def test_invalid_spec_rejected(self):
        with self.assertRaises(ValueError):
            self.store.add_characteristic("P", "x", "mm", usl=1, lsl=2)
        with self.assertRaises(ValueError):
            self.store.add_characteristic("P", "x", "mm")
        with self.assertRaises(ValueError):
            self.store.add_measurements(999, [1.0])


if __name__ == "__main__":
    unittest.main()
