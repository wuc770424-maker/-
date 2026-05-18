"""
migrate_indexes.py - CASE1.6 database index migration.

Run from the project directory:
    python migrate_indexes.py

The script only creates missing indexes and never changes existing data.
"""

import os
import sqlite3


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("CASE_DB_PATH", os.path.join(BASE_DIR, "cases.db"))


INDEXES = [
    ("cases", "idx_cases_case_number", "case_number", "CREATE INDEX IF NOT EXISTS idx_cases_case_number ON cases(case_number)"),
    ("cases", "idx_cases_accident_time", "accident_time", "CREATE INDEX IF NOT EXISTS idx_cases_accident_time ON cases(accident_time)"),
    ("cases", "idx_cases_created_by", "created_by", "CREATE INDEX IF NOT EXISTS idx_cases_created_by ON cases(created_by)"),
    ("cases", "idx_cases_incident_id", "incident_id", "CREATE INDEX IF NOT EXISTS idx_cases_incident_id ON cases(incident_id)"),
    ("cases", "idx_cases_status_time", "case_status,accident_time", "CREATE INDEX IF NOT EXISTS idx_cases_status_time ON cases(case_status, accident_time)"),
    ("cases", "idx_cases_created_by_created", "created_by,created_at", "CREATE INDEX IF NOT EXISTS idx_cases_created_by_created ON cases(created_by, created_at)"),
    ("incidents", "idx_incidents_dispatched_to", "dispatched_to", "CREATE INDEX IF NOT EXISTS idx_incidents_dispatched_to ON incidents(dispatched_to)"),
    ("incidents", "idx_incidents_dispatched_at", "dispatched_at", "CREATE INDEX IF NOT EXISTS idx_incidents_dispatched_at ON incidents(dispatched_at)"),
    ("incidents", "idx_incidents_case_id", "case_id", "CREATE INDEX IF NOT EXISTS idx_incidents_case_id ON incidents(case_id)"),
    ("incidents", "idx_incidents_status_received", "status,received_at", "CREATE INDEX IF NOT EXISTS idx_incidents_status_received ON incidents(status, received_at)"),
    ("parties", "idx_parties_case_id", "case_id", "CREATE INDEX IF NOT EXISTS idx_parties_case_id ON parties(case_id)"),
    ("evidence", "idx_evidence_case_id", "case_id", "CREATE INDEX IF NOT EXISTS idx_evidence_case_id ON evidence(case_id)"),
    ("modification_requests", "idx_modreq_status_created", "status,created_at", "CREATE INDEX IF NOT EXISTS idx_modreq_status_created ON modification_requests(status, created_at)"),
    ("modification_requests", "idx_modreq_case_status", "case_id,status", "CREATE INDEX IF NOT EXISTS idx_modreq_case_status ON modification_requests(case_id, status)"),
    ("case_review_requests", "idx_caserev_status_requested", "status,requested_at", "CREATE INDEX IF NOT EXISTS idx_caserev_status_requested ON case_review_requests(status, requested_at)"),
    ("case_review_requests", "idx_caserev_case_status", "case_id,status", "CREATE INDEX IF NOT EXISTS idx_caserev_case_status ON case_review_requests(case_id, status)"),
    ("incident_logs", "idx_incident_logs_incident_created", "incident_id,created_at", "CREATE INDEX IF NOT EXISTS idx_incident_logs_incident_created ON incident_logs(incident_id, created_at)"),
    ("users", "idx_users_unit", "unit", "CREATE INDEX IF NOT EXISTS idx_users_unit ON users(unit)"),
    ("users", "idx_users_role", "role", "CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)"),
    ("logs", "idx_logs_created_at", "created_at", "CREATE INDEX IF NOT EXISTS idx_logs_created_at ON logs(created_at)"),
]


def table_columns(db, table_name):
    try:
        return {row[1] for row in db.execute(f"PRAGMA table_info({table_name})").fetchall()}
    except sqlite3.OperationalError:
        return set()


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"Database not found: {DB_PATH}")

    db = sqlite3.connect(DB_PATH, timeout=60)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")

    added = 0
    skipped = 0
    for table, name, required_columns, sql in INDEXES:
        columns = table_columns(db, table)
        required = [c.strip() for c in required_columns.split(",")]
        if not columns or any(c not in columns for c in required):
            print(f"SKIP {name}: missing table/columns")
            skipped += 1
            continue
        db.execute(sql)
        print(f"OK   {name}")
        added += 1

    db.commit()
    db.execute("ANALYZE")
    db.commit()
    db.close()
    print(f"Done. Checked {added + skipped} indexes, skipped {skipped}.")


if __name__ == "__main__":
    main()
