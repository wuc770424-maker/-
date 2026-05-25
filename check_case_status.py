import sqlite3, os
os.chdir("F:/CASE1.6")

conn = sqlite3.connect("cases.db")
conn.row_factory = sqlite3.Row
c = conn.cursor()

# 查看所有记录
c.execute("SELECT id, incident_number, status, case_status, assigned_unit FROM incidents ORDER BY id")
print("所有接警单:")
for r in c.fetchall():
    print("  id=%s: status=%s, case_status=|%s|, unit=%s" % (r["id"], r["status"], r["case_status"], r["assigned_unit"]))

# 精确查询
r = c.execute("SELECT COUNT(*) as cnt FROM incidents WHERE case_status = 'closed'").fetchone()
print("\nWHERE case_status = 'closed': %s" % r["cnt"])

# 使用LIKE
r = c.execute("SELECT COUNT(*) as cnt FROM incidents WHERE case_status LIKE '%lose%'").fetchone()
print("WHERE case_status LIKE '%%close%%': %s" % r["cnt"])

# 检查长度
c.execute("SELECT DISTINCT case_status, length(case_status) FROM incidents")
print("\nDistinct case_status values:")
for r in c.fetchall():
    print("  value=|%s| len=%s bytes=%s" % (r[0], r[1], [ord(c) for c in r[0]] if r[0] else []))

conn.close()
