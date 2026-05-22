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
