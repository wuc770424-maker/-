import sqlite3, os
os.chdir("F:/CASE1.6")

conn = sqlite3.connect("cases.db")
c = conn.cursor()

# 先看哪些case没有设置incident_id
c.execute("SELECT c.id, c.case_number, c.incident_id, i.id as inc_id FROM cases c LEFT JOIN incidents i ON i.case_id = c.id")
rows = c.fetchall()
print("当前cases表的incident_id:")
for r in rows:
    print("  case(id=%s, num=%s, incident_id=%s) -> incident(id=%s)" % (r[0], r[1], r[2], r[3]))

# 修复：将incident_id设置为对应的incident id
c.execute("UPDATE cases SET incident_id = (SELECT id FROM incidents WHERE incidents.case_id = cases.id) WHERE incident_id IS NULL")
conn.commit()

count = c.rowcount
print("\n已修复 %s 条记录的incident_id" % count)

# 验证
c.execute("SELECT c.id, c.case_number, c.incident_id FROM cases c WHERE c.incident_id IS NOT NULL")
print("\n验证:")
for r in c.fetchall():
    print("  case(id=%s, num=%s) -> incident_id=%s" % r)

conn.close()
