import sys, os
sys.path.insert(0, "F:/CASE1.6")
os.chdir("F:/CASE1.6")

from flask import Flask
from config import DATABASE, SECRET_KEY

app = Flask(__name__)
app.config["DATABASE"] = DATABASE
app.secret_key = SECRET_KEY

print("CWD: %s" % os.getcwd())
print("DB path from config: %s" % DATABASE)
print("Full DB path: %s" % os.path.abspath(DATABASE))
print("DB exists: %s" % os.path.exists(DATABASE))

with app.app_context():
    from db import get_db
    db = get_db()
    
    try:
        r = db.execute("SELECT COUNT(*) as cnt FROM incidents").fetchone()
        print("total: %s" % r["cnt"])
    except Exception as e:
        print("Error: %s" % str(e))
        # Check what tables exist
        cursor = db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        print("Tables in DB: %s" % tables)
