# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect("F:/CASE1.6/cases.db")
c = conn.cursor()

c.execute("SELECT id, incident_number, status, case_status, assigned_unit, dispatched_to, case_id, archive_no FROM incidents ORDER BY id")
print("当前接警单状态:")
for r in c.fetchall():
    print(f"  ID={r[0]}: {r[1]} | 状态:{r[2]} | 结案标记:{r[3]} | 单位:{r[4]} | 民警ID:{r[5]} | 案件ID:{r[6]} | 档案号:{r[7]}")

print()
c.execute("SELECT id, case_number, case_status, case_remark, officer_name FROM cases")
print("案件表:")
for r in c.fetchall():
    print(f"  ID={r[0]}: {r[1]} | 状态:{r[2]} | 民警:{r[4]} | 备注:{r[3]}")

print()
c.execute("SELECT id, incident_id, action, detail, created_at FROM incident_logs ORDER BY id")
print("操作日志:")
for r in c.fetchall():
    print(f"  ID={r[0]}: 接警单{r[1]} | {r[2]} | {r[3][:40]} | {r[4]}")

conn.close()
