"""
tracking_bp.py - 案件流转追踪蓝图
为调度员提供案件全链路追踪看板
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from db import get_db
from auth import require_role
import datetime

bp = Blueprint("tracking", __name__, template_folder="templates")


@bp.route("/tracking")
def tracking_dashboard():
    """案件追踪看板 - 调度员查看所有案件当前持有人和流转轨迹"""
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    if not require_role(("dispatcher", "admin")):
        return redirect(url_for("index"))

    return render_template("tracking.html")


@bp.route("/api/tracking/cases")
def api_tracking_cases():
    """API: 获取案件追踪列表（含当前持有人信息）"""
    if not session.get("logged_in"):
        return jsonify({"error": "未登录"}), 401
    if not require_role(("dispatcher", "admin")):
        return jsonify({"error": "无权限"}), 403

    db = get_db()
    
    team = request.args.get("team", "")
    holder_type = request.args.get("holder_type", "")
    search = request.args.get("search", "")

    sql = """
       SELECT
           c.id,
           c.case_number,
           c.accident_time,
           c.accident_location,
           c.case_status,
           c.officer_name,
           c.created_at,
           u.unit AS officer_unit,
           u.username AS officer_username,
           (
               SELECT MAX(created_at) FROM case_transfer_log WHERE case_id = c.id
           ) AS last_transfer_time,
           (
               SELECT operator_name FROM case_transfer_log WHERE case_id = c.id
               ORDER BY created_at DESC LIMIT 1
           ) AS last_operator
       FROM cases c
       LEFT JOIN users u ON c.officer_name = u.username
   WHERE 1=1
   """
    # 只显示当前由办案组持有的案件（办案一组～办案八组）
    sql += """
        AND (
            u.unit LIKE '\u529e\u6848%'
            OR c.officer_name LIKE '\u529e\u6848%'
        )
    """
    params = []

    if team:
        sql += " AND (u.unit = ? OR c.officer_name = ?)"
        params.extend([team, team])

    if search:
        sql += " AND c.case_number LIKE ?"
        params.append(f"%{search}%")

    sql += " ORDER BY c.created_at DESC LIMIT 200"

    rows = db.execute(sql, params).fetchall()
    db.close()

    results = []
    for r in rows:
        holder = r["officer_name"] or "未分配"
        unit = r["officer_unit"] or ""

        # 判断持有人类型
        if not r["officer_name"]:
            holder_type_str = "未分配"
        elif unit and not r["officer_name"].startswith("办案"):
            holder_type_str = "个人"
            holder = f"[{unit}] " + r["officer_name"]
        elif r["officer_name"] and r["officer_name"].startswith("办案"):
            holder_type_str = "团队"
        elif r["officer_name"] == "调度待分配":
            holder_type_str = "待分配"
        else:
            holder_type_str = "个人"

        # 归属团队
        assigned_team = unit if unit and (unit.startswith("办案") or unit.endswith("中队") or unit.startswith("事故") or unit.startswith("机动")) else ""
        if not assigned_team and r["officer_name"] and r["officer_name"].startswith("办案"):
            assigned_team = r["officer_name"]

        results.append({
            "id": r["id"],
            "case_number": r["case_number"],
            "accident_time": r["accident_time"],
            "accident_location": r["accident_location"],
            "case_status": r["case_status"],
            "holder": holder,
            "holder_type": holder_type_str,
            "assigned_team": assigned_team,
            "last_transfer_time": r["last_transfer_time"],
            "last_operator": r["last_operator"] or "-",
            "created_at": r["created_at"],
        })

    return jsonify(results)


@bp.route("/api/tracking/<int:case_id>/trajectory")
def api_case_trajectory(case_id):
    """API: 获取单个案件的完整流转轨迹"""
    if not session.get("logged_in"):
        return jsonify({"error": "未登录"}), 401
    if not require_role(("dispatcher", "admin")):
        return jsonify({"error": "无权限"}), 403

    db = get_db()

    case = db.execute(
        "SELECT id, case_number, officer_name FROM cases WHERE id=?", (case_id,)
    ).fetchone()
    if not case:
        db.close()
        return jsonify({"error": "案件不存在"}), 404

    logs = db.execute(
        """
        SELECT * FROM case_transfer_log
        WHERE case_id = ?
        ORDER BY created_at ASC
        """,
        (case_id,),
    ).fetchall()
    db.close()

    trajectory = []
    for log in logs:
        trajectory.append({
            "id": log["id"],
            "from_holder": log["from_holder"] or "",
            "to_holder": log["to_holder"],
            "transfer_type": log["transfer_type"],
            "operator_name": log["operator_name"] or "",
            "remark": log["remark"] or "",
            "created_at": log["created_at"],
        })

    return jsonify({
        "case_id": case["id"],
        "case_number": case["case_number"],
        "current_holder": case["officer_name"] or "未分配",
        "trajectory": trajectory,
    })


@bp.route("/api/tracking/teams")
def api_tracking_teams():
    """API: 获取所有办案组列表（供筛选用）"""
    if not session.get("logged_in"):
        return jsonify({"error": "未登录"}), 401

    db = get_db()
    rows = db.execute(
        """SELECT DISTINCT unit FROM users WHERE unit IS NOT NULL AND unit != '' ORDER BY CASE unit
            WHEN '一中队' THEN 1 WHEN '二中队' THEN 2 WHEN '三中队' THEN 3 WHEN '四中队' THEN 4
            WHEN '机动队' THEN 5 WHEN '事故队' THEN 6
            WHEN '事故队-办案一组' THEN 7 WHEN '事故队-办案二组' THEN 8 WHEN '事故队-办案三组' THEN 9 WHEN '事故队-办案四组' THEN 10
            WHEN '事故队-办案五组' THEN 11 WHEN '事故队-办案六组' THEN 12 WHEN '事故队-办案七组' THEN 13 WHEN '事故队-办案八组' THEN 14
            ELSE 99 END"""
    ).fetchall()
    db.close()

    teams = [r["unit"] for r in rows]
    return jsonify(teams)

