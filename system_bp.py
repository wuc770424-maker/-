# system - 系统设置蓝图
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_file, current_app, abort
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import zipfile
import sqlite3
import os
import license_control

bp = Blueprint('system', __name__, template_folder='templates')

@bp.route('/system_stats')
def system_stats():
    """管理员系统综合统计分析页面"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin', 'reviewer')):
        return redirect(url_for('index'))

    db = get_db()
    now = datetime.date.today()

    # 时间维度筛选
    dim = request.args.get('dim', 'quarter')
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    
    if date_from and date_to:
        # 自定义时间段
        dim = 'custom'
        start_date = date_from
        end_date = date_to
        dim_label = f'{date_from} ~ {date_to}（自定义）'
    elif dim == 'day':
        start_date = now.isoformat()
        end_date = now.isoformat()
        dim_label = f'{now}（今日）'
    elif dim == 'week':
        weekday = now.weekday()
        start_date = (now - datetime.timedelta(days=weekday)).isoformat()
        end_date = now.isoformat()
        dim_label = f'{start_date} ~ {now}（本周）'
    elif dim == 'quarter':
        q_start_month = ((now.month - 1) // 3) * 3 + 1
        start_date = f'{now.year}-{q_start_month:02d}-01'
        end_date = now.isoformat()
        dim_label = f'{now.year}年第{q_start_month // 3 + 1}季度'
    elif dim == 'year':
        start_date = f'{now.year}-01-01'
        end_date = now.isoformat()
        dim_label = f'{now.year}年（全年）'
    else:  # month
        start_date = now.replace(day=1).isoformat()
        end_date = now.isoformat()
        dim_label = f'{now.year}年{now.month}月（本月）'

    # ========== 1. 全局概览数据 ==========
    total_cases = db.execute(
        "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)>=? AND date(created_at)<=?", (start_date, end_date)
    ).fetchone()['cnt']
    closed_cases = db.execute(
        "SELECT COUNT(*) as cnt FROM cases WHERE case_status='closed' AND date(created_at)>=? AND date(created_at)<=?", (start_date, end_date)
    ).fetchone()['cnt']
    archived_cases = db.execute(
        "SELECT COUNT(*) as cnt FROM cases WHERE case_status='archived' AND date(created_at)>=? AND date(created_at)<=?", (start_date, end_date)
    ).fetchone()['cnt']
    investigating_cases = db.execute(
        "SELECT COUNT(*) as cnt FROM cases WHERE case_status='under_investigation' AND date(created_at)>=? AND date(created_at)<=?", (start_date, end_date)
    ).fetchone()['cnt']
    done_cases = closed_cases + archived_cases
    closed_rate = round(done_cases / total_cases * 100, 1) if total_cases > 0 else 0

    # 总接警量
    total_incidents = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at)>=? AND date(received_at)<=?", (start_date, end_date)
    ).fetchone()['cnt']
    # 视频接警量
    video_incidents = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE source='video' AND date(received_at)>=? AND date(received_at)<=?", (start_date, end_date)
    ).fetchone()['cnt']
    # 待处理接警单
    pending_incidents = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE status='pending' AND date(received_at)>=? AND date(received_at)<=?", (start_date, end_date)
    ).fetchone()['cnt']

    # ========== 2. 事故类型分布 ==========
    type_stats = db.execute(
        "SELECT case_type, COUNT(*) as cnt FROM cases WHERE date(created_at)>=? AND date(created_at)<=? GROUP BY case_type ORDER BY cnt DESC",
        (start_date, end_date)
    ).fetchall()
    type_map = {
        'collision': '碰撞', 'property_damage': '财产损失', 'injury': '伤人',
        'fatality': '死亡', 'hit_and_run': '逃逸', 'pedestrian': '行人事故',
        'ebike': '电动车', 'scrape': '刮擦', 'rear_end': '追尾',
        'multi_vehicle': '多车碰撞', 'single_vehicle': '单车',
        'single': '单方事故', 'damage': '车辆受损', 'minor': '轻微事故',
        'unknown': '其他', 'other': '其他'
    }
    type_labels = [type_map.get(r['case_type'], r['case_type']) for r in type_stats]
    type_data = [r['cnt'] for r in type_stats]

    # ====== 电动车事故专项统计 ======
    ebike_total = db.execute('''
        SELECT COUNT(DISTINCT c.id) as cnt
        FROM cases c JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '电动自行车' OR p.vehicle_type = '共享单车')
          AND date(c.created_at) >= ? AND date(c.created_at) <= ?
    ''', (start_date, end_date)).fetchone()['cnt']

    ebike_closed = db.execute('''
        SELECT COUNT(DISTINCT c.id) as cnt
        FROM cases c JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '电动自行车' OR p.vehicle_type = '共享单车')
          AND c.case_status = 'closed' AND date(c.created_at) >= ? AND date(c.created_at) <= ?
    ''', (start_date, end_date)).fetchone()['cnt']

    ebike_archived = db.execute('''
        SELECT COUNT(DISTINCT c.id) as cnt
        FROM cases c JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '电动自行车' OR p.vehicle_type = '共享单车')
          AND c.case_status = 'archived' AND date(c.created_at) >= ? AND date(c.created_at) <= ?
    ''', (start_date, end_date)).fetchone()['cnt']

    ebike_investigating = db.execute('''
        SELECT COUNT(DISTINCT c.id) as cnt
        FROM cases c JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '电动自行车' OR p.vehicle_type = '共享单车')
          AND c.case_status = 'under_investigation' AND date(c.created_at) >= ? AND date(c.created_at) <= ?
    ''', (start_date, end_date)).fetchone()['cnt']

    ebike_done = ebike_closed + ebike_archived
    ebike_rate = round(ebike_done / ebike_total * 100, 1) if ebike_total > 0 else 0
    ebike_proportion = round(ebike_total / total_cases * 100, 1) if total_cases > 0 else 0

    # 电动车事故趋势（按 dim）
    ebike_trend = []
    if dim == 'day':
        for h in range(24):
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE (p.vehicle_type='电动自行车' OR p.vehicle_type='共享单车') "
                "AND date(c.created_at)=? AND strftime('%H',c.created_at)=?",
                (now.isoformat(), f'{h:02d}')
            ).fetchone()['cnt']
            ebike_trend.append({'label': f'{h}时', 'cnt': cnt})
    elif dim == 'week':
        weekday = now.weekday()
        for i in range(7):
            d = (now - datetime.timedelta(days=weekday)) + datetime.timedelta(days=i)
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE (p.vehicle_type='电动自行车' OR p.vehicle_type='共享单车') AND date(c.created_at)=?",
                (d.isoformat(),)
            ).fetchone()['cnt']
            ebike_trend.append({'label': f'{d.month}/{d.day}', 'cnt': cnt})
    elif dim == 'quarter':
        q_start = datetime.date(now.year, ((now.month - 1) // 3) * 3 + 1, 1)
        while q_start <= now:
            week_end = q_start + datetime.timedelta(days=6)
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE (p.vehicle_type='电动自行车' OR p.vehicle_type='共享单车') "
                "AND date(c.created_at)>=? AND date(c.created_at)<=?",
                (q_start.isoformat(), week_end.isoformat())
            ).fetchone()['cnt']
            ebike_trend.append({'label': f'{q_start.month}/{q_start.day}', 'cnt': cnt})
            q_start += datetime.timedelta(days=7)
    elif dim == 'year':
        for m in range(1, now.month + 1):
            m_start = f'{now.year}-{m:02d}-01'
            m_end = f'{now.year}-{m+1:02d}-01' if m < 12 else f'{now.year+1}-01-01'
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE (p.vehicle_type='电动自行车' OR p.vehicle_type='共享单车') "
                "AND date(c.created_at)>=? AND date(c.created_at)<?",
                (m_start, m_end)
            ).fetchone()['cnt']
            ebike_trend.append({'label': f'{m}月', 'cnt': cnt})
    else:  # month
        days_in_month = (now.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
        max_day = min(now.day, days_in_month.day)
        for i in range(1, max_day + 1):
            d = f'{now.year}-{now.month:02d}-{i:02d}'
            cnt = db.execute(
                "SELECT COUNT(DISTINCT c.id) as cnt FROM cases c JOIN parties p ON p.case_id = c.id "
                "WHERE (p.vehicle_type='电动自行车' OR p.vehicle_type='共享单车') AND date(c.created_at)=?",
                (d,)
            ).fetchone()['cnt']
            ebike_trend.append({'label': f'{i}', 'cnt': cnt})

    # 电动车事故类型分布
    ebike_type_stats = db.execute('''
        SELECT c.case_type, COUNT(DISTINCT c.id) as cnt
        FROM cases c JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '电动自行车' OR p.vehicle_type = '共享单车')
          AND date(c.created_at) >= ? AND date(c.created_at) <= ?
          AND c.case_type IS NOT NULL AND c.case_type != ''
        GROUP BY c.case_type
        ORDER BY cnt DESC
    ''', (start_date, end_date)).fetchall()

    # 电动车事故多发地点 TOP5
    ebike_location_stats = db.execute('''
        SELECT c.accident_location, COUNT(DISTINCT c.id) as cnt
        FROM cases c JOIN parties p ON p.case_id = c.id
        WHERE (p.vehicle_type = '电动自行车' OR p.vehicle_type = '共享单车')
          AND date(c.created_at) >= ? AND date(c.created_at) <= ?
          AND c.accident_location IS NOT NULL AND c.accident_location != ''
        GROUP BY c.accident_location
        ORDER BY cnt DESC
        LIMIT 5
    ''', (start_date, end_date)).fetchall()

    # ========== 3. 事故多发地点 TOP10 ==========
    location_stats = db.execute(
        "SELECT accident_location, COUNT(*) as cnt FROM cases WHERE date(created_at)>=? AND date(created_at)<=? GROUP BY accident_location ORDER BY cnt DESC LIMIT 10",
        (start_date, end_date)
    ).fetchall()
    loc_labels = [r['accident_location'] for r in location_stats]
    loc_data = [r['cnt'] for r in location_stats]

    # ========== 3.5 案件类型同比环比分析 ==========
    import calendar as _cal
    _sd = datetime.date.fromisoformat(start_date) if isinstance(start_date, str) else start_date

    # 计算上期（环比）和去年同期（同比）的日期范围
    # 环比：本月vs上月、本季vs上季、本年vs上年
    # 同比：本月vs去年同月、本季vs去年同季、本年vs前年
    def _period_range(sd, dim, now):
        """返回 (prev_start, prev_end, yoy_start, yoy_end)
        仅 month/quarter/year 维度有同比环比，day/week 返回全相同范围"""
        if dim == 'month':
            # 上月
            if sd.month == 1:
                prev_s = datetime.date(sd.year - 1, 12, 1)
            else:
                prev_s = datetime.date(sd.year, sd.month - 1, 1)
            prev_e = datetime.date(sd.year, sd.month, 1) - datetime.timedelta(days=1)
            # 去年同月
            yoy_s = datetime.date(sd.year - 1, sd.month, 1)
            yoy_e = datetime.date(sd.year - 1, sd.month, _cal.monthrange(sd.year - 1, sd.month)[1])
        elif dim == 'quarter':
            qm = ((sd.month - 1) // 3) * 3 + 1  # 本季首月
            # 上季
            if qm <= 3:
                prev_s = datetime.date(sd.year - 1, 10, 1)
            else:
                prev_s = datetime.date(sd.year, qm - 3, 1)
            prev_qm_end = prev_s.month + 2
            prev_e = datetime.date(prev_s.year, prev_qm_end, _cal.monthrange(prev_s.year, prev_qm_end)[1])
            # 去年同季
            yoy_s = datetime.date(sd.year - 1, qm, 1)
            yoy_e = datetime.date(sd.year - 1, qm + 2, _cal.monthrange(sd.year - 1, qm + 2)[1])
        elif dim == 'year':
            # 上年
            prev_s = datetime.date(sd.year - 1, 1, 1)
            prev_e = datetime.date(sd.year - 1, 12, 31)
            # 去年
            yoy_s = datetime.date(sd.year - 1, 1, 1)
            yoy_e = datetime.date(sd.year - 1, 12, 31)
        else:  # day / week — 不适用同比环比，返回与本期相同范围
            prev_s, prev_e = sd, now
            yoy_s, yoy_e = sd, now
        return prev_s, prev_e, yoy_s, yoy_e

    prev_start, prev_end, yoy_start, yoy_end = _period_range(_sd, dim, now)

    def _query_type_counts(start, end):
        rows = db.execute(
            "SELECT case_type, COUNT(*) as cnt FROM cases WHERE date(created_at) BETWEEN ? AND ? GROUP BY case_type",
            (start.isoformat(), end.isoformat())
        ).fetchall()
        return {r['case_type']: r['cnt'] for r in rows}

    cur_counts = _query_type_counts(_sd, now)
    prev_counts = _query_type_counts(prev_start, prev_end)
    yoy_counts = _query_type_counts(yoy_start, yoy_end)

    analysis_type_map = {
        'collision': '碰撞事故', 'property_damage': '财产损失', 'injury': '人员受伤',
        'fatality': '人员死亡', 'hit_and_run': '肇事逃逸', 'pedestrian': '行人事故',
        'ebike': '电动车事故', 'multi_vehicle': '多车事故', 'single_vehicle': '单车事故',
        'drunk_driving': '酒驾事故', 'unknown': '其他'
    }

    type_analysis = []
    for eng_key, cn_name in analysis_type_map.items():
        c = cur_counts.get(eng_key, 0)
        p = prev_counts.get(eng_key, 0)
        y = yoy_counts.get(eng_key, 0)
        qoq_rate = round((c - p) / p * 100, 1) if p > 0 else (100.0 if c > 0 else 0.0)
        yoy_rate = round((c - y) / y * 100, 1) if y > 0 else (100.0 if c > 0 else 0.0)
        if c > 0 or p > 0 or y > 0:
            type_analysis.append({
                'key': eng_key, 'name': cn_name, 'current': c,
                'prev': p, 'yoy': y,
                'qoq_change': c - p, 'qoq_rate': qoq_rate,
                'yoy_change': c - y, 'yoy_rate': yoy_rate,
            })

    # 同比环比日期标签（传给模板展示）
    if dim == 'month':
        prev_label = f'{prev_start.year}年{prev_start.month}月'
        yoy_label = f'{yoy_start.year}年{yoy_start.month}月'
    elif dim == 'quarter':
        prev_label = f'{prev_start.year}年第{(prev_start.month - 1) // 3 + 1}季度'
        yoy_label = f'{yoy_start.year}年第{(yoy_start.month - 1) // 3 + 1}季度'
    elif dim == 'year':
        prev_label = f'{prev_start.year}年'
        yoy_label = f'{yoy_start.year}年'
    else:  # day / week
        prev_label = ''
        yoy_label = ''

    # ========== 4. 各单位案件统计（中队、机动队、办案组） ==========
    # 固定单位顺序：一中队~四中队、机动队、三组~九组+追逃+自报
    valid_units = [
        '一中队', '二中队', '三中队', '四中队', '机动队',
        '事故队-办案一组', '事故队-办案二组', '事故队-办案三组', '事故队-办案四组',
        '事故队-办案五组', '事故队-办案六组', '事故队-办案七组', '事故队-办案八组',
        '视频快处'
    ]
    # 逐个单位统计案件数据
    unit_names = []
    unit_totals = []
    unit_closed = []
    unit_archived = []
    unit_investigating = []
    unit_rate_data = []

    for unit in valid_units:
        if unit == '视频快处':
            # 视频快处从 incidents 表统计
            row = db.execute('''
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN status='closed' THEN 1 ELSE 0 END) as closed_cnt,
                    0 as archived_cnt,
                    0 as investigating_cnt
                FROM incidents
                WHERE source='video' AND date(received_at) >= ? AND date(received_at) <= ?
            ''', (start_date, end_date)).fetchone()
        else:
            row = db.execute('''
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN case_status='closed' THEN 1 ELSE 0 END) as closed_cnt,
                    SUM(CASE WHEN case_status='archived' THEN 1 ELSE 0 END) as archived_cnt,
                    SUM(CASE WHEN case_status='under_investigation' THEN 1 ELSE 0 END) as investigating_cnt
                FROM cases
                WHERE date(created_at) >= ? AND date(created_at) <= ?
                  AND officer_name IN (SELECT username FROM users WHERE unit = ?)
            ''', (start_date, end_date, unit)).fetchone()

        total = row['total'] or 0
        closed_cnt = row['closed_cnt'] or 0
        archived_cnt = row['archived_cnt'] or 0
        investigating_cnt = row['investigating_cnt'] or 0
        done = closed_cnt + archived_cnt
        rate = round(done / total * 100, 1) if total > 0 else 0

        unit_names.append(unit)
        unit_totals.append(total)
        unit_closed.append(closed_cnt)
        unit_archived.append(archived_cnt)
        unit_investigating.append(investigating_cnt)
        unit_rate_data.append({'unit': unit, 'rate': rate, 'total': total, 'done': done})

    # ========== 6. 案件趋势 ==========
    trend = []
    if dim == 'day':
        for h in range(24):
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)=? AND strftime('%H',created_at)=?",
                (now.isoformat(), f'{h:02d}')
            ).fetchone()['cnt']
            trend.append({'label': f'{h}时', 'cnt': cnt})
        trend_label = '时'
    elif dim == 'week':
        weekday = now.weekday()
        for i in range(7):
            d = (now - datetime.timedelta(days=weekday)) + datetime.timedelta(days=i)
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)=?", (d.isoformat(),)
            ).fetchone()['cnt']
            trend.append({'label': f'{d.month}/{d.day}', 'cnt': cnt})
        trend_label = '日'
    elif dim == 'quarter':
        trend_label = '周'
        q_start = datetime.date(now.year, ((now.month - 1) // 3) * 3 + 1, 1)
        while q_start <= now:
            week_end = q_start + datetime.timedelta(days=6)
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)>=? AND date(created_at)<=?",
                (q_start.isoformat(), week_end.isoformat())
            ).fetchone()['cnt']
            trend.append({'label': f'{q_start.month}/{q_start.day}', 'cnt': cnt})
            q_start += datetime.timedelta(days=7)
    elif dim == 'year':
        trend_label = '月'
        for m in range(1, now.month + 1):
            m_start = f'{now.year}-{m:02d}-01'
            m_end = f'{now.year}-{m+1:02d}-01' if m < 12 else f'{now.year+1}-01-01'
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)>=? AND date(created_at)<?",
                (m_start, m_end)
            ).fetchone()['cnt']
            trend.append({'label': f'{m}月', 'cnt': cnt})
    else:
        trend_label = '日'
        days_in_month = (now.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
        max_day = min(now.day, days_in_month.day)
        for i in range(1, max_day + 1):
            d = f'{now.year}-{now.month:02d}-{i:02d}'
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM cases WHERE date(created_at)=?", (d,)
            ).fetchone()['cnt']
            trend.append({'label': f'{i}', 'cnt': cnt})

    # ========== 7. 接警量趋势 ==========
    incident_trend = []
    if dim == 'year':
        for m in range(1, now.month + 1):
            m_start = f'{now.year}-{m:02d}-01'
            m_end = f'{now.year}-{m+1:02d}-01' if m < 12 else f'{now.year+1}-01-01'
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at)>=? AND date(received_at)<?",
                (m_start, m_end)
            ).fetchone()['cnt']
            incident_trend.append({'label': f'{m}月', 'cnt': cnt})
    elif dim == 'quarter':
        trend_label_inc = '周'
        q_start = datetime.date(now.year, ((now.month - 1) // 3) * 3 + 1, 1)
        while q_start <= now:
            week_end = q_start + datetime.timedelta(days=6)
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at)>=? AND date(received_at)<=?",
                (q_start.isoformat(), week_end.isoformat())
            ).fetchone()['cnt']
            incident_trend.append({'label': f'{q_start.month}/{q_start.day}', 'cnt': cnt})
            q_start += datetime.timedelta(days=7)
    elif dim == 'week':
        weekday = now.weekday()
        for i in range(7):
            d = (now - datetime.timedelta(days=weekday)) + datetime.timedelta(days=i)
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at)=?", (d.isoformat(),)
            ).fetchone()['cnt']
            incident_trend.append({'label': f'{d.month}/{d.day}', 'cnt': cnt})
    else:
        days_in_month = (now.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
        max_day = min(now.day, days_in_month.day)
        for i in range(1, max_day + 1):
            d = f'{now.year}-{now.month:02d}-{i:02d}'
            cnt = db.execute(
                "SELECT COUNT(*) as cnt FROM incidents WHERE date(received_at)=?", (d,)
            ).fetchone()['cnt']
            incident_trend.append({'label': f'{i}', 'cnt': cnt})

    # 全部时间总量
    total_cases_all = db.execute("SELECT COUNT(*) as cnt FROM cases").fetchone()['cnt']
    total_incidents_all = db.execute("SELECT COUNT(*) as cnt FROM incidents").fetchone()['cnt']

    

    return render_template('system_stats.html',
        dim=dim, dim_label=dim_label, date_from=date_from, date_to=date_to, end_date=end_date,
        total_cases=total_cases, closed_cases=closed_cases, archived_cases=archived_cases,
        investigating_cases=investigating_cases, done_cases=done_cases, closed_rate=closed_rate,
        total_incidents=total_incidents, video_incidents=video_incidents, pending_incidents=pending_incidents,
        total_cases_all=total_cases_all, total_incidents_all=total_incidents_all,
        type_labels=type_labels, type_data=type_data,
        loc_labels=loc_labels, loc_data=loc_data,
        unit_names=unit_names, unit_totals=unit_totals,
        unit_closed=unit_closed, unit_archived=unit_archived, unit_investigating=unit_investigating,
        unit_rate_data=unit_rate_data,
        trend=trend, trend_label=trend_label,
        incident_trend=incident_trend,
        type_analysis=type_analysis, prev_label=prev_label, yoy_label=yoy_label,
        ebike_total=ebike_total, ebike_closed=ebike_closed, ebike_archived=ebike_archived,
        ebike_investigating=ebike_investigating,
        ebike_rate=ebike_rate, ebike_proportion=ebike_proportion,
        ebike_trend=ebike_trend,
        ebike_type_stats=[{'type': r['case_type'], 'cnt': r['cnt']} for r in ebike_type_stats],
        ebike_location_stats=[{'location': r['accident_location'], 'cnt': r['cnt']} for r in ebike_location_stats],
    )

# ==================== 系统设置 ====================

@bp.route('/backup/download/<filename>')
def backup_download(filename):
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backups')
    safe_name = os.path.basename(filename)
    filepath = os.path.join(backup_dir, safe_name)
    if not filepath.startswith(os.path.abspath(backup_dir) + os.sep) or not os.path.exists(filepath):
        abort(404)
    return send_file(filepath, as_attachment=True)


@bp.route('/system_settings', methods=['GET', 'POST'])
def system_settings():
    """系统设置页面"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))

    db = get_db()
    msg = ''
    msg_type = ''

    # 处理各项操作
    if request.method == 'POST':
        action = request.form.get('action', '')

        if action == 'backup':
            # 完整备份（数据库 + 上传文件）
            import zipfile
            from datetime import datetime
            backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backups')
            os.makedirs(backup_dir, exist_ok=True)
            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_file = os.path.join(backup_dir, f'backup_{ts}.zip')
            
            with zipfile.ZipFile(backup_file, 'w', zipfile.ZIP_DEFLATED) as zf:
                # 数据库
                if os.path.exists('cases.db'):
                    zf.write('cases.db')
                # 上传文件
                if os.path.exists('uploads'):
                    for root, dirs, files in os.walk('uploads'):
                        for fn in files:
                            fp = os.path.join(root, fn)
                            zf.write(fp, os.path.relpath(fp, '.'))
            
            db.execute('INSERT INTO logs (user_id, action, message) VALUES (?,?,?)',
                (session.get('user_id'), '数据备份', f'完整备份: backup_{ts}.zip'))
            db.commit()
            msg = f'完整备份已创建：backups/backup_{ts}.zip'
            msg_type = 'success'

        elif action == 'transfer':
            # 人员跨组调动
            user_id = request.form.get('user_id', type=int)
            new_unit = request.form.get('new_unit', '').strip()
            if user_id and new_unit:
                old_unit = db.execute('SELECT unit FROM users WHERE id=?', (user_id,)).fetchone()
                old_unit = old_unit['unit'] if old_unit else ''
                username = db.execute('SELECT username FROM users WHERE id=?', (user_id,)).fetchone()
                username = username['username'] if username else f'ID:{user_id}'
                db.execute('UPDATE users SET unit=? WHERE id=?', (new_unit, user_id))
                db.commit()
                db.execute('INSERT INTO logs (user_id, action, message) VALUES (?,?,?)',
                    (session.get('user_id'), '人员调动', f'{username}: {old_unit}→{new_unit}'))
                db.commit()
                msg = f'人员已调动至 {new_unit}'
                msg_type = 'success'

        elif action == 'cleanup':
            # 清理无效数据：无关联案件的接警单（已结案且超过30天）
            from datetime import timedelta
            cutoff = (datetime.now() - timedelta(days=30)).isoformat()
            result = db.execute(
                "DELETE FROM incidents WHERE status='case_created' AND date(created_at)<? "
                "AND id NOT IN (SELECT DISTINCT incident_id FROM cases WHERE incident_id IS NOT NULL)",
                (cutoff,)
            )
            db.commit()
            db.execute('INSERT INTO logs (user_id, action, message) VALUES (?,?,?)',
                (session.get('user_id'), '数据清理', f'清理了 {result.rowcount} 条无效接警单'))
            db.commit()
            msg = f'已清理 {result.rowcount} 条无效接警单记录'
            msg_type = 'success'

        elif action == 'optimize':
            # 数据库优化
            db.execute('VACUUM')
            db.execute('ANALYZE')
            db.execute('INSERT INTO logs (user_id, action, message) VALUES (?,?,?)',
                (session.get('user_id'), '数据库优化', 'VACUUM + ANALYZE'))
            db.commit()
            msg = '数据库已优化（VACUUM + ANALYZE 完成）'
            msg_type = 'success'
            db = get_db()

        elif action == 'update_title':
            # 更新系统标题
            new_title = request.form.get('system_title', '').strip()
            if new_title:
                with open('system_title.txt', 'w', encoding='utf-8') as f:
                    f.write(new_title)
                db.execute('INSERT INTO logs (user_id, action, message) VALUES (?,?,?)',
                    (session.get('user_id'), '系统设置', f'更新系统标题为: {new_title}'))
                db.commit()
                msg = '系统标题已更新'
                msg_type = 'success'

        elif action == 'export_logs':
            # 导出操作日志
            import csv
            from flask import Response
            logs = db.execute('SELECT l.id, l.user_id, u.username, l.action, l.message, l.created_at FROM logs l LEFT JOIN users u ON l.user_id=u.id ORDER BY l.id DESC').fetchall()
            output = '\ufeff'  # UTF-8 BOM
            output += '序号,操作人,操作类型,操作详情,操作时间\n'
            for row in logs:
                output += f'{row["id"]},{row["username"] or ""},{row["action"]},{row["message"]},{row["created_at"]}\n'
            return Response(
                output.encode('utf-8-sig'),
                mimetype='text/csv; charset=utf-8',
                headers={'Content-Disposition': 'attachment; filename=operation_logs.csv'}
            )

    # 读取系统标题
    system_title = '江汉区交通大队案件管理系统'
    if os.path.exists('system_title.txt'):
        with open('system_title.txt', 'r', encoding='utf-8') as f:
            system_title = f.read().strip()

    # 人员列表（用于调动）
    all_officers = db.execute(
        """SELECT id, username, unit, role FROM users WHERE role IN ('officer','dispatcher','clerk') ORDER BY CASE unit
            WHEN '一中队' THEN 1 WHEN '二中队' THEN 2 WHEN '三中队' THEN 3 WHEN '四中队' THEN 4
            WHEN '机动队' THEN 5 WHEN '事故队' THEN 6
            WHEN '事故队-办案一组' THEN 7 WHEN '事故队-办案二组' THEN 8 WHEN '事故队-办案三组' THEN 9 WHEN '事故队-办案四组' THEN 10
            WHEN '事故队-办案五组' THEN 11 WHEN '事故队-办案六组' THEN 12 WHEN '事故队-办案七组' THEN 13 WHEN '事故队-办案八组' THEN 14
            ELSE 99 END, username"""
    ).fetchall()

    # 备份文件列表
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backups')
    backups = []
    if os.path.exists(backup_dir):
        backups = sorted(os.listdir(backup_dir), reverse=True)

    # 数据库统计信息
    license_status = license_control.status(current_app)

    db_size = os.path.getsize('cases.db') if os.path.exists('cases.db') else 0
    case_cnt = db.execute('SELECT COUNT(*) as cnt FROM cases').fetchone()['cnt']
    user_cnt = db.execute('SELECT COUNT(*) as cnt FROM users').fetchone()['cnt']
    inc_cnt = db.execute('SELECT COUNT(*) as cnt FROM incidents').fetchone()['cnt']

    

    # 系统操作日志（最近50条）
    logs = db.execute('SELECT l.*, u.username FROM logs l LEFT JOIN users u ON l.user_id=u.id ORDER BY l.id DESC LIMIT 50').fetchall()

    return render_template('system_settings.html',
        msg=msg, msg_type=msg_type,
        system_title=system_title,
        all_officers=all_officers,
        backups=backups,
        db_size=db_size,
        case_cnt=case_cnt,
        user_cnt=user_cnt,
        inc_cnt=inc_cnt,
        logs=logs,
        license_status=license_status,
    )

# ==================== 接警单（指挥平台 / 视频快处）====================


@bp.route("/operation_logs")
def operation_logs():
    """??????"""
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    if not require_role(("admin",)):
        return redirect(url_for("index"))

    db = get_db()
    page = request.args.get("page", 1, type=int)
    per_page = 50

    total = db.execute("SELECT COUNT(*) as cnt FROM logs").fetchone()["cnt"]
    logs = db.execute("SELECT l.*, u.username FROM logs l LEFT JOIN users u ON l.user_id=u.id ORDER BY l.id DESC LIMIT ? OFFSET ?",
        (per_page, (page-1)*per_page)).fetchall()

    total_pages = max(1, (total + per_page - 1) // per_page)

    return render_template("operation_logs.html",
        logs=logs, page=page, total_pages=total_pages, total=total)



