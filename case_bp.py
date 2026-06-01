# case - 案件核心蓝图
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_file, current_app
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import sqlite3
import os

bp = Blueprint('case', __name__, template_folder='templates')

# ==================== 统计分析 & 案件查询 ====================

@bp.route('/search', methods=['GET', 'POST'])
def search_case():
    """案件查询页面"""
    if not session.get('logged_in'):
        return redirect(url_for('index'))

    page = request.args.get('page', 1, type=int)
    per_page = 25

    filters = {
        'case_number': request.args.get('q_case_number', '').strip(),
        'location': request.args.get('q_location', '').strip(),
        'status': request.args.get('q_status', '').strip(),
        'type': request.args.get('q_type', '').strip(),
        'officer': request.args.get('q_officer', '').strip(),
        'party': request.args.get('q_party', '').strip(),
        'vehicle': request.args.get('q_vehicle', '').strip(),
        'settlement_number': request.args.get('q_settlement_number', '').strip(),
        'date_from': request.args.get('q_date_from', '').strip(),
        'date_to': request.args.get('q_date_to', '').strip(),
        'impounded': request.args.get('q_impounded', '').strip(),
        'vehicle_type': request.args.get('q_vehicle_type', '').strip(),
    }

    sql = '''
        SELECT c.*, (SELECT 1 FROM case_review_requests r WHERE r.case_id = c.id AND r.status = 'pending' LIMIT 1) as has_pending_review, u.username as created_by_name, u2.unit as officer_unit,
               (SELECT GROUP_CONCAT(party_name, '、') FROM parties WHERE case_id = c.id) as party_names
        FROM cases c
        JOIN users u ON c.created_by=u.id
        LEFT JOIN users u2 ON c.officer_name = u2.username
        WHERE 1=1
    '''
    params = []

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
    if filters['party']:
        sql += ' AND c.id IN (SELECT case_id FROM parties WHERE party_name LIKE ?)'
        params.append(f"%{filters['party']}%")
    if filters['officer']:
        sql += ' AND c.officer_name LIKE ?'
        params.append(f"%{filters['officer']}%")
    if filters['vehicle']:
        sql += ' AND c.vehicle_plates LIKE ?'
        params.append(f"%{filters['vehicle']}%")
    if filters['settlement_number']:
        sql += ' AND c.settlement_number LIKE ?'
        params.append(f"%{filters['settlement_number']}%")
    if filters['date_from']:
        sql += ' AND c.accident_time >= ?'
        params.append(filters['date_from'])
    if filters['date_to']:
        sql += ' AND c.accident_time <= ?'
        params.append(filters['date_to'])
    if filters['impounded']:
        sql += ' AND c.vehicle_impounded=?'
        params.append(filters['impounded'])
    if filters['vehicle_type']:
        sql += ' AND c.id IN (SELECT case_id FROM parties WHERE vehicle_type = ?)'
        params.append(filters['vehicle_type'])

    # 事故队成员查询时，不显示1-4中队和机动队的案件
    user_unit = session.get('unit', '')
    if user_unit.startswith('事故队-'):
        sql += " AND (u2.unit NOT IN ('一中队','二中队','三中队','四中队','机动队') OR u2.unit IS NULL)"

    db = get_db()
    total = db.execute(f'SELECT COUNT(*) FROM ({sql})', params).fetchone()[0]
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1
    offset = (page - 1) * per_page

    sql += ' ORDER BY c.accident_time DESC LIMIT ? OFFSET ?'
    params.extend([per_page, offset])

    cases_raw = db.execute(sql, params).fetchall()

    # 为每个案件计算可编辑权限
    user_unit = session.get('unit', '')
    user_role = session.get('role', '')
    is_group_officer = (user_role == 'officer' and user_unit and
                        (user_unit.startswith('事故队-') or user_unit.endswith('中队') or user_unit == '机动队'))
    group_usernames = set()
    if is_group_officer:
        gu_rows = db.execute("SELECT username FROM users WHERE unit=?", (user_unit,)).fetchall()
        group_usernames = {r['username'] for r in gu_rows}

    cases = []
    for c in cases_raw:
        d = dict(c)
        if is_group_officer:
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

    return render_template('search.html', cases=cases, filters=filters,
                           page=page, total_pages=total_pages, total=total, per_page=per_page)

@bp.route('/search/export')
def search_export():
    """导出查询结果到Excel"""
    if not session.get('logged_in'):
        return redirect(url_for('index'))

    filters = {
        'case_number': request.args.get('q_case_number', '').strip(),
        'location': request.args.get('q_location', '').strip(),
        'status': request.args.get('q_status', '').strip(),
        'type': request.args.get('q_type', '').strip(),
        'officer': request.args.get('q_officer', '').strip(),
        'party': request.args.get('q_party', '').strip(),
        'vehicle': request.args.get('q_vehicle', '').strip(),
        'vehicle_type': request.args.get('q_vehicle_type', '').strip(),
        'settlement_number': request.args.get('q_settlement_number', '').strip(),
        'date_from': request.args.get('q_date_from', '').strip(),
        'date_to': request.args.get('q_date_to', '').strip(),
        'impounded': request.args.get('q_impounded', '').strip(),
    }

    sql = '''
        SELECT c.*, u.username as created_by_name, u2.unit as officer_unit,
               (SELECT GROUP_CONCAT(party_name, '\u3001') FROM parties WHERE case_id = c.id) as party_names,
               (SELECT GROUP_CONCAT(vehicle_type, '\u3001') FROM parties WHERE case_id = c.id) as party_vehicle_types
        FROM cases c
        JOIN users u ON c.created_by=u.id
        LEFT JOIN users u2 ON c.officer_name = u2.username
        WHERE 1=1
    '''
    params = []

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
    if filters['party']:
        sql += ' AND c.id IN (SELECT case_id FROM parties WHERE party_name LIKE ?)'
        params.append(f"%{filters['party']}%")
    if filters['officer']:
        sql += ' AND c.officer_name LIKE ?'
        params.append(f"%{filters['officer']}%")
    if filters['vehicle']:
        sql += ' AND c.vehicle_plates LIKE ?'
        params.append(f"%{filters['vehicle']}%")
    if filters['vehicle_type']:
        sql += ' AND c.id IN (SELECT case_id FROM parties WHERE vehicle_type = ?)'
        params.append(filters['vehicle_type'])
    if filters['settlement_number']:
        sql += ' AND c.settlement_number LIKE ?'
        params.append(f"%{filters['settlement_number']}%")
    if filters['date_from']:
        sql += ' AND c.accident_time >= ?'
        params.append(filters['date_from'])
    if filters['date_to']:
        sql += ' AND c.accident_time <= ?'
        params.append(filters['date_to'])
    if filters['impounded']:
        sql += ' AND c.vehicle_impounded=?'
        params.append(filters['impounded'])

    sql += ' ORDER BY c.accident_time DESC'

    db = get_db()
    rows = db.execute(sql, params).fetchall()

    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    from io import BytesIO

    wb = Workbook()
    ws = wb.active
    ws.title = '\u6848\u4ef6\u67e5\u8be2\u7ed3\u679c'

    # \u8868\u5934
    headers = ['\u6848\u53f7', '\u4e8b\u6545\u65f6\u95f4', '\u4e8b\u6545\u5730\u70b9', '\u6848\u4ef6\u7c7b\u578b',
               '\u6848\u4ef6\u72b6\u6001', '\u529e\u6848\u4eba\u5458', '\u5f53\u4e8b\u4eba', '\u4ea4\u901a\u65b9\u5f0f',
               '\u8f66\u724c\u53f7\u7801', '\u8f66\u8f86\u72b6\u6001', '\u5b9a\u8d23\u4e66\u53f7', '\u5929\u6c14', '\u63cf\u8ff0']

    header_font = Font(bold=True, size=11)
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    header_font_white = Font(bold=True, size=11, color='FFFFFF')
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font_white
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = thin_border

    # \u7c7b\u578b\u6620\u5c04
    type_map = {'property_damage':'\u8d22\u4ea7\u635f\u5931','injury':'\u4f24\u4eba','fatality':'\u6b7b\u4ea1',
                'collision':'\u78b0\u649e','multi_vehicle':'\u591a\u8f66\u78b0\u649e','single_vehicle':'\u5355\u8f66',
                'pedestrian':'\u884c\u4eba','hit_and_run':'\u9003\u9038','drunk_driving':'\u996e\u9152\u9a7e\u8f66'}
    status_map = {'under_investigation':'\u8c03\u67e5\u4e2d','assigned':'\u5df2\u5b9a\u8d23','closed':'\u5df2\u7ed3\u6848'}
    impound_map = {'no':'\u672a\u6263\u7559','impounded':'\u5df2\u6263\u7559','released':'\u5df2\u653e\u884c'}

    for i, row in enumerate(rows, 2):
        officer_unit = row['officer_unit'] if row['officer_unit'] else ''
        officer_name = row['officer_name'] if row['officer_name'] else ''
        officer_display = f"[{officer_unit}] {officer_name}" if officer_unit and officer_name else (officer_name or '-')
        ws.cell(row=i, column=1, value=row['case_number']).border = thin_border
        ws.cell(row=i, column=2, value=(row['accident_time'] or '').replace('T', ' ')).border = thin_border
        ws.cell(row=i, column=3, value=row['accident_location'] or '').border = thin_border
        ws.cell(row=i, column=4, value=type_map.get(row['case_type'], row['case_type'] or '')).border = thin_border
        ws.cell(row=i, column=5, value=status_map.get(row['case_status'], row['case_status'] or '')).border = thin_border
        ws.cell(row=i, column=6, value=officer_display).border = thin_border
        ws.cell(row=i, column=7, value=row['party_names'] or '').border = thin_border
        ws.cell(row=i, column=8, value=row['party_vehicle_types'] or '').border = thin_border
        ws.cell(row=i, column=9, value=row['vehicle_plates'] or '').border = thin_border
        ws.cell(row=i, column=10, value=impound_map.get(row['vehicle_impounded'], row['vehicle_impounded'] or '')).border = thin_border
        ws.cell(row=i, column=11, value=row['settlement_number'] or '').border = thin_border
        ws.cell(row=i, column=12, value=row['weather'] or '').border = thin_border
        ws.cell(row=i, column=13, value=row['description'] or '').border = thin_border

    # \u8bbe\u7f6e\u5217\u5bbd
    col_widths = [18, 20, 30, 12, 10, 18, 20, 16, 16, 10, 18, 12, 40]
    for idx, w in enumerate(col_widths, 1):
        ws.column_dimensions[chr(64 + idx)].width = w

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f'\u6848\u4ef6\u67e5\u8be2\u7ed3\u679c_{datetime.date.today().isoformat()}.xlsx'
    )


@bp.route('/closed_case_review')
def closed_case_review():
    """结案审核：根据角色显示不同内容
    - 办案人员(officer/clerk/video_officer)：待审批 + 已批准的修改申请（自己提交的）
    - 调度员/管理员(dispatcher/command/reviewer/admin)：所有待审批 + 已批准的修改申请
    """
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'officer', 'command', 'reviewer', 'admin', 'clerk', 'video_officer', '事故队审核', '事故队接警')):
        return redirect(url_for('index'))

    role = session.get('role')
    db = get_db()

    case_review_requests = []
    case_review_approved = []

    if role in ('officer', 'clerk', 'video_officer'):
        # 办案人员：只看自己提交的
        pending_rows = db.execute("""
            SELECT r.id as req_id, r.reason, r.created_at as req_created_at, r.status,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   u1.username as requester_name, u2.username as created_by_name
            FROM modification_requests r
            JOIN cases c ON r.case_id = c.id
            JOIN users u1 ON r.requester_id = u1.id
            JOIN users u2 ON c.created_by = u2.id
            WHERE r.status = 'pending' AND r.requester_id = ?
            ORDER BY r.created_at DESC
            LIMIT 500
        """, (session['user_id'],)).fetchall()

        approved_rows = db.execute("""
            SELECT r.id as req_id, r.reason, r.created_at as req_created_at, r.status,
                   r.reviewed_at, ru.username as reviewer_name, r.reviewer_note,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   u1.username as requester_name, u2.username as created_by_name
            FROM modification_requests r
            JOIN cases c ON r.case_id = c.id
            JOIN users u1 ON r.requester_id = u1.id
            JOIN users u2 ON c.created_by = u2.id
            LEFT JOIN users ru ON r.reviewer_id = ru.id
            WHERE r.status = 'approved' AND r.requester_id = ?
            ORDER BY r.reviewed_at DESC
            LIMIT 500
        """, (session['user_id'],)).fetchall()

        rejected_rows = db.execute("""
            SELECT r.id as req_id, r.reason, r.created_at as req_created_at, r.status,
                   r.reviewed_at, ru.username as reviewer_name, r.reviewer_note,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   u1.username as requester_name, u2.username as created_by_name
            FROM modification_requests r
            JOIN cases c ON r.case_id = c.id
            JOIN users u1 ON r.requester_id = u1.id
            JOIN users u2 ON c.created_by = u2.id
            LEFT JOIN users ru ON r.reviewer_id = ru.id
            WHERE r.status = 'rejected' AND r.requester_id = ?
            ORDER BY r.reviewed_at DESC
            LIMIT 500
        """, (session['user_id'],)).fetchall()

        # 办案人员：定责/结案审核申请（自己提交的，待审核）
        case_review_requests = db.execute("""
            SELECT cr.id as req_id, cr.request_type, cr.status as review_status,
                   cr.requester_note, cr.requested_at as req_created_at,
                   cr.reviewed_at, cr.reviewer_comment,
                   u1.username as requester_name, u2.username as reviewer_name,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   c.case_status
            FROM case_review_requests cr
            JOIN cases c ON cr.case_id = c.id
            JOIN users u1 ON cr.requested_by = u1.id
            LEFT JOIN users u2 ON cr.reviewer_id = u2.id
            WHERE cr.requested_by = ? AND cr.status = 'pending'
            ORDER BY cr.requested_at DESC
            LIMIT 500
        """, (session['user_id'],)).fetchall()

        case_review_approved = db.execute("""
            SELECT cr.id as req_id, cr.request_type, cr.status as review_status,
                   cr.requester_note, cr.requested_at as req_created_at,
                   cr.reviewed_at, cr.reviewer_comment,
                   u1.username as requester_name, u2.username as reviewer_name,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   c.case_status
            FROM case_review_requests cr
            JOIN cases c ON cr.case_id = c.id
            JOIN users u1 ON cr.requested_by = u1.id
            LEFT JOIN users u2 ON cr.reviewer_id = u2.id
            WHERE cr.requested_by = ? AND cr.status IN ('approved', 'rejected')
            ORDER BY cr.requested_at DESC
            LIMIT 500
        """, (session['user_id'],)).fetchall()
    else:
        # 调度员/管理员：看所有（含修改申请 + 定责/结案审核申请）
        pending_rows = db.execute("""
            SELECT r.id as req_id, r.reason, r.created_at as req_created_at, r.status,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   u1.username as requester_name, u2.username as created_by_name
            FROM modification_requests r
            JOIN cases c ON r.case_id = c.id
            JOIN users u1 ON r.requester_id = u1.id
            JOIN users u2 ON c.created_by = u2.id
            WHERE r.status = 'pending'
            ORDER BY r.created_at DESC
            LIMIT 500
        """).fetchall()

        approved_rows = db.execute("""
            SELECT r.id as req_id, r.reason, r.created_at as req_created_at, r.status,
                   r.reviewed_at, ru.username as reviewer_name, r.reviewer_note,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   u1.username as requester_name, u2.username as created_by_name
            FROM modification_requests r
            JOIN cases c ON r.case_id = c.id
            JOIN users u1 ON r.requester_id = u1.id
            JOIN users u2 ON c.created_by = u2.id
            LEFT JOIN users ru ON r.reviewer_id = ru.id
            WHERE r.status = 'approved'
            ORDER BY r.reviewed_at DESC
            LIMIT 500
        """).fetchall()

        rejected_rows = db.execute("""
            SELECT r.id as req_id, r.reason, r.created_at as req_created_at, r.status,
                   r.reviewed_at, ru.username as reviewer_name, r.reviewer_note,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   u1.username as requester_name, u2.username as created_by_name
            FROM modification_requests r
            JOIN cases c ON r.case_id = c.id
            JOIN users u1 ON r.requester_id = u1.id
            JOIN users u2 ON c.created_by = u2.id
            LEFT JOIN users ru ON r.reviewer_id = ru.id
            WHERE r.status = 'rejected'
            ORDER BY r.reviewed_at DESC
            LIMIT 500
        """).fetchall()

        # 定责/结案审核申请（办案组提交给调度）
        case_review_requests = db.execute("""
            SELECT cr.id as req_id, cr.request_type, cr.status as review_status,
                   cr.requester_note, cr.requested_at as req_created_at,
                   cr.reviewed_at, cr.reviewer_comment,
                   u1.username as requester_name, u2.username as reviewer_name,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   c.case_status
            FROM case_review_requests cr
            JOIN cases c ON cr.case_id = c.id
            JOIN users u1 ON cr.requested_by = u1.id
            LEFT JOIN users u2 ON cr.reviewer_id = u2.id
            WHERE cr.status = 'pending'
            ORDER BY cr.requested_at DESC
            LIMIT 500
        """).fetchall()

        case_review_approved = db.execute("""
            SELECT cr.id as req_id, cr.request_type, cr.status as review_status,
                   cr.requester_note, cr.requested_at as req_created_at,
                   cr.reviewed_at, cr.reviewer_comment,
                   u1.username as requester_name, u2.username as reviewer_name,
                   c.id as case_id, c.case_number, c.accident_time, c.accident_location,
                   c.case_status
            FROM case_review_requests cr
            JOIN cases c ON cr.case_id = c.id
            JOIN users u1 ON cr.requested_by = u1.id
            LEFT JOIN users u2 ON cr.reviewer_id = u2.id
            WHERE cr.status IN ('approved', 'rejected')
            ORDER BY cr.reviewed_at DESC
            LIMIT 500
        """).fetchall()

    db.close()

    return render_template('closed_case_review.html',
                           pending_requests=pending_rows,
                           approved_requests=approved_rows,
                           rejected_requests=rejected_rows,
                           case_review_requests=case_review_requests,
                           case_review_approved=case_review_approved,
                           role=role)


@bp.route('/archive', methods=['GET', 'POST'])
def case_archive():
    """来队备案"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('command', 'officer', 'dispatcher', 'clerk', 'video_officer', 'admin', '事故队接警')):
        return redirect(url_for('index'))
    db = get_db()
    if request.method == 'POST':
        data = request.form.to_dict()
        db.execute(
            'INSERT INTO record_book (record_date, accident_time, accident_location, '
            'reporter_name, reporter_phone, involved_party, description, outcome, settlement_note, created_by) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (data.get('record_date', ''), data.get('accident_time', ''),
             data.get('accident_location', ''), data.get('reporter_name', ''),
             data.get('reporter_phone', ''), data.get('involved_party', ''),
             data.get('description', ''), data.get('outcome', 'pending'),
             data.get('settlement_note', ''), session['user_id'])
        )
        db.commit()
        db.close()
        flash('备案登记成功！', 'success')
        return redirect(url_for('case.case_archive'))
    page = request.args.get('page', 1, type=int)
    per_page = 30
    q = request.args.get('q', '').strip()
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    where = ['1=1']
    params = []
    if q:
        where.append('(reporter_name LIKE ? OR accident_location LIKE ? OR description LIKE ?)')
        like = '%' + q + '%'
        params.extend([like, like, like])
    if date_from:
        where.append('record_date >= ?')
        params.append(date_from)
    if date_to:
        where.append('record_date <= ?')
        params.append(date_to)
    if session.get('role') not in ('admin',):
        where.append('created_by = ?')
        params.append(session['user_id'])
    where_sql = ' AND '.join(where)
    total = db.execute('SELECT COUNT(*) FROM record_book WHERE ' + where_sql, params).fetchone()[0]
    records = db.execute(
        'SELECT r.*, u.username as creator_name FROM record_book r '
        'JOIN users u ON r.created_by = u.id WHERE ' + where_sql + ' ORDER BY r.id DESC LIMIT ? OFFSET ?',
        params + [per_page, (page - 1) * per_page]
    ).fetchall()
    db.close()
    total_pages = (total + per_page - 1) // per_page
    outcome_map = {'pending': '待处理', 'processed': '已处理', 'dismissed': '未立案'}
    return render_template('case_archive.html', records=records, page=page,
                         total_pages=total_pages, total=total, q=q,
                         date_from=date_from, date_to=date_to,
                         outcome_map=outcome_map,
                         date_today=datetime.date.today().isoformat())


@bp.route('/archive/<int:record_id>/create_case', methods=['POST'])
def archive_create_case(record_id):
    """来队备案一键建案"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    db = get_db()
    record = db.execute('SELECT * FROM record_book WHERE id = ?', (record_id,)).fetchone()
    if not record:
        flash('备案记录不存在', 'error')
        return redirect(url_for('case.case_archive'))
    case_number = _generate_case_number(db, record['accident_time'] or '')
    cursor = db.execute(
        'INSERT INTO cases (case_number, accident_time, accident_location, case_status, weather, '
        'description, created_by, officer_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (case_number, record['accident_time'] or '', record['accident_location'] or '',
         'under_investigation', '', record['description'] or '',
         session['user_id'], session.get('username', ''))
    )
    case_id = cursor.lastrowid
    if record['reporter_name']:
        db.execute(
            'INSERT INTO parties (case_id, party_name, party_role, contact_phone) VALUES (?, ?, ?, ?)',
            (case_id, record['reporter_name'], '甲方', record['reporter_phone'] or '')
        )
    if record['involved_party']:
        db.execute(
            'INSERT INTO parties (case_id, party_name, party_role) VALUES (?, ?, ?)',
            (case_id, record['involved_party'], '乙方')
        )
    db.execute('UPDATE record_book SET outcome = ? WHERE id = ?', ('processed', record_id))
    db.commit()
    db.close()
    flash('已从备案创建案件 ' + case_number + '，请补充详细信息！', 'success')
    return redirect(url_for('case.edit_case', case_id=case_id))



@bp.route('/file_transfer')
def file_transfer():
    """档案借调 - 案件材料调阅登记"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin', '事故队审核')):
        return redirect(url_for('index'))
    
    db = get_db()
    q = request.args.get('q', '').strip()
    results = []
    if q:
        like = '%' + q + '%'
        results = db.execute('''
            SELECT c.id, c.case_number, c.accident_time, c.accident_location, c.case_status,
                   c.officer_name, c.settlement_number
            FROM cases c
            WHERE c.case_number LIKE ? OR c.accident_location LIKE ? OR c.officer_name LIKE ?
            ORDER BY c.id DESC
            LIMIT 50
        ''', (like, like, like)).fetchall()
    
    db.close()
    return render_template('file_transfer.html', results=results, q=q,
                         date_today=datetime.date.today().isoformat())


@bp.route('/file_transfer/submit', methods=['POST'])
def file_transfer_submit():
    """提交档案借调登记"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin')):
        return redirect(url_for('index'))
    
    db = get_db()
    case_id = request.form.get('case_id', type=int)
    case_number = request.form.get('case_number', '')
    requester_name = request.form.get('requester_name', '').strip()
    requester_unit = request.form.get('requester_unit', '').strip()
    reason = request.form.get('reason', '').strip()
    borrow_date = request.form.get('borrow_date', '')
    expected_return_date = request.form.get('expected_return_date', '')
    
    if not all([case_id, requester_name, requester_unit, reason, borrow_date, expected_return_date]):
        flash('请填写完整的借调信息', 'error')
        return redirect(url_for('case.file_transfer'))
    
    try:
        db.execute('''INSERT INTO file_transfers 
            (case_id, case_number, requester_name, requester_unit, reason,
             borrow_date, expected_return_date, status, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (case_id, case_number, requester_name, requester_unit, reason,
             borrow_date, expected_return_date, 'registered', session['user_id']))
        db.commit()
        flash('档案借调已登记成功！', 'success')
    except Exception as e:
        flash('登记失败：' + str(e), 'error')
    finally:
        db.close()
    
    return redirect(url_for('case.file_transfer'))


@bp.route('/file_transfer/list')
def file_transfer_list():
    """查看借调记录列表（管理员）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))
    
    db = get_db()
    transfers = db.execute('''
        SELECT ft.*, u.username as creator_name
        FROM file_transfers ft
        LEFT JOIN users u ON ft.created_by = u.id
        ORDER BY ft.created_at DESC
        LIMIT 200
    ''').fetchall()
    db.close()
    
    return render_template('file_transfer_list.html', transfers=transfers)


@bp.route('/my_cases')
def my_cases():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    db = get_db()
    role = session.get("role", "")
    my_unit = session.get("unit", "")
    
    # Search/Filter params
    keyword = request.args.get("keyword", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    status_filter = request.args.get("status", "").strip()
    
    if role == "officer" and my_unit.startswith("事故队"):
        sql = "SELECT i.id, COALESCE((SELECT case_number FROM cases WHERE id = i.case_id), i.incident_number) as case_number, i.case_id, i.received_at as accident_time, i.location as accident_location, COALESCE(i.case_status, i.status) as case_status, (SELECT 1 FROM case_review_requests r WHERE r.case_id = i.case_id AND r.status = 'pending' LIMIT 1) as has_pending_review, i.incident_type as case_type, i.description, i.created_at, i.assigned_unit, i.dispatched_unit, i.status as incident_status, (SELECT GROUP_CONCAT(party_name, '、') FROM parties WHERE case_id = i.case_id) as party_names, (SELECT vehicle_plates FROM cases WHERE id = i.case_id) as vehicle_plates FROM incidents i WHERE (i.dispatched_unit = ? OR i.dispatched_to = ?) AND datetime(i.received_at) >= datetime('now', '-30 days') AND i.status NOT IN ('pending', 'unit_assigned')"
        params = [my_unit, session["user_id"]]
        
        if keyword:
            sql += " AND (i.incident_number LIKE ? OR i.location LIKE ? OR i.description LIKE ?)"
            kw = f"%{keyword}%"
            params.extend([kw, kw, kw])
        if date_from:
            sql += " AND datetime(i.received_at) >= ?"
            params.append(date_from)
        if date_to:
            sql += " AND datetime(i.received_at) <= ?"
            params.append(date_to + " 23:59:59")
        if status_filter:
            sql += " AND COALESCE(i.case_status, i.status) = ?"
            params.append(status_filter)
        
        sql += " ORDER BY i.received_at DESC LIMIT 200"
        cases = db.execute(sql, params).fetchall()
    else:
        sql = "SELECT c.*, (SELECT 1 FROM case_review_requests r WHERE r.case_id = c.id AND r.status = 'pending' LIMIT 1) as has_pending_review, c.id as case_id, u.username as created_by_name FROM cases c JOIN users u ON c.created_by = u.id WHERE c.created_by = ?"
        params = [session["user_id"]]
        
        if keyword:
            sql += " AND (c.case_number LIKE ? OR c.accident_location LIKE ? OR c.description LIKE ?)"
            kw = f"%{keyword}%"
            params.extend([kw, kw, kw])
        if date_from:
            sql += " AND datetime(c.accident_time) >= ?"
            params.append(date_from)
        if date_to:
            sql += " AND datetime(c.accident_time) <= ?"
            params.append(date_to + " 23:59:59")
        if status_filter:
            sql += " AND c.case_status = ?"
            params.append(status_filter)
        
        sql += " ORDER BY c.accident_time DESC LIMIT 500"
        cases = db.execute(sql, params).fetchall()
    
    db.close()
    return render_template("my_cases.html", cases=cases, keyword=keyword, date_from=date_from, date_to=date_to, status_filter=status_filter)

# ==================== CRUD 操作 ====================

@bp.route('/cases', methods=['GET', 'POST'])
def manage_cases():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        data = request.form.to_dict()
        
        case_number = re.sub(r'\s+', '', data.get('case_number', ''))  # 去除空格
        conn = get_db()

        # 去重检查：相同事故时间 + 重叠车辆牌照 → 疑似重复
        accident_time_str = data.get('accident_time', '')
        vehicle_plates_str = data.get('vehicle_plates', '').strip()
        if accident_time_str and vehicle_plates_str:
            input_plates = [p.strip() for p in vehicle_plates_str.split(',') if p.strip()]
            existing_cases = conn.execute('''
                SELECT id, case_number, vehicle_plates
                FROM cases
                WHERE accident_time = ?
            ''', (accident_time_str,)).fetchall()
            dup_numbers = []
            for case in existing_cases:
                db_plates = [p.strip() for p in (case['vehicle_plates'] or '').split(',') if p.strip()]
                if set(input_plates) & set(db_plates):
                    dup_numbers.append(case['case_number'])
            if dup_numbers:
                conn.close()
                flash('⚠️ 疑似重复录入！以下案件与当前输入时间/车辆相同：%s。请核实后再录入。' % '、'.join(dup_numbers), 'warning')
                return redirect(url_for('case.manage_cases'))

        try:
            cursor = conn.execute('''
                INSERT INTO cases (case_number, accident_time, accident_location, case_status, 
                                   case_type, description, settlement_number,
                                   officer_name, vehicle_plates, contact_info, vehicle_impounded,
                                   weather, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                case_number,
                datetime.datetime.fromisoformat(data['accident_time']).isoformat(),
                ('武汉市江汉区' + data.get('accident_location', '')),
                data.get('case_status', 'under_investigation'),
                data.get('case_type', 'property_damage'),
                data.get('description'),
                data.get('settlement_number'),
                data.get('officer_name'),
                data.get('vehicle_plates'),
                data.get('contact_info'),
                data.get('vehicle_impounded', 'no'),
                data.get('weather', ''),
                session['user_id']
            ))
            
            case_id = cursor.lastrowid

            # 保存当事人信息
            i = 0
            while True:
                name = data.get(f'party_name_{i}', '').strip()
                if not name:
                    i += 1
                    if i > 20:
                        break
                    continue
                role = data.get(f'party_role_{i}', '当事人')
                liability = data.get(f'party_liability_{i}', '').strip()
                phone = data.get(f'party_phone_{i}', '').strip()
                vid = data.get(f'party_vehicle_{i}', '').strip()
                plate = data.get(f'party_plate_{i}', '').strip()
                id_num = data.get(f'party_id_{i}', '').strip()
                address = data.get(f'party_address_{i}', '').strip()
                vehicle_stat = data.get(f'party_vehicle_status_{i}', '').strip()
                conn.execute('''
                    INSERT INTO parties (case_id, party_name, party_role, liability, contact_phone, vehicle_type,
                                         vehicle_plate, identity_number, address, vehicle_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (case_id, name, role, liability, phone, vid, plate, id_num, address, vehicle_stat))
                i += 1

            # 如果case_number是临时号（含-xxx），生成正式案号
            if '-xxx' in case_number or not case_number:
                import datetime as _dt
                now = _dt.datetime.now()
                date_prefix = now.strftime('DA-%Y%m%d-')
                # 查找当天最大序号
                row = conn.execute("SELECT case_number FROM cases WHERE case_number LIKE ? ORDER BY id DESC LIMIT 1",
                                   (date_prefix + '%',)).fetchone()
                if row and row[0]:
                    last_num = row[0].rsplit('-', 1)[-1]
                    try:
                        seq = int(last_num) + 1
                    except:
                        seq = 1
                else:
                    seq = 1
                real_case_number = f'{date_prefix}{seq:03d}'
                conn.execute("UPDATE cases SET case_number=? WHERE id=?", (real_case_number, case_id))
                case_number = real_case_number

            conn.commit()
            upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], str(case_id))
            os.makedirs(upload_dir, exist_ok=True)
            files = request.files.getlist('files')
            evidence_desc = data.get('evidence_desc', '')
            uploaded_count = 0

            for idx, file in enumerate(files):
                if file and file.filename:
                    safe_filename = datetime.datetime.now().strftime('%Y%m%d_%H%M%S') + \
                                   f'_{idx}_' + re.sub(r'[^\w.-]', '_', file.filename)
                    file.save(os.path.join(upload_dir, safe_filename))

                    ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
                    if ext in ('jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp'):
                        evidence_type = 'photo'
                    elif ext in ('mp4', 'avi', 'mov', 'wmv', 'flv', 'mkv', 'webm'):
                        evidence_type = 'video'
                    elif ext in ('pdf', 'doc', 'docx', 'txt'):
                        evidence_type = 'document'
                    else:
                        evidence_type = 'other'

                    name = evidence_desc or file.filename
                    if len(files) > 1:
                        name = (name + f'_{idx+1}') if evidence_desc else file.filename

                    conn.execute('''
                        INSERT INTO evidence (case_id, evidence_name, evidence_type,
                                             file_path, description, upload_date)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (
                        case_id,
                        name,
                        evidence_type,
                        safe_filename,
                        evidence_desc or '',
                        datetime.date.today()
                    ))
                    uploaded_count += 1

            conn.commit()
            conn.close()
            
            if uploaded_count > 0:
                flash(f'案件录入成功！已上传 {uploaded_count} 个附件！', 'success')
            else:
                flash('案件录入成功！', 'success')
            return redirect(url_for('case.manage_cases'))
        except sqlite3.IntegrityError:
            flash('案号已存在，请使用新的案号！', 'error')
    
    # GET：查询案件列表（分页）+ 排序 + 超时待处理案件
    page = request.args.get('page', 1, type=int)
    per_page = 25
    offset = (page - 1) * per_page
    sort = request.args.get('sort', 'id_desc')

    # 排序映射
    order_map = {
        'id_desc':       'c.id DESC',
        'id_asc':        'c.id ASC',
        'case_number':   'c.case_number ASC',
        'time_desc':     'c.accident_time DESC',
        'time_asc':      'c.accident_time ASC',
        'location':      'c.accident_location ASC',
        'status':        'c.case_status ASC',
        'type':          'c.case_type ASC',
        'officer':       'c.officer_name ASC',
    }
    order_by = order_map.get(sort, 'c.id DESC')

    db = get_db()

    # 总数 & 总页数
    total = db.execute('SELECT COUNT(*) FROM cases').fetchone()[0]
    total_pages = (total + per_page - 1) // per_page

    cases_raw = db.execute(f'''
        SELECT c.*, u.username as created_by_name, u2.unit as officer_unit,
               (SELECT 1 FROM case_review_requests r
                WHERE r.case_id = c.id AND r.status = 'pending' LIMIT 1) as has_pending_review,
               (SELECT request_type FROM case_review_requests r
                WHERE r.case_id = c.id AND r.status = 'pending' LIMIT 1) as pending_review_type
        FROM cases c
        JOIN users u ON c.created_by = u.id
        LEFT JOIN users u2 ON c.officer_name = u2.username
        ORDER BY {order_by}
        LIMIT ? OFFSET ?
    ''', (per_page, offset)).fetchall()

    # 为每个案件计算可编辑权限
    user_unit = session.get('unit', '')
    user_role = session.get('role', '')
    is_group_officer = (user_role == 'officer' and user_unit and
                        (user_unit.startswith('事故队-') or user_unit.endswith('中队') or user_unit == '机动队'))
    group_usernames = set()
    if is_group_officer:
        gu_rows = db.execute("SELECT username FROM users WHERE unit=?", (user_unit,)).fetchall()
        group_usernames = {r['username'] for r in gu_rows}

    cases = []
    for c in cases_raw:
        d = dict(c)
        if is_group_officer:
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

    # 超时提醒：调查中超过 7 天未处理的案件 ID 列表
    stale_rows = db.execute('''
        SELECT id FROM cases
        WHERE case_status = 'under_investigation'
          AND date(created_at) <= date('now', '-7 days')
    ''').fetchall()
    stale_case_ids = [r['id'] for r in stale_rows]

    db.close()

    return render_template('cases.html',
                           cases=cases,
                           stale_case_ids=stale_case_ids,
                           page=page,
                           total_pages=total_pages,
                           total=total,
                           per_page=per_page,
                           sort=sort)

@bp.route('/api/similar_cases')
def api_similar_cases():
    """相似案件比对接口：优先按车牌+时间匹配，地点仅作辅助"""
    if not session.get('logged_in'):
        return jsonify({'error': '需要登录'}), 401

    date_str   = request.args.get('date', '').strip()       # 格式 YYYY-MM-DD
    plates     = request.args.get('plates', '').strip()       # 车牌关键词
    location   = request.args.get('location', '').strip()    # 地点（辅助，不再主匹配）
    exclude_id = request.args.get('exclude_id', '')
    results    = []
    seen_ids   = set()

    db = get_db()

    # 解析输入日期，用于时间相近判断
    input_date = None
    if date_str:
        try:
            input_date = datetime.date.fromisoformat(date_str)
        except ValueError:
            pass

    def is_recent(case_date_str):
        """判断案件日期是否与输入日期相近（±7天内）"""
        if not input_date or not case_date_str:
            return False
        try:
            d = datetime.date.fromisoformat(str(case_date_str))
            return abs((d - input_date).days) <= 7
        except ValueError:
            return False

    def add_result(r, reason, priority):
        """去重添加到结果，priority 越小越靠前（1=最高）"""
        cid = r['id']
        if cid in seen_ids or (exclude_id and str(cid) == str(exclude_id)):
            return
        seen_ids.add(cid)
        results.append({
            'id': cid, 'case_number': r['case_number'],
            'accident_time': str(r['accident_time']),
            'accident_location': r['accident_location'],
            'case_status': r['case_status'], 'case_type': r['case_type'],
            'officer_name': r['officer_name'] or '',
            'vehicle_plates': r['vehicle_plates'] or '',
            'match_reason': reason,
            'priority': priority,
        })

    # ===== 匹配策略1（最高优先级）：车牌相同 + 时间相近 =====
    if plates:
        plate_list = [p.strip() for p in plates.replace('，', ',').split(',') if len(p.strip()) >= 4]
        for plate in plate_list:
            rows = db.execute('''
                SELECT id, case_number, accident_time, accident_location,
                       case_status, case_type, officer_name, vehicle_plates
                FROM cases WHERE vehicle_plates LIKE ?
                ORDER BY accident_time DESC LIMIT 5
            ''', (f'%{plate}%',)).fetchall()
            for r in rows:
                reason = f'车牌相同：{plate}'
                if input_date and is_recent(r['accident_time']):
                    reason += f'，时间相近（{r["accident_time"]}）'
                add_result(r, reason, 1 if (input_date and is_recent(r['accident_time'])) else 2)

    # ===== 匹配策略2（中优先级）：同车牌但时间较远 =====
    # （策略1已覆盖，这里不需要重复）

    # ===== 匹配策略3（辅助）：时间完全相同时有其他车辆信息参考 =====
    if input_date and not plates:
        # 无车牌时，按时间精确匹配（同日案件），地点作为辅助参考
        rows = db.execute('''
            SELECT id, case_number, accident_time, accident_location,
                   case_status, case_type, officer_name, vehicle_plates
            FROM cases WHERE accident_time = ?
        ''', (date_str,)).fetchall()
        for r in rows:
            reason = f'时间相同：{date_str}'
            if location and len(location) >= 4 and location in (r['accident_location'] or ''):
                reason += f'，地点相近'
            add_result(r, reason, 3)

    # ===== 匹配策略4（低优先级）：时间相近但无车牌，仅地点相似 =====
    # 仅当无任何车牌匹配结果时，才用地点作辅助提示
    if not results and location and len(location) >= 4:
        rows = db.execute('''
            SELECT id, case_number, accident_time, accident_location,
                   case_status, case_type, officer_name, vehicle_plates
            FROM cases WHERE accident_location LIKE ?
            ORDER BY accident_time DESC LIMIT 3
        ''', (f'%{location}%',)).fetchall()
        for r in rows:
            reason = f'地点相近：{location}'
            if input_date and is_recent(r['accident_time']):
                reason += f'，时间相近（{r["accident_time"]}）'
            add_result(r, reason, 4)

    

    # 按优先级排序
    results.sort(key=lambda x: x['priority'])
    for r in results:
        del r['priority']

    return jsonify({'count': len(results), 'cases': results})

@bp.route('/api/cases_by_plate_and_period')
def api_cases_by_plate_and_period():
    """按车牌 + 时间段查询相似案件（支持多车牌、日期范围）"""
    if not session.get('logged_in'):
        return jsonify({'error': '需要登录'}), 401

    plates     = request.args.get('plates', '').strip()
    date_from  = request.args.get('date_from', '').strip()
    date_to    = request.args.get('date_to', '').strip()
    exclude_id = request.args.get('exclude_id', '').strip()

    if not plates:
        return jsonify({'count': 0, 'cases': []})

    plate_list = [p.strip() for p in plates.replace('，', ',').split(',') if p.strip()]
    results    = []
    seen_ids   = set()
    db = get_db()

    for plate in plate_list:
        sql = '''
            SELECT id, case_number, accident_time, accident_location,
                   case_status, case_type, officer_name, vehicle_plates
            FROM cases
            WHERE vehicle_plates LIKE ?
        '''
        params = [f'%{plate}%']

        if date_from:
            sql += ' AND date(accident_time) >= ?'
            params.append(date_from)
        if date_to:
            sql += ' AND date(accident_time) <= ?'
            params.append(date_to)

        sql += ' ORDER BY accident_time DESC'

        for r in db.execute(sql, params).fetchall():
            cid = r['id']
            if cid in seen_ids:
                continue
            if exclude_id and str(cid) == str(exclude_id):
                continue
            seen_ids.add(cid)
            results.append({
                'id':              cid,
                'case_number':     r['case_number'],
                'accident_time':  str(r['accident_time']),
                'accident_location': r['accident_location'],
                'case_status':    r['case_status'],
                'case_type':      r['case_type'],
                'officer_name':   r['officer_name'] or '',
                'vehicle_plates': r['vehicle_plates'] or '',
                'match_plate':    plate,
            })

    
    return jsonify({'count': len(results), 'cases': results})

@bp.route('/api/check_duplicate')
def api_check_duplicate():
    """实时查重：相同事故时间（分钟级）+ 重叠车牌 -> 返回匹配案件"""
    if not session.get('logged_in'):
        return jsonify({'error': 'need login'}), 401

    accident_time = request.args.get('accident_time', '').strip()
    vehicle_plates_str = request.args.get('vehicle_plates', '').strip()
    exclude_id = request.args.get('exclude_id', '').strip()

    if not accident_time or not vehicle_plates_str:
        return jsonify({"count": 0, "cases": []})

    # 标准化输入时间：统一为 "YYYY-MM-DD HH:MM:00"（去掉T）
    norm_time = accident_time.replace('T', ' ')
    if len(norm_time) == 16:  # 无秒，补充秒
        norm_time += ':00'

    input_plates = [p.strip() for p in vehicle_plates_str.replace('，', ',').split(',') if p.strip()]
    if not input_plates:
        return jsonify({"count": 0, "cases": []})

    db = get_db()
    rows = db.execute('''
        SELECT id, case_number, accident_time, accident_location, vehicle_plates
        FROM cases
        WHERE accident_time = ?
    ''', (norm_time,)).fetchall()

    matches = []
    for r in rows:
        if exclude_id and str(r['id']) == str(exclude_id):
            continue
        db_plates = [p.strip() for p in (r['vehicle_plates'] or '').replace('，', ',').split(',') if p.strip()]
        if set(input_plates) & set(db_plates):
            matches.append({
                'id': r['id'],
                'case_number': r['case_number'],
                'accident_time': str(r['accident_time']),
                'accident_location': r['accident_location'],
                'vehicle_plates': r['vehicle_plates'],
            })

    
    return jsonify({"count": len(matches), "cases": matches})

@bp.route('/case/add', methods=['POST'])
def add_case():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('clerk', 'officer', 'reviewer', 'admin')):
        return redirect(url_for('index'))
    
    data = request.form.to_dict()
    case_number = re.sub(r'\s+', '', data.get('case_number', ''))
    conn = get_db()
    
    try:
        cursor = conn.execute('''
            INSERT INTO cases (case_number, accident_time, accident_location, case_status, 
                               case_type, description, settlement_number,
                               officer_name, vehicle_plates, vehicle_impounded,
                               weather, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            case_number,
            datetime.datetime.fromisoformat(data['accident_time']).date(),
            data.get('accident_location'),
            data.get('case_status', 'under_investigation'),
            data.get('case_type', 'property_damage'),
            data.get('description'),
            data.get('settlement_number'),
            data.get('officer_name'),
            data.get('vehicle_plates'),
            data.get('vehicle_impounded', 'no'),
            data.get('weather', ''),
            session['user_id']
        ))
        
        case_id = cursor.lastrowid

        # 保存当事人信息
        i = 0
        while True:
            name = data.get(f'party_name_{i}', '').strip()
            if not name:
                i += 1
                if i > 20:  # 最多20个当事人
                    break
                # 如果姓名为空，跳过但继续检查下一个
                # 如果连续5个都为空，认为已无更多当事人
                empty_count = 0
                while not name and i <= 20:
                    name = data.get(f'party_name_{i}', '').strip()
                    if not name:
                        empty_count += 1
                        if empty_count >= 5:
                            break
                    i += 1
                if empty_count >= 5 or i > 20:
                    break

            role = data.get(f'party_role_{i}', '当事人')
            phone = data.get(f'party_phone_{i}', '').strip()
            id_num = data.get(f'party_id_{i}', '').strip()
            address = data.get(f'party_address_{i}', '').strip()

            conn.execute('''
                INSERT INTO parties (case_id, party_name, party_role, contact_phone, identity_number, address)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (case_id, name, role, phone, id_num, address))
            i += 1

        conn.commit()
        conn.close()
        
        flash('案件创建成功！', 'success')
        return redirect(url_for('case.manage_cases'))
    except sqlite3.IntegrityError:
        flash('案号已存在，请使用新的案号！', 'error')

@bp.route('/case/<int:case_id>/edit', methods=['GET', 'POST'])
def edit_case(case_id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    db = get_db()
    case = db.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
    if not case:
        flash('案件不存在', 'error')
        db.close()
        return redirect(url_for('index'))
    # 权限判断：可以直接编辑 / 需走审批流程 / 无权限
    if can_edit_case(case['created_by'], case['case_status'], case['officer_name'] if 'officer_name' in case.keys() else None):
        pass  # 可以直接编辑，继续显示编辑表单
    elif case['case_status'] == 'closed' and session.get('role') in ('officer', 'clerk', 'video_officer'):
        # 已结案 + 非直接编辑角色 → 走审批流程
        db.close()
        return redirect(url_for('case.request_edit_case', case_id=case_id))
    else:
        flash('权限不足，无法编辑该案件', 'error')
        db.close()
        return redirect(url_for('index'))

    # 判断当前用户是否属于办案一组~八组的 officer
    def is_case_group_officer():
        role = session.get('role', '')
        unit = session.get('unit', '')
        if role != 'officer':
            return False
        # 匹配"办案一组"到"办案八组"或"事故队-三组"到"事故队-九组"
        import re
        return bool(re.match(r'^(办案[一二三四五六七八]组|事故队-[三四五六七八九]组)$', unit))

    if request.method == 'POST':
        data = request.form.to_dict()
        new_case_status = data.get('case_status', 'under_investigation')

        # ===== 办案组结案/定责拦截：必须走调度审核流程 =====
        if new_case_status in ('closed', 'assigned') \
                and case['case_status'] in ('under_investigation', 'case_created'):
            # 检查是否已有待审核申请
            existing = db.execute(
                "SELECT id FROM case_review_requests WHERE case_id=? AND status='pending'",
                (case_id,)
            ).fetchone()
            if existing:
                flash('已有待审核申请，请等待审核员审核后再操作', 'warning')
                db.close()
                return redirect(url_for('case.edit_case', case_id=case_id))
            # 先保存其他字段变化（不更新 case_status）
            try:
                db.execute('''
                    UPDATE cases SET
                        accident_time=?, accident_location=?, weather=?,
                        case_type=?, description=?, settlement_number=?,
                        officer_name=?, vehicle_plates=?, contact_info=?, vehicle_impounded=?,
                        pending_review_type=?
                    WHERE id=?
                ''', (
                    datetime.datetime.fromisoformat(data['accident_time']).isoformat(),
                    ('武汉市江汉区' + data.get('accident_location', '')),
                    data.get('weather', ''),
                    data.get('case_type', 'collision'),
                    data.get('description'),
                    data.get('settlement_number'),
                    data.get('officer_name'),
                    data.get('vehicle_plates'),
                    data.get('contact_info'),
                    data.get('vehicle_impounded', 'no'),
                    new_case_status,
                    case_id
                ))
                # 创建审核申请
                type_label = '已定责' if new_case_status == 'assigned' else '已结案'
                requester_note = data.get('requester_note', '').strip() or f'申请将案件标记为{type_label}'
                db.execute('''
                    INSERT INTO case_review_requests
                        (case_id, requested_by, request_type, requester_note, status)
                    VALUES (?, ?, ?, ?, 'pending')
                ''', (case_id, session['user_id'], new_case_status, requester_note))
                db.commit()
                flash(f'已提交{type_label}审核申请，请等待审核员核对纸质文件后审核确认', 'info')
            except Exception as e:
                flash(f'提交审核失败：{str(e)}', 'error')
            finally:
                db.close()

            return redirect(url_for('case.edit_case', case_id=case_id))

        # ===== 普通保存逻辑（admin/dispatcher/reviewer 或非定责结案操作） =====
        try:
            db.execute('''
                UPDATE cases SET
                    accident_time=?, accident_location=?, case_status=?,
                    case_type=?, description=?, settlement_number=?,
                    officer_name=?, vehicle_plates=?, contact_info=?, vehicle_impounded=?,
                    weather=?
                WHERE id=?
            ''', (
                datetime.datetime.fromisoformat(data['accident_time']).isoformat(),
                ('武汉市江汉区' + data.get('accident_location', '')),
                new_case_status,
                data.get('case_type', 'collision'),
                data.get('description'),
                data.get('settlement_number'),
                data.get('officer_name'),
                data.get('vehicle_plates'),
                data.get('contact_info'),
                data.get('vehicle_impounded', 'no'),
                data.get('weather', ''),
                case_id
            ))
            # 同步更新关联的接警单状态（案件结案/定责时同步 incidents 表）
            if new_case_status in ('closed', 'assigned') and case['incident_id']:
                inc_new_status = 'closed' if new_case_status == 'closed' else 'archived'
                db.execute(
                    'UPDATE incidents SET case_status=?, status=? WHERE id=?',
                    (new_case_status, inc_new_status, case['incident_id'])
                )
            # 保存当事人信息（先删后插）
            db.execute('DELETE FROM parties WHERE case_id=?', (case_id,))
            i = 0
            while True:
                name = data.get(f'party_name_{i}', '').strip()
                if not name:
                    i += 1
                    if i > 20:
                        break
                    continue
                party_role = data.get(f'party_role_{i}', '当事人')
                phone = data.get(f'party_phone_{i}', '').strip()
                vid = data.get(f'party_vehicle_{i}', '').strip()
                plate = data.get(f'party_plate_{i}', '').strip()
                id_num = data.get(f'party_id_{i}', '').strip()
                address = data.get(f'party_address_{i}', '').strip()
                vehicle_stat = data.get(f'party_vehicle_status_{i}', '').strip()
                db.execute('''
                    INSERT INTO parties (case_id, party_name, party_role, contact_phone, vehicle_type,
                                         vehicle_plate, identity_number, address, vehicle_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (case_id, name, party_role, phone, vid, plate, id_num, address, vehicle_stat))
                i += 1
            db.commit()
            flash('案件信息更新成功！', 'success')
        except Exception as e:
            flash(f'更新失败：{str(e)}', 'error')
        finally:
            db.close()

        return redirect(url_for('case.edit_case', case_id=case_id))

    # GET：同时获取证据列表（含文件大小）及待审核申请
    evidence_rows = db.execute('SELECT * FROM evidence WHERE case_id=? ORDER BY id DESC', (case_id,)).fetchall()
    evidence = []
    for row in evidence_rows:
        ev = dict(row)
        fpath = os.path.join(current_app.config['UPLOAD_FOLDER'], str(case_id), ev['file_path'])
        try:
            ev['file_size'] = os.path.getsize(fpath) if os.path.exists(fpath) else None
        except OSError:
            ev['file_size'] = None
        evidence.append(ev)

    # 获取该案件待审核申请（最新一条）
    pending_review = db.execute(
        "SELECT * FROM case_review_requests WHERE case_id=? AND status='pending' ORDER BY requested_at DESC LIMIT 1",
        (case_id,)
    ).fetchone()
    

    # 获取当事人列表
    parties = db.execute("SELECT * FROM parties WHERE case_id=? ORDER BY id ASC", (case_id,)).fetchall()
    
    return render_template('case_edit.html', case=case, evidence=evidence, parties=parties,
                           pending_review=pending_review,
                           is_case_group_officer=is_case_group_officer())

# ==================== 办案组结案/定责调度审核 ====================

@bp.route('/case_reviews', methods=['GET'])
def case_reviews():
    """调度员查看结案/定责审核申请列表"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin', '事故队审核')):
        return redirect(url_for('index'))

    status_filter = request.args.get('status', 'pending')
    db = get_db()
    if status_filter == 'all':
        rows = db.execute('''
            SELECT cr.*, c.case_number, c.accident_location, c.officer_name,
                   u.username AS requester_name, u.unit AS requester_unit,
                   rv.username AS reviewer_name
            FROM case_review_requests cr
            JOIN cases c ON cr.case_id = c.id
            JOIN users u ON cr.requested_by = u.id
            LEFT JOIN users rv ON cr.reviewer_id = rv.id
            ORDER BY cr.requested_at DESC
        ''').fetchall()
    else:
        rows = db.execute('''
            SELECT cr.*, c.case_number, c.accident_location, c.officer_name,
                   u.username AS requester_name, u.unit AS requester_unit,
                   rv.username AS reviewer_name
            FROM case_review_requests cr
            JOIN cases c ON cr.case_id = c.id
            JOIN users u ON cr.requested_by = u.id
            LEFT JOIN users rv ON cr.reviewer_id = rv.id
            WHERE cr.status = ?
            ORDER BY cr.requested_at DESC
        ''', (status_filter,)).fetchall()

    pending_count = db.execute(
        "SELECT COUNT(*) FROM case_review_requests WHERE status='pending'"
    ).fetchone()[0]
    
    return render_template('case_reviews.html', reviews=rows,
                           status_filter=status_filter, pending_count=pending_count)

@bp.route('/case_review/<int:review_id>/approve', methods=['POST'])
def approve_case_review(review_id):
    """调度员审核通过——核对纸质文件后确认结案/定责"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin', '事故队审核')):
        return redirect(url_for('index'))

    reviewer_comment = request.form.get('reviewer_comment', '').strip()
    if not reviewer_comment:
        flash('请填写审核意见（确认已核对纸质文件）', 'error')
        return redirect(url_for('case.case_reviews'))

    db = get_db()
    try:
        review = db.execute('SELECT * FROM case_review_requests WHERE id=?', (review_id,)).fetchone()
        if not review:
            flash('审核申请不存在', 'error')
            db.close()
            return redirect(url_for('case.case_reviews'))
        if review['status'] != 'pending':
            flash('该申请已处理', 'warning')
            db.close()
            return redirect(url_for('case.case_reviews'))

        case_id = review['case_id']
        new_status = review['request_type']  # 'assigned' 或 'closed'

        # 更新审核申请状态
        db.execute('''
            UPDATE case_review_requests SET
                status='approved', reviewer_id=?, reviewed_at=CURRENT_TIMESTAMP,
                reviewer_comment=?
            WHERE id=?
        ''', (session['user_id'], reviewer_comment, review_id))

        # 正式更新案件状态，清除待审核标记
        db.execute('''
            UPDATE cases SET case_status=?, pending_review_type=NULL WHERE id=?
        ''', (new_status, case_id))

        # 同步接警单状态
        case_row = db.execute('SELECT incident_id FROM cases WHERE id=?', (case_id,)).fetchone()
        if case_row and case_row['incident_id']:
            inc_new_status = 'closed' if new_status == 'closed' else 'archived'
            db.execute(
                'UPDATE incidents SET case_status=?, status=? WHERE id=?',
                (new_status, inc_new_status, case_row['incident_id'])
            )

        db.commit()
        type_label = '已定责' if new_status == 'assigned' else '已结案'
        flash(f'审核通过，案件已标记为【{type_label}】', 'success')
    except Exception as e:
        flash(f'审核操作失败：{str(e)}', 'error')
    finally:
        db.close()

    return redirect(url_for('case.case_reviews'))

@bp.route('/case_review/<int:review_id>/reject', methods=['POST'])
def reject_case_review(review_id):
    """调度员驳回审核申请"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin', '事故队审核')):
        return redirect(url_for('index'))

    reviewer_comment = request.form.get('reviewer_comment', '').strip()
    if not reviewer_comment:
        flash('请填写驳回理由', 'error')
        return redirect(url_for('case.case_reviews'))

    db = get_db()
    try:
        review = db.execute('SELECT * FROM case_review_requests WHERE id=?', (review_id,)).fetchone()
        if not review or review['status'] != 'pending':
            flash('申请不存在或已处理', 'warning')
            db.close()
            return redirect(url_for('case.case_reviews'))

        db.execute('''
            UPDATE case_review_requests SET
                status='rejected', reviewer_id=?, reviewed_at=CURRENT_TIMESTAMP,
                reviewer_comment=?
            WHERE id=?
        ''', (session['user_id'], reviewer_comment, review_id))

        # 清除案件的待审核标记
        db.execute(
            'UPDATE cases SET pending_review_type=NULL WHERE id=?',
            (review['case_id'],)
        )

        db.commit()
        flash('已驳回审核申请，案件状态保持不变', 'warning')
    except Exception as e:
        flash(f'操作失败：{str(e)}', 'error')
    finally:
        db.close()

    return redirect(url_for('case.case_reviews'))

@bp.route('/case/<int:case_id>/delete', methods=['POST'])
def delete_case(case_id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))
    
    conn = get_db()
    try:
        conn.execute('DELETE FROM cases WHERE id=?', (case_id,))
        conn.commit()
        conn.close()
        flash('案件已删除！', 'success')
    except Exception as e:
        flash(f'删除失败：{str(e)}', 'error')
    
    return redirect(url_for('case.manage_cases'))

# ==================== 审批流程 ====================

@bp.route('/case/<int:case_id>/submit', methods=['POST'])
def submit_case(case_id):
    """提交案件审批"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('officer', 'reviewer', 'admin')):
        return redirect(url_for('index'))
    
    conn = get_db()
    try:
        conn.execute('''
            UPDATE cases SET approval_status='pending_approval' WHERE id=? AND approval_status='draft'
        ''', (case_id,))
        conn.commit()
        flash('案件已提交审批！', 'success')
    except Exception as e:
        flash(f'提交失败：{str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('case.edit_case', case_id=case_id))

@bp.route('/case/<int:case_id>/approve', methods=['POST'])
def approve_case(case_id):
    """审批通过"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin')):
        return redirect(url_for('index'))
    
    comment = request.form.get('approval_comment', '')
    conn = get_db()
    try:
        conn.execute('''
            UPDATE cases SET 
                approval_status='approved',
                approval_by=?,
                approval_at=CURRENT_TIMESTAMP,
                approval_comment=?
            WHERE id=?
        ''', (session['user_id'], comment, case_id))
        conn.commit()
        flash('案件审批已通过！', 'success')
    except Exception as e:
        flash(f'审批失败：{str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('case.edit_case', case_id=case_id))

@bp.route('/case/<int:case_id>/reject', methods=['POST'])
def reject_case(case_id):
    """审批驳回"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin')):
        return redirect(url_for('index'))
    
    comment = request.form.get('approval_comment', '')
    if not comment:
        flash('驳回必须填写意见！', 'error')
        return redirect(url_for('case.edit_case', case_id=case_id))
    
    conn = get_db()
    try:
        conn.execute('''
            UPDATE cases SET 
                approval_status='rejected',
                approval_by=?,
                approval_at=CURRENT_TIMESTAMP,
                approval_comment=?
            WHERE id=?
        ''', (session['user_id'], comment, case_id))
        conn.commit()
        flash('案件已驳回！', 'success')
    except Exception as e:
        flash(f'操作失败：{str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('case.edit_case', case_id=case_id))

# ==================== 修改申请审批 ====================

@bp.route('/case/<int:case_id>/request_edit', methods=['GET', 'POST'])
def request_edit_case(case_id):
    """录入员提交修改申请"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    db = get_db()
    case = db.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
    if not case:
        flash('案件不存在', 'error')
        db.close()
        return redirect(url_for('index'))

    # 已结案：所有角色均需走审批流程；未结案：只有 clerk/video_officer 需要申请
    if case['case_status'] != 'closed' and session.get('role') != 'clerk' and session.get('role') != 'video_officer':
        db.close()
        return redirect(url_for('case.edit_case', case_id=case_id))

    # 检查是否已有待审批的修改申请，避免重复提交
    pending_req = db.execute(
        "SELECT id, reason, created_at FROM modification_requests WHERE case_id=? AND status='pending' LIMIT 1",
        (case_id,)
    ).fetchone()

    if request.method == 'POST':
        data = request.form.to_dict()
        reason = data.get('reason', '').strip()
        if not reason:
            flash('请填写修改理由', 'error')
            return redirect(url_for('case.request_edit_case', case_id=case_id))

        # 收集案件字段（排除 reason 和 submit 按钮）
        exclude_keys = {'reason', 'submit'}
        form_data = {k: v for k, v in data.items() if k not in exclude_keys}

        db.execute('''
            INSERT INTO modification_requests (case_id, requester_id, form_data, reason)
            VALUES (?, ?, ?, ?)
        ''', (case_id, session['user_id'], json.dumps(form_data, ensure_ascii=False), reason))
        db.commit()
        db.close()

        flash('修改申请已提交，等待调度人员审批！', 'success')
        return redirect(url_for('case.manage_cases'))

    # GET：展示申请表单（复用案件数据）
    evidence_rows = db.execute(
        'SELECT * FROM evidence WHERE case_id=? ORDER BY id DESC', (case_id,)
    ).fetchall()
    evidence = []
    for row in evidence_rows:
        ev = dict(row)
        fpath = os.path.join(current_app.config['UPLOAD_FOLDER'], str(case_id), ev['file_path'])
        try:
            ev['file_size'] = os.path.getsize(fpath) if os.path.exists(fpath) else None
        except OSError:
            ev['file_size'] = None
        evidence.append(ev)
    

    db.close()
    return render_template('request_edit_form.html', case=case, evidence=evidence)

@bp.route('/modification_requests')
def modification_requests():
    """审批页面：列出修改申请（支持状态筛选）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin', 'command', 'dispatcher', '事故队审核')):
        return redirect(url_for('index'))

    # 支持状态筛选：pending / approved / rejected / all
    status_filter = request.args.get('status', 'pending')

    db = get_db()

    sql = '''
        SELECT r.*, c.case_number, u.username as requester_name,
               ru.username as reviewer_name
        FROM modification_requests r
        JOIN cases c ON r.case_id = c.id
        JOIN users u ON r.requester_id = u.id
        LEFT JOIN users ru ON r.reviewer_id = ru.id
    '''
    params = []
    if status_filter != 'all':
        sql += ' WHERE r.status = ?'
        params.append(status_filter)
    sql += ' ORDER BY r.created_at DESC'

    rows = db.execute(sql, params).fetchall()

    # 解析每条申请的 form_data，并获取案件当前值用于对比
    requests = []
    for row in rows:
        req = dict(row)
        form_data = json.loads(req['form_data'])
        req['changes'] = form_data
        case = db.execute('SELECT * FROM cases WHERE id=?', (req['case_id'],)).fetchone()
        req['current'] = dict(case) if case else {}

        # 计算真正有变化的字段（accident_time 去掉秒后对比，避免格式差异误判）
        def _norm(key, val):
            if val is None:
                return ''
            s = str(val).strip().replace(' ', 'T')
            if key == 'accident_time' and len(s) > 16:
                s = s[:16]
            return s

        req['diff_fields'] = set()
        for k, new_v in form_data.items():
            cur_norm = _norm(k, req['current'].get(k))
            new_norm = _norm(k, new_v)
            if cur_norm != new_norm:
                req['diff_fields'].add(k)

        requests.append(req)


    db.close()

    return render_template('modification_requests.html', requests=requests, status_filter=status_filter)

@bp.route('/modification_request/<int:req_id>/approve', methods=['POST'])
def approve_modification(req_id):
    """批准修改申请：按申请的字段更新案件"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin', 'command', 'dispatcher', '事故队审核')):
        return redirect(url_for('index'))

    reviewer_note = request.form.get('reviewer_note', '').strip()
    db = get_db()
    req = db.execute('SELECT * FROM modification_requests WHERE id=?', (req_id,)).fetchone()
    if not req or req['status'] != 'pending':
        flash('申请不存在或已处理', 'error')
        db.close()
        return redirect(url_for('case.modification_requests'))

    # 解析申请的修改字段并更新案件
    form_data = json.loads(req['form_data'])
    case_id = req['case_id']

    # 构造 UPDATE 语句（只更新有变化的字段）
    # 注意：case_status 由审批流程统一管理，不允许通过 form_data 覆盖
    # 注意：police_report_number 已废弃，改用 settlement_number
    allowed_fields = {
        'accident_time', 'accident_location',
        'case_type', 'description', 'officer_name',
        'vehicle_plates', 'contact_info', 'vehicle_impounded'
    }
    updates = {}
    for k, v in form_data.items():
        if k in allowed_fields:
            updates[k] = v

    if updates:
        set_clause = ', '.join(f'{k}=?' for k in updates)
        params = list(updates.values()) + [case_id]
        db.execute(f'UPDATE cases SET {set_clause} WHERE id=?', params)

    # 关键：批准后强制将案件状态设为 under_investigation，使办案人员可以编辑
    db.execute("UPDATE cases SET case_status='under_investigation' WHERE id=?", (case_id,))

    # 更新申请状态
    db.execute('''
        UPDATE modification_requests
        SET status='approved', reviewer_id=?, reviewer_note=?, reviewed_at=CURRENT_TIMESTAMP
        WHERE id=?
    ''', (session['user_id'], reviewer_note, req_id))
    db.commit()
    db.close()

    flash('修改申请已批准，案件已更新！', 'success')
    return redirect(url_for('case.closed_case_review'))

@bp.route('/modification_request/<int:req_id>/reject', methods=['POST'])
def reject_modification(req_id):
    """驳回修改申请"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('reviewer', 'admin', 'command', 'dispatcher', '事故队审核')):
        return redirect(url_for('index'))

    reviewer_note = request.form.get('reviewer_note', '').strip()
    if not reviewer_note:
        flash('驳回必须填写审批意见！', 'error')
        return redirect(url_for('case.closed_case_review'))

    db = get_db()
    db.execute('''
        UPDATE modification_requests
        SET status='rejected', reviewer_id=?, reviewer_note=?, reviewed_at=CURRENT_TIMESTAMP
        WHERE id=? AND status='pending'
    ''', (session['user_id'], reviewer_note, req_id))
    db.commit()
    db.close()

    flash('修改申请已驳回', 'success')
    return redirect(url_for('case.closed_case_review'))

# ==================== 当事人管理 ====================

@bp.route('/case/<int:case_id>/parties', methods=['GET', 'POST'])
def manage_parties(case_id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    db = get_db()
    case = db.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
    if not case:
        flash('案件不存在', 'error')
        db.close()
        return redirect(url_for('index'))

    # 权限检查：clerk 只能管理自己创建案件的当事人
    if not can_edit_case(case['created_by'], case['case_status'], case['officer_name'] if 'officer_name' in case.keys() else None):
        flash('权限不足，无法管理该案件的当事人', 'error')
        db.close()
        return redirect(url_for('index'))

    if request.method == 'POST':
        data = request.form.to_dict()
        action = data.get('action', 'add')

        if action == 'delete':
            party_id = data.get('party_id')
            if party_id:
                db.execute('DELETE FROM parties WHERE id=? AND case_id=?', (party_id, case_id))
                db.commit()
                flash('当事人已删除！', 'success')
            return redirect(url_for('case.manage_parties', case_id=case_id))

        # 添加当事人
        try:
            db.execute('''
                INSERT INTO parties (case_id, party_name, party_role, liability, identity_type,
                                   identity_number, contact_phone, vehicle_plate, address)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                case_id,
                data.get('party_name'),
                data.get('party_role'),
                data.get('liability'),
                data.get('identity_type'),
                data.get('identity_number'),
                data.get('contact_phone'),
                data.get('vehicle_plate'),
                data.get('address')
            ))
            db.commit()
            flash('当事人信息添加成功！', 'success')
        except Exception as e:
            flash(f'添加失败：{str(e)}', 'error')

    parties = db.execute('''
        SELECT * FROM parties WHERE case_id=? ORDER BY id DESC
    ''', (case_id,)).fetchall()
    db.close()

    return render_template('parties.html', case=case, case_id=case_id, parties=parties)

# ==================== 证据管理 ====================

@bp.route('/case/<int:case_id>/evidence', methods=['GET', 'POST'])
def manage_evidence(case_id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], str(case_id))
    os.makedirs(upload_dir, exist_ok=True)

    if request.method == 'POST':
        data = request.form.to_dict()
        action = data.get('action', 'upload')

        conn = get_db()

        # 处理删除证据
        if action == 'delete':
            evidence_id = data.get('evidence_id')
            file_path = data.get('file_path')
            if evidence_id:
                # 删除物理文件
                if file_path:
                    fpath = os.path.join(current_app.config['UPLOAD_FOLDER'], str(case_id), file_path)
                    if os.path.exists(fpath):
                        os.remove(fpath)
                # 删除数据库记录
                conn.execute('DELETE FROM evidence WHERE id=?', (evidence_id,))
                conn.commit()
                flash('证据已删除！', 'success')
            conn.close()
            return redirect(url_for('case.manage_evidence', case_id=case_id))

        # 处理上传证据
        files = request.files.getlist('files')
        next_url = data.get('next', '')
        uploaded_count = 0
        try:
            for idx, file in enumerate(files):
                if file and file.filename:
                    safe_filename = datetime.datetime.now().strftime('%Y%m%d_%H%M%S') + \
                                   f'_{idx}_' + re.sub(r'[^\w.-]', '_', file.filename)
                    file.save(os.path.join(upload_dir, safe_filename))

                    # 自动根据文件扩展名判断类型
                    ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
                    if ext in ('jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp'):
                        evidence_type = 'photo'
                    elif ext in ('mp4', 'avi', 'mov', 'wmv', 'flv', 'mkv', 'webm'):
                        evidence_type = 'video'
                    elif ext in ('pdf', 'doc', 'docx', 'txt'):
                        evidence_type = 'document'
                    else:
                        evidence_type = data.get('evidence_type', 'photo')

                    name = data.get('evidence_name', '')
                    if len(files) > 1:
                        name = (name + f'_{idx+1}') if name else file.filename
                    elif not name:
                        name = file.filename

                    conn.execute('''
                        INSERT INTO evidence (case_id, evidence_name, evidence_type,
                                             file_path, description, upload_date)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (
                        case_id,
                        name,
                        evidence_type,
                        safe_filename,
                        data.get('description', ''),
                        datetime.date.today()
                    ))
                    uploaded_count += 1

            conn.commit()
            flash(f'成功上传 {uploaded_count} 个文件！', 'success')
        except Exception as e:
            flash(f'上传失败：{str(e)}', 'error')
        finally:
            conn.close()

        if next_url:
            return redirect(next_url)
        return redirect(url_for('case.manage_evidence', case_id=case_id))

    db = get_db()
    case = db.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
    if not case:
        flash('案件不存在', 'error')
        db.close()
        return redirect(url_for('index'))
    evidence = db.execute('SELECT * FROM evidence WHERE case_id=? ORDER BY id DESC', (case_id,)).fetchall()
    db.close()
    

    return render_template('evidence.html', case=case, case_id=case_id, evidence=evidence)

# ==================== 附件删除 ====================

@bp.route('/case/<int:case_id>/evidence/<int:evidence_id>/delete', methods=['POST'])
def delete_evidence(case_id, evidence_id):
    """删除附件：同时删除数据库记录和物理文件"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    db = get_db()
    ev = db.execute('SELECT * FROM evidence WHERE id=? AND case_id=?', (evidence_id, case_id)).fetchone()
    if ev:
        # 删除物理文件
        fpath = os.path.join(current_app.config['UPLOAD_FOLDER'], str(case_id), ev['file_path'])
        if os.path.exists(fpath):
            os.remove(fpath)
        # 删除数据库记录
        db.execute('DELETE FROM evidence WHERE id=?', (evidence_id,))
        db.commit()
        flash('附件已删除！', 'success')
    else:
        flash('附件不存在！', 'error')

    db.close()
    next_url = request.args.get('next', '')
    if next_url:
        return redirect(next_url)
    return redirect(url_for('case.edit_case', case_id=case_id))

# ==================== API 接口 ====================

@bp.route('/api/cases.json')
def api_cases():
    """返回所有案件的 JSON 数据"""
    if not session.get('logged_in'):
        return jsonify({'error': '需要登录'}), 401
    
    cases = get_db().execute('''
        SELECT * FROM cases ORDER BY id DESC
    ''').fetchall()
    
    result = []
    for c in cases:
        # 关联当事人数据
        parties = get_db().execute('''
            SELECT * FROM parties WHERE case_id=?
        ''', (c['id'],)).fetchall()
        
        party_data = [{'name': p['party_name'], 'role': p['party_role']} for p in parties]
        
        result.append({
            'id': c['id'],
            'case_number': c['case_number'],
            'accident_time': str(c['accident_time']),
            'location': c['accident_location'],
            'status': c['case_status'],
            'parties_count': len(party_data),
            'created_at': c['created_at']
        })
    
    return jsonify(result)

@bp.route('/case/<int:case_id>/quick_close', methods=['POST'])
def quick_close_case(case_id):
    """快速结案（调度员专用）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin')):
        return redirect(url_for('index'))
    
    settlement = request.form.get('settlement_number', '').strip()
    if not settlement:
        flash('请输入结案编号', 'error')
        return redirect(url_for('case.edit_case', case_id=case_id))
    
    db = get_db()
    db.execute('UPDATE cases SET case_status=?, settlement_number=? WHERE id=?',
        ('closed', settlement, case_id))
    db.execute('INSERT INTO logs (user_id, action, message) VALUES (?, ?, ?)',
        (session['user_id'], '案件结案', '结案编号:' + settlement))
    db.commit()
    db.close()
    flash('案件已结案！结案编号:' + settlement, 'success')
    return redirect(url_for('index'))


@bp.route('/case/<int:case_id>/transfer', methods=['POST'])
def transfer_case(case_id):
    """办案组之间案件流转 / 退回调度"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('officer', 'dispatcher', 'admin')):
        return redirect(url_for('index'))
    
    db = get_db()
    case = db.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
    if not case:
        flash('案件不存在', 'error')
        return redirect(url_for('index'))
    
    target_unit = request.form.get('target_unit', '').strip()
    reason = request.form.get('reason', '').strip()
    
    if not target_unit or not reason:
        flash('请填写完整的流转信息', 'error')
        return redirect(url_for('case.edit_case', case_id=case_id))
    
    old_officer = case['officer_name'] or '未分配'
    
    if target_unit == '__dispatcher__':
        new_officer = '调度待分配'
        log_msg = '案件从 [' + old_officer + '] 退回调度，原因：' + reason
    else:
        new_officer = ''
        log_msg = '案件从 [' + old_officer + '] 流转至 [' + target_unit + ']，原因：' + reason
    
    db.execute('UPDATE cases SET officer_name=? WHERE id=?', (new_officer, case_id))
    
    # 记录流转轨迹
    transfer_type = 'return' if target_unit == '__dispatcher__' else 'transfer'
    db.execute(
        'INSERT INTO case_transfer_log (case_id, case_number, from_holder, to_holder, transfer_type, operator_id, operator_name, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (case_id, case['case_number'], old_officer, new_officer, transfer_type, session['user_id'], session.get('username', ''), reason)
    )
    
    db.execute('INSERT INTO logs (user_id, action, message) VALUES (?, ?, ?)',
        (session['user_id'], '案件流转', log_msg))
    db.commit()
    db.close()
    
    flash('案件已成功流转至 ' + (new_officer or target_unit) + '！', 'success')
    return redirect(url_for('case.edit_case', case_id=case_id))


@bp.route('/uploads/<case_id>/<filename>')
def serve_upload(case_id, filename):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    upload_root = os.path.abspath(current_app.config['UPLOAD_FOLDER'])
    case_dir = os.path.abspath(os.path.join(upload_root, str(case_id)))
    file_path = os.path.abspath(os.path.join(case_dir, filename))

    if not file_path.startswith(case_dir + os.sep):
        return jsonify({'error': '非法文件路径'}), 400

    if os.path.exists(file_path) and os.path.isfile(file_path):
        return send_file(file_path)
    return jsonify({'error': '文件不存在'}), 404

# ==================== 用户管理（仅管理员） ====================


