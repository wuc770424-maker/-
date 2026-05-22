from flask import Blueprint, render_template, request
from db import get_db
from datetime import datetime, timedelta

bp = Blueprint('reconcile', __name__, url_prefix='/reconcile')

def parse_dt(s):
    if not s:
        return None
    s = s.replace('Z', '+00:00')
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S.%f'):
        try:
            return datetime.strptime(s[:19], fmt.replace('%f', '').replace('T', ' '))
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None

def build_periods(dim):
    now = datetime.now()
    periods = []
    if dim == 'week':
        days = 7
    elif dim == '15d':
        days = 15
    else:
        days = 30
    for i in range(days - 1, -1, -1):
        d = now - timedelta(days=i)
        periods.append({
            'label': d.strftime('%m-%d'),
            'start': d.replace(hour=0, minute=0, second=0, microsecond=0),
            'end': d.replace(hour=23, minute=59, second=59, microsecond=999999),
        })
    return periods

@bp.route('/')
def reconcile_index():
    """指挥中心对账：每天派发给各单位的接警数、结案数、中队转事故队数"""
    from flask import session, redirect, url_for
    from auth import require_role
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin', 'dispatcher', 'command')):
        return redirect(url_for('index'))

    dim = request.args.get('dim', 'day')
    periods = build_periods(dim)
    db = get_db()

    all_units = ['一中队', '二中队', '三中队', '四中队', '机动队', '事故队']
    rows = []
    for period in periods:
        fmt_start = period['start'].strftime('%Y-%m-%dT%H:%M:%S')
        fmt_end = period['end'].strftime('%Y-%m-%dT%H:%M:%S')
        unit_data = {}
        for unit in all_units:
            dispatched = db.execute(
                'SELECT COUNT(*) as cnt FROM incidents WHERE source="command" AND assigned_unit=? AND received_at >= ? AND received_at <= ?',
                (unit, fmt_start, fmt_end)
            ).fetchone()['cnt']
            closed = db.execute(
                'SELECT COUNT(DISTINCT i.id) as cnt FROM incidents i JOIN cases c ON c.incident_id=i.id WHERE i.source="command" AND i.assigned_unit=? AND c.case_status="closed" AND i.received_at >= ? AND i.received_at <= ?',
                (unit, fmt_start, fmt_end)
            ).fetchone()['cnt']
            transferred = db.execute(
                'SELECT COUNT(*) as cnt FROM incidents WHERE source="command" AND assigned_unit=? AND (status="forwarded" OR status="returned") AND received_at >= ? AND received_at <= ?',
                (unit, fmt_start, fmt_end)
            ).fetchone()['cnt']
            diff = dispatched - closed
            unit_data[unit] = {
                'dispatched': dispatched,
                'closed': closed,
                'transferred': transferred,
                'diff': diff,
            }
        rows.append({'period': period['label'], 'units': unit_data})

    db.close()
    return render_template('reconcile.html', rows=rows, dim=dim, all_units=all_units)
