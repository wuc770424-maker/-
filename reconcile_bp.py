from flask import Blueprint, render_template, request
from db import get_db
from datetime import datetime, timedelta

bp = Blueprint('reconcile', __name__, url_prefix='/reconcile')


def parse_dt(s):
    """兼容多种日期格式转 datetime"""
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
    """根据维度（week/15d/day）生成以天为单位的时间段列表"""
    now = datetime.now()
    periods = []

    if dim == 'week':
        days = 7
    elif dim == '15d':
        days = 15
    else:  # dim == 'day' (近30天)
        days = 30

    for i in range(days - 1, -1, -1):
        d = now - timedelta(days=i)
        periods.append({
            'label': d.strftime('%m-%d'),
            'start': d.replace(hour=0, minute=0, second=0, microsecond=0),
            'end': d.replace(hour=23, minute=59, second=59, microsecond=999999),
        })

    return periods


def _pending_with_duration(rows):
    """为接警单列表附加 dispatch_duration 字段"""
    now_dt = datetime.now()
    result = []
    for row in rows:
        inc = dict(row)
        recv = parse_dt(inc.get('received_at') or '')
        if recv:
            inc['dispatch_duration'] = round((now_dt - recv).total_seconds() / 3600, 1)
        else:
            inc['dispatch_duration'] = None
        result.append(inc)
    return result


@bp.route('/')
def reconcile_index():
    """警情对账页面"""
    from flask import session, redirect, url_for
    from auth import require_role
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin', 'dispatcher', 'command')):
        return redirect(url_for('index'))

    dim = request.args.get('dim', 'day')
    periods = build_periods(dim)
    rows = []
    db = get_db()

    for period in periods:
        fmt_start = period['start'].strftime('%Y-%m-%dT%H:%M:%S')
        fmt_end = period['end'].strftime('%Y-%m-%dT%H:%M:%S')

        # ① 接警数：指挥平台接收的接警单
        cmd_recv = db.execute(
            "SELECT COUNT(*) as cnt FROM incidents WHERE source='command' AND assigned_unit LIKE '\u4e8b\u6545\u961f%' AND received_at >= ? AND received_at <= ?",
            (fmt_start, fmt_end)
        ).fetchone()['cnt']

        # ② 派警数：已派发的接警单（dispatched_to IS NOT NULL）
        cmd_dispatched = db.execute(
            "SELECT COUNT(*) as cnt FROM incidents WHERE source='command' AND assigned_unit LIKE '\u4e8b\u6545\u961f%' AND dispatched_to IS NOT NULL AND received_at >= ? AND received_at <= ?",
            (fmt_start, fmt_end)
        ).fetchone()['cnt']

        # ③ 建案数：已转为案件的接警单
        cmd_built_row = db.execute(
            """SELECT COUNT(DISTINCT i.id) as cnt
                 FROM incidents i
                 JOIN cases c ON c.incident_id = i.id
                WHERE i.source='command' AND assigned_unit LIKE '\u4e8b\u6545\u961f%' AND i.received_at >= ? AND i.received_at <= ?""",
            (fmt_start, fmt_end)
        ).fetchone()
        cmd_built = cmd_built_row['cnt'] if cmd_built_row else 0

        # ④ 结案数：已结案的案件
        cmd_closed_row = db.execute(
            """SELECT COUNT(DISTINCT i.id) as cnt
                 FROM incidents i
                 JOIN cases c ON c.incident_id = i.id
                WHERE i.source='command' AND assigned_unit LIKE '\u4e8b\u6545\u961f%' AND c.case_status='closed'
                  AND i.received_at >= ? AND i.received_at <= ?""",
            (fmt_start, fmt_end)
        ).fetchone()
        cmd_closed = cmd_closed_row['cnt'] if cmd_closed_row else 0

        # 差异 = 接警数 - 建案数（未建案的接警单）
        cmd_diff = cmd_recv - cmd_built

        # 未建案接警单详情
        cmd_pending_rows = db.execute(
            """SELECT i.*, u.unit as dispatched_group_name
                 FROM incidents i
                 LEFT JOIN cases c ON c.incident_id = i.id
                 LEFT JOIN users u ON i.dispatched_to = u.id
                WHERE i.source='command' AND i.assigned_unit LIKE '事故队%' AND i.received_at >= ? AND i.received_at <= ?
                  AND c.id IS NULL
                ORDER BY i.received_at DESC""",
            (fmt_start, fmt_end)
        ).fetchall()
        cmd_pending = _pending_with_duration(cmd_pending_rows)

        # 调度员接警数（指挥中心派发给调度员处理的接警单）
        dispatcher_rows = db.execute("""
            SELECT u.username, COUNT(DISTINCT il.incident_id) as cnt
            FROM incident_logs il
            JOIN users u ON il.operator_id = u.id
            WHERE u.role = 'dispatcher'
              AND il.action IN ('派发', '改派民警', '转派')
              AND REPLACE(il.created_at, 'T', ' ') >= REPLACE(?, 'T', ' ') AND REPLACE(il.created_at, 'T', ' ') <= REPLACE(?, 'T', ' ')
            GROUP BY u.username
            ORDER BY cnt DESC
        """, (fmt_start, fmt_end)).fetchall()
        dispatcher_stats = [{'name': r['username'], 'cnt': r['cnt']} for r in dispatcher_rows]

        # 各组建案/结案统计
        unit_groups = ['办案一组','办案二组','办案三组','办案四组',
                       '办案五组','办案六组','办案七组','办案八组']
        unit_stats = []
        for unit in unit_groups:
            members = db.execute("SELECT username FROM users WHERE unit=?", (unit,)).fetchall()
            names = [m['username'] for m in members]
            if not names:
                unit_stats.append({'unit': unit, 'created': 0, 'closed': 0})
                continue
            ph = ','.join('?' for _ in names)
            created = db.execute(
                f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({ph}) AND date(created_at)>=? AND date(created_at)<=?",
                (*names, fmt_start[:10], fmt_end[:10])
            ).fetchone()['cnt']
            closed = db.execute(
                f"SELECT COUNT(*) as cnt FROM cases WHERE officer_name IN ({ph}) AND case_status='closed' AND date(created_at)>=? AND date(created_at)<=?",
                (*names, fmt_start[:10], fmt_end[:10])
            ).fetchone()['cnt']
            unit_stats.append({'unit': unit, 'created': created, 'closed': closed})

        rows.append({
            'period': period['label'],
            'cmd_recv': cmd_recv,
            'cmd_dispatched': cmd_dispatched,
            'cmd_built': cmd_built,
            'cmd_closed': cmd_closed,
            'cmd_diff': cmd_diff,
            'cmd_pending': cmd_pending,
            'dispatcher_stats': dispatcher_stats,
            'unit_stats': unit_stats,
        })

    db.close()
    return render_template('reconcile.html', rows=rows, dim=dim)

