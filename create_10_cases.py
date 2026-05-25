# -*- coding: utf-8 -*-
import sqlite3
from datetime import datetime, timedelta

conn = sqlite3.connect("F:/CASE1.6/cases.db")
c = conn.cursor()

# 清空旧数据
for t in ["cases","incidents","incident_logs","case_transfer_log","evidence","parties","modification_requests","case_review_requests","file_transfers","timelines","mediation_records","record_book","logs"]:
    c.execute(f"DELETE FROM \"{t}\"")
c.execute("DELETE FROM sqlite_sequence")
conn.commit()

command_user_id = 14
now = datetime.now()

# 10条完整案件数据
data = [
    {
        "inc_num": f"JJ-{now.year}-{10001}",
        "received_at": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=1, minutes=20)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区解放大道与新华路路口",
        "incident_type": "scrape",
        "caller_info": "张明 13971567890",
        "description": "两车在路口变道时发生轻微剐蹭，无人员受伤，双方就责任划分有争议，已靠边等待交警处理",
        "weather": "晴",
        "unit": "一中队",
        "officer_id": 148,
        "officer_name": "吴刚",
        "plate": "鄂A87654",
        "result": "经现场勘查，认定变道车辆负全责，双方无异议，已出具事故认定书"
    },
    {
        "inc_num": f"JJ-{now.year}-{10002}",
        "received_at": (now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=2, minutes=15)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区建设大道与青年路交叉口",
        "incident_type": "rear_end",
        "caller_info": "李华 15812345678",
        "description": "出租车在路口未保持安全距离追尾前方私家车，后保险杠变形，后尾灯破损，无人员受伤",
        "weather": "多云",
        "unit": "二中队",
        "officer_id": 209,
        "officer_name": "冯朝辉",
        "plate": "鄂A12345",
        "result": "追尾全责，已通知保险公司定损，双方达成赔偿协议"
    },
    {
        "inc_num": f"JJ-{now.year}-{10003}",
        "received_at": (now - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=3, minutes=10)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区中山大道与民生路路口",
        "incident_type": "pedestrian",
        "caller_info": "王芳 15987654321",
        "description": "行人横穿马路未走斑马线，被正常行驶电动车撞倒，行人腿部轻微擦伤，已送协和医院检查",
        "weather": "阴",
        "unit": "一中队",
        "officer_id": 149,
        "officer_name": "蔡玉涛",
        "plate": "鄂B78901",
        "result": "行人违规横穿负主要责任，电动车未注意观察负次要责任，伤者已就医无大碍"
    },
    {
        "inc_num": f"JJ-{now.year}-{10004}",
        "received_at": (now - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=4, minutes=25)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区发展大道与常青路路口",
        "incident_type": "multi_vehicle",
        "caller_info": "赵强 13699887766",
        "description": "三车连环追尾事故，中间一辆SUV受损较重，前后保险杠均变形，最后一辆货车负全责，已通知拖车",
        "weather": "小雨",
        "unit": "三中队",
        "officer_id": 254,
        "officer_name": "刘军",
        "plate": "鄂C34567",
        "result": "货车未保持安全距离负全责，三车均已定损，保险公司已介入处理"
    },
    {
        "inc_num": f"JJ-{now.year}-{10005}",
        "received_at": (now - timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区汉口火车站广场东南侧",
        "incident_type": "collision",
        "caller_info": "陈伟 18765432100",
        "description": "出租车在广场出口处与右转私家车发生侧面碰撞，出租车右侧车门凹陷，私家车左前翼子板受损",
        "weather": "晴",
        "unit": "机动队",
        "officer_id": 336,
        "officer_name": "程澄",
        "plate": "鄂D90123",
        "result": "出租车未按规定让行负全责，双方对认定无异议，已现场处理完毕"
    },
    {
        "inc_num": f"JJ-{now.year}-{10006}",
        "received_at": (now - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=6, minutes=12)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区青年路与雪松路路口",
        "incident_type": "ebike",
        "caller_info": "刘洋 15533221100",
        "description": "电动车闯红灯通过路口，与正常绿灯通行的轿车相撞，电动车骑手倒地擦伤手臂，已送医院包扎",
        "weather": "多云",
        "unit": "三中队",
        "officer_id": 273,
        "officer_name": "胡伟立",
        "plate": "鄂E56789",
        "result": "电动车闯红灯负全部责任，轿车无责，骑手轻微伤已自行就医"
    },
    {
        "inc_num": f"JJ-{now.year}-{10007}",
        "received_at": (now - timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=7, minutes=18)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区唐家墩路与发展大道路口",
        "incident_type": "property_damage",
        "caller_info": "周军 13355667788",
        "description": "车辆变道未打转向灯导致与正常行驶车辆发生侧面刮擦，无人员受伤，双方车辆均有受损已靠边停车",
        "weather": "晴",
        "unit": "四中队",
        "officer_id": 386,
        "officer_name": "丰云",
        "plate": "鄂F23456",
        "result": "变道车辆未打转向灯负全责，已通过快处快赔处理完毕"
    },
    {
        "inc_num": f"JJ-{now.year}-{10008}",
        "received_at": (now - timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=8, minutes=40)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区万松园路与雪松路路口",
        "incident_type": "hit_and_run",
        "caller_info": "孙丽 18922334455",
        "description": "停在路边停车位的私家车被撞，左后保险杠受损，肇事车辆已逃离现场，热心市民记下车牌尾号鄂A·789，已调取周边监控",
        "weather": "阴",
        "unit": "二中队",
        "officer_id": 210,
        "officer_name": "王凯",
        "plate": "鄂G34567",
        "result": "通过监控锁定肇事车辆鄂A·XXX789，已联系车主到队处理"
    },
    {
        "inc_num": f"JJ-{now.year}-{10009}",
        "received_at": (now - timedelta(hours=9)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=9, minutes=5)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区香港路与建设大道交叉口",
        "incident_type": "injury",
        "caller_info": "黄波 17766554433",
        "description": "摩托车在路口与转弯轿车相撞，摩托车驾驶员倒地腿部疑似骨折，已呼叫120急救车送医，现场已保护",
        "weather": "中雨",
        "unit": "机动队",
        "officer_id": 337,
        "officer_name": "黄晨",
        "plate": "鄂H78901",
        "result": "轿车转弯未让直行负主要责任，摩托车超速负次要责任，伤者已送医治疗"
    },
    {
        "inc_num": f"JJ-{now.year}-{10010}",
        "received_at": (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%S"),
        "accident_time": (now - timedelta(hours=10, minutes=8)).strftime("%Y-%m-%dT%H:%M:%S"),
        "location": "武汉市江汉区沿江大道与江汉路路口",
        "incident_type": "other",
        "caller_info": "吴敏 13800998877",
        "description": "路面污水井盖缺失导致轿车右前轮陷入受损，底盘刮擦，已通知水务集团处理，需出具事故证明用于保险理赔",
        "weather": "晴",
        "unit": "四中队",
        "officer_id": 387,
        "officer_name": "陈帆",
        "plate": "鄂I01234",
        "result": "已出具事故证明，联系市政部门处理井盖问题，车主凭证明走保险理赔"
    },
]

print("正在创建10条完整案件...")
print()

for i, d in enumerate(data):
    inc_id = i + 1
    case_id = i + 1
    created_at = now.strftime("%Y-%m-%d %H:%M:%S")
    archive_no = f"DA-{now.strftime('%Y%m%d')}-{i+1:03d}"
    
    # 1. 插入接警单
    c.execute("""INSERT INTO incidents (
        id, incident_number, received_at, accident_time, location,
        incident_type, caller_info, description, source, status,
        dispatched_unit, assigned_unit, created_by, created_at, weather
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        inc_id, d["inc_num"], d["received_at"], d["accident_time"], d["location"],
        d["incident_type"], d["caller_info"], d["description"], "command", "pending",
        "290室", "290室", command_user_id, created_at, d["weather"]
    ))
    
    # 派发
    dispatched_at = (now - timedelta(minutes=(10-i)*3)).strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""UPDATE incidents SET 
        assigned_unit=?, dispatched_to=?, dispatched_unit=?, archive_no=?,
        status='dispatched', dispatched_at=?
        WHERE id=?""", (d["unit"], d["officer_id"], d["unit"], archive_no, dispatched_at, inc_id))
    
    c.execute("INSERT INTO incident_logs (incident_id, action, detail, operator_id, created_at) VALUES (?, ?, ?, ?, ?)",
              (inc_id, "派发", f"派发给 {d['unit']} - 民警 {d['officer_name']}", command_user_id, dispatched_at))
    
    # 接单
    accepted_at = (now - timedelta(minutes=(10-i)*3 - 5)).strftime("%Y-%m-%d %H:%M:%S")
    c.execute("UPDATE incidents SET status='accepted', accepted_at=? WHERE id=?", (accepted_at, inc_id))
    c.execute("INSERT INTO incident_logs (incident_id, action, detail, operator_id, created_at) VALUES (?, ?, ?, ?, ?)",
              (inc_id, "接单", f"民警 {d['officer_name']} 已接单", d["officer_id"], accepted_at))
    
    # 2. 创建案件
    case_num = f"{now.year}-{i+1:04d}"
    case_created_at = (now - timedelta(minutes=(10-i)*3 - 8)).strftime("%Y-%m-%d %H:%M:%S")
    
    c.execute("""INSERT INTO cases (
        id, case_number, accident_time, accident_location, case_status, case_type,
        description, created_by, created_at, officer_name, weather,
        vehicle_plates, contact_info, case_remark
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        case_id, case_num, d["accident_time"], d["location"], "closed", d["incident_type"],
        d["description"], d["officer_id"], case_created_at, d["officer_name"], d["weather"],
        d["plate"], d["caller_info"], d["result"]
    ))
    
    # 关联案件并结案
    c.execute("UPDATE incidents SET status='case_created', case_id=?, case_status='closed' WHERE id=?", (case_id, inc_id))
    
    # 结案日志
    closed_at = (now - timedelta(minutes=(10-i)*3 - 10)).strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT INTO incident_logs (incident_id, action, detail, operator_id, created_at) VALUES (?, ?, ?, ?, ?)",
              (inc_id, "结案", f"案件 {case_num} 已结案 - {d['result'][:30]}...", d["officer_id"], closed_at))
    
    print(f"  [{i+1}] {d['inc_num']}")
    print(f"      地点: {d['location']}")
    print(f"      报警人: {d['caller_info']}")
    print(f"      类型: {d['incident_type']} | 天气: {d['weather']}")
    print(f"      办警: {d['unit']}/{d['officer_name']} | 车牌: {d['plate']}")
    print(f"      案号: {case_num} | 处理结果: {d['result'][:40]}...")
    print()

conn.commit()

print("=== 完成 ===")
c.execute("SELECT COUNT(*) FROM incidents")
print(f"总接警单: {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM incidents WHERE status='case_created' AND case_status='closed'")
print(f"已结案: {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM cases WHERE case_status='closed'")
print(f"案件(已结案): {c.fetchone()[0]}")
c.execute("SELECT COUNT(*) FROM incident_logs")
print(f"操作日志: {c.fetchone()[0]}")

conn.close()
