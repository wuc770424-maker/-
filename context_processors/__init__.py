"""
context_processors/__init__.py - 模板上下文处理器
向所有模板注入公共变量和类型映射
"""

from flask import session
from db import get_db

# 统一的案件类型中英文映射
INCIDENT_TYPE_MAP = {
    'collision': '碰撞事故',
    'rear_end': '追尾事故',
    'scrape': '剐蹭事故',
    'pedestrian': '行人事故',
    'property_damage': '财产损失事故',
    'injury': '伤人事故',
    'fatality': '死亡事故',
    'multi_vehicle': '多车碰撞事故',
    'single_vehicle': '单车事故',
    'hit_and_run': '逃逸事故',
    'drunk_driving': '饮酒驾车事故',
    'ebike': '电动车事故',
    'other': '其他',
}

# 案件状态中英文映射
CASE_STATUS_MAP = {
    'draft': '草稿',
    'pending': '待处理',
    'under_investigation': '调查中',
    'assigned': '已定责',
    'closed': '已结案',
    'submitted': '待审核',
    'approved': '已批准',
    'rejected': '已驳回',
}

# 接警单状态中英文映射
INCIDENT_STATUS_MAP = {
    'pending': '待处理',
    'dispatched': '已派警',
    'unit_assigned': '已派民警',
    'accepted': '已接单',
    'returned': '已退回',
    'closed': '已办结',
}


def inject_pending_count():
    """向所有模板注入待审数量 + 超时提醒 + 接警预警（连接由 teardown 自动关闭）"""
    defaults = dict(
        pending_request_count=0, stale_case_count=0,
        officer_pending_count=0, incident_pending_count=0,
        dispatch_pending_count=0, my_dispatch_count=0,
        returned_count=0, closed_review_count=0,
        case_review_pending_count=0,
        type_map=INCIDENT_TYPE_MAP,
        case_status_map=CASE_STATUS_MAP,
        incident_status_map=INCIDENT_STATUS_MAP,
    )
    if not session.get('logged_in'):
        return defaults

    role = session.get('role', '')
    try:
        db = get_db()

        # 一次性获取通用统计
        row = db.execute('''
            SELECT
              (SELECT COUNT(*) FROM modification_requests WHERE status='pending') as mod_pending,
              (SELECT COUNT(*) FROM cases WHERE case_status='pending' AND date(created_at)<=date('now','-7 days')) as stale,
              (SELECT COUNT(*) FROM incidents WHERE status='pending' AND datetime(received_at)<=datetime('now','-48 hours')) as incident_pending,
              (SELECT COUNT(*) FROM incidents WHERE status='dispatched' AND datetime(dispatched_at)<=datetime('now','-24 hours')) as dispatch_pending,
              (SELECT COUNT(*) FROM incidents WHERE status='returned') as returned,
              (SELECT COUNT(DISTINCT c.id) FROM cases c JOIN modification_requests r ON r.case_id=c.id WHERE c.case_status='closed' AND r.status='pending') as closed_review,
              (SELECT COUNT(*) FROM case_review_requests WHERE status='pending') as case_review
        ''').fetchone()

        if role in ('reviewer', 'admin', 'command', 'dispatcher'):
            defaults['pending_request_count'] = row['mod_pending']

        defaults['stale_case_count'] = row['stale']

        if role in ('command', 'dispatcher', 'admin'):
            defaults['incident_pending_count'] = row['incident_pending']
        if role in ('dispatcher', 'admin'):
            defaults['dispatch_pending_count'] = row['dispatch_pending']
        if role in ('command', 'admin', 'reviewer'):
            defaults['returned_count'] = row['returned']
        if role in ('dispatcher', 'officer', 'command', 'reviewer', 'admin', 'clerk', 'video_officer'):
            defaults['closed_review_count'] = row['closed_review']
        if role in ('dispatcher', 'admin'):
            defaults['case_review_pending_count'] = row['case_review']

        # 角色专用查询
        if role == 'dispatcher':
            u = db.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
            unit = u['unit'] if u and u['unit'] else ''
            if unit:
                r2 = db.execute('SELECT COUNT(*) as cnt FROM incidents WHERE assigned_unit=? AND status="unit_assigned"', (unit,)).fetchone()
                defaults['my_dispatch_count'] = r2['cnt'] if r2 else 0

        if role == 'officer':
            r3 = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE dispatched_to=? AND status='dispatched'",
                (session['user_id'],)
            ).fetchone()
            defaults['officer_pending_count'] = r3['cnt'] if r3 else 0

    except Exception:
        pass

    return defaults
