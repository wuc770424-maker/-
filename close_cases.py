# -*- coding: utf-8 -*-
import sqlite3
import random
from datetime import datetime, timedelta

conn = sqlite3.connect("F:/CASE1.6/cases.db")
c = conn.cursor()

command_user_id = 14  # 指挥中心
now = datetime.now()

# 获取所有待派发案件
c.execute("SELECT id, incident_number, location, incident_type, caller_info, description, weather, received_at, accident_time FROM incidents WHERE status='pending' ORDER BY id")
pending = c.fetchall()

print(f"待派发案件数: {len(pending)}")

# 分配民警（按单位分组）
officers_by_unit = {}
c.execute("SELECT id, username, unit FROM users WHERE role='officer' AND unit IS NOT NULL AND unit != ''")
for o in c.fetchall():
    officers_by_unit.setdefault(o[2], []).append(o)

units_list = [u for u in officers_by_unit.keys() if u != "事故队-追逃" and u != "事故队-自报"]

# 处理结果
results = [
    "双方协商一致，自行处理",
    "民警现场调解成功，责任明确",
    "已出具事故认定书，双方签字确认",
    "经调解，双方达成赔偿协议",
    "现场勘查完毕，已出具责任认定",
    "已通知保险公司到场定损",
    "伤者已送医，事故责任待进一步调查",
    "肇事车辆已扣留，案件正在处理中",
    "已调取监控视频，确认责任方",
    "双方对责任认定无异议，已结案",
]

dispatched_at = now - timedelta(hours=1)

for i, inc in enumerate(pending):
    inc_id, inc_num, loc, inc_type, caller, desc, weather, recv_at, acc_at = inc
    
    # 随机选一个单位和民警
    unit = random.choice(units_list)
    officer = random.choice(officers_by_unit[unit])
    officer_id = officer[0]
    officer_name = officer[1]
    
    # 生成档案号
    archive_no = f"DA-{now.strftime('%Y%m%d')}-{i+1:03d}"
    
    # 1. 派发（dispatched）
    dt = (dispatched_at - timedelta(minutes=i*5)).strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""UPDATE incidents SET 
        assigned_unit=?, dispatched_to=?, dispatched_unit=?, archive_no=?,
        status='dispatched', dispatched_at=?
        WHERE id=?""", (unit, officer_id, unit, archive_no, dt, inc_id))
    
    # 派发日志
    c.execute("INSERT INTO incident_logs (incident_id, action, detail, operator_id, created_at) VALUES (?, ?, ?, ?, ?)",
              (inc_id, '派发', f"派发给 {unit} - 民警 {officer_name}", command_user_id, dt))
    
    # 2. 接单（accepted）
    acc_at = (dispatched_at - timedelta(minutes=i*5) + timedelta(minutes=random.randint(5, 30))).strftime("%Y-%m-%d %H:%M:%S")
    c.execute("UPDATE incidents SET status='accepted', accepted_at=? WHERE id=?", (acc_at, inc_id))
    c.execute("INSERT INTO incident_logs (incident_id, action, detail, operator_id, created_at) VALUES (?, ?, ?, ?, ?)",
              (inc_id, '接单', f"民警 {officer_name} 已接单", officer_id, acc_at))
    
    # 3. 创建案件（case_created）
    case_num = f"{now.year}-{i+1:04d}"
    case_created = (dispatched_at - timedelta(minutes=i*5) + timedelta(minutes=random.randint(30, 60))).strftime("%Y-%m-%d %H:%M:%S")
    
    c.execute("""INSERT INTO cases (
        case_number, accident_time, accident_location, case_status, case_type,
        description, created_by, created_at, officer_name, weather,
        vehicle_plates, contact_info, case_remark
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        case_num, acc_at, loc, 'closed', inc_type,
        desc, officer_id, case_created, officer_name, weather,
        f"鄂A{random.choice('ABCDEFGH')}{random.randint(10000,99999)}",
        caller,
        random.choice(results)
    ))
    
    case_id = c.lastrowid
    
    # 关联case
    c.execute("UPDATE incidents SET status='case_created', case_id=? WHERE id=?", (case_id, inc_id))
    
    # 4. 结案（closed）- 在cases表里直接设置case_status=closed
    closed_at = (dispatched_at - timedelta(minutes=i*5) + timedelta(hours=1, minutes=random.randint(0, 30))).strftime("%Y-%m-%d %H:%M:%S")
    c.execute("UPDATE cases SET case_status='closed' WHERE id=?", (case_id,))
    
    # 在接警单上也标记结案
    c.execute("UPDATE incidents SET case_status='closed' WHERE id=?", (inc_id,))
    
    # 结案日志
    c.execute("INSERT INTO incident_logs (incident_id, action, detail, operator_id, created_at) VALUES (?, ?, ?, ?, ?)",
              (inc_id, '结案', f"案件 {case_num} 已结案 - {random.choice(results)}", officer_id, closed_at))
    
    print(f"  [{i+1}] {inc_num} -> {unit}/{officer_name} -> 已结案 (案号: {case_num})")

conn.commit()

print()
print("=== 验证 ===")
c.execute("SELECT COUNT(*) FROM incidents")
print(f"总接警单: {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM incidents WHERE status='case_created'")
print(f"已建案: {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM incidents WHERE case_status='closed'")
print(f"已结案(接警单标记): {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM cases WHERE case_status='closed'")
print(f"已结案(案件表): {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM incident_logs")
print(f"操作日志: {c.fetchone()[0]}")

print()
print("各案件详情:")
c.execute("""SELECT i.incident_number, i.assigned_unit, u.username, c.case_number, c.case_status, c.case_remark
FROM incidents i
LEFT JOIN users u ON i.dispatched_to=u.id
LEFT JOIN cases c ON i.case_id=c.id
ORDER BY i.id""")
for r in c.fetchall():
    print(f"  {r[0]} | 单位:{r[1]} | 民警:{r[2]} | 案号:{r[3]} | 状态:{r[4]} | 备注:{r[5] or '-'}")

conn.close()
