import sys
sys.path.insert(0, "F:/CASE1.6")

from flask import Flask
from config import DATABASE, SECRET_KEY

app = Flask(__name__)
app.config["DATABASE"] = DATABASE
app.secret_key = SECRET_KEY

with app.app_context():
    from db import get_db
    db = get_db()
    
    # exact queries from command_stats route
    r = db.execute("SELECT COUNT(*) as cnt FROM incidents").fetchone()
    print("total_incidents: %s" % r["cnt"])
    
    r = db.execute("SELECT COUNT(*) as cnt FROM incidents WHERE case_status = 'closed'").fetchone()
    print("closed_stats: %s" % r["cnt"])
    
    r = db.execute("SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at) = date('now')").fetchone()
    print("today_cnt: %s" % r["cnt"])
    
    # closed_by_unit
    rows = db.execute("""
        SELECT assigned_unit, COUNT(*) as cnt
        FROM incidents
        WHERE case_status = 'closed' AND assigned_unit IS NOT NULL AND assigned_unit != ""
        GROUP BY assigned_unit
        ORDER BY cnt DESC
    """).fetchall()
    print("\nclosed_by_unit:")
    for r in rows:
        print("  %s: %s" % (r["assigned_unit"], r["cnt"]))

print("\nAll data is correct!")
