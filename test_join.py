import sqlite3

conn = sqlite3.connect("F:/CASE1.6/cases.db")
conn.row_factory = sqlite3.Row
c = conn.cursor()

rows = c.execute("""
    SELECT i.assigned_unit as unit,
           COUNT(*) as total,
           SUM(CASE WHEN c.case_status = "closed" THEN 1 ELSE 0 END) as closed,
           ROUND(CAST(SUM(CASE WHEN c.case_status = "closed" THEN 1 ELSE 0 END) AS REAL) / CAST(COUNT(*) AS REAL) * 100, 1) as rate
    FROM incidents i
    LEFT JOIN cases c ON i.case_id = c.id
    WHERE i.assigned_unit IS NOT NULL AND i.assigned_unit != "" AND i.assigned_unit != "\u5ba4" AND i.assigned_unit != "1\u697c"
    GROUP BY i.assigned_unit
    ORDER BY total DESC
""").fetchall()

print("单位详情统计:")
for r in rows:
    print("  %s: 总量=%s, 结案=%s, 结案率=%s%%" % (r["unit"], r["total"], r["closed"], r["rate"]))

print()
# Also test without join, directly counting incidents.case_status
rows2 = c.execute("SELECT assigned_unit, COUNT(*) as cnt FROM incidents WHERE case_status = \"closed\" AND assigned_unit IS NOT NULL AND assigned_unit != \"\" GROUP BY assigned_unit ORDER BY cnt DESC").fetchall()
print("直接统计(incidents.case_status=closed):")
for r in rows2:
    print("  %s: %s" % (r["assigned_unit"], r["cnt"]))

conn.close()
