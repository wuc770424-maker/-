#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
交通事故案件管理系统 - Web 应用入口
作者：OpenClaw 助手
"""

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file
import os
import datetime
import hashlib
import re
import json
import secrets
import sqlite3
import logging

import config
from db import get_db, init_app
import license_control

app = Flask(__name__)
app.config.from_object('config')
app.secret_key = config.SECRET_KEY
app.jinja_env.auto_reload = True
init_app(app)

# 确保上传目录存在（如果已存在则跳过，避免权限问题）
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    try:
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    except PermissionError:
        pass  # 目录可能已被其他进程创建


@app.before_request
def enforce_license():
    endpoint = request.endpoint or ''
    if endpoint in ('license_page', 'static') or endpoint.startswith('static'):
        return None

    try:
        lic = license_control.status(app)
    except Exception:
        return redirect(url_for('license_page'))

    if lic['is_expired'] or lic['expires_today']:
        return redirect(url_for('license_page'))
    return None


@app.route('/license', methods=['GET', 'POST'])
def license_page():
    lic = license_control.status(app)
    error = None
    if request.method == 'POST':
        key = request.form.get('license_key', '').strip()
        _, error = license_control.activate(app, key)
        if not error:
            flash('授权密钥已激活，系统可继续使用。', 'success')
            return redirect(url_for('index'))
    return render_template('license.html', license_status=lic, error=error)


@app.context_processor
def inject_globals():
    # 类型中文映射，所有模板可用
    type_map = {
        'collision': '碰撞事故',
        'property_damage': '财产损失',
        'injury': '伤人事故',
        'fatality': '死亡事故',
        'multi_vehicle': '多车碰撞事故',
        'single_vehicle': '单车事故',
        'pedestrian': '行人事故',
        'hit_and_run': '逃逸事故',
        'drunk_driving': '饮酒驾车',
        'ebike': '电动车事故',
        'rear_end': '追尾事故',
        'scrape': '刮擦事故',
        'damage': '车辆受损',
        'single': '单方事故',
        'minor': '轻微事故',
        'unknown': '其他',
        'other': '其他',
    }

    defaults = dict(pending_request_count=0, stale_case_count=0,
                    officer_pending_count=0, incident_pending_count=0,
                    dispatch_pending_count=0, my_dispatch_count=0,
                    returned_count=0, closed_review_count=0,
                    case_review_pending_count=0,
                    app_version=app.config.get('APP_VERSION', 'CASE1.7'))
    try:
        defaults['license_status'] = license_control.status(app)
    except Exception:
        defaults['license_status'] = None
    if not session.get('logged_in'):
        return defaults

    role = session.get('role', '')
    try:
        db = get_db()
        # ========== 一次性获取通用统计（不依赖角色） ==========
        row = db.execute('''
            SELECT
              (SELECT COUNT(*) FROM modification_requests WHERE status='pending') as mod_pending,
              (SELECT COUNT(*) FROM cases WHERE case_status='under_investigation' AND date(created_at)<=date('now','-7 days')) as stale,
              (SELECT COUNT(*) FROM incidents WHERE status='pending' AND datetime(received_at)<=datetime('now','-48 hours')) as incident_pending,
              (SELECT COUNT(*) FROM incidents WHERE status='dispatched' AND datetime(dispatched_at)<=datetime('now','-24 hours')) as dispatch_pending,
              (SELECT COUNT(*) FROM incidents WHERE status='returned') as returned,
              (SELECT COUNT(DISTINCT c.id) FROM cases c JOIN modification_requests r ON r.case_id=c.id WHERE c.case_status='closed' AND r.status='pending') as closed_review,
              (SELECT COUNT(*) FROM case_review_requests WHERE status='pending') as case_review
        ''').fetchone()

        # 修改申请数（按角色过滤可见性）
        if role in ('reviewer', 'admin', 'command', 'dispatcher', '事故队审核'):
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
        if role in ('dispatcher', 'admin', '事故队审核'):
            defaults['case_review_pending_count'] = row['case_review']

        # ========== 角色专用查询 ==========
        if role == 'dispatcher':
            u = db.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
            unit = u['unit'] if u and u['unit'] else ''
            if unit:
                r2 = db.execute('SELECT COUNT(*) as cnt FROM incidents WHERE assigned_unit=? AND status="unit_assigned"', (unit,)).fetchone()
                defaults['my_dispatch_count'] = r2['cnt'] if r2 else 0

        if role == 'officer':
            my_unit = session.get('unit', '')
            if my_unit.startswith('事故队-'):
                r3 = db.execute(
                    "SELECT COUNT(*) as cnt FROM incidents WHERE (dispatched_to=? OR (dispatched_to IS NULL AND dispatched_unit=?)) AND status='dispatched'",
                    (session['user_id'], my_unit)
                ).fetchone()
            else:
                r3 = db.execute(
                    "SELECT COUNT(*) as cnt FROM incidents WHERE dispatched_to=? AND status='dispatched'",
                    (session['user_id'],)
                ).fetchone()
            defaults['officer_pending_count'] = r3['cnt'] if r3 else 0

    except Exception:
        logging.exception('inject_globals() 数据库异常')

    defaults['type_map'] = type_map
    return defaults


# ==================== 权限助手 ====================

def require_role(allowed_roles):
    """检查当前用户角色是否在允许列表中，否则跳转并提示"""
    user_role = session.get('role', '')
    if user_role not in allowed_roles:
        flash('权限不足，无法执行此操作', 'error')
        return False
    return True


def can_edit_case(case_creator_id, case_status=None, case_officer_name=None):
    """判断当前用户是否可以编辑该案件
    - admin: 始终可以编辑所有案件
    - 已结案(closed): admin 和 dispatcher 可以直接编辑，其他角色需走审批流程
    - officer/reviewer/command/dispatcher: 可以编辑未结案案件
    - 办案组/中队/机动队的officer: 只能编辑本组未结案案件
    - clerk/video_officer: 只能编辑自己创建的案件
    """
    user_role = session.get('role', '')
    user_id = session.get('user_id', 0)
    # 已结案：admin 和 dispatcher 可以直接编辑
    if case_status == 'closed' and user_role not in ('admin', 'dispatcher'):
        return False
    if user_role in ('admin', 'command', 'dispatcher', 'reviewer', '事故队接警'):
        return True
    if user_role == 'officer':
        # 办案组/中队/机动队：只能编辑本组未结案案件
        user_unit = session.get('unit', '')
        if user_unit and (user_unit.startswith('事故队-') or user_unit.endswith('中队') or user_unit == '机动队'):
            # 如果案件没有指定办案民警，检查是否为自己创建的案件
            if not case_officer_name:
                return user_id == case_creator_id
            # 检查案件的 officer_name 是否属于同 unit 的用户
            db = get_db()
            match = db.execute(
                "SELECT 1 FROM users WHERE username=? AND unit=?",
                (case_officer_name, user_unit)
            ).fetchone()
            db.close()
            return bool(match)
        return True
    if user_role in ('clerk', 'video_officer'):
        return user_id == case_creator_id
    return False


def init_db():
    """初始化数据库"""
    db_path = app.config['DATABASE']
    new_db = not os.path.exists(db_path)
    
    if new_db:
        with open('init.sql', 'r', encoding='utf-8') as f:
            sql = f.read()
        conn = sqlite3.connect(db_path)
        conn.executescript(sql)
        conn.commit()
        conn.close()
        print("[OK] 数据库已初始化")
    
    # 迁移：添加新字段（如果已存在会忽略错误）
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    # 添加 contact_info 字段
    try:
        cursor.execute('ALTER TABLE cases ADD COLUMN contact_info TEXT')
        print("[migrate] 已添加 contact_info 字段")
    except sqlite3.OperationalError:
        pass  # 字段已存在
    # 添加 vehicle_impounded 字段
    try:
        cursor.execute("ALTER TABLE cases ADD COLUMN vehicle_impounded TEXT DEFAULT 'no'")
        print("[migrate] 已添加 vehicle_impounded 字段")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 添加 users.role 字段
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'admin'")
        print("[migrate] 已添加 role 字段到 users 表")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 添加 users.unit 字段（派发单位：290室 / 1楼）
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN unit TEXT DEFAULT ''")
        print("[migrate] 已添加 unit 字段到 users 表")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 添加 cases.settlement_number 字段（定责书编号，替代 police_report_number）
    try:
        cursor.execute("ALTER TABLE cases ADD COLUMN settlement_number TEXT")
        print("[migrate] 已添加 settlement_number 字段")
    except sqlite3.OperationalError:
        pass  # 字段已存在
    # 迁移旧数据：将 police_report_number 的值复制到 settlement_number
    try:
        cursor.execute("UPDATE cases SET settlement_number = police_report_number WHERE settlement_number IS NULL AND police_report_number IS NOT NULL AND police_report_number != ''")
        print("[migrate] 已迁移 police_report_number 数据到 settlement_number")
    except sqlite3.OperationalError:
        pass


    existing = cursor.execute('SELECT username FROM users').fetchall()
    existing_names = [r[0] for r in existing]

    default_users = [
        ('admin', '123456', 'admin', ''),
        ('reviewer', '123456', 'reviewer', ''),
        ('officer1', '123456', 'officer', ''),
        ('officer2', '123456', 'officer', ''),
        ('clerk1', '123456', 'clerk', ''),
        ('command1', '123456', 'command', ''),
        ('dispatcher1', '123456', 'dispatcher', ''),
        ('dispatcher2', '123456', 'dispatcher', ''),
        ('video1', '123456', 'video_officer', ''),
    ]
    for username, password, role, unit in default_users:
        if username not in existing_names:
            cursor.execute(
                'INSERT INTO users (username, password, role, unit) VALUES (?,?,?,?)',
                (username, password, role, unit)
            )
            print(f"[OK] 已创建用户: {username} ({role}, {unit})")

    # 已有用户补充 unit 字段默认值
    cursor.execute("UPDATE users SET unit='' WHERE unit IS NULL OR unit=''")
    print("[migrate] 已补充已有用户的 unit 默认值")

    # 创建 modification_requests 表（修改审批表）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS modification_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            requester_id INTEGER NOT NULL,
            form_data TEXT NOT NULL,
            reason TEXT,
            status TEXT DEFAULT 'pending',
            reviewer_id INTEGER,
            reviewer_note TEXT,
            reviewed_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (case_id) REFERENCES cases(id),
            FOREIGN KEY (requester_id) REFERENCES users(id),
            FOREIGN KEY (reviewer_id) REFERENCES users(id)
        )
    ''')

    # 创建接警单表 incidents
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            incident_number TEXT UNIQUE NOT NULL,
            received_at DATETIME NOT NULL,
            location TEXT NOT NULL,
            incident_type TEXT DEFAULT 'collision',
            caller_info TEXT,
            description TEXT,
            source TEXT DEFAULT 'command',
            status TEXT DEFAULT 'pending',
            dispatched_to INTEGER,
            dispatched_at DATETIME,
            accepted_at DATETIME,
            case_id INTEGER,
            created_by INTEGER NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (dispatched_to) REFERENCES users(id),
            FOREIGN KEY (case_id) REFERENCES cases(id),
            FOREIGN KEY (created_by) REFERENCES users(id)
        )
    ''')

    # 添加 cases.incident_id 字段（关联接警单）
    try:
        cursor.execute('ALTER TABLE cases ADD COLUMN incident_id INTEGER')
        print('[OK] 已添加 cases.incident_id 字段')
    except sqlite3.OperationalError:
        pass

    # 添加 incidents.assigned_unit 字段（指挥录入时选定责任单位）
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN assigned_unit TEXT DEFAULT ''")
        print("[migrate] 已添加 assigned_unit 字段到 incidents 表")
    except sqlite3.OperationalError:
        pass

    # 添加 incidents.dispatched_unit 字段（派发单位）
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN dispatched_unit TEXT DEFAULT ''")
        print("[migrate] 已添加 dispatched_unit 字段到 incidents 表")
    except sqlite3.OperationalError:
        pass

    # 添加"被退回"相关字段
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN return_reason TEXT")
        print("[migrate] 已添加 return_reason 字段到 incidents 表")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN returned_at DATETIME")
        print("[migrate] 已添加 returned_at 字段到 incidents 表")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN returned_by INTEGER")
        print("[migrate] 已添加 returned_by 字段到 incidents 表")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN forward_to TEXT")
        print("[migrate] 已添加 forward_to 字段到 incidents 表（转发给事故队）")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN forwarded_at DATETIME")
        print("[migrate] 已添加 forwarded_at 字段到 incidents 表")
    except sqlite3.OperationalError:
        pass

    # 添加 merged_into 字段（合并警情时指向主接警单）
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN merged_into INTEGER")
        print("[migrate] 已添加 merged_into 字段到 incidents 表")
    except sqlite3.OperationalError:
        pass

    # 创建操作日志表（派发/退回/转派/转发等操作历史）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS incident_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            incident_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            detail TEXT,
            operator_id INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (incident_id) REFERENCES incidents(id),
            FOREIGN KEY (operator_id) REFERENCES users(id)
        )
    ''')
    print("[migrate] incident_logs 表就绪")

    # 给 incidents 表添加 case_status 字段（用于指挥中心标注已定责/已结案）
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN case_status TEXT DEFAULT NULL")
        print("[OK] incidents.case_status 字段就绪")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 给 incidents 表添加 case_remark 字段（结案/定责处置备注）
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN case_remark TEXT DEFAULT NULL")
        print("[OK] incidents.case_remark 字段就绪")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 给 incidents 表添加 archive_no 字段（档案号，派民警时自动生成）
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN archive_no TEXT DEFAULT NULL")
        print("[OK] incidents.archive_no 字段就绪")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 给 incidents 表添加 accident_time 字段（事故发生时间）
    try:
        cursor.execute("ALTER TABLE incidents ADD COLUMN accident_time DATETIME")
        print("[OK] incidents.accident_time 字段就绪")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 给 cases 表添加 case_remark 字段（结案/定责处置备注）
    try:
        cursor.execute("ALTER TABLE cases ADD COLUMN case_remark TEXT DEFAULT NULL")
        print("[OK] cases.case_remark 字段就绪")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 给 cases 表添加 pending_review_type 字段（待审核目标状态：assigned/closed）
    try:
        cursor.execute("ALTER TABLE cases ADD COLUMN pending_review_type TEXT DEFAULT NULL")
        print("[OK] cases.pending_review_type 字段就绪")
    except sqlite3.OperationalError:
        pass  # 字段已存在

    # 创建 case_review_requests 表（办案组结案/定责审核申请）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS case_review_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            requested_by INTEGER NOT NULL,
            requested_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            request_type TEXT NOT NULL,       -- 'assigned'(已定责) 或 'closed'(已结案)
            requester_note TEXT,              -- 申请备注
            status TEXT DEFAULT 'pending',    -- pending / approved / rejected
            reviewer_id INTEGER,
            reviewed_at DATETIME,
            reviewer_comment TEXT,            -- 调度审核意见（含纸质核对确认）
            FOREIGN KEY (case_id) REFERENCES cases(id),
            FOREIGN KEY (requested_by) REFERENCES users(id),
            FOREIGN KEY (reviewer_id) REFERENCES users(id)
        )
    ''')
    print("[migrate] case_review_requests 表就绪")

    conn.commit()
    conn.close()

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('logged_in'):
        return redirect(url_for('index'))
    
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        
        # 密码验证（实际项目请改用 bcrypt）
        user = get_db().execute(
            'SELECT * FROM users WHERE username=? AND password=?',
            (username, password)
        ).fetchone()
        
        if user:
            session['logged_in'] = True
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['unit'] = user['unit'] or ''
            return redirect(url_for('index'))
        else:
            error = '用户名或密码错误'
    
    return render_template('login_clean.html', error=error)


@app.route('/logout', methods=['GET', 'POST'])
def logout():
    session.clear()
    return redirect(url_for('index'))


# ==================== 首页 ====================

@app.route('/')
def index():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    page = request.args.get('page', 1, type=int)
    per_page = 25
    sort_by = request.args.get('sort_by', 'accident_time').strip()
    sort_order = request.args.get('sort_order', 'desc').strip().lower()
    if sort_order not in ('asc', 'desc'):
        sort_order = 'desc'

    sort_columns = {
        'accident_time': 'c.accident_time',
        'location': 'c.accident_location',
        'status': 'c.case_status',
        'type': 'c.case_type',
        'result': 'c.case_remark',
        'officer': 'c.officer_name',
        'created_at': 'c.created_at',
    }
    if sort_by not in sort_columns:
        sort_by = 'accident_time'

    # 获取搜索参数
    filters = {
        'case_number': request.args.get('q_case_number', '').strip(),
        'location': request.args.get('q_location', '').strip(),
        'status': request.args.get('q_status', '').strip(),
        'type': request.args.get('q_type', '').strip(),
    }
    
    # 构建活跃筛选条件描述
    active_filters = []
    if filters['case_number']:
        active_filters.append(f"案号：{filters['case_number']}")
    if filters['location']:
        active_filters.append(f"地点：{filters['location']}")
    if filters['status']:
        status_labels = {'under_investigation': '调查中', 'assigned': '已定责', 'closed': '已结案'}
        active_filters.append(f"状态：{status_labels.get(filters['status'], filters['status'])}")
    if filters['type']:
        type_labels = {'property_damage': '财产损失事故', 'injury': '伤人事故', 'fatality': '死亡事故', 'multi_vehicle': '多车碰撞事故', 'single_vehicle': '单车事故', 'pedestrian': '行人事故', 'hit_and_run': '逃逸事故', 'drunk_driving': '饮酒驾车事故', 'collision': '碰撞事故', 'ebike': '电动车事故'}
        active_filters.append(f"类型：{type_labels.get(filters['type'], filters['type'])}")
    
    filters['active'] = ' | '.join(active_filters) if active_filters else ''
    
    # 构建动态查询
    sql = '''
        SELECT c.*, u.username as created_by_name, u2.unit as officer_unit
        FROM cases c
        JOIN users u ON c.created_by=u.id
        LEFT JOIN users u2 ON c.officer_name = u2.username
        WHERE 1=1
    '''
    show_all = request.args.get('show_all', '0') == '1'
    params = []
    # 默认仅显示最近30天的案件（show_all=1可查看全部）
    if not show_all:
        thirty_days_ago = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        sql += ' AND c.accident_time >= ?'
        params.append(thirty_days_ago)

    if filters['case_number']:
        sql += ' AND c.case_number LIKE ?'
        params.append(f"%{filters['case_number']}%")

    if filters['location']:
        sql += ' AND c.accident_location LIKE ?'
        params.append(f"%{filters['location']}%")

    if filters['status']:
        sql += ' AND c.case_status=?'
        params.append(filters['status'])

    if filters['type']:
        sql += ' AND c.case_type=?'
        params.append(filters['type'])

    # 查总数
    db = get_db()
    total = db.execute(f'SELECT COUNT(*) FROM ({sql})', params).fetchone()[0]
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1
    offset = (page - 1) * per_page

    order_expr = sort_columns[sort_by]
    sql += f' ORDER BY {order_expr} {sort_order.upper()}, c.id DESC LIMIT ? OFFSET ?'
    params.extend([per_page, offset])

    cases_raw = db.execute(sql, params).fetchall()

    # 为每个案件计算可编辑权限
    user_unit = session.get('unit', '')
    user_role = session.get('role', '')
    is_group_officer = (user_role == 'officer' and user_unit and
                        (user_unit.startswith('事故队-') or user_unit.endswith('中队') or user_unit == '机动队'))
    # 获取当前用户unit下所有username，用于匹配
    group_usernames = set()
    if is_group_officer:
        gu_rows = db.execute("SELECT username FROM users WHERE unit=?", (user_unit,)).fetchall()
        group_usernames = {r['username'] for r in gu_rows}

    cases = []
    for c in cases_raw:
        d = dict(c)
        if is_group_officer:
            # 办案组：只能编辑本组未结案案件
            d['can_edit'] = (c['case_status'] != 'closed' and
                             c['officer_name'] and c['officer_name'] in group_usernames)
        elif user_role == 'statistician':
            d['can_edit'] = False
        else:
            d['can_edit'] = True
        # 拼接办案人员显示：单位+人名
        officer_unit = d.get('officer_unit')
        officer_name = d.get('officer_name')
        if officer_unit and officer_name:
            d['officer_display'] = f"[{officer_unit}] {officer_name}"
        else:
            d['officer_display'] = officer_name or '-'
        cases.append(d)

    db.close()

    return render_template('index.html', cases=cases, filters=filters,
                           page=page, total_pages=total_pages, total=total, per_page=per_page,
                           sort_by=sort_by, sort_order=sort_order)


# ==================== 统计分析 & 案件查询 ====================


@app.route('/api/health')
def health_check():
    """健康检查接口"""
    return jsonify({
        'status': 'ok',
        'database': 'connected' if os.path.exists(app.config['DATABASE']) else 'not_found'
    })


# ==================== 静态资源 ====================



# ==================== 蓝图注册 ====================
from case_bp import bp as case_bp
from incident_bp import bp as incident_bp
from stats_bp import bp as stats_bp
from system_bp import bp as system_bp
from user_bp import bp as user_bp
from video_bp import bp as video_bp
from reconcile_bp import bp as reconcile_bp
from tracking_bp import bp as tracking_bp

app.register_blueprint(case_bp)
app.register_blueprint(incident_bp)
app.register_blueprint(stats_bp)
app.register_blueprint(system_bp)
app.register_blueprint(user_bp)
app.register_blueprint(video_bp)
app.register_blueprint(reconcile_bp)
app.register_blueprint(tracking_bp)


if __name__ == '__main__':
    init_db()

    # 生产环境
    debug = True

    print("=" * 50)
    print("   交通事故案件管理系统")
    print("=" * 50)
    print(f"   访问地址：http://localhost:5000")
    print('   本地局域网 IP 查询:')
    print('   ipconfig | findstr /i address')
    print("=" * 50)
    print("\n   提示：生产环境请使用 gunicorn 部署！\n")

        # 生产环境多线程模式
    app.run(host='0.0.0.0', port=5000, debug=debug, threaded=True)





    params = []

    # 默认仅显示最近30天的案件（可通过搜索参数重置）
    thirty_days_ago = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
    # thirty_days_ago is a date-only string like '2026-04-24', which works with accident_time (ISO datetime)
