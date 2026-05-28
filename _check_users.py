import sqlite3
db = sqlite3.connect("F:\\CASE1.6\\case_management.db")
c = db.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in c.fetchall()]
print("Tables:", tables)

if 'users' in tables:
    c = db.execute("SELECT id,username,role,unit FROM users")
    for r in c.fetchall():
        print(r)
else:
    print("users table not found")
