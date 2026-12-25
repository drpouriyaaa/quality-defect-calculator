"""SQLite storage for inspections, NCRs and CAPA actions.

One file database a factory can back up by copying. All writes validate
their inputs; NCR status moves only through the allowed workflow.
"""

from __future__ import annotations

import sqlite3
from datetime import date

NCR_STATUSES = ("open", "under_review", "capa_in_progress",
                "verification", "closed")
# Allowed forward transitions (reopen from verification/closed included).
_TRANSITIONS = {
    "open": {"under_review", "closed"},
    "under_review": {"capa_in_progress", "closed"},
    "capa_in_progress": {"verification"},
    "verification": {"closed", "capa_in_progress"},
    "closed": {"open"},
}
SEVERITIES = ("minor", "major", "critical")
DISPOSITIONS = ("use_as_is", "rework", "repair", "scrap", "return_to_supplier",
                "sort_100")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS inspections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    line TEXT NOT NULL,
    part_name TEXT NOT NULL,
    shift TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    total_inspected INTEGER NOT NULL CHECK (total_inspected > 0),
    defective_parts INTEGER NOT NULL CHECK (defective_parts >= 0),
    defect_type TEXT NOT NULL,
    CHECK (defective_parts <= total_inspected)
);
CREATE TABLE IF NOT EXISTS ncrs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT UNIQUE NOT NULL,
    date TEXT NOT NULL,
    line TEXT NOT NULL,
    part_name TEXT NOT NULL,
    defect_type TEXT NOT NULL,
    quantity_affected INTEGER NOT NULL DEFAULT 0,
    severity TEXT NOT NULL DEFAULT 'major',
    description TEXT DEFAULT '',
    root_cause TEXT DEFAULT '',
    disposition TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    owner TEXT DEFAULT '',
    due_date TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    closed_at TEXT
);
CREATE TABLE IF NOT EXISTS capa_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ncr_id INTEGER NOT NULL REFERENCES ncrs(id),
    action TEXT NOT NULL,
    owner TEXT DEFAULT '',
    due_date TEXT DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    done_date TEXT
);
"""


class Store:
    def __init__(self, path="quality.db"):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---- inspections -------------------------------------------------
    def add_inspection(self, date_, line, part_name, total_inspected,
                       defective_parts, defect_type, shift="", operator=""):
        if total_inspected <= 0:
            raise ValueError("total_inspected must be greater than zero")
        if not 0 <= defective_parts <= total_inspected:
            raise ValueError("defective_parts must be between 0 and inspected")
        if not line.strip() or not part_name.strip() or not defect_type.strip():
            raise ValueError("line, part_name and defect_type are required")
        cur = self.conn.execute(
            "INSERT INTO inspections (date, line, part_name, shift, operator,"
            " total_inspected, defective_parts, defect_type)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (date_, line, part_name, shift, operator,
             total_inspected, defective_parts, defect_type),
        )
        self.conn.commit()
        return cur.lastrowid

    def inspection_rows(self):
        """Rows in the shape main.build_report / dashboard expect."""
        rows = self.conn.execute(
            "SELECT date, line, part_name, total_inspected AS inspected,"
            " defective_parts AS defective, defect_type"
            " FROM inspections ORDER BY date, id"
        ).fetchall()
        return [dict(r) for r in rows]

    def import_csv_rows(self, rows):
        count = 0
        for r in rows:
            self.add_inspection(r["date"], r["line"], r["part_name"],
                                r["inspected"], r["defective"],
                                r["defect_type"])
            count += 1
        return count

    # ---- NCR / CAPA ----------------------------------------------------
    def create_ncr(self, line, part_name, defect_type, quantity_affected=0,
                   severity="major", description="", owner="",
                   due_date="", date_=None):
        if severity not in SEVERITIES:
            raise ValueError(f"severity must be one of {SEVERITIES}")
        if quantity_affected < 0:
            raise ValueError("quantity_affected must not be negative")
        date_ = date_ or date.today().isoformat()
        year = date_[:4]
        seq = self.conn.execute(
            "SELECT COUNT(*) FROM ncrs WHERE number LIKE ?",
            (f"NCR-{year}-%",),
        ).fetchone()[0] + 1
        number = f"NCR-{year}-{seq:04d}"
        cur = self.conn.execute(
            "INSERT INTO ncrs (number, date, line, part_name, defect_type,"
            " quantity_affected, severity, description, owner, due_date)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (number, date_, line, part_name, defect_type,
             quantity_affected, severity, description, owner, due_date),
        )
        self.conn.commit()
        return self.get_ncr(cur.lastrowid)

    def get_ncr(self, ncr_id):
        row = self.conn.execute(
            "SELECT * FROM ncrs WHERE id = ?", (ncr_id,)).fetchone()
        if row is None:
            raise ValueError(f"NCR {ncr_id} not found")
        ncr = dict(row)
        ncr["actions"] = [dict(r) for r in self.conn.execute(
            "SELECT * FROM capa_actions WHERE ncr_id = ? ORDER BY id",
            (ncr_id,)).fetchall()]
        return ncr

    def list_ncrs(self, status=None):
        if status is not None and status not in NCR_STATUSES:
            raise ValueError(f"status must be one of {NCR_STATUSES}")
        query = "SELECT * FROM ncrs"
        params = ()
        if status:
            query += " WHERE status = ?"
            params = (status,)
        rows = self.conn.execute(query + " ORDER BY id DESC", params).fetchall()
        return [dict(r) for r in rows]

    def set_ncr_status(self, ncr_id, new_status, root_cause=None,
                       disposition=None):
        if new_status not in NCR_STATUSES:
            raise ValueError(f"status must be one of {NCR_STATUSES}")
        ncr = self.get_ncr(ncr_id)
        if new_status != ncr["status"] and \
                new_status not in _TRANSITIONS[ncr["status"]]:
            raise ValueError(
                f"cannot move NCR from {ncr['status']} to {new_status}")
        if disposition is not None and disposition not in DISPOSITIONS:
            raise ValueError(f"disposition must be one of {DISPOSITIONS}")
        if new_status == "closed":
            open_actions = [a for a in ncr["actions"] if not a["done"]]
            if open_actions:
                raise ValueError(
                    "cannot close NCR with unfinished CAPA actions")
            if not (root_cause or ncr["root_cause"]):
                raise ValueError("root cause is required before closing")
        self.conn.execute(
            "UPDATE ncrs SET status = ?,"
            " root_cause = COALESCE(?, root_cause),"
            " disposition = COALESCE(?, disposition),"
            " closed_at = CASE WHEN ? = 'closed' THEN CURRENT_TIMESTAMP"
            " ELSE NULL END WHERE id = ?",
            (new_status, root_cause, disposition, new_status, ncr_id),
        )
        self.conn.commit()
        return self.get_ncr(ncr_id)

    def add_capa_action(self, ncr_id, action, owner="", due_date=""):
        self.get_ncr(ncr_id)  # raises if missing
        if not action.strip():
            raise ValueError("action text is required")
        cur = self.conn.execute(
            "INSERT INTO capa_actions (ncr_id, action, owner, due_date)"
            " VALUES (?, ?, ?, ?)",
            (ncr_id, action, owner, due_date),
        )
        self.conn.commit()
        return cur.lastrowid

    def complete_capa_action(self, action_id, done_date=None):
        cur = self.conn.execute(
            "UPDATE capa_actions SET done = 1, done_date = ? WHERE id = ?",
            (done_date or date.today().isoformat(), action_id),
        )
        if cur.rowcount == 0:
            raise ValueError(f"CAPA action {action_id} not found")
        self.conn.commit()

    def overdue_ncrs(self, today=None):
        today = today or date.today().isoformat()
        rows = self.conn.execute(
            "SELECT * FROM ncrs WHERE status != 'closed'"
            " AND due_date != '' AND due_date < ? ORDER BY due_date",
            (today,),
        ).fetchall()
        return [dict(r) for r in rows]

    def ncr_summary(self):
        counts = {s: 0 for s in NCR_STATUSES}
        for row in self.conn.execute(
                "SELECT status, COUNT(*) AS c FROM ncrs GROUP BY status"):
            counts[row["status"]] = row["c"]
        counts["overdue"] = len(self.overdue_ncrs())
        return counts
