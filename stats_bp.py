# stats - 统计分析蓝图
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import sqlite3
import os

bp = Blueprint('stats', __name__, template_folder='templates')

@bp.route('/analysis')
@bp.route('/stats')
def stats():
    """统计分析页面"""
    if not session.get('logged_in'):
        return redirect(url_for('index'))
    if not require_role(('officer', 'reviewer', 'admin', 'statistician')):
        return redirect(url_for('index'))

    db = get_db()

    # 自定义时间段筛选
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")

    # 案件日期过滤
    date_where = ""
    date_params = []
    if start_date and end_date:
        date_where = " AND date(created_at) >= ? AND date(created_at) <= ?"
        date_params = [start_date, end_date]
    elif start_date:
        date_where = " AND date(created_at) >= ?"
        date_params = [start_date]
    elif end_date:
        date_where = " AND date(created_at) <= ?"
        date_params = [end_date]

    # 接警单日期过滤
    incident_date_where = ""
    incident_date_params = []
    if start_date and end_date:
        incident_date_where = " AND date(received_at) >= ? AND date(received_at) <= ?"
        incident_date_params = [start_date, end_date]
    elif start_date:
        incident_date_where = " AND date(received_at) >= ?"
        incident_date_params = [start_date]
    elif end_date:
        incident_date_where = " AND date(received_at) <= ?"
        incident_date_params = [end_date]

    total = db.execute('SELECT COUNT(*) as cnt FROM cases WHERE 1=1' + date_where, date_params).fetchone()['cnt']

    type_stats = db.execute('''
        SELECT case_type, COUNT(*) as cnt
        FROM cases
        WHERE 1=1
    ''' + date_where + '''
        GROUP BY case_type
        ORDER BY cnt DESC
    ''', date_params).fetchall()

    status_stats = db.execute('''
        SELECT case_status, COUNT(*) as cnt
        FROM cases
        WHERE 1=1
    ''' + date_where + '''
        GROUP BY case_status
    ''', date_params).fetchall()

    # 接警单状态统计
    incident_status_stats = db.execute('''
        SELECT status, COUNT(*) as cnt
        FROM incidents
        GROUP BY status
        ORDER BY cnt DESC
    ''').fetchall()

    closed = db.execute("SELECT COUNT(*) as cnt FROM cases WHERE case_status='closed'" + date_where, date_params).fetchone()['cnt']
    resolution_rate = round(closed / total * 100, 1) if total > 0 else 0

    now = datetime.date.today()
    month_start = now.replace(day=1).isoformat()
    if start_date:
        month_new = db.execute(
            "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at) >= ?" + date_where,
            [start_date] + date_params
        ).fetchone()['cnt']
    else:
        month_new = db.execute(
            "SELECT COUNT(*) as cnt FROM cases WHERE created_at >= ?", (month_start,)
        ).fetchone()['cnt']

        # 时间维度分析
    dim = request.args.get('dim', 'month')  # year, month, day

    # 如果有自定义时间段，按趋势展示
    if start_date and end_date:
        from datetime import timedelta
        trend = []
        s = datetime.date.fromisoformat(start_date)
        e = datetime.date.fromisoformat(end_date)
        days = (e - s).days
        if days <= 62:
            # 62天内按日展示
            for i in range(days + 1):
                d = s + timedelta(days=i)
                day_str = d.isoformat()
                cnt = db.execute(
                    "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)=?", (day_str,)
                ).fetchone()['cnt']
                trend.append({'label': day_str[5:], 'cnt': cnt})
        else:
            # 超过62天按月展示
            cur = s.replace(day=1)
            while cur <= e:
                month_str = cur.strftime('%Y-%m')
                if cur.month == 12:
                    nxt = cur.replace(year=cur.year+1, month=1)
                else:
                    nxt = cur.replace(month=cur.month+1)
                cnt = db.execute(
                    "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at) >= ? AND date(created_at) < ?",
                    (cur.isoformat(), nxt.isoformat())
                ).fetchone()['cnt']
                trend.append({'label': month_str, 'cnt': cnt})
                cur = nxt
    elif dim == 'year':
        # 按年统计：最近5年
        trend = []
        for i in range(4, -1, -1):
            y = now.year - i
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE strftime('%Y', created_at)=?", (str(y),)
            ).fetchone()['cnt']
            trend.append({'label': str(y) + '年', 'cnt': cnt})
    elif dim == 'day':
        # 按日统计：最近30天
        trend = []
        for i in range(29, -1, -1):
            d = now - datetime.timedelta(days=i)
            day_str = d.isoformat()
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)=?", (day_str,)
            ).fetchone()['cnt']
            trend.append({'label': day_str[5:], 'cnt': cnt})
    else:
        # 按月统计：最近6个月（默认）
        trend = []
        for i in range(5, -1, -1):
            y = now.year
            m = now.month - i
            while m <= 0:
                m += 12
                y -= 1
            month_str = f"{y}-{m:02d}"
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE strftime('%Y-%m', created_at)=?", (month_str,)
            ).fetchone()['cnt']
            trend.append({'label': month_str, 'cnt': cnt})
# 办案人员统计 - 按固定分组列出所有队的办案数量
    UNIT_GROUPS = [
        '一中队', '二中队', '三中队', '四中队', '机动队',
        '事故队-三组', '事故队-四组', '事故队-五组', '事故队-六组',
        '事故队-七组', '事故队-八组', '事故队-九组',
        '视频快处',
    ]
    officer_stats_rows = db.execute('''
        SELECT u.unit, COUNT(DISTINCT c.id) as cnt
        FROM cases c
        JOIN users u ON c.officer_name = u.username
        WHERE c.officer_name IS NOT NULL AND c.officer_name != ''
          AND u.unit IS NOT NULL AND u.unit != ''
        GROUP BY u.unit
    ''').fetchall()
    cnt_map = {r['unit']: r['cnt'] for r in officer_stats_rows}
    officer_stats = [{'officer': g, 'cnt': cnt_map.get(g, 0)} for g in UNIT_GROUPS]
    # Also add counts for groups not in UNIT_GROUPS but have cases
    for r in officer_stats_rows:
        if r['unit'] not in UNIT_GROUPS:
            officer_stats.append({'officer': r['unit'], 'cnt': r['cnt']})

    # 视频快处：直接统计视频接警单数量（按 assigned_unit 分组）
    video_officer_rows = db.execute('''
        SELECT assigned_unit, COUNT(*) as cnt
        FROM incidents
        WHERE source = 'video'
          AND assigned_unit IS NOT NULL AND assigned_unit != ''
        GROUP BY assigned_unit
    ''').fetchall()
    video_cnt_map = {r['assigned_unit']: r['cnt'] for r in video_officer_rows}
    video_officer_stats = [{'officer': g, 'cnt': video_cnt_map.get(g, 0)} for g in UNIT_GROUPS]

    # ====== 专项分析：按交通方式统计 ======
    vt_analysis = request.args.get('vt_analysis', '').strip()
    vt_analysis_total = 0
    vt_analysis_closed = 0
    vt_analysis_assigned = 0
    vt_analysis_rate = 0
    vt_analysis_proportion = 0
    vt_analysis_trend = []
    vt_analysis_type_stats = []
    vt_analysis_hour_stats = []
    vt_analysis_loc_stats = []
    if vt_analysis:
        vt_analysis_total = db.execute(
            "SELECT COUNT(*) as cnt FROM parties p WHERE p.vehicle_type=?", (vt_analysis,)).fetchone()['cnt']
        cr = db.execute("SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? AND c.case_status='closed'", (vt_analysis,)).fetchone()
        vt_analysis_closed = cr['cnt'] if cr else 0
        ar = db.execute("SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? AND c.case_status='assigned'", (vt_analysis,)).fetchone()
        vt_analysis_assigned = ar['cnt'] if ar else 0
        vt_done = vt_analysis_closed + vt_analysis_assigned
        vt_analysis_rate = round(vt_done / vt_analysis_total * 100, 1) if vt_analysis_total > 0 else 0
        vt_analysis_proportion = round(vt_analysis_total / total * 100, 1) if total > 0 else 0
        if dim == 'year':
            for i in range(4, -1, -1):
                y = now.year - i
                c = db.execute("SELECT COUNT(DISTINCT c.id) FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? AND strftime('%Y',c.created_at)=?", (vt_analysis, str(y))).fetchone()[0] or 0
                vt_analysis_trend.append({'label': str(y)+'年', 'cnt': c})
        elif dim == 'day':
            for i in range(29, -1, -1):
                d = now - datetime.timedelta(days=i)
                c = db.execute("SELECT COUNT(DISTINCT c.id) FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? AND date(c.created_at)=?", (vt_analysis, d.isoformat())).fetchone()[0] or 0
                vt_analysis_trend.append({'label': d.isoformat()[5:], 'cnt': c})
        else:
            for i in range(5, -1, -1):
                y = now.year; m = now.month - i
                while m <= 0: m += 12; y -= 1
                ms = f"{y}-{m:02d}"
                c = db.execute("SELECT COUNT(DISTINCT c.id) FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? AND strftime('%Y-%m',c.created_at)=?", (vt_analysis, ms)).fetchone()[0] or 0
                vt_analysis_trend.append({'label': ms, 'cnt': c})
        vt_analysis_type_stats = db.execute(
            "SELECT c.case_type, COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? AND c.case_type IS NOT NULL AND c.case_type!='' GROUP BY c.case_type ORDER BY cnt DESC", (vt_analysis,)).fetchall()
        vt_analysis_hour_stats = db.execute(
            "SELECT CAST(strftime('%H', c.accident_time) AS INTEGER) as hour, COUNT(DISTINCT c.id) as cnt "
            "FROM cases c JOIN parties p ON p.case_id=c.id "
            "WHERE p.vehicle_type=? AND c.accident_time IS NOT NULL AND c.accident_time != '' "
            "GROUP BY hour ORDER BY hour", (vt_analysis,)).fetchall()
        vt_analysis_loc_stats = db.execute(
            "SELECT c.accident_location, COUNT(DISTINCT c.id) as cnt "
            "FROM cases c JOIN parties p ON p.case_id=c.id "
            "WHERE p.vehicle_type=? AND c.accident_location IS NOT NULL AND c.accident_location != '' "
            "GROUP BY c.accident_location ORDER BY cnt DESC LIMIT 10", (vt_analysis,)).fetchall()
    # 案发地点前十
    location_stats = db.execute('''
        SELECT accident_location, COUNT(*) as cnt
        FROM cases
        WHERE accident_location IS NOT NULL AND accident_location != ''
        GROUP BY accident_location
        ORDER BY cnt DESC
        LIMIT 10
    ''').fetchall()

    # ====== 环比 / 同比 ======
    from datetime import timedelta

    # 确定对比期间
    if start_date and end_date:
        p_start = datetime.date.fromisoformat(start_date)
        p_end = datetime.date.fromisoformat(end_date)
        p_days = (p_end - p_start).days + 1
        prev_p_end = p_start - timedelta(days=1)
        prev_p_start = prev_p_end - timedelta(days=p_days - 1)
        yoy_p_start = p_start.replace(year=p_start.year - 1)
        yoy_p_end = p_end.replace(year=p_end.year - 1)
    else:
        now_dt = datetime.date.today()
        if dim == "year":
            p_start = now_dt.replace(month=1, day=1)
            p_end = now_dt.replace(month=12, day=31)
            prev_p_start = p_start.replace(year=p_start.year - 1)
            prev_p_end = p_end.replace(year=p_end.year - 1)
            yoy_p_start = prev_p_start
            yoy_p_end = prev_p_end
        elif dim == "day":
            p_start = now_dt - timedelta(days=29)
            p_end = now_dt
            prev_p_start = p_start - timedelta(days=30)
            prev_p_end = p_start - timedelta(days=1)
            yoy_p_start = p_start.replace(year=p_start.year - 1)
            yoy_p_end = p_end.replace(year=p_end.year - 1)
        else:
            p_start = now_dt.replace(day=1)
            if p_start.month == 12:
                p_end = p_start.replace(month=12, day=31)
            else:
                p_end = p_start.replace(month=p_start.month + 1) - timedelta(days=1)
            prev_p_end = p_start - timedelta(days=1)
            if prev_p_end.month == 1 and prev_p_end.year == p_start.year:
                prev_p_start = prev_p_end.replace(month=1, day=1)
            else:
                prev_p_start = prev_p_end.replace(day=1)
            yoy_p_start = p_start.replace(year=p_start.year - 1)
            yoy_p_end = p_end.replace(year=p_end.year - 1)

    # 当前期总数 vs 上期 vs 同期
    total_prev = db.execute("SELECT COUNT(*) as cnt FROM cases WHERE date(created_at) >= ? AND date(created_at) <= ?", (prev_p_start.isoformat(), prev_p_end.isoformat())).fetchone()["cnt"]
    total_yoy = db.execute("SELECT COUNT(*) as cnt FROM cases WHERE date(created_at) >= ? AND date(created_at) <= ?", (yoy_p_start.isoformat(), yoy_p_end.isoformat())).fetchone()["cnt"]
    hb_ratio = round((total - total_prev) / total_prev * 100, 1) if total_prev > 0 else 0
    tb_ratio = round((total - total_yoy) / total_yoy * 100, 1) if total_yoy > 0 else 0

    closed_prev = db.execute("SELECT COUNT(*) as cnt FROM cases WHERE case_status='closed' AND date(created_at) >= ? AND date(created_at) <= ?", (prev_p_start.isoformat(), prev_p_end.isoformat())).fetchone()["cnt"]
    closed_yoy = db.execute("SELECT COUNT(*) as cnt FROM cases WHERE case_status='closed' AND date(created_at) >= ? AND date(created_at) <= ?", (yoy_p_start.isoformat(), yoy_p_end.isoformat())).fetchone()["cnt"]

    hb_label = f"上期({prev_p_start.isoformat()}~{prev_p_end.isoformat()})"
    tb_label = f"同期({yoy_p_start.isoformat()}~{yoy_p_end.isoformat()})"
    # ====== 交通方式统计 ======
    vehicle_type_stats = db.execute("""SELECT p.vehicle_type, COUNT(*) as cnt
        FROM parties p
        WHERE p.vehicle_type IS NOT NULL AND p.vehicle_type != ''
        GROUP BY p.vehicle_type
        ORDER BY cnt DESC""").fetchall()

    selected_vt = request.args.get('q_vehicle_type', '').strip()
    vt_filtered_total = 0
    vt_filtered_types = []
    vt_filtered_statuses = []
    if selected_vt:
        row = db.execute("SELECT COUNT(*) as cnt FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=?", (selected_vt,)).fetchone()
        vt_filtered_total = row['cnt'] if row else 0
        vt_filtered_types = db.execute("SELECT c.case_type, COUNT(*) as cnt FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? GROUP BY c.case_type ORDER BY cnt DESC", (selected_vt,)).fetchall()
        vt_filtered_statuses = db.execute("SELECT c.case_status, COUNT(*) as cnt FROM cases c JOIN parties p ON p.case_id=c.id WHERE p.vehicle_type=? GROUP BY c.case_status", (selected_vt,)).fetchall()
    stats = {
        'total': total,
        'closed': closed,
        'resolution_rate': resolution_rate,
        'month_new': month_new,
        'type_stats': [{'type': r['case_type'], 'cnt': r['cnt']} for r in type_stats],
        'status_stats': [{'status': r['case_status'], 'cnt': r['cnt']} for r in status_stats],
        'incident_status_stats': [{'status': r['status'], 'cnt': r['cnt']} for r in incident_status_stats],
        'trend': trend,
        'officer_stats': officer_stats,
        'video_officer_stats': video_officer_stats,
        'location_stats': [{'location': r['accident_location'], 'cnt': r['cnt']} for r in location_stats],
        'vt_analysis': vt_analysis,
        'vt_analysis_total': vt_analysis_total,
        'vt_analysis_closed': vt_analysis_closed,
        'vt_analysis_assigned': vt_analysis_assigned,
        'vt_analysis_rate': vt_analysis_rate,
        'vt_analysis_proportion': vt_analysis_proportion,
        'vt_analysis_trend': vt_analysis_trend,
        'vt_analysis_type_stats': [{'type': r['case_type'], 'cnt': r['cnt']} for r in vt_analysis_type_stats],
        'vt_analysis_hour_stats': [{'hour': r['hour'], 'cnt': r['cnt']} for r in vt_analysis_hour_stats],
        'vt_analysis_loc_stats': [{'location': r['accident_location'], 'cnt': r['cnt']} for r in vt_analysis_loc_stats],
        'vehicle_type_stats': [{'type': r['vehicle_type'], 'cnt': r['cnt']} for r in vehicle_type_stats],
        'selected_vt': selected_vt,
        'vt_filtered_total': vt_filtered_total,
        'vt_filtered_types': [{'type': r['case_type'], 'cnt': r['cnt']} for r in vt_filtered_types],
        'vt_filtered_statuses': [{'status': r['case_status'], 'cnt': r['cnt']} for r in vt_filtered_statuses],
        'hb_ratio': hb_ratio,
        'tb_ratio': tb_ratio,
        'total_prev': total_prev,
        'total_yoy': total_yoy,
        'closed_prev': closed_prev,
        'closed_yoy': closed_yoy,
        'hb_label': hb_label,
        'tb_label': tb_label,
    }

    return render_template('stats.html', stats=stats, dim=dim, start_date=start_date, end_date=end_date)



@bp.route('/analysis/export')
def analysis_export():
    """统计分析报告导出"""
    if not session.get('logged_in'):
        return redirect(url_for('index'))
    if not require_role(('officer', 'reviewer', 'admin', 'statistician')):
        return redirect(url_for('index'))

    db = get_db()
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    dim = request.args.get('dim', 'month')

    date_where = ""
    date_params = []
    if start_date and end_date:
        date_where = " AND date(created_at) >= ? AND date(created_at) <= ?"
        date_params = [start_date, end_date]

    total = db.execute('SELECT COUNT(*) as cnt FROM cases WHERE 1=1' + date_where, date_params).fetchone()['cnt']
    type_stats = db.execute('SELECT case_type, COUNT(*) as cnt FROM cases WHERE 1=1' + date_where + ' GROUP BY case_type ORDER BY cnt DESC', date_params).fetchall()
    status_stats = db.execute('SELECT case_status, COUNT(*) as cnt FROM cases WHERE 1=1' + date_where + ' GROUP BY case_status', date_params).fetchall()

    closed = 0
    for s in status_stats:
        if s['case_status'] == 'closed':
            closed = s['cnt']
            break
    resolution_rate = round(closed / total * 100, 1) if total > 0 else 0

    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    from io import BytesIO
    import datetime

    wb = Workbook()
    ws = wb.active
    ws.title = "统计报告"

    ws.cell(row=1, column=1, value="江汉区交通大队案件统计分析报告").font = Font(bold=True, size=14)
    ws.merge_cells('A1:F1')
    period = f"{start_date or '全部'} ~ {end_date or '全部'}"
    ws.cell(row=2, column=1, value=f"统计时间: {period}").font = Font(size=10, color='666666')
    ws.merge_cells('A2:F2')

    headers = ["指标", "数值"]
    row = 4
    ws.cell(row=row, column=1, value="核心指标").font = Font(bold=True, size=12)
    row += 1
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=h)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    row += 1
    for name, val in [("案件总数", total), ("已结案", closed), ("结案率", f"{resolution_rate}%")]:
        ws.cell(row=row, column=1, value=name)
        ws.cell(row=row, column=2, value=val)
        row += 1

    row += 1
    ws.cell(row=row, column=1, value="案件类型分布").font = Font(bold=True, size=12)
    row += 1
    type_map = {'property_damage':'财产损失','injury':'伤人','fatality':'死亡','collision':'碰撞','multi_vehicle':'多车碰撞','single_vehicle':'单车','pedestrian':'行人','hit_and_run':'逃逸','drunk_driving':'饮酒驾车'}
    for col, h in enumerate(["类型", "数量", "占比"], 1):
        cell = ws.cell(row=row, column=col, value=h)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    row += 1
    total_safe = total if total > 0 else 1
    for s in type_stats:
        t = type_map.get(s['case_type'], s['case_type'])
        ws.cell(row=row, column=1, value=t)
        ws.cell(row=row, column=2, value=s['cnt'])
        ws.cell(row=row, column=3, value=f"{round(s['cnt']/total_safe*100,1)}%")
        row += 1

    row += 1
    ws.cell(row=row, column=1, value="案件状态分布").font = Font(bold=True, size=12)
    row += 1
    status_map = {'pending':'待处理','under_investigation':'调查中','in_mediation':'调解中','assigned':'已定责','closed':'已结案'}
    for col, h in enumerate(["状态", "数量", "占比"], 1):
        cell = ws.cell(row=row, column=col, value=h)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    row += 1
    for s in status_stats:
        t = status_map.get(s['case_status'], s['case_status'])
        ws.cell(row=row, column=1, value=t)
        ws.cell(row=row, column=2, value=s['cnt'])
        ws.cell(row=row, column=3, value=f"{round(s['cnt']/total_safe*100,1)}%")
        row += 1

    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 15

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    today_str = datetime.date.today().isoformat()
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f"统计分析报告_{today_str}.xlsx"
    )

@bp.route('/group_stats')
def group_stats():
    """办案组统计页面"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('officer', 'admin')):
        return redirect(url_for('index'))

    db = get_db()

    is_admin = session.get('role') == 'admin'
    
    # 获取所有办案组列表（供管理员选择）
    all_groups = []
    if is_admin:
        all_groups = db.execute(
            """SELECT DISTINCT unit FROM users WHERE unit LIKE '事故队-%' ORDER BY CASE unit
            WHEN '一中队' THEN 1 WHEN '二中队' THEN 2 WHEN '三中队' THEN 3 WHEN '四中队' THEN 4
            WHEN '机动队' THEN 5 WHEN '事故队' THEN 6
            WHEN '事故队-办案一组' THEN 7 WHEN '事故队-办案二组' THEN 8 WHEN '事故队-办案三组' THEN 9 WHEN '事故队-办案四组' THEN 10
            WHEN '事故队-办案五组' THEN 11 WHEN '事故队-办案六组' THEN 12 WHEN '事故队-办案七组' THEN 13 WHEN '事故队-办案八组' THEN 14
            ELSE 99 END"""
        ).fetchall()
        all_groups = [g['unit'] for g in all_groups]
    
    if is_admin:
        # 管理员：查看所有办案组或选择特定办案组
        selected_unit = request.args.get('unit', '')
        if selected_unit:
            # 选择特定办案组
            unit = selected_unit
            members = db.execute(
                "SELECT id, username FROM users WHERE unit=?",
                (unit,)
            ).fetchall()
        else:
            # 所有办案组
            members = db.execute(
                "SELECT id, username FROM users WHERE unit LIKE '事故队-%'"
            ).fetchall()
            unit = '所有办案组'
    else:
        # 普通办案员：只能查看自己所在的办案组
        user = db.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
        if not user or not user['unit'] or not user['unit'].startswith('事故队-'):
            flash('仅办案组可访问此页面', 'error')
            
            return redirect(url_for('index'))
        
        unit = user['unit']
        
        members = db.execute(
            "SELECT id, username FROM users WHERE unit=?",
            (unit,)
        ).fetchall()
    
    names = [m['username'] for m in members]
    ids = [m['id'] for m in members]
    placeholders = ','.join('?' for _ in names) if names else '?'
    names = names or ['']
    id_placeholders = ','.join('?' for _ in ids) if ids else '?'
    ids = ids or [0]

    # 时间维度筛选
    dim = request.args.get('dim', 'month')
    now = datetime.date.today()

    if dim == 'day':
        start_date = now.isoformat()
        dim_label = f'{now}（今日）'
    elif dim == 'week':
        weekday = now.weekday()
        start_date = (now - datetime.timedelta(days=weekday)).isoformat()
        dim_label = f'{start_date} ~ {now}（本周）'
    elif dim == 'year':
        start_date = f'{now.year}-01-01'
        dim_label = f'{now.year}年（全年）'
    else:  # month
        start_date = now.replace(day=1).isoformat()
        dim_label = f'{now.year}年{now.month}月（本月）'

    # 统计案件数
    period_cases = db.execute(
        f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=?",
        (*names, start_date)
    ).fetchone()['cnt']

    # 案件类型分布（限定时间范围）
    type_stats = db.execute(
        f"SELECT case_type, COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? GROUP BY case_type ORDER BY cnt DESC",
        (*names, start_date)
    ).fetchall()

    # 派单数（限定时间范围）
    dispatch_cnt = db.execute(
        f"SELECT COUNT(*) as cnt FROM incidents WHERE dispatched_to IN ({id_placeholders}) AND date(created_at)>=?",
        (*ids, start_date)
    ).fetchone()['cnt']

    # 视频快处接警数量（该组民警创建或被派发的视频接警单）
    video_incident_cnt = db.execute(
        f"SELECT COUNT(*) as cnt FROM incidents WHERE source='video' AND (dispatched_to IN ({id_placeholders}) OR created_by IN ({id_placeholders})) AND date(created_at)>=?",
        (*ids, *ids, start_date)
    ).fetchone()['cnt']

    # 结案/定责
    closed_cnt = db.execute(
        f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? AND case_status='closed'",
        (*names, start_date)
    ).fetchone()['cnt']
    assigned_cnt = db.execute(
        f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? AND case_status='assigned'",
        (*names, start_date)
    ).fetchone()['cnt']
    investigating_cnt = period_cases - assigned_cnt - closed_cnt
    # 结案率 = (已结案+已定责) / 时段总案件
    done_cnt = closed_cnt + assigned_cnt
    closed_rate = round(done_cnt / period_cases * 100, 1) if period_cases > 0 else 0

    # 趋势数据
    trend_label = ''
    if dim == 'day':
        # 今日按小时
        trend_label = '时'
        trend = []
        for h in range(24):
            cnt = db.execute(
                f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)=? AND strftime('%H',created_at)=?",
                (*names, now.isoformat(), f'{h:02d}')
            ).fetchone()['cnt']
            trend.append({'label': f'{h}时', 'cnt': cnt})
    elif dim == 'week':
        # 本周按天
        trend_label = '日'
        weekday = now.weekday()
        trend = []
        for i in range(7):
            d = now - datetime.timedelta(days=weekday - i) if i >= weekday else now - datetime.timedelta(days=weekday - i)
            d2 = (now - datetime.timedelta(days=weekday)) + datetime.timedelta(days=i)
            day_str = d2.isoformat()
            cnt = db.execute(
                f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)=?",
                (*names, day_str)
            ).fetchone()['cnt']
            trend.append({'label': f'{d2.month}/{d2.day}', 'cnt': cnt})
    elif dim == 'year':
        # 全年按月
        trend_label = '月'
        trend = []
        for m in range(1, 13):
            m_start = f'{now.year}-{m:02d}-01'
            if m == 12:
                m_end = f'{now.year+1}-01-01'
            else:
                m_end = f'{now.year}-{m+1:02d}-01'
            cnt = db.execute(
                f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? AND date(created_at)<?",
                (*names, m_start, m_end)
            ).fetchone()['cnt']
            trend.append({'label': f'{m}月', 'cnt': cnt})
    else:
        # 本月按天
        trend_label = '日'
        days_in_month = (now.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
        max_day = min(now.day, days_in_month.day)
        trend = []
        for i in range(1, max_day + 1):
            d = f'{now.year}-{now.month:02d}-{i:02d}'
            cnt = db.execute(
                f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)=?",
                (*names, d)
            ).fetchone()['cnt']
            trend.append({'label': f'{i}', 'cnt': cnt})

    

    type_labels = [r['case_type'] for r in type_stats]
    type_data = [r['cnt'] for r in type_stats]
    type_labels = [{'collision':'碰撞','property_damage':'财产损失','injury':'伤人','fatality':'死亡','hit_and_run':'逃逸','drunk_driving':'饮酒驾车','rear_end':'追尾','scrape':'刮擦','multi_vehicle':'多车碰撞'}.get(t, t) for t in type_labels]

    return render_template('group_stats.html',
        unit=unit,
        all_groups=all_groups if is_admin else None,
        is_admin=is_admin,
        dim=dim,
        dim_label=dim_label,
        period_cases=period_cases,
        type_labels=type_labels,
        type_data=type_data,
        dispatch_cnt=dispatch_cnt,
        video_incident_cnt=video_incident_cnt,
        investigating_cnt=investigating_cnt,
        assigned_cnt=assigned_cnt,
        closed_cnt=closed_cnt,
        done_cnt=done_cnt,
        closed_rate=closed_rate,
        trend=trend,
        trend_label=trend_label,
    )

@bp.route('/command_stats')
def command_stats():
    """指挥中心统计分析页面"""
    if not session.get('logged_in'):
        return redirect(url_for('index'))
    if not require_role(('command', 'admin')):
        return redirect(url_for('index'))

    db = get_db()
    now = datetime.date.today()

    # 时间维度
    dim = request.args.get('dim', 'month')
    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()

    # 构建时间筛选条件和参数
    date_filter = ''
    date_params = []
    date_from_val = ''
    date_to_val = ''

    if start_date and end_date:
        date_filter = ' AND date(received_at) >= ? AND date(received_at) <= ?'
        date_params = [start_date, end_date]
        date_from_val = start_date
        date_to_val = end_date
    elif start_date:
        date_filter = ' AND date(received_at) >= ?'
        date_params = [start_date]
        date_from_val = start_date
    elif end_date:
        date_filter = ' AND date(received_at) <= ?'
        date_params = [end_date]
        date_to_val = end_date

    # ====== 模块1：接警总量趋势（基于incidents表的received_at） ======
    trend = []
    if start_date and end_date:
        # 自定义时间段：按日趋势
        rows = db.execute('''
            SELECT date(received_at) as period, COUNT(*) as cnt
            FROM incidents WHERE date(received_at) >= ? AND date(received_at) <= ?
            GROUP BY period ORDER BY period
        ''', (start_date, end_date)).fetchall()
        trend = [{'label': r['period'][5:], 'cnt': r['cnt']} for r in rows]
    elif dim == 'year':
        rows = db.execute('''
            SELECT strftime('%Y', received_at) as period, COUNT(*) as cnt
            FROM incidents WHERE received_at >= ?
            GROUP BY period ORDER BY period
        ''', (f'{now.year-5}-01-01',)).fetchall()
        trend = [{'label': r['period'] + '年', 'cnt': r['cnt']} for r in rows]
    elif dim == 'day':
        rows = db.execute('''
            SELECT date(received_at) as period, COUNT(*) as cnt
            FROM incidents WHERE received_at >= ?
            GROUP BY period ORDER BY period
        ''', ((now - datetime.timedelta(days=30)).isoformat(),)).fetchall()
        trend = [{'label': r['period'][5:], 'cnt': r['cnt']} for r in rows]
    else:
        rows = db.execute('''
            SELECT strftime('%Y-%m', received_at) as period, COUNT(*) as cnt
            FROM incidents WHERE received_at >= ?
            GROUP BY period ORDER BY period
        ''', (f'{now.year-1}-{now.month:02d}-01',)).fetchall()
        trend = [{'label': r['period'], 'cnt': r['cnt']} for r in rows]

    # ====== 模块2：各单位接警量排名（基于incidents表的assigned_unit） ======
    if date_filter:
        unit_stats = db.execute(f'''
            SELECT assigned_unit, COUNT(*) as cnt
            FROM incidents
            WHERE assigned_unit IS NOT NULL AND assigned_unit != '' {date_filter}
            GROUP BY assigned_unit
            ORDER BY cnt DESC
        ''', date_params).fetchall()
    else:
        unit_stats = db.execute('''
            SELECT assigned_unit, COUNT(*) as cnt
            FROM incidents
            WHERE assigned_unit IS NOT NULL AND assigned_unit != ''
            GROUP BY assigned_unit
            ORDER BY cnt DESC
        ''').fetchall()

    # ====== 模块4：现场处理结案统计 ======
    if date_filter:
        closed_stats = db.execute(f"SELECT COUNT(*) as cnt FROM incidents WHERE case_status = 'closed' {date_filter}", date_params).fetchone()['cnt']
        total_incidents = db.execute(f"SELECT COUNT(*) as cnt FROM incidents WHERE 1=1 {date_filter}", date_params).fetchone()['cnt']
    else:
        try:
            debug_total = db.execute('SELECT COUNT(*) as cnt FROM incidents').fetchone()['cnt']
            debug_closed = db.execute("SELECT COUNT(*) as cnt FROM incidents WHERE case_status = 'closed'").fetchone()['cnt']
            print(f"[DEBUG] total_incidents={debug_total}, closed_stats={debug_closed}", flush=True)
        except Exception as debug_e:
            print(f"[DEBUG ERROR] {debug_e}", flush=True)
        closed_stats = db.execute("SELECT COUNT(*) as cnt FROM incidents WHERE case_status = 'closed'").fetchone()['cnt']
        total_incidents = db.execute('SELECT COUNT(*) as cnt FROM incidents').fetchone()['cnt']

    # ====== 模块5：事故类型分布（基于incidents表的incident_type） ======
    if date_filter:
        type_stats = db.execute(f'''
            SELECT incident_type, COUNT(*) as cnt
            FROM incidents
            WHERE incident_type IS NOT NULL AND incident_type != '' {date_filter}
            GROUP BY incident_type
            ORDER BY cnt DESC
        ''', date_params).fetchall()
    else:
        type_stats = db.execute('''
            SELECT incident_type, COUNT(*) as cnt
            FROM incidents
            WHERE incident_type IS NOT NULL AND incident_type != ''
            GROUP BY incident_type
            ORDER BY cnt DESC
        ''').fetchall()

    # 接警总量（用于顶部卡片）
    today_cnt = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at)=?", (now.isoformat(),)
    ).fetchone()['cnt']
    month_start = now.replace(day=1).isoformat()
    month_cnt = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE received_at >= ?", (month_start,)
    ).fetchone()['cnt']

    # 本月现场处理结案数
    month_closed = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE case_status='closed' AND received_at >= ?", (month_start,)
    ).fetchone()['cnt']

    # 各单位现场处理结案统计
    if date_filter:
        closed_by_unit = db.execute(f'''
            SELECT assigned_unit, COUNT(*) as cnt
            FROM incidents
            WHERE case_status = 'closed' AND assigned_unit IS NOT NULL AND assigned_unit != '' {date_filter}
            GROUP BY assigned_unit
            ORDER BY cnt DESC
        ''', date_params).fetchall()
    else:
        closed_by_unit = db.execute('''
            SELECT assigned_unit, COUNT(*) as cnt
            FROM incidents
            WHERE case_status = 'closed' AND assigned_unit IS NOT NULL AND assigned_unit != ''
            GROUP BY assigned_unit
            ORDER BY cnt DESC
        ''').fetchall()

    # ====== 单位数据明细统计 ======
    if date_filter:
        unit_details = db.execute(f'''
            SELECT i.assigned_unit as unit,
                   COUNT(*) as total,
                   SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) as closed,
                   ROUND(CAST(SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) AS REAL) / CAST(COUNT(*) AS REAL) * 100, 1) as rate
            FROM incidents i
            LEFT JOIN cases c ON i.case_id = c.id
            WHERE i.assigned_unit IS NOT NULL AND i.assigned_unit != '' AND i.assigned_unit != '室' AND i.assigned_unit != '1楼'
              AND date(i.received_at) >= ? AND date(i.received_at) <= ?
            GROUP BY i.assigned_unit
            ORDER BY total DESC
        ''', date_params if len(date_params) == 2 else [start_date or '2000-01-01', end_date or now.isoformat()]).fetchall()
    else:
        unit_details = db.execute('''
            SELECT i.assigned_unit as unit,
                   COUNT(*) as total,
                   SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) as closed,
                   ROUND(CAST(SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) AS REAL) / CAST(COUNT(*) AS REAL) * 100, 1) as rate
            FROM incidents i
            LEFT JOIN cases c ON i.case_id = c.id
            WHERE i.assigned_unit IS NOT NULL AND i.assigned_unit != '' AND i.assigned_unit != '室' AND i.assigned_unit != '1楼'
            GROUP BY i.assigned_unit
            ORDER BY total DESC
        ''').fetchall()
    unit_details_list = []
    for r in unit_details:
        unit_details_list.append({
            'unit': r['unit'],
            'total': r['total'],
            'closed': r['closed'],
            'rate': r['rate'],
            'hours': 0
        })

    stats_data = {
        'total': total_incidents,
        'today_cnt': today_cnt,
        'month_cnt': month_cnt,
        'trend': trend,
        'unit_stats': [{'unit': r['assigned_unit'], 'cnt': r['cnt']} for r in unit_stats if r['assigned_unit'] != '室' and r['assigned_unit'] != '1楼'],
        'closed_cnt': closed_stats,
        'month_closed_cnt': month_closed,
        'total_for_pct': total_incidents if total_incidents > 0 else 1,
        'closed_by_unit': [{'unit': r['assigned_unit'], 'cnt': r['cnt']} for r in closed_by_unit],
        'closed_rate': round(closed_stats / total_incidents * 100, 1) if total_incidents > 0 else 0,
        'type_stats': [{'type': r['incident_type'], 'cnt': r['cnt']} for r in type_stats],
    

        'closed_total': 0,
        'unit_close_stats': [],
        'avg_duration': 0,
        'unit_duration': [],
        'weather_stats': [],
        'unit_details': unit_details_list,
        'current_month_cnt': 0,
        'last_month_cnt': 0,
        'last_year_cnt': 0,
        'date_from': date_from_val,
        'date_to': date_to_val,
}


    return render_template('command_stats.html', stats=stats_data, dim=dim,
                          start_date=date_from_val, end_date=date_to_val)

@bp.route('/api/location_stats')
def api_location_stats():
    """事故地段热点统计 API"""
    if not session.get('logged_in'):
        return jsonify({'code': 401, 'message': '未登录'})

    db = get_db()
    rows = db.execute('''
        SELECT location, COUNT(*) as cnt
        FROM incidents
        WHERE location IS NOT NULL AND location != ''
        GROUP BY location
        ORDER BY cnt DESC
        LIMIT 50
    ''').fetchall()
    

    data = []
    for r in rows:
        # 去掉"武汉市江汉区"前缀，展示更简洁
        loc = r['location']
        if loc.startswith('武汉市江汉区'):
            loc = loc[6:]
        data.append({'location': loc, 'count': r['cnt']})

    return jsonify({'code': 200, 'data': data})

