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
    
    date_str = request.args.get('date', '').strip()
    start_str = request.args.get('start_date', '').strip()
    end_str = request.args.get('end_date', '').strip()
    
    # 判断模式：同时提供 start_date 和 end_date 则为区间模式
    is_range = bool(start_str and end_str)
    
    if is_range:
        try:
            query_start = datetime.strptime(start_str, '%Y-%m-%d')
            query_end = datetime.strptime(end_str, '%Y-%m-%d')
            fmt_start = query_start.strftime('%Y-%m-%dT00:00:00')
            fmt_end = query_end.strftime('%Y-%m-%dT23:59:59')
            display_title = start_str + ' ~ ' + end_str
            range_days = (query_end - query_start).days + 1
        except ValueError:
            is_range = False
    
    if not is_range:
        # 单日模式（原有逻辑）
        if not date_str:
            date_str = datetime.now().strftime('%Y-%m-%d')
        try:
            query_date = datetime.strptime(date_str, '%Y-%m-%d')
        except ValueError:
            query_date = datetime.now()
            date_str = query_date.strftime('%Y-%m-%d')
        fmt_start = query_date.strftime('%Y-%m-%dT00:00:00')
        fmt_end = query_date.strftime('%Y-%m-%dT23:59:59')
        display_title = date_str
        range_days = 1
        start_str = date_str
        end_str = date_str
    
    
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
    
    # 前后日期导航
    if is_range:
        prev_date = (query_start - timedelta(days=range_days)).strftime('%Y-%m-%d')
        next_date = (query_end + timedelta(days=range_days)).strftime('%Y-%m-%d')
        is_today = (query_end.date() >= datetime.now().date()) if is_range else False
    else:
        prev_date = (query_date - timedelta(days=1)).strftime('%Y-%m-%d')
        next_date = (query_date + timedelta(days=1)).strftime('%Y-%m-%d')
        is_today = (query_date.date() == datetime.now().date())

    db.close()
    return render_template('reconcile.html',
        date_str=date_str,
        start_date=start_str,
        end_date=end_str,
        is_range=is_range,
        display_title=display_title,
        range_days=range_days,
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
    now_dt = datetime.now()
    
    # 汇总统计：按赟责单位分组，统计推送数、建档数、未建档数、超期数
    stats = db.execute("""
        SELECT 
            COALESCE(i.assigned_unit, '事故队') as unit_name,
            COUNT(*) as total_dispatched,
            SUM(CASE WHEN c.id IS NOT NULL THEN 1 ELSE 0 END) as filed_count,
            SUM(CASE WHEN c.id IS NULL THEN 1 ELSE 0 END) as unfiled_count,
            SUM(CASE 
                WHEN c.id IS NULL 
                     AND i.dispatched_at IS NOT NULL 
                     AND datetime(i.dispatched_at) <= datetime('now', '-3 days')
                THEN 1 ELSE 0 END) as overdue_count,
            SUM(CASE WHEN c.case_status = 'closed' THEN 1 ELSE 0 END) as closed_count,
            SUM(CASE WHEN c.case_status = 'assigned' THEN 1 ELSE 0 END) as assigned_count
        FROM incidents i
        LEFT JOIN cases c ON c.incident_id = i.id
        WHERE i.assigned_unit LIKE '事故队-%' AND i.assigned_unit != '事故队'
        GROUP BY i.assigned_unit
        ORDER BY i.assigned_unit
    """).fetchall()
    
    # 也统计接警直录案件
    direct_total = db.execute("""
        SELECT COUNT(*) as cnt,
               SUM(CASE WHEN case_status = 'closed' THEN 1 ELSE 0 END) as closed_count,
               SUM(CASE WHEN case_status = 'assigned' THEN 1 ELSE 0 END) as assigned_count
        FROM cases c
        JOIN users u ON c.created_by = u.id
        WHERE u.role = '事故队接警'
           AND (c.incident_id IS NULL OR c.incident_id = 0)
    """).fetchone()
    
    summary = []
    grand_total = 0
    grand_filed = 0
    grand_unfiled = 0
    grand_overdue = 0
    grand_closed = 0
    grand_assigned = 0
    
    for r in stats:
        d = dict(r)
        summary.append(d)
        grand_total += d['total_dispatched']
        grand_filed += d['filed_count']
        grand_unfiled += d['unfiled_count']
        grand_overdue += d['overdue_count']
        grand_closed += d['closed_count']
        grand_assigned += d['assigned_count']
    
    db.close()
    return render_template('reconcile_case_review.html',
        summary=summary,
        direct_total=dict(direct_total),
        grand_total=grand_total,
        grand_filed=grand_filed,
        grand_unfiled=grand_unfiled,
        grand_overdue=grand_overdue,
        grand_closed=grand_closed,
        grand_assigned=grand_assigned)
