"""Seed a realistic 30-day demo database for sales presentations.

    python3 seed_demo.py            # writes demo.db
    QUALITY_DB=demo.db python3 server.py

Demo users (change before any real deployment):
    admin / demo-admin   (admin)
    quality / demo-quality (quality)
    inspector / demo-inspector (inspector)
"""

from __future__ import annotations

import os
import random
from datetime import date, timedelta

from store import Store

# line -> (daily inspected range, base defect rate, parts, defects)
LINES = {
    "Injection": ((800, 1200), 0.016,
                  ["Bumper_Front", "Mirror_Housing", "Door_Trim"],
                  ["Short_Shot", "Sink_Mark", "Flash_Excess"]),
    "Paint_Shop": ((400, 650), 0.038,
                   ["Bumper_Front", "Mirror_Housing"],
                   ["Orange_Peel", "Dust_Inclusion", "Scratch"]),
    "Blow_Molding": ((250, 400), 0.010,
                     ["Fuel_Tank_Shell"],
                     ["Flash_Excess", "Scratch"]),
    "Assembly": ((550, 800), 0.011,
                 ["Door_Trim", "Mirror_Housing"],
                 ["Clip_Damage", "Scratch"]),
}
SHIFTS = ["A", "B", "C"]
OPERATORS = ["رضایی", "محمدی", "کریمی", "احمدی", "حسینی"]


def seed(path="demo.db", days=30, seed_value=42):
    if os.path.exists(path):
        os.remove(path)
    rng = random.Random(seed_value)
    store = Store(path)
    today = date.today()
    try:
        for username, password, role in [
            ("admin", "demo-admin", "admin"),
            ("quality", "demo-quality", "quality"),
            ("inspector", "demo-inspector", "inspector"),
        ]:
            store.create_user(username, password, role)

        for offset in range(days, 0, -1):
            day = today - timedelta(days=offset)
            if day.weekday() == 4:  # Friday off
                continue
            for line, ((lo, hi), base_rate, parts, defects) in LINES.items():
                inspected = rng.randint(lo, hi)
                # Paint shop drifts worse in the last week: an SPC story.
                rate = base_rate
                if line == "Paint_Shop" and offset <= 7:
                    rate *= 1.45
                defective = max(0, round(inspected * rate
                                         * rng.uniform(0.7, 1.3)))
                # Split defectives across defect types, weighted.
                remaining = defective
                for i, defect in enumerate(defects):
                    if i == len(defects) - 1:
                        count = remaining
                    else:
                        count = round(remaining * rng.uniform(0.35, 0.65))
                        remaining -= count
                    if count == 0:
                        continue
                    share = max(count, round(inspected / len(defects)))
                    store.add_inspection(
                        day.isoformat(), line, rng.choice(parts),
                        min(share, inspected), count, defect,
                        rng.choice(SHIFTS), rng.choice(OPERATORS))

        ncr = store.create_ncr(
            "Paint_Shop", "Bumper_Front", "Orange_Peel", 120, "major",
            "افزایش پوست‌پرتقالی در شیفت B", owner="quality",
            due_date=(today + timedelta(days=5)).isoformat(),
            date_=(today - timedelta(days=3)).isoformat())
        store.set_ncr_status(ncr["id"], "under_review")
        store.set_ncr_status(ncr["id"], "capa_in_progress")
        store.add_capa_action(ncr["id"], "تنظیم ویسکوزیته رنگ و بررسی نازل‌ها",
                              "quality",
                              (today + timedelta(days=4)).isoformat())
        store.create_ncr(
            "Injection", "Mirror_Housing", "Short_Shot", 45, "major",
            "کسری تزریق در قالب ۳", owner="quality",
            due_date=(today - timedelta(days=1)).isoformat(),
            date_=(today - timedelta(days=6)).isoformat())
        store.add_instrument("CAL-01", "کولیس دیجیتال ۱۵۰ میلی‌متر",
                             "آزمایشگاه کیفیت", 12,
                             (today - timedelta(days=380)).isoformat())
        store.add_instrument("CAL-02", "میکرومتر ۲۵ میلی‌متر",
                             "خط تزریق", 12,
                             (today - timedelta(days=350)).isoformat())
        store.add_instrument("CAL-03", "ضخامت‌سنج رنگ",
                             "رنگ‌کاری", 6,
                             (today - timedelta(days=60)).isoformat())
        audit_id = store.create_audit(
            "ممیزی داخلی فرآیند تزریق", "IATF 16949", "تزریق پلاستیک",
            "quality", (today + timedelta(days=10)).isoformat())
        store.add_audit_finding(
            audit_id, "برچسب کالیبراسیون کولیس CAL-01 از سررسید گذشته است",
            "7.1.5", "major", (today + timedelta(days=7)).isoformat())
        cid = store.add_characteristic(
            "Mirror_Housing", "ضخامت دیواره", "mm", usl=2.7, lsl=2.3,
            target=2.5)
        store.add_measurements(
            cid, [round(rng.gauss(2.53, 0.05), 3) for _ in range(50)],
            operator="quality")
        cid2 = store.add_characteristic(
            "Bumper_Front", "ضخامت رنگ", "µm", usl=60, lsl=30, target=45)
        store.add_measurements(
            cid2, [round(rng.gauss(41, 6), 1) for _ in range(50)],
            operator="quality")
        return store.inspection_rows()
    finally:
        store.close()


if __name__ == "__main__":
    rows = seed()
    print(f"Demo database ready: {len(rows)} inspection records in demo.db")
