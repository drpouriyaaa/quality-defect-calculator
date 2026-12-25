"""SQLite storage for inspections, NCRs and CAPA actions.

One file database a factory can back up by copying. All writes validate
their inputs; NCR status moves only through the allowed workflow.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import date, datetime, timedelta, timezone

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
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS instruments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    location TEXT DEFAULT '',
    interval_months INTEGER NOT NULL DEFAULT 12 CHECK (interval_months > 0),
    last_calibrated TEXT DEFAULT '',
    next_due TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_service'
);
CREATE TABLE IF NOT EXISTS calibrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    date TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT 'pass',
    certificate TEXT DEFAULT '',
    performed_by TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    standard TEXT DEFAULT 'ISO 9001',
    area TEXT DEFAULT '',
    auditor TEXT DEFAULT '',
    planned_date TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'planned'
);
CREATE TABLE IF NOT EXISTS audit_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id INTEGER NOT NULL REFERENCES audits(id),
    clause TEXT DEFAULT '',
    finding TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'minor',
    status TEXT NOT NULL DEFAULT 'open',
    due_date TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS characteristics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    part_name TEXT NOT NULL,
    name TEXT NOT NULL,
    unit TEXT DEFAULT 'mm',
    usl REAL,
    lsl REAL,
    target REAL
);
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    characteristic_id INTEGER NOT NULL REFERENCES characteristics(id),
    date TEXT NOT NULL,
    value REAL NOT NULL,
    operator TEXT DEFAULT ''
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


def _add_months(iso_date, months):
    d = date.fromisoformat(iso_date)
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    # Clamp day to the target month's length.
    if month == 12:
        next_first = date(year + 1, 1, 1)
    else:
        next_first = date(year, month + 1, 1)
    last_day = (next_first - timedelta(days=1)).day
    return date(year, month, min(d.day, last_day)).isoformat()


def _capability(char):
    """Mean, sample std, Cp/Cpk and out-of-spec share for a characteristic."""
    values = char["values"]
    result = {"n": len(values), "mean": None, "std": None,
              "cp": None, "cpk": None, "out_of_spec_pct": None,
              "verdict": "داده کافی نیست"}
    if len(values) < 2:
        return result
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    std = variance ** 0.5
    result.update(mean=mean, std=std)
    out = sum(1 for v in values
              if (char["usl"] is not None and v > char["usl"])
              or (char["lsl"] is not None and v < char["lsl"]))
    result["out_of_spec_pct"] = 100.0 * out / len(values)
    if std > 0:
        cpu = (char["usl"] - mean) / (3 * std) \
            if char["usl"] is not None else None
        cpl = (mean - char["lsl"]) / (3 * std) \
            if char["lsl"] is not None else None
        if cpu is not None and cpl is not None:
            result["cp"] = (char["usl"] - char["lsl"]) / (6 * std)
            result["cpk"] = min(cpu, cpl)
        else:
            result["cpk"] = cpu if cpu is not None else cpl
    cpk = result["cpk"]
    if cpk is not None:
        result["verdict"] = ("عالی" if cpk >= 1.67 else
                             "قابل قبول" if cpk >= 1.33 else
                             "مرزی" if cpk >= 1.0 else "ناکافی")
    return result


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

    # ---- calibration -----------------------------------------------------
    def add_instrument(self, code, name, location="", interval_months=12,
                       last_calibrated=""):
        if interval_months <= 0:
            raise ValueError("interval_months must be positive")
        next_due = _add_months(last_calibrated, interval_months) \
            if last_calibrated else ""
        try:
            cur = self.conn.execute(
                "INSERT INTO instruments (code, name, location,"
                " interval_months, last_calibrated, next_due)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (code.strip(), name.strip(), location, interval_months,
                 last_calibrated, next_due))
        except sqlite3.IntegrityError:
            raise ValueError(f"instrument code {code} already exists") from None
        self.conn.commit()
        return cur.lastrowid

    def list_instruments(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM instruments ORDER BY next_due, code").fetchall()]

    def record_calibration(self, instrument_id, date_, result="pass",
                           certificate="", performed_by=""):
        row = self.conn.execute(
            "SELECT * FROM instruments WHERE id = ?",
            (instrument_id,)).fetchone()
        if row is None:
            raise ValueError(f"instrument {instrument_id} not found")
        if result not in ("pass", "fail", "adjusted"):
            raise ValueError("result must be pass, fail or adjusted")
        self.conn.execute(
            "INSERT INTO calibrations (instrument_id, date, result,"
            " certificate, performed_by) VALUES (?, ?, ?, ?, ?)",
            (instrument_id, date_, result, certificate, performed_by))
        status = "out_of_service" if result == "fail" else "in_service"
        self.conn.execute(
            "UPDATE instruments SET last_calibrated = ?, next_due = ?,"
            " status = ? WHERE id = ?",
            (date_, _add_months(date_, row["interval_months"]), status,
             instrument_id))
        self.conn.commit()

    def calibration_alerts(self, today=None, warn_days=30):
        today = today or date.today().isoformat()
        limit = (date.fromisoformat(today)
                 + timedelta(days=warn_days)).isoformat()
        overdue, due_soon = [], []
        for inst in self.list_instruments():
            if not inst["next_due"] or inst["status"] != "in_service":
                continue
            if inst["next_due"] < today:
                overdue.append(inst)
            elif inst["next_due"] <= limit:
                due_soon.append(inst)
        return {"overdue": overdue, "due_soon": due_soon}

    # ---- audits ----------------------------------------------------------
    def create_audit(self, title, standard="ISO 9001", area="",
                     auditor="", planned_date=""):
        if not title.strip():
            raise ValueError("audit title is required")
        cur = self.conn.execute(
            "INSERT INTO audits (title, standard, area, auditor,"
            " planned_date) VALUES (?, ?, ?, ?, ?)",
            (title.strip(), standard, area, auditor, planned_date))
        self.conn.commit()
        return cur.lastrowid

    def list_audits(self):
        audits = []
        for row in self.conn.execute(
                "SELECT * FROM audits ORDER BY planned_date, id DESC"):
            audit = dict(row)
            audit["findings"] = [dict(r) for r in self.conn.execute(
                "SELECT * FROM audit_findings WHERE audit_id = ? ORDER BY id",
                (audit["id"],)).fetchall()]
            audit["open_findings"] = sum(
                1 for f in audit["findings"] if f["status"] == "open")
            audits.append(audit)
        return audits

    def set_audit_status(self, audit_id, status):
        if status not in ("planned", "in_progress", "completed"):
            raise ValueError("invalid audit status")
        cur = self.conn.execute(
            "UPDATE audits SET status = ? WHERE id = ?", (status, audit_id))
        if cur.rowcount == 0:
            raise ValueError(f"audit {audit_id} not found")
        self.conn.commit()

    def add_audit_finding(self, audit_id, finding, clause="",
                          severity="minor", due_date=""):
        if severity not in SEVERITIES:
            raise ValueError(f"severity must be one of {SEVERITIES}")
        if not finding.strip():
            raise ValueError("finding text is required")
        if self.conn.execute("SELECT 1 FROM audits WHERE id = ?",
                             (audit_id,)).fetchone() is None:
            raise ValueError(f"audit {audit_id} not found")
        cur = self.conn.execute(
            "INSERT INTO audit_findings (audit_id, clause, finding,"
            " severity, due_date) VALUES (?, ?, ?, ?, ?)",
            (audit_id, clause, finding.strip(), severity, due_date))
        self.conn.commit()
        return cur.lastrowid

    def close_audit_finding(self, finding_id):
        cur = self.conn.execute(
            "UPDATE audit_findings SET status = 'closed' WHERE id = ?",
            (finding_id,))
        if cur.rowcount == 0:
            raise ValueError(f"finding {finding_id} not found")
        self.conn.commit()

    # ---- measurement & process capability ------------------------------
    def add_characteristic(self, part_name, name, unit="mm", usl=None,
                           lsl=None, target=None):
        if not part_name.strip() or not name.strip():
            raise ValueError("part_name and characteristic name are required")
        if usl is None and lsl is None:
            raise ValueError("at least one specification limit is required")
        if usl is not None and lsl is not None and usl <= lsl:
            raise ValueError("USL must be greater than LSL")
        cur = self.conn.execute(
            "INSERT INTO characteristics (part_name, name, unit, usl, lsl,"
            " target) VALUES (?, ?, ?, ?, ?, ?)",
            (part_name.strip(), name.strip(), unit, usl, lsl, target))
        self.conn.commit()
        return cur.lastrowid

    def list_characteristics(self):
        chars = []
        for row in self.conn.execute(
                "SELECT * FROM characteristics ORDER BY id"):
            char = dict(row)
            char["values"] = [r[0] for r in self.conn.execute(
                "SELECT value FROM measurements"
                " WHERE characteristic_id = ? ORDER BY id",
                (char["id"],)).fetchall()]
            char["capability"] = _capability(char)
            chars.append(char)
        return chars

    def add_measurements(self, characteristic_id, values, date_=None,
                         operator=""):
        if self.conn.execute(
                "SELECT 1 FROM characteristics WHERE id = ?",
                (characteristic_id,)).fetchone() is None:
            raise ValueError(f"characteristic {characteristic_id} not found")
        if not values:
            raise ValueError("at least one measurement value is required")
        date_ = date_ or date.today().isoformat()
        self.conn.executemany(
            "INSERT INTO measurements (characteristic_id, date, value,"
            " operator) VALUES (?, ?, ?, ?)",
            [(characteristic_id, date_, float(v), operator) for v in values])
        self.conn.commit()
        return len(values)

    # ---- users & sessions ----------------------------------------------
    ROLES = ("admin", "quality", "inspector", "viewer")
    # Minimum role rank for each capability.
    _RANK = {"viewer": 0, "inspector": 1, "quality": 2, "admin": 3}
    PERMISSIONS = {
        "view": "viewer",        # dashboard & reports
        "entry": "inspector",    # record inspections
        "ncr": "quality",        # create/manage NCR & CAPA
        "admin": "admin",        # manage users
    }

    @classmethod
    def can(cls, role, permission):
        needed = cls.PERMISSIONS.get(permission)
        if needed is None or role not in cls._RANK:
            return False
        return cls._RANK[role] >= cls._RANK[needed]

    @staticmethod
    def _hash_password(password, salt=None):
        salt = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000)
        return f"pbkdf2${salt}${digest.hex()}"

    def create_user(self, username, password, role="viewer"):
        if role not in self.ROLES:
            raise ValueError(f"role must be one of {self.ROLES}")
        if not username.strip():
            raise ValueError("username is required")
        if len(password) < 8:
            raise ValueError("password must be at least 8 characters")
        try:
            cur = self.conn.execute(
                "INSERT INTO users (username, password_hash, role)"
                " VALUES (?, ?, ?)",
                (username.strip(), self._hash_password(password), role))
        except sqlite3.IntegrityError:
            raise ValueError(f"username {username} already exists") from None
        self.conn.commit()
        return cur.lastrowid

    def user_count(self):
        return self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def list_users(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT id, username, role, active, created_at FROM users"
            " ORDER BY id").fetchall()]

    def set_user_active(self, user_id, active):
        self.conn.execute("UPDATE users SET active = ? WHERE id = ?",
                          (1 if active else 0, user_id))
        if not active:
            self.conn.execute("DELETE FROM sessions WHERE user_id = ?",
                              (user_id,))
        self.conn.commit()

    def set_user_role(self, user_id, role):
        if role not in self.ROLES:
            raise ValueError(f"role must be one of {self.ROLES}")
        self.conn.execute("UPDATE users SET role = ? WHERE id = ?",
                          (role, user_id))
        self.conn.commit()

    def set_user_password(self, user_id, password):
        if len(password) < 8:
            raise ValueError("password must be at least 8 characters")
        self.conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (self._hash_password(password), user_id))
        # Force re-login everywhere with the new password.
        self.conn.execute("DELETE FROM sessions WHERE user_id = ?",
                          (user_id,))
        self.conn.commit()

    def active_admin_count(self):
        return self.conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1"
        ).fetchone()[0]

    def authenticate(self, username, password):
        """Return the user dict on success, None on bad credentials."""
        row = self.conn.execute(
            "SELECT * FROM users WHERE username = ? AND active = 1",
            (username.strip(),)).fetchone()
        if row is None:
            return None
        _, salt, _ = row["password_hash"].split("$", 2)
        candidate = self._hash_password(password, salt)
        if not hmac.compare_digest(candidate, row["password_hash"]):
            return None
        return {"id": row["id"], "username": row["username"],
                "role": row["role"]}

    def create_session(self, user_id, days=7):
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        expires = (datetime.now(timezone.utc)
                   + timedelta(days=days)).isoformat()
        self.conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at)"
            " VALUES (?, ?, ?)", (token_hash, user_id, expires))
        self.conn.commit()
        return token

    def user_for_session(self, token):
        if not token:
            return None
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        row = self.conn.execute(
            "SELECT u.id, u.username, u.role, s.expires_at FROM sessions s"
            " JOIN users u ON u.id = s.user_id"
            " WHERE s.token_hash = ? AND u.active = 1",
            (token_hash,)).fetchone()
        if row is None:
            return None
        if datetime.fromisoformat(row["expires_at"]) < \
                datetime.now(timezone.utc):
            self.conn.execute("DELETE FROM sessions WHERE token_hash = ?",
                              (token_hash,))
            self.conn.commit()
            return None
        return {"id": row["id"], "username": row["username"],
                "role": row["role"]}

    def delete_session(self, token):
        if token:
            self.conn.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (hashlib.sha256(token.encode()).hexdigest(),))
            self.conn.commit()

    def ncr_summary(self):
        counts = {s: 0 for s in NCR_STATUSES}
        for row in self.conn.execute(
                "SELECT status, COUNT(*) AS c FROM ncrs GROUP BY status"):
            counts[row["status"]] = row["c"]
        counts["overdue"] = len(self.overdue_ncrs())
        return counts
