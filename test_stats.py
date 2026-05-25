import sqlite3

conn = sqlite3.connect("F:/CASE1.6/cases.db")
conn.row_factory = sqlite3.Row
c = conn.cursor()

# 完整模拟 command_stats 的核心查询
r = c.execute("SELECT COUNT(*) as cnt FROM incidents").fetchone()
print("total: %s" % r["cnt"])

r = c.execute("SELECT COUNT(*) as cnt FROM incidents WHERE case_status = 'closed'").fetchone()
print("closed_stats: %s" % r["cnt"])

# 检查 incicents 表的实际状态
c.execute("SELECT id, incident_number, status, case_status, source FROM incidents ORDER BY id")
for r in c.fetchall():
    print("  id=%s, status=%s, case_status=%s, source=%s" % (r["id"], r["status"], r["case_status"], r["source"]))

conn.close()
