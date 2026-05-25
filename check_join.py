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
    rows = db.execute("SELECT i.id, i.case_id, i.assigned_unit, c.id, c.case_status, c.assigned_unit FROM incidents i LEFT JOIN cases c ON i.case_id = c.id ORDER BY i.id").fetchall()
    print("incident->case linking:")
    for r in rows:
        print("  inc(id=%s, unit=%s, case_id=%s) -> case(id=%s, status=%s, unit=%s)" % (r["id"], r[2], r[1], r[3], r[4], r[5]))
    
    print()
    
    # unit_details exact query
    rows2 = db.execute("""
        SELECT i.assigned_unit as unit,
               COUNT(*) as total,
               SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) as closed,
               ROUND(CAST(SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) AS REAL) / CAST(COUNT(*) AS REAL) * 100, 1) as rate
        FROM incidents i
        LEFT JOIN cases c ON i.case_id = c.id
        WHERE i.assigned_unit IS NOT NULL AND i.assigned_unit != "" AND i.assigned_unit != chr(60) || chr(228) || chr(186) || chr(186) AND i.assigned_unit != "1楼"
        GROUP BY i.assigned_unit
        ORDER BY total DESC
    """).fetchall()
    # Actually let me use the exact string
    
    # Let me just use parameterized WHERE
    rows2 = db.execute("""
        SELECT i.assigned_unit as unit,
               COUNT(*) as total,
               SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) as closed
        FROM incidents i
        LEFT JOIN cases c ON i.case_id = c.id
        WHERE i.assigned_unit IS NOT NULL AND i.assigned_unit != ? AND i.assigned_unit != ? AND i.assigned_unit != ?
        GROUP BY i.assigned_unit
        ORDER BY total DESC
    """, ("", chr(23460), "1" + chr(27004))).fetchall()
    print()
    print("unit_details:")
    for r in rows2:
        print("  %s: total=%s, closed=%s" % (r[0], r[1], r[2]))
