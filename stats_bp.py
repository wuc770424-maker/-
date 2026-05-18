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

    total = db.execute('SELECT COUNT(*) as cnt FROM cases').fetchone()['cnt']

    type_stats = db.execute('''
        SELECT case_type, COUNT(*) as cnt
        FROM cases
        GROUP BY case_type
        ORDER BY cnt DESC
    ''').fetchall()

    status_stats = db.execute('''
        SELECT case_status, COUNT(*) as cnt
        FROM cases
        GROUP BY case_status
    ''').fetchall()

    # 接警单状态统计
    incident_status_stats = db.execute('''
        SELECT status, COUNT(*) as cnt
        FROM incidents
        GROUP BY status
        ORDER BY cnt DESC
    ''').fetchall()

    closed = db.execute("SELECT COUNT(*) as cnt FROM cases WHERE case_status='closed'").fetchone()['cnt']
    resolution_rate = round(closed / total * 100, 1) if total > 0 else 0

    now = datetime.date.today()
    month_start = now.replace(day=1).isoformat()
    month_new = db.execute(
        "SELECT COUNT(*) as cnt FROM cases WHERE created_at >= ?", (month_start,)
    ).fetchone()['cnt']

    # 时间维度分析
    dim = request.args.get('dim', 'month')  # year, month, day

    if dim == 'year':
        # 按年统计：最近5年
        trend = []
        for i in range(4, -1, -1):
            y = now.year - i
            year_str = "{y}"
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE strftime('%Y', created_at)=?", (year_str,)
            ).fetchone()['cnt']
            trend.append({'label': year_str + '年', 'cnt': cnt})
    elif dim == 'day':
        # 按日统计：最近30天
        trend = []
        for i in range(29, -1, -1):
            d = now - datetime.timedelta(days=i)
            day_str = d.isoformat()
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)=?", (day_str,)
            ).fetchone()['cnt']
            trend.append({'label': day_str[5:], 'cnt': cnt})  # 显示 MM-DD
    else:
        # 按月统计：最近6个月（默认）
        trend = []
        for i in range(5, -1, -1):
            y = now.year
            m = now.month - i
            while m <= 0:
                m += 12
                y -= 1
            month_str = "{y}-{m:02d}"
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE strftime('%Y-%m', created_at)=?", (month_str,)
            ).fetchone()['cnt']
            trend.append({'label': month_str, 'cnt': cnt})

    # 办案人员统计 - 按固定分组列出所有队的办案数量
    UNIT_GROUPS = [
        '办案一组', '办案二组', '办案三组', '办案四组',
        '办案五组', '办案六组', '办案七组', '办案八组',
        '一中队', '二中队', '三中队', '四中队', '机动队', '290室'
    ]
    officer_stats_rows = db.execute('''
        SELECT officer_name, COUNT(*) as cnt
        FROM cases
        WHERE officer_name IS NOT NULL AND officer_name != ''
        GROUP BY officer_name
    ''').fetchall()
    cnt_map = {r['officer_name']: r['cnt'] for r in officer_stats_rows}
    officer_stats = [{'officer': g, 'cnt': cnt_map.get(g, 0)} for g in UNIT_GROUPS]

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

    # ====== 电动车事故专项统计 ======
    # 统计涉及电动自行车的案件总数
    ebike_total = db.execute('''
        SELECT COUNT(*) as cnt
        FROM parties p
        WHERE (p.vehicle_type = '\u7535\u52a8\u81ea\u884c\u8f66' OR p.vehicle_type = '\u5171\u4eab\u5355\u8f66')
    ''').fetchone()['cnt']

    # 电动车事故结案数
    ebike_closed = db.execute('''
        SELECT COUNT(DISTINCT c.id) as cnt
        FROM cases c
        JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '\u7535\u52a8\u81ea\u884c\u8f66' OR p.vehicle_type = '\u5171\u4eab\u5355\u8f66') AND c.case_status = 'closed'
    ''').fetchone()['cnt']

    # 电动车事故定责数
    ebike_assigned = db.execute('''
        SELECT COUNT(DISTINCT c.id) as cnt
        FROM cases c
        JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '\u7535\u52a8\u81ea\u884c\u8f66' OR p.vehicle_type = '\u5171\u4eab\u5355\u8f66') AND c.case_status = 'assigned'
    ''').fetchone()['cnt']

    # 电动车事故结案率
    ebike_done = ebike_closed + ebike_assigned
    ebike_rate = round(ebike_done / ebike_total * 100, 1) if ebike_total > 0 else 0
    ebike_proportion = round(ebike_total / total * 100, 1) if total > 0 else 0

    # 电动车事故趋势（按当前 dim）
    ebike_trend = []
    if dim == 'year':
        for i in range(4, -1, -1):
            y = now.year - i
            year_str = f"{y}"
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE p.vehicle_type='\u7535\u52a8\u81ea\u884c\u8f66' AND strftime('%Y', c.created_at)=?",
                (year_str,)
            ).fetchone()['cnt']
            ebike_trend.append({'label': year_str + '\u5e74', 'cnt': cnt})
    elif dim == 'day':
        for i in range(29, -1, -1):
            d = now - datetime.timedelta(days=i)
            day_str = d.isoformat()
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE p.vehicle_type='\u7535\u52a8\u81ea\u884c\u8f66' AND date(c.created_at)=?",
                (day_str,)
            ).fetchone()['cnt']
            ebike_trend.append({'label': day_str[5:], 'cnt': cnt})
    else:
        for i in range(5, -1, -1):
            y = now.year
            m = now.month - i
            while m <= 0:
                m += 12
                y -= 1
            month_str = f"{y}-{m:02d}"
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE p.vehicle_type='\u7535\u52a8\u81ea\u884c\u8f66' AND strftime('%Y-%m', c.created_at)=?",
                (month_str,)
            ).fetchone()['cnt']
            ebike_trend.append({'label': month_str, 'cnt': cnt})

    # 电动车事故类型分布
    ebike_type_stats = db.execute('''
        SELECT c.case_type, COUNT(DISTINCT c.id) as cnt
        FROM cases c
        JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '\u7535\u52a8\u81ea\u884c\u8f66' OR p.vehicle_type = '\u5171\u4eab\u5355\u8f66')
          AND c.case_type IS NOT NULL AND c.case_type != ''
        GROUP BY c.case_type
        ORDER BY cnt DESC
    ''').fetchall()

    # 案发地点前十
    location_stats = db.execute('''
        SELECT accident_location, COUNT(*) as cnt
        FROM cases
        WHERE accident_location IS NOT NULL AND accident_location != ''
        GROUP BY accident_location
        ORDER BY cnt DESC
        LIMIT 10
    ''').fetchall()

    # ====== 交通方式统计 ======
    vehicle_type_stats = db.execute("""SELECT p.vehicle_type, COUNT(*) as cnt
        FROM parties p
        WHERE p.vehicle_type IS NOT NULL AND p.vehicle_type != ''
        GROUP BY p.vehicle_type
        ORDER BY cnt DESC""").fetchall()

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
        'ebike_total': ebike_total,
        'ebike_closed': ebike_closed,
        'ebike_assigned': ebike_assigned,
        'ebike_rate': ebike_rate,
        'ebike_proportion': ebike_proportion,
        'ebike_trend': ebike_trend,
        'ebike_type_stats': [{'type': r['case_type'], 'cnt': r['cnt']} for r in ebike_type_stats],
        'vehicle_type_stats': [{'type': r['vehicle_type'], 'cnt': r['cnt']} for r in vehicle_type_stats],
    }

    return render_template('stats.html', stats=stats, dim=dim)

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
            "SELECT DISTINCT unit FROM users WHERE unit LIKE '办案%' ORDER BY unit"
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
                "SELECT id, username FROM users WHERE unit LIKE '办案%'"
            ).fetchall()
            unit = '所有办案组'
    else:
        # 普通办案员：只能查看自己所在的办案组
        user = db.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
        if not user or not user['unit'] or not user['unit'].startswith('办案'):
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
        "SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=?",
        (*names, start_date)
    ).fetchone()['cnt']

    # 案件类型分布（限定时间范围）
    type_stats = db.execute(
        "SELECT case_type, COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? GROUP BY case_type ORDER BY cnt DESC",
        (*names, start_date)
    ).fetchall()

    # 派单数（限定时间范围）
    dispatch_cnt = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE dispatched_to IN ({id_placeholders}) AND date(created_at)>=?",
        (*ids, start_date)
    ).fetchone()['cnt']

    # 视频快处接警数量（该组民警创建或被派发的视频接警单）
    video_incident_cnt = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE source='video' AND (dispatched_to IN ({id_placeholders}) OR created_by IN ({id_placeholders})) AND date(created_at)>=?",
        (*ids, *ids, start_date)
    ).fetchone()['cnt']

    # 结案/定责
    closed_cnt = db.execute(
        "SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? AND case_status='closed'",
        (*names, start_date)
    ).fetchone()['cnt']
    assigned_cnt = db.execute(
        "SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? AND case_status='assigned'",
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
                "SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)=? AND strftime('%H',created_at)=?",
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
                "SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)=?",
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
                "SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)>=? AND date(created_at)<?",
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
                "SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({placeholders}) AND date(created_at)=?",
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
    if not require_role(('command', 'reviewer', 'admin')):
        return redirect(url_for('index'))

    db = get_db()
    now = datetime.date.today()

    # 时间维度
    dim = request.args.get('dim', 'month')

    # ====== 模块1：接警总量趋势（基于incidents表的received_at） ======
    trend = []
    if dim == 'year':
        for i in range(4, -1, -1):
            y = now.year - i
            year_str = "{y}"
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE strftime('%Y', received_at)=?", (year_str,)
            ).fetchone()['cnt']
            trend.append({'label': year_str + '年', 'cnt': cnt})
    elif dim == 'day':
        for i in range(29, -1, -1):
            d = now - datetime.timedelta(days=i)
            day_str = d.isoformat()
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at)=?", (day_str,)
            ).fetchone()['cnt']
            trend.append({'label': day_str[5:], 'cnt': cnt})
    else:
        for i in range(5, -1, -1):
            y = now.year
            m = now.month - i
            while m <= 0:
                m += 12
                y -= 1
            month_str = "{y}-{m:02d}"
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE strftime('%Y-%m', received_at)=?", (month_str,)
            ).fetchone()['cnt']
            trend.append({'label': month_str, 'cnt': cnt})

    # ====== 模块2：各单位接警量排名（基于incidents表的assigned_unit） ======
    unit_stats = db.execute('''
        SELECT assigned_unit, COUNT(*) as cnt
        FROM incidents
        WHERE assigned_unit IS NOT NULL AND assigned_unit != ''
        GROUP BY assigned_unit
        ORDER BY cnt DESC
    ''').fetchall()

    # ====== 模块4：退回/转发统计 ======
    return_stats = db.execute('''
        SELECT COUNT(*) as cnt FROM incidents WHERE status = 'returned'
    ''').fetchone()['cnt']
    forwarded_stats = db.execute('''
        SELECT COUNT(*) as cnt FROM incidents WHERE status = 'forwarded'
    ''').fetchone()['cnt']
    total_incidents = db.execute('SELECT COUNT(*) as cnt FROM incidents').fetchone()['cnt']

    # 退回原因统计
    return_reasons = db.execute('''
        SELECT return_reason, COUNT(*) as cnt
        FROM incidents
        WHERE status = 'returned' AND return_reason IS NOT NULL AND return_reason != ''
        GROUP BY return_reason
        ORDER BY cnt DESC
    ''').fetchall()

    # 转发目标统计
    forward_targets = db.execute('''
        SELECT forward_to, COUNT(*) as cnt
        FROM incidents
        WHERE status = 'forwarded' AND forward_to IS NOT NULL AND forward_to != ''
        GROUP BY forward_to
        ORDER BY cnt DESC
    ''').fetchall()

    # ====== 模块5：事故类型分布（基于incidents表的incident_type） ======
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

    

    stats_data = {
        'total': total_incidents,
        'today_cnt': today_cnt,
        'month_cnt': month_cnt,
        'trend': trend,
        'unit_stats': [{'unit': r['assigned_unit'], 'cnt': r['cnt']} for r in unit_stats],
        'return_cnt': return_stats,
        'forwarded_cnt': forwarded_stats,
        'total_for_pct': total_incidents if total_incidents > 0 else 1,
        'return_reasons': [{'reason': r['return_reason'], 'cnt': r['cnt']} for r in return_reasons],
        'forward_targets': [{'target': r['forward_to'], 'cnt': r['cnt']} for r in forward_targets],
        'type_stats': [{'type': r['incident_type'], 'cnt': r['cnt']} for r in type_stats],
    }

    return render_template('command_stats.html', stats=stats_data, dim=dim)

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

