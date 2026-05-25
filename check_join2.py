import sqlite3, os
os.chdir("F:/CASE1.6")

from flask import Flask
from config import DATABASE, SECRET_KEY

app = Flask(__name__)
app.config["DATABASE"] = DATABASE
app.secret_key = SECRET_KEY

with app.app_context():
    from db import get_db
    db = get_db()
    
    # Check case_id linking
    rows = db.execute("SELECT i.id, i.case_id, i.assigned_unit, c.id as cid, c.case_status FROM incidents i LEFT JOIN cases c ON i.case_id = c.id ORDER BY i.id").fetchall()
    print("incident->case linking:")
    for r in rows:
        print("  inc(id=%s, case_id=%s, unit=%s) -> case(id=%s, status=%s)" % (r["id"], r["case_id"], r["assigned_unit"], r["cid"], r["case_status"]))
    
    print()
    
    # unit_details exact query (without Chinese chars in WHERE)
    rows2 = db.execute("""
        SELECT i.assigned_unit as unit,
               COUNT(*) as total,
               SUM(CASE WHEN c.case_status = "closed" THEN 1 ELSE 0 END) as closed
        FROM incidents i
        LEFT JOIN cases c ON i.case_id = c.id
        WHERE i.assigned_unit IS NOT NULL AND i.assigned_unit != ""
        GROUP BY i.assigned_unit
        ORDER BY total DESC
    """).fetchall()
    print("unit_details (all assigned_units, excluding empty and null):")
    for r in rows2:
        print("  %s: total=%s, closed=%s" % (r["unit"], r["total"], r["closed"]))
