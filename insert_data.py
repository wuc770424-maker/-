# -*- coding: utf-8 -*-
import sqlite3
from datetime import datetime, timedelta

conn = sqlite3.connect("F:/CASE1.6/cases.db")
c = conn.cursor()

# 清空所有数据
for t in ["cases","incidents","incident_logs","case_transfer_log","evidence","parties","modification_requests","case_review_requests","file_transfers","timelines","mediation_records","record_book","logs"]:
    c.execute(f"DELETE FROM \"{t}\"")
c.execute("DELETE FROM sqlite_sequence")
conn.commit()

command_user_id = 14
now = datetime.now()

data = [
    {"inc_num": f"JJ-{now.year}-{10001}", "loc": "武汉市江汉区解放大道与新华路路口", "caller": "张明 13971567890", "desc": "两车轻微剐蹭，无人员受伤，双方就责任划分有争议", "type": "scrape", "weather": "晴", "hours": 2},
    {"inc_num": f"JJ-{now.year}-{10002}", "loc": "武汉市江汉区建设大道与青年路交叉口", "caller": "李华 15812345678", "desc": "出租车追尾私家车，后保险杠变形，无人员受伤", "type": "rear_end", "weather": "多云", "hours": 3},
    {"inc_num": f"JJ-{now.year}-{10003}", "loc": "武汉市江汉区中山大道与民生路路口", "caller": "王芳 15987654321", "desc": "行人横穿马路被电动车撞倒，轻微擦伤已送医院", "type": "pedestrian", "weather": "阴", "hours": 4},
    {"inc_num": f"JJ-{now.year}-{10004}", "loc": "武汉市江汉区发展大道与常青路路口", "caller": "赵强 13699887766", "desc": "三车连环追尾，中间车辆受损较重，已通知拖车", "type": "multi_vehicle", "weather": "小雨", "hours": 5},
    {"inc_num": f"JJ-{now.year}-{10005}", "loc": "武汉市江汉区汉口火车站广场东南侧", "caller": "陈伟 18765432100", "desc": "出租车与私家车在广场出口碰撞，车辆右前侧受损", "type": "collision", "weather": "晴", "hours": 6},
    {"inc_num": f"JJ-{now.year}-{10006}", "loc": "武汉市江汉区青年路与雪松路路口", "caller": "刘洋 15533221100", "desc": "电动车闯红灯与正常行驶轿车相撞，骑手轻微擦伤", "type": "ebike", "weather": "多云", "hours": 7},
    {"inc_num": f"JJ-{now.year}-{10007}", "loc": "武汉市江汉区唐家墩路与发展大道路口", "caller": "周军 13355667788", "desc": "变道未打转向灯导致刮擦，无人员受伤，双方已靠边", "type": "property_damage", "weather": "晴", "hours": 8},
    {"inc_num": f"JJ-{now.year}-{10008}", "loc": "武汉市江汉区万松园路与雪松路路口", "caller": "孙丽 18922334455", "desc": "停在路边的车辆被撞，肇事车辆已逃逸，目击者记下车牌尾号789", "type": "hit_and_run", "weather": "阴", "hours": 9},
    {"inc_num": f"JJ-{now.year}-{10009}", "loc": "武汉市江汉区香港路与建设大道交叉口", "caller": "黄波 17766554433", "desc": "摩托车与轿车相撞，摩托车驾驶员腿部受伤，已呼叫120", "type": "injury", "weather": "中雨", "hours": 10},
    {"inc_num": f"JJ-{now.year}-{10010}", "loc": "武汉市江汉区沿江大道与江汉路路口", "caller": "吴敏 13800998877", "desc": "路面井盖缺失导致车辆底盘受损，需联系相关部门处理", "type": "other", "weather": "晴", "hours": 11},
]

print(f"=== 插入 {len(data)} 条待派发案件 ===")
print()

for i, d in enumerate(data):
    rid = i + 1
    received = (now - timedelta(hours=d["hours"])).strftime("%Y-%m-%dT%H:%M:%S")
    accident = (now - timedelta(hours=d["hours"], minutes=15)).strftime("%Y-%m-%dT%H:%M:%S")
    created = now.strftime("%Y-%m-%d %H:%M:%S")
    
    c.execute("""INSERT INTO incidents (
        id, incident_number, received_at, accident_time, location,
        incident_type, caller_info, description, source, status,
        dispatched_unit, assigned_unit, created_by, created_at, weather
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        rid, d["inc_num"], received, accident, d["loc"],
        d["type"], d["caller"], d["desc"], "command", "pending",
        "290室", "290室", command_user_id, created, d["weather"]
    ))
    
    # Verify
    c.execute("SELECT location, caller_info FROM incidents WHERE id=?", (rid,))
    r = c.fetchone()
    print(f"  [{i+1}] {d['inc_num']} | 地点: {r[0]} | 联系人: {r[1]}")

conn.commit()

print()
print("=== 验证 ===")
c.execute("SELECT COUNT(*) FROM incidents")
print(f"总案件数: {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM incidents WHERE status='pending'")
print(f"待派发: {c.fetchone()[0]}")

conn.close()
print("完成！")
