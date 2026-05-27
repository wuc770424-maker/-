from flask import Blueprint, render_template, request
from db import get_db
from datetime import datetime, timedelta

bp = Blueprint('reconcile', __name__, url_prefix='/reconcile')

@bp.route('/')
def reconcile_index():
    from flask import session, redirect, url_for
    from auth import require_role
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin', 'dispatcher', 'command')):
        return redirect(url_for('index'))

    db = get_db()
    
    # 日期参数，默认为当天
    date_str = request.args.get('date', '').strip()
    if not date_str:
        date_str = datetime.now().strftime('%Y-%m-%d')
    
    try:
        query_date = datetime.strptime(date_str, '%Y-%m-%d')
    except ValueError:
        query_date = datetime.now()
        date_str = query_date.strftime('%Y-%m-%d')
    
    fmt_start = query_date.strftime('%Y-%m-%dT00:00:00')
    fmt_end = query_date.strftime('%Y-%m-%dT23:59:59')
    
    # 当日接警总数
    total_recv = db.execute(
        'SELECT COUNT(*) as cnt FROM incidents WHERE source="command" AND received_at >= ? AND received_at <= ?',
        (fmt_start, fmt_end)
    ).fetchone()['cnt']
    
    # 当日已派出数
    total_dispatched = db.execute(
        'SELECT COUNT(*) as cnt FROM incidents WHERE source="command" AND status!="pending" AND received_at >= ? AND received_at <= ?',
        (fmt_start, fmt_end)
    ).fetchone()['cnt']
    
    # 各单位接单数 + 结案数
    all_units = ['一中队', '二中队', '三中队', '四中队', '机动队', '事故队']
    unit_data = {}
    max_received = 0
    for unit in all_units:
        received = db.execute(
            'SELECT COUNT(*) as cnt FROM incidents WHERE source="command" AND assigned_unit=? AND received_at >= ? AND received_at <= ?',
            (unit, fmt_start, fmt_end)
        ).fetchone()['cnt']
        closed = db.execute(
            'SELECT COUNT(DISTINCT i.id) as cnt FROM incidents i JOIN cases c ON c.incident_id=i.id WHERE i.source="command" AND i.assigned_unit=? AND c.case_status="closed" AND i.received_at >= ? AND i.received_at <= ?',
            (unit, fmt_start, fmt_end)
        ).fetchone()['cnt']
        if received > max_received:
            max_received = received
        unit_data[unit] = {'received': received, 'closed': closed}
    
    unit_list = []
    for unit in all_units:
        u = unit_data[unit]
        pct = (u['received'] / max_received * 100) if max_received > 0 else 0
        unit_list.append({
            'name': unit,
            'received': u['received'],
            'closed': u['closed'],
            'pct': round(pct, 1),
        })
    
    # 前后日期
    prev_date = (query_date - timedelta(days=1)).strftime('%Y-%m-%d')
    next_date = (query_date + timedelta(days=1)).strftime('%Y-%m-%d')
    is_today = (query_date.date() == datetime.now().date())

    db.close()
    return render_template('reconcile.html',
        date_str=date_str,
        total_recv=total_recv,
        total_dispatched=total_dispatched,
        total_pending=total_recv - total_dispatched,
        unit_list=unit_list,
        prev_date=prev_date,
        next_date=next_date,
        is_today=is_today)


@bp.route('/case_review')
def case_review():
    from flask import session, redirect, url_for
    from auth import require_role
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('事故队审核', 'admin', 'dispatcher')):
        return redirect(url_for('index'))

    db = get_db()
    
    rows = db.execute("""
        SELECT 
            i.id as incident_id,
            i.incident_number,
            i.received_at,
            i.dispatched_at,
            i.accident_time,
            i.location,
            i.assigned_unit,
            i.dispatched_unit,
            i.status as inc_status,
            i.case_status as inc_case_status,
            c.id as case_id,
            c.case_number,
            c.case_status as case_status,
            c.officer_name,
            c.settlement_number,
            u.username as creator_name
        FROM incidents i
        LEFT JOIN cases c ON c.incident_id = i.id
        LEFT JOIN users u ON c.created_by = u.id
        WHERE (i.assigned_unit LIKE '事故队-%' AND i.assigned_unit != '事故队')
           OR (i.source = 'command' AND i.assigned_unit = '事故队')
        ORDER BY i.received_at DESC
    """).fetchall()
    
    # 转为 dict 以便添加计算字段
    rows = [dict(r) for r in rows]

    # 计算每个警情的推送天数 + 超期提醒（3天未建档）
    now_dt = datetime.now()
    for r in rows:
        dispatch_str = r.get('dispatched_at') or r.get('received_at')
        if dispatch_str:
            try:
                dt = datetime.fromisoformat(dispatch_str)
                days_since = (now_dt - dt).days
                r['dispatch_days'] = days_since
                r['overdue'] = days_since >= 3 and not r.get('case_id')
            except:
                r['dispatch_days'] = None
                r['overdue'] = False
        else:
            r['dispatch_days'] = None
            r['overdue'] = False

    direct_cases = db.execute("""
        SELECT 
            c.id as case_id,
            c.case_number,
            c.accident_time,
            c.accident_location,
            c.case_status,
            c.officer_name,
            c.settlement_number,
            u.username as creator_name,
            u.unit as creator_unit
        FROM cases c
        JOIN users u ON c.created_by = u.id
        WHERE u.role = '事故队接警'
           AND (c.incident_id IS NULL OR c.incident_id = 0)
        ORDER BY c.accident_time DESC
    """).fetchall()

    groups = db.execute("""
        SELECT DISTINCT unit FROM users 
        WHERE unit LIKE '事故队-%' AND unit != '事故队'
        ORDER BY unit
    """).fetchall()
    group_list = [r['unit'] for r in groups]

    db.close()
    return render_template('reconcile_case_review.html',
        rows=rows,
        direct_cases=direct_cases,
        group_list=group_list)
