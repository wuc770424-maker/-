import sqlite3

conn = sqlite3.connect("F:/CASE1.6/cases.db")
conn.row_factory = sqlite3.Row
c = conn.cursor()

c.execute("SELECT id, incident_number, received_at FROM incidents ORDER BY id")
print("接警单时间:")
for r in c.fetchall():
    print("  ID=%s: %s | received_at=%s" % (r["id"], r["incident_number"], r["received_at"]))

conn.close()
