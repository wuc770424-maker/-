# incident - 接警管理蓝图
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import sqlite3
import os

bp = Blueprint('incident', __name__, template_folder='templates')

def gen_incident_number(source='command'):
    """生成接警单号：JJ-YYYY-NNNN 或 SP-YYYY-NNNN"""
    prefix = 'SP' if source == 'video' else 'JJ'
    year = datetime.datetime.now().year
    db = get_db()
    row = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE incident_number LIKE ?",
        (f'{prefix}-{year}-%',)
    ).fetchone()
    seq = (row['cnt'] if row else 0) + 1
    return f'{prefix}-{year}-{seq:04d}'


def gen_archive_no(received_at):
    """生成档案号：DA-YYYYMMDD-NNN"""
    try:
        accident_date = received_at[:10].replace('-', '')
    except (TypeError, AttributeError, IndexError):
        accident_date = datetime.datetime.now().strftime('%Y%m%d')
    prefix = f'DA-{accident_date}-'
    db = get_db()
    last = db.execute(
        'SELECT archive_no FROM incidents WHERE archive_no LIKE ? ORDER BY archive_no DESC LIMIT 1',
        (prefix + '%',)
    ).fetchone()
    if last and last['archive_no']:
        seq = int(last['archive_no'].split('-')[-1]) + 1
    else:
        seq = 1
    return f'DA-{accident_date}-{seq:03d}'


def gen_case_number(received_at, archive_no=None):
    """生成案号：DA-YYYYMMDD-SEQ，按事故日期+当天流水号"""
    if archive_no:
        return archive_no
    try:
        accident_date = received_at[:10].replace('-', '') if received_at else datetime.datetime.now().strftime('%Y%m%d')
    except (TypeError, AttributeError, IndexError):
        accident_date = datetime.datetime.now().strftime('%Y%m%d')
    prefix = 'DA-' + accident_date + '-'
    db = get_db()
    last = db.execute(
        'SELECT case_number FROM cases WHERE case_number LIKE ? ORDER BY case_number DESC LIMIT 1',
        (prefix + '%',)
    ).fetchone()
    if last and last['case_number']:
        seq = int(last['case_number'].rsplit('-', 1)[-1]) + 1
    else:
        seq = 1
    return 'DA-' + accident_date + '-' + f'{seq:03d}'

@bp.route('/incidents')
def incident_list():
    """接警单列表（指挥平台视角：command/dispatcher/admin/reviewer/officer）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('command', 'dispatcher', 'officer', 'reviewer', 'admin')):
        return redirect(url_for('index'))

    status_filter = request.args.get('status', '') or ''
    case_status_filter = request.args.get('case_status', '') or ''
    # 默认显示待派发（pending）
    if not status_filter and not case_status_filter:
        status_filter = 'pending'
    source_filter = request.args.get('source', 'command')
    sort_by = request.args.get('sort_by', 'time')
    sort_order = request.args.get('sort_order', 'desc')
    page = request.args.get('page', 1, type=int)
    per_page = 20
    offset = (page - 1) * per_page
    show_all = request.args.get('show_all', '0') == '1'

    db = get_db()

    # 获取当前用户单位（调度员限定）
    user_unit = None
    if session.get('role') == 'dispatcher':
        u = db.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
        user_unit = u['unit'] if u and u['unit'] else None

    # 构建查询条件
    cond = ''
    params = [source_filter]
    # show_all=1 时显示全部记录，否则默认仅显示最近30天
    if not show_all:
        cond += ' AND i.received_at >= datetime(\'now\', \'-30 days\')'
    # 默认排除已合并的警情
    if status_filter != 'merged':
        cond += ' AND (i.merged_into IS NULL OR i.merged_into = 0)'
    else:
        cond += ' AND i.merged_into IS NOT NULL AND i.merged_into != 0'
    if user_unit:
        cond += ' AND i.assigned_unit = ?'
        params.append(user_unit)
    if session.get('role') == 'officer':
        user_unit = session.get('unit', '')
        if user_unit.startswith('事故队-'):
            cond += ' AND (i.dispatched_to = ? OR (i.dispatched_unit = ? AND i.dispatched_to IS NULL))'
            params.append(session['user_id'])
            params.append(user_unit)
        else:
            cond += ' AND i.dispatched_to = ?'
            params.append(session['user_id'])
    if status_filter:
        if status_filter == 'returned':
            # 已转派：查 incident_logs 中有"转派"记录的案件（含 returned/forwarded/reassigned）
            cond += ' AND i.id IN (SELECT incident_id FROM incident_logs WHERE action = ?)'
            params.append('转派')
        elif status_filter == 'accident_team':
            # 已派事故队：已派给事故队的案件
            cond += " AND i.assigned_unit LIKE ? AND i.status IN (?,?) AND datetime(i.dispatched_at) >= datetime('now', '-30 days')"
            params.append('事故队%')
            params.append('unit_assigned')
            params.append('dispatched')
        elif status_filter == 'dispatched':
            # 已派民警：只显示3天内的派警
            cond += " AND i.status=? AND datetime(i.dispatched_at) >= datetime('now', '-3 days')"
            params.append('dispatched')
        elif status_filter == 'unit_assigned':
            # 已派单位：包括 unit_assigned +（已直接派民警的事故队）
            cond += ' AND (i.status=? OR (i.status=? AND i.assigned_unit LIKE ?))'
            params.append('unit_assigned')
            params.append('dispatched')
            params.append('事故队%')
        else:
            cond += ' AND i.status=?'
            params.append(status_filter)
    if case_status_filter:
        # 按case_status筛选（已定责/已结案），指挥平台只能看一~四中队和机动队，且只显示30天内的案件
        cond += " AND i.case_status=? AND i.assigned_unit IN (?,?,?,?,?) AND datetime(i.received_at) >= datetime('now', '-30 days')"
        params.append(case_status_filter)
        params.extend(['一中队', '二中队', '三中队', '四中队', '机动队'])
    elif not status_filter and not case_status_filter:
        # 默认排除已建案、已派单位、事故队、已定责/已结案的接警单
        cond += ' AND i.status NOT IN (?, ?, ?, ?) AND (i.case_status IS NULL OR i.case_status = ?)'
        cond += ' AND (i.assigned_unit IS NULL OR i.assigned_unit NOT LIKE ?)'
        params.append('case_created')
        params.append('unit_assigned')
        params.append('dispatched')
        params.append('accepted')
        params.append('')
        params.append('事故队%')

    # 总数查询（用于分页）
    count_sql = 'SELECT COUNT(*) as cnt FROM incidents i WHERE i.source = ?' + cond
    total = db.execute(count_sql, params).fetchone()['cnt']
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1

    # 主查询
    order_field_map = {
        'time': 'i.received_at',
        'status': 'i.status',
        'location': 'i.location',
        'type': 'i.incident_type',
        'unit': 'i.assigned_unit',
        'officer': 'u2.username',
    }
    order_field = order_field_map.get(sort_by, 'i.received_at')
    order_dir = 'ASC' if sort_order == 'asc' else 'DESC'

    sql = '''
        SELECT COALESCE(i.case_remark, c.case_remark) as case_remark,
               i.*, u1.username as creator_name,
               u2.username as officer_name,
               u3.username as returned_by_name,
               u3.unit as returned_by_unit,
               c.case_number as case_number,
               COALESCE(i.case_status, c.case_status) as case_status,
               (SELECT il.detail FROM incident_logs il WHERE il.incident_id = i.id AND il.action IN ('转派', '流转办案组') ORDER BY il.created_at DESC LIMIT 1) as reassign_detail,
               (SELECT il.operator_id FROM incident_logs il WHERE il.incident_id = i.id AND il.action IN ('转派', '流转办案组') ORDER BY il.created_at DESC LIMIT 1) as reassign_operator_id
        FROM incidents i
        JOIN users u1 ON i.created_by = u1.id
        LEFT JOIN users u2 ON i.dispatched_to = u2.id
        LEFT JOIN users u3 ON i.returned_by = u3.id
        LEFT JOIN cases c ON i.case_id = c.id
        WHERE i.source = ?
    ''' + cond + f' ORDER BY {order_field} {order_dir} LIMIT ? OFFSET ?'
    params.extend([per_page, offset])
    incidents_raw = db.execute(sql, params).fetchall()

    # 统一转为 dict（sqlite3.Row 不支持 .get()）
    incidents = [dict(inc) for inc in incidents_raw]

    # 为有转派记录的案件补充操作者信息（用户名、单位）
    operator_ids = list(set(i.get('reassign_operator_id') for i in incidents if i.get('reassign_operator_id')))
    if operator_ids:
        operator_map = {}
        placeholders = ','.join('?' * len(operator_ids))
        op_rows = db.execute(
            f'SELECT id, username, unit, role FROM users WHERE id IN ({placeholders})',
            operator_ids
        ).fetchall()
        operator_map = {r['id']: r for r in op_rows}
        for inc in incidents:
            op_id = inc.get('reassign_operator_id')
            if op_id and op_id in operator_map:
                inc['reassign_operator_name'] = operator_map[op_id]['username']
                inc['reassign_operator_unit'] = operator_map[op_id]['unit']
            else:
                inc['reassign_operator_name'] = None
                inc['reassign_operator_unit'] = None

    # 预警统计
    warn_48h = db.execute('''
        SELECT COUNT(*) as cnt FROM incidents
        WHERE status='pending' AND source=?
          AND datetime(received_at) <= datetime('now', '-48 hours')
    ''', (source_filter,)).fetchone()['cnt']
    warn_24h = db.execute('''
        SELECT COUNT(*) as cnt FROM incidents
        WHERE status='dispatched' AND source=?
          AND datetime(dispatched_at) <= datetime('now', '-24 hours')
    ''', (source_filter,)).fetchone()['cnt']
    # 已转派数量（incident_logs 中有转派记录的案件数）
    returned_count = 0
    if session.get('role') in ('command', 'admin', 'reviewer'):
        returned_count = db.execute(
            "SELECT COUNT(DISTINCT incident_id) as cnt FROM incident_logs WHERE action='转派'"
        ).fetchone()['cnt']

    
    return render_template('incidents.html',
                           incidents=incidents,
                           status_filter=status_filter,
                           case_status_filter=case_status_filter,
                           source_filter=source_filter,
                           sort_by=sort_by,
                           sort_order=sort_order,
                           warn_48h=warn_48h,
                           warn_24h=warn_24h,
                           returned_count=returned_count,
                           page=page,
                           total_pages=total_pages,
                           total=total,
                           per_page=per_page,
                           show_all=show_all,
                           new_incident_count=0)

@bp.route('/incident/new', methods=['GET', 'POST'])
def new_incident():
    """接警录入（指挥平台 command 角色）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('command', 'admin')):
        return redirect(url_for('index'))

    if request.method == 'POST':
        data = request.form.to_dict()

        # 地址处理：前端已拼接"武汉市江汉区+街道"，若未拼接则兜底
        raw_location = data.get('location', '').strip()
        if raw_location and not raw_location.startswith('武汉市江汉区'):
            raw_location = '武汉市江汉区' + raw_location

        # 建议辖区中队：前端自动识别，仅供指挥人员参考，不自动分配
        suggested_unit = data.get('suggested_unit', '').strip() or None

        # 始终保持 pending 状态，由指挥人员手动派发
        incident_number = gen_incident_number('command')
        db = get_db()
        try:
            db.execute('''
                INSERT INTO incidents
                    (incident_number, received_at, accident_time, location, incident_type,
                     caller_info, description, source, status, created_by, weather)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            ''', (
                incident_number,
                data.get('received_at'),
                data.get('accident_time') or None,
                raw_location,
                data.get('incident_type', 'collision'),
                data.get('caller_info'),
                data.get('description'),
                'command',
                'pending',
                session['user_id'],
                data.get('weather', ''),
            ))
            db.commit()
            new_id = db.execute('SELECT last_insert_rowid()').fetchone()[0]
            flash(f'接警单 {incident_number} 已录入，等待派发至单位', 'success')
            # inline=1 时从接警单列表内联表单提交，录入后留在列表页
            if data.get('inline') == '1':
                return redirect(url_for('incident.incident_list'))
            if suggested_unit:
                return redirect(url_for('incident.incident_detail', iid=new_id, suggested=suggested_unit))
            else:
                return redirect(url_for('incident.incident_detail', iid=new_id))
        except Exception as e:
            flash(f'录入失败：{str(e)}', 'error')
        finally:
            pass

    now_str = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')
    return render_template('incident_form.html', mode='command', now_str=now_str, incident=None)

@bp.route('/api/check_incident_duplicate', methods=['GET'])
def api_check_incident_duplicate():
    """接警重复检测 API：30分钟窗口 + 精确路段匹配"""
    if not session.get('logged_in'):
        return jsonify({'code': 401, 'message': '未登录'})

    street      = request.args.get('street', '').strip()
    received_at = request.args.get('received_at', '').strip()
    caller_info = request.args.get('caller_info', '').strip()
    plate_no    = request.args.get('plate', '').strip()

    # 参数校验
    if not street and not plate_no:
        return jsonify({'code': 400, 'message': '缺少查询条件'})

    try:
        # 解析时间
        if received_at:
            ref_time = datetime.datetime.fromisoformat(received_at.replace('T', ' '))
        else:
            ref_time = datetime.datetime.now()
    except ValueError:
        return jsonify({'code': 400, 'message': '时间格式错误'})

    # 时间窗口 ±30 分钟
    window_min = (ref_time - datetime.timedelta(minutes=30)).strftime('%Y-%m-%d %H:%M')
    window_max = (ref_time + datetime.timedelta(minutes=30)).strftime('%Y-%m-%d %H:%M')

    db = get_db()
    matches = []

    # ---- 查询1：精确路段匹配（街道文本完全包含在已存地址中）----
    if street:
        full_location = '武汉市江汉区' + street
        rows = db.execute('''
            SELECT id, incident_number, received_at, location, incident_type,
                   caller_info, status, assigned_unit, created_at
            FROM incidents
            WHERE received_at BETWEEN ? AND ?
              AND location LIKE ?
            ORDER BY received_at DESC
        ''', (window_min, window_max, '%' + full_location + '%')).fetchall()

        for r in rows:
            matches.append({
                'id':             r['id'],
                'incident_number': r['incident_number'],
                'received_at':     r['received_at'],
                'location':        r['location'],
                'incident_type':   r['incident_type'],
                'caller_info':     r['caller_info'] or '',
                'status':          r['status'],
                'assigned_unit':   r['assigned_unit'] or '',
                'match_reason':    '地点一致',
            })

    # ---- 查询2：号牌匹配（从 caller_info 中提取号牌）----
    if caller_info or plate_no:
        # 提取鄂A/鄂B等 + 5位字母数字组合
        plate_pattern = re.compile(r'[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领][A-Z][A-Z0-9]{4,5}[A-Z0-9挂学警港澳]?')
        new_plates = plate_pattern.findall(caller_info + ' ' + plate_no)

        for plate in new_plates:
            rows = db.execute('''
                SELECT id, incident_number, received_at, location, incident_type,
                       caller_info, status, assigned_unit, created_at
                FROM incidents
                WHERE received_at BETWEEN ? AND ?
                  AND caller_info LIKE ?
                ORDER BY received_at DESC
            ''', (window_min, window_max, '%' + plate + '%')).fetchall()

            for r in rows:
                # 避免重复添加
                if not any(m['id'] == r['id'] for m in matches):
                    matches.append({
                        'id':             r['id'],
                        'incident_number': r['incident_number'],
                        'received_at':     r['received_at'],
                        'location':        r['location'],
                        'incident_type':   r['incident_type'],
                        'caller_info':     r['caller_info'] or '',
                        'status':          r['status'],
                        'assigned_unit':   r['assigned_unit'] or '',
                        'match_reason':    f'号牌一致：{plate}',
                    })

    

    # 按时间倒序
    matches.sort(key=lambda x: x['received_at'], reverse=True)

    return jsonify({
        'code':    200,
        'message': f'发现 {len(matches)} 条疑似重复警情' if matches else '未发现重复警情',
        'data': {
            'count':    len(matches),
            'matches':  matches,
            'query': {
                'street':      street,
                'received_at': received_at,
                'window_min':  window_min,
                'window_max':  window_max,
            }
        }
    })

@bp.route('/api/mark_returned', methods=['POST'])
def api_mark_returned():
    """指挥中心标记接警单为被退回（中队电台回呼无法处理时由指挥中心标注）"""
    if not session.get('logged_in'):
        return jsonify({'code': 401, 'message': '未登录'})
    if not require_role(('command', 'admin')):
        return jsonify({'code': 403, 'message': '无权限'})

    incident_id = request.form.get('incident_id', '').strip()
    if not incident_id or not incident_id.isdigit():
        return jsonify({'code': 400, 'message': '缺少接警单ID'})

    db = get_db()
    inc = db.execute('SELECT id, status FROM incidents WHERE id=?', (int(incident_id),)).fetchone()
    if not inc:
        
        return jsonify({'code': 404, 'message': '接警单不存在'})
    if inc['status'] == 'returned':
        
        return jsonify({'code': 400, 'message': '该接警单已是被退回状态'})

    try:
        db.execute('UPDATE incidents SET status=? WHERE id=?', ('returned', int(incident_id)))
        db.commit()
        
        return jsonify({'code': 200, 'message': '已标记为被退回'})
    except Exception as e:
        
        return jsonify({'code': 500, 'message': f'操作失败：{str(e)}'})

@bp.route('/api/merge_incidents', methods=['POST'])
def api_merge_incidents():
    """合并警情API
    模式一（从列表合并）：source_id=源接警单ID, merge_target=目标主单ID
    模式二（录入时合并）：merge_target=目标主单ID, location等表单字段（创建新记录再合并）
    """
    if not session.get('logged_in'):
        return jsonify({'code': 401, 'message': '未登录'})
    if not require_role(('command', 'admin')):
        return jsonify({'code': 403, 'message': '无权限'})

    data = request.form.to_dict()
    merge_target = data.get('merge_target', '').strip()
    if not merge_target or not merge_target.isdigit():
        return jsonify({'code': 400, 'message': '缺少合并目标ID'})

    merge_target_id = int(merge_target)
    db = get_db()

    # 检查目标是否存在
    target = db.execute('SELECT id, incident_number FROM incidents WHERE id=?', (merge_target_id,)).fetchone()
    if not target:
        
        return jsonify({'code': 404, 'message': '目标接警单不存在'})

    # 模式一：直接将已有接警单标记为已合并
    source_id = data.get('source_id', '').strip()
    if source_id and source_id.isdigit():
        source_id = int(source_id)
        if source_id == merge_target_id:
            
            return jsonify({'code': 400, 'message': '不能将接警单合并到自身'})
        source = db.execute('SELECT id, incident_number FROM incidents WHERE id=?', (source_id,)).fetchone()
        if not source:
            
            return jsonify({'code': 404, 'message': '源接警单不存在'})
        try:
            db.execute('UPDATE incidents SET status=?, merged_into=? WHERE id=?', ('merged', merge_target_id, source_id))
            db.commit()
            
            return jsonify({'code': 200, 'message': '合并成功', 'target_number': target['incident_number']})
        except Exception as e:
            
            return jsonify({'code': 500, 'message': f'合并失败：{str(e)}'})

    # 模式二：创建新记录再合并（录入时查重合并）
    raw_location = data.get('location', '').strip()
    if raw_location and not raw_location.startswith('武汉市江汉区'):
        raw_location = '武汉市江汉区' + raw_location

    try:
        incident_number = gen_incident_number('command')
        db.execute('''
            INSERT INTO incidents
                (incident_number, received_at, location, incident_type,
                 caller_info, description, source, status, created_by, merged_into, weather)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        ''', (
            incident_number,
            data.get('received_at'),
            raw_location,
            data.get('incident_type', 'collision'),
            data.get('caller_info'),
            data.get('description'),
            'command',
            'merged',
            session['user_id'],
            merge_target_id,
            data.get('weather', ''),
        ))
        db.commit()
        flash(f'已合并至接警单 {target["incident_number"]}', 'success')
        
        return jsonify({'code': 200, 'message': '合并成功', 'target_number': target['incident_number']})
    except Exception as e:
        
        return jsonify({'code': 500, 'message': f'合并失败：{str(e)}'})

@bp.route('/api/officers_by_unit/<unit_name>')
def api_officers_by_unit(unit_name):
    """根据单位名称查询该单位下的民警列表（用于派发联动）"""
    if not session.get('logged_in'):
        return jsonify({'code': 401, 'message': '未登录'})
    db = get_db()
    rows = db.execute(
        "SELECT id, username FROM users WHERE role IN ('officer','dispatcher','clerk') AND unit=? ORDER BY username",
        (unit_name,)
    ).fetchall()
    
    return jsonify({'code': 200, 'officers': [dict(r) for r in rows]})

@bp.route('/incident/<int:iid>')
def incident_detail(iid):
    """接警单详情"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    db = get_db()
    inc = db.execute('''
        SELECT i.*,
               u1.username as creator_name,
               u2.username as officer_username,
               u3.username as reassigned_by_name
        FROM incidents i
        JOIN users u1 ON i.created_by = u1.id
        LEFT JOIN users u2 ON i.dispatched_to = u2.id
        LEFT JOIN users u3 ON i.reassigned_by = u3.id
        WHERE i.id=?
    ''', (iid,)).fetchone()
    if not inc:
        flash('接警单不存在', 'error')
        
        return redirect(url_for('incident.incident_list'))

    # 关联案件
    linked_case = None
    if inc['case_id']:
        linked_case = db.execute('SELECT id, case_number, case_status FROM cases WHERE id=?',
                                  (inc['case_id'],)).fetchone()

    # 查询已合并到本条的子警情
    merged_sub = db.execute('''
        SELECT i.id, i.incident_number, i.received_at, i.location, i.caller_info,
               i.description, i.incident_type, i.status,
               u.username as creator_name
        FROM incidents i
        JOIN users u ON i.created_by = u.id
        WHERE i.merged_into = ?
        ORDER BY i.received_at ASC
    ''', (iid,)).fetchall()

    # 如果本条本身是被合并的子单，查询其主单
    merged_parent = None
    if inc['merged_into']:
        merged_parent = db.execute('''
            SELECT id, incident_number, received_at, location
            FROM incidents WHERE id = ?
        ''', (inc['merged_into'],)).fetchone()

    # 可派发的民警列表（按接警单的 assigned_unit 过滤）
    if inc['assigned_unit']:
        if inc['assigned_unit'] == '事故队':
            officers = db.execute(
                "SELECT id, username, unit, role FROM users WHERE role IN ('officer','dispatcher','clerk') AND (unit=? OR unit LIKE ?) ORDER BY unit, username",
                ('事故队', '事故队-%')
            ).fetchall()
        else:
            officers = db.execute(
                "SELECT id, username, unit, role FROM users WHERE role IN ('officer','dispatcher','clerk') AND unit=? ORDER BY username",
                (inc['assigned_unit'],)
            ).fetchall()
    else:
        officers = []

    # 所有民警按单位分组（供派发/转派按钮组直接显示）
    # 事故队优先排在前面
    all_officers_rows = db.execute("""SELECT id, username, unit, role FROM users WHERE role IN ('officer','dispatcher','clerk') ORDER BY CASE unit
            WHEN '一中队' THEN 1 WHEN '二中队' THEN 2 WHEN '三中队' THEN 3 WHEN '四中队' THEN 4
            WHEN '机动队' THEN 5 WHEN '事故队' THEN 6
            WHEN '事故队-办案一组' THEN 7 WHEN '事故队-办案二组' THEN 8 WHEN '事故队-办案三组' THEN 9 WHEN '事故队-办案四组' THEN 10
            WHEN '事故队-办案五组' THEN 11 WHEN '事故队-办案六组' THEN 12 WHEN '事故队-办案七组' THEN 13 WHEN '事故队-办案八组' THEN 14
            ELSE 99 END, username"""
    ).fetchall()
    all_officers_by_unit = {}
    for o in all_officers_rows:
        all_officers_by_unit.setdefault(o['unit'], []).append(o)
    # 重排：事故队放最前面
    from collections import OrderedDict
    _priority = lambda u: (0, u) if u.startswith('事故队') else (1, u)
    all_officers_by_unit = OrderedDict(sorted(all_officers_by_unit.items(), key=lambda kv: _priority(kv[0])))

    # 操作日志
    logs = db.execute('''
        SELECT l.action, l.detail, l.created_at, u.username as operator_name
        FROM incident_logs l
        LEFT JOIN users u ON l.operator_id = u.id
        WHERE l.incident_id = ?
        ORDER BY l.created_at ASC
    ''', (iid,)).fetchall()

    # 待派发接警单列表（最近10条，排除当前这条）
    pending_incidents = []
    if session.get('role') in ('command', 'admin', 'reviewer'):
        pending_incidents = db.execute('''
            SELECT i.id, i.incident_number, i.received_at, i.location, i.incident_type,
                   u.username as creator_name
            FROM incidents i
            JOIN users u ON i.created_by = u.id
            WHERE i.status = 'pending' AND i.id != ?
            ORDER BY i.received_at DESC
            LIMIT 10
        ''', (iid,)).fetchall()

    

    # 录入时前端识别的建议辖区中队（来自URL参数，仅作参考提示）
    suggested_unit = request.args.get('suggested', '').strip() or None

    return render_template('incident_detail.html', inc=inc, linked_case=linked_case,
                           officers=officers, all_officers_by_unit=all_officers_by_unit,
                           suggested_unit=suggested_unit,
                           merged_sub=merged_sub, merged_parent=merged_parent,
                           incident_logs=logs, pending_incidents=pending_incidents)

@bp.route('/incident/<int:iid>/assign_unit', methods=['POST'])
def assign_unit(iid):
    """派发单位+民警（指挥室/调度员/管理员操作）：一步完成派发"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('command', 'dispatcher', 'admin', 'reviewer')):
        return redirect(url_for('index'))

    assigned_unit = request.form.get('assigned_unit', '').strip()
    officer_id = request.form.get('officer_id', '').strip()

    if not assigned_unit:
        flash('请选择派发单位', 'error')
        return redirect(url_for('incident.incident_detail', iid=iid))
    
    # 事故队只能派给调度员（周艳/李芳），不能直接派给办案组或ADMIN
    if assigned_unit == '事故队' and officer_id:
        db = get_db()
        o = db.execute('SELECT role FROM users WHERE id=? AND unit=?', (int(officer_id), '事故队')).fetchone()
        if not o or o['role'] != 'dispatcher':
            flash('事故队只能派给调度员（周艳/李芳）', 'error')
            return redirect(url_for('incident.incident_detail', iid=iid))

    # 指挥中心直接派发给办案组（事故队-三组 ~ 事故队-九组等）
    if assigned_unit.startswith('事故队-'):
        db = get_db()
        inc = db.execute('SELECT received_at FROM incidents WHERE id=?', (iid,)).fetchone()
        archive_no = gen_archive_no(inc['received_at']) if inc else gen_archive_no(None)
        try:
            db.execute('''UPDATE incidents SET assigned_unit=?, status='dispatched',
                          dispatched_to=NULL, dispatched_unit=?,
                          dispatched_at=datetime('now','localtime'), archive_no=?
                          WHERE id=? AND status='pending' ''',
                       (assigned_unit, assigned_unit, archive_no, iid))
            db.execute('''INSERT INTO incident_logs (incident_id, action, detail, operator_id)
                          VALUES (?, ?, ?, ?)''',
                       (iid, '派发办案组', f'指挥中心直接派发给 {assigned_unit}', session['user_id']))
            db.commit()
            flash(f'已成功派发给 {assigned_unit}', 'success')
        except Exception as e:
            flash(f'派发失败：{str(e)}', 'error')
        return redirect(url_for('incident.incident_detail', iid=iid))

    db = get_db()
    try:
        if officer_id:
            officer = db.execute('SELECT username FROM users WHERE id=?', (int(officer_id),)).fetchone()
            officer_name = officer['username'] if officer else officer_id
            inc_data = db.execute('SELECT received_at FROM incidents WHERE id=?', (iid,)).fetchone()
            archive_no = gen_archive_no(inc_data['received_at']) if inc_data else gen_archive_no(None)
            # 事故队派给调度员（周艳/李芳），状态为 unit_assigned，由调度员再派给办案组
            if assigned_unit == '事故队':
                new_status = 'unit_assigned'
            else:
                new_status = 'dispatched'
            db.execute('''
                UPDATE incidents
                SET assigned_unit=?, status=?, dispatched_to=?,
                    dispatched_unit=?, dispatched_at=datetime('now','localtime'), archive_no=?
                WHERE id=? AND status='pending'
            ''', (assigned_unit, new_status, int(officer_id), assigned_unit, archive_no, iid))
            db.execute('''
                INSERT INTO incident_logs (incident_id, action, detail, operator_id)
                VALUES (?, ?, ?, ?)
            ''', (iid, '派发', f'派发给 {assigned_unit} - 民警 {officer_name}', session['user_id']))
            db.commit()
            flash(f'已派发给 {assigned_unit} - 民警 {officer_name}', 'success')
        else:
            # 只派发单位，不选民警（保持 unit_assigned 状态）
            db.execute('''
                UPDATE incidents
                SET assigned_unit=?, status='unit_assigned'
                WHERE id=? AND status='pending'
            ''', (assigned_unit, iid))
            db.execute('''
                INSERT INTO incident_logs (incident_id, action, detail, operator_id)
                VALUES (?, ?, ?, ?)
            ''', (iid, '派发单位', f'派发给 {assigned_unit}', session['user_id']))
            db.commit()
            flash(f'已派发给 {assigned_unit}，请选择民警派送', 'success')
    except Exception as e:
        flash(f'操作失败：{str(e)}', 'error')
    finally:
        pass

    return redirect(url_for('incident.incident_detail', iid=iid))

@bp.route('/incident/<int:iid>/dispatch', methods=['POST'])
def dispatch_incident(iid):
    """调度员派发接警单给民警（unit_assigned → dispatched）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin', 'reviewer')):
        return redirect(url_for('index'))

    officer_id = request.form.get('officer_id', '').strip()
    if not officer_id:
        flash('请选择派发民警', 'error')
        return redirect(url_for('incident.incident_detail', iid=iid))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    unit = inc['assigned_unit'] or '290室'
    # 获取民警姓名
    officer = db.execute('SELECT username FROM users WHERE id=?', (int(officer_id),)).fetchone()
    officer_name = officer['username'] if officer else officer_id
    archive_no = gen_archive_no(inc['received_at'])
    try:
        # 判断是首次派发还是改派
        is_reassign = inc['status'] in ('dispatched', 'accepted')
        if is_reassign:
            # 改派：保留原档案号，重置为待接单，更新民警和时间
            db.execute('''
                UPDATE incidents
                SET status='dispatched', dispatched_to=?, dispatched_unit=?, dispatched_at=datetime('now','localtime'), accepted_at=NULL
                WHERE id=? AND status IN ('dispatched', 'accepted')
            ''', (int(officer_id), unit, iid))
            # 获取原派发民警名
            old_officer = db.execute('SELECT username FROM users WHERE id=?', (inc['dispatched_to'],)).fetchone()
            old_name = old_officer['username'] if old_officer else '未知'
            db.execute('''
                INSERT INTO incident_logs (incident_id, action, detail, operator_id)
                VALUES (?, ?, ?, ?)
            ''', (iid, '改派民警', f'{unit} - 由 {old_name} 改派给 {officer_name}', session['user_id']))
            flash('已成功改派民警！', 'success')
        else:
            # 首次派发
            db.execute('''
                UPDATE incidents
                SET status='dispatched', dispatched_to=?, dispatched_unit=?, dispatched_at=datetime('now','localtime'), archive_no=?
                WHERE id=? AND status='unit_assigned'
            ''', (int(officer_id), unit, archive_no, iid))
            db.execute('''
                INSERT INTO incident_logs (incident_id, action, detail, operator_id)
                VALUES (?, ?, ?, ?)
            ''', (iid, '派发民警', f'{unit} - 派发给民警 {officer_name}', session['user_id']))
            flash('已成功派发给民警！', 'success')
        db.commit()
    except Exception as e:
        flash(f'派发失败：{str(e)}', 'error')
    finally:
        pass

    return redirect(url_for('incident.incident_detail', iid=iid))

@bp.route('/incident/<int:iid>/dispatch_group', methods=['POST'])
def dispatch_group(iid):
    """调度员直接派发给办案组（组内所有民警可见）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('dispatcher', 'admin')):
        return redirect(url_for('index'))

    group_name = request.form.get('group_name', '').strip()
    if not group_name:
        flash('请选择办案组', 'error')
        return redirect(url_for('incident.my_dispatches'))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc or inc['status'] not in ('unit_assigned', 'dispatched'):
        flash('仅待派单的警情可以派发给办案组', 'error')
        return redirect(url_for('incident.my_dispatches'))

    archive_no = gen_archive_no(inc['received_at'])
    try:
        db.execute('''
            UPDATE incidents
            SET status='dispatched', dispatched_to=NULL, dispatched_unit=?,
                dispatched_at=datetime('now','localtime'), archive_no=?,
                accepted_at=NULL
            WHERE id=?
        ''', (group_name, archive_no, iid))
        db.execute('''
            INSERT INTO incident_logs (incident_id, action, detail, operator_id)
            VALUES (?, ?, ?, ?)
        ''', (iid, '派发办案组', f'派发给 {group_name}', session['user_id']))
        db.commit()
        flash(f'已成功派发给 {group_name} ！', 'success')
    except Exception as e:
        flash(f'派发失败：{str(e)}', 'error')

    return redirect(url_for('incident.my_dispatches'))


@bp.route('/incident/<int:iid>/unit_transfer', methods=['POST'])
def unit_transfer(iid):
    """办案组间流转（待接单情景可转至其他办案组）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('officer', 'dispatcher', 'admin')):
        return redirect(url_for('index'))

    target_unit = request.form.get('target_unit', '').strip()
    reason = request.form.get('reason', '').strip()
    if not target_unit:
        flash('请选择目标单位', 'error')
        return redirect(url_for('incident.my_dispatches'))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc or inc['status'] not in ('dispatched', 'accepted', 'case_created'):
        flash('仅待接单的警情可以流转', 'error')
        return redirect(url_for('incident.my_dispatches'))

    # 查找目标单位的组长账号
    target_user = db.execute(
        'SELECT id, username FROM users WHERE unit=? AND username=unit LIMIT 1',
        (target_unit,)
    ).fetchone()
    if not target_user:
        flash(f'未找到目标单位 {target_unit} 的负责人', 'error')
        return redirect(url_for('incident.my_dispatches'))

    old_unit = inc['assigned_unit']
    old_officer_name = ''
    if inc['dispatched_to']:
        old_o = db.execute('SELECT username FROM users WHERE id=?', (inc['dispatched_to'],)).fetchone()
        if old_o:
            old_officer_name = old_o['username']

    try:
        db.execute('''
            UPDATE incidents
            SET assigned_unit=?, dispatched_to=?, status='dispatched', dispatched_at=datetime('now','localtime'), accepted_at=NULL
            WHERE id=? AND status IN ('dispatched', 'accepted', 'case_created')
        ''', (target_unit, target_user['id'], iid))
        db.execute('''
            INSERT INTO incident_logs (incident_id, action, detail, operator_id)
            VALUES (?, ?, ?, ?)
        ''', (iid, '流转办案组', f'从 {old_unit}({old_officer_name}) 流转至 {target_unit}({target_user["username"]})，原因：{reason}', session['user_id']))
        db.commit()
        flash(f'案件已流转至 {target_unit}', 'success')
    except Exception as e:
        flash(f'流转失败：{str(e)}', 'error')

    return redirect(url_for('incident.my_dispatches'))

@bp.route('/incident/<int:iid>/accept', methods=['POST'])
def accept_incident(iid):
    """民警接单"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('officer', 'admin')):
        return redirect(url_for('index'))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc:
        flash('接警单不存在', 'error')
        
        return redirect(url_for('incident.my_dispatches'))

    # 只有被派发给自己的才能接单（admin 除外）
    if session.get('role') != 'admin' and inc['dispatched_to'] != session['user_id']:
        if inc['dispatched_to'] is not None or inc['dispatched_unit'] is None:
            flash('该警情未派发给您', 'error')
            return redirect(url_for('incident.my_dispatches'))
        user_unit = session.get('unit', '')
        if not user_unit or inc['dispatched_unit'] != user_unit:
            flash('该警情未派发给您的办案组', 'error')
            return redirect(url_for('incident.my_dispatches'))

    db.execute('''
        UPDATE incidents SET status='accepted', accepted_at=CURRENT_TIMESTAMP,
            dispatched_to=?
        WHERE id=? AND status IN ('dispatched', 'accepted', 'case_created')
    ''', (session['user_id'], iid))
    db.execute('''
        INSERT INTO incident_logs (incident_id, action, detail, operator_id)
        VALUES (?, ?, ?, ?)
    ''', (iid, '接单', f'民警 {session["username"]} 已接单', session['user_id']))
    db.commit()
    
    flash('已接单！', 'success')
    return redirect(url_for('incident.incident_detail', iid=iid))

@bp.route('/incident/<int:iid>/reassign', methods=['POST'])
def reassign_incident(iid):
    """转派接警单（command/admin 将已派发/已接单的警情重新派发给其他单位）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('command', 'admin')):
        return redirect(url_for('index'))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc:
        flash('接警单不存在', 'error')
        
        return redirect(url_for('incident.incident_list'))

    if inc['status'] not in ('unit_assigned', 'dispatched', 'accepted'):
        flash('当前状态不允许转派', 'error')
        
        return redirect(url_for('incident.incident_detail', iid=iid))

    new_unit    = request.form.get('assigned_unit', '').strip()
    new_officer_id = request.form.get('officer_id', '').strip()
    reassign_reason = request.form.get('reassign_reason', '').strip()
    if not new_unit:
        flash('请选择处理单位', 'error')
        
        return redirect(url_for('incident.incident_detail', iid=iid))
    if not reassign_reason:
        flash('请填写转派原因', 'error')
        
        return redirect(url_for('incident.incident_detail', iid=iid))

    old_unit = inc['assigned_unit'] or ''

    if new_officer_id:
        # 转派并直接指定民警
        officer = db.execute('SELECT username FROM users WHERE id=?', (int(new_officer_id),)).fetchone()
        officer_name = officer['username'] if officer else new_officer_id
        # 若未生成档案号，转派时自动补生成
        if not inc['archive_no']:
            inc_data = db.execute('SELECT received_at FROM incidents WHERE id=?', (iid,)).fetchone()
            archive_no_val = gen_archive_no(inc_data['received_at']) if inc_data else gen_archive_no(None)
        else:
            archive_no_val = inc['archive_no']
        db.execute('''
            UPDATE incidents
            SET status='unit_assigned',
                assigned_unit=?,
                dispatched_to=NULL,
                dispatched_unit=NULL,
                dispatched_at=NULL,
                accepted_at=NULL,
                archive_no=?,
                reassign_reason=?,
                reassigned_at=datetime('now','localtime'),
                reassigned_by=?
            WHERE id=?
        ''', (new_unit, archive_no_val, reassign_reason, session['user_id'], iid))
        db.execute('''
            INSERT INTO incident_logs (incident_id, action, detail, operator_id)
            VALUES (?, ?, ?, ?)
        ''', (iid, '转派', f'从 {old_unit} 转派至 {new_unit} - 民警 {officer_name}，原因：{reassign_reason}', session['user_id']))
        db.commit()
        
        flash(f'已转派至 {new_unit} - 民警 {officer_name}', 'success')
    else:
        # 只转派单位，不选民警
        db.execute('''
            UPDATE incidents
            SET status='unit_assigned',
                assigned_unit=?,
                dispatched_to=NULL,
                dispatched_at=NULL,
                accepted_at=NULL,
                reassign_reason=?,
                reassigned_at=datetime('now','localtime'),
                reassigned_by=?
            WHERE id=?
        ''', (new_unit, reassign_reason, session['user_id'], iid))
        db.execute('''
            INSERT INTO incident_logs (incident_id, action, detail, operator_id)
            VALUES (?, ?, ?, ?)
        ''', (iid, '转派', f'从 {old_unit} 转派至 {new_unit}，原因：{reassign_reason}', session['user_id']))
        db.commit()
        
        flash('已转派至 ' + new_unit + '，请选择民警派送。', 'success')
    return redirect(url_for('incident.incident_detail', iid=iid))

@bp.route('/incident/<int:iid>/return', methods=['POST'])
def return_incident(iid):
    """民警退回接警单（现场无法处理，电台回呼指挥室）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('officer', 'dispatcher', 'command', 'admin')):
        return redirect(url_for('index'))

    reason = request.form.get('return_reason', '').strip()
    if not reason:
        flash('请填写退回原因', 'error')
        return redirect(url_for('incident.incident_detail', iid=iid))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc:
        flash('接警单不存在', 'error')
        
        return redirect(url_for('incident.incident_list'))

    # 允许退回的状态：dispatched / accepted
    if inc['status'] not in ('dispatched', 'accepted'):
        flash('当前状态不可退回', 'error')
        
        return redirect(url_for('incident.incident_detail', iid=iid))

    try:
        db.execute('''
            UPDATE incidents
            SET status='returned',
                return_reason=?,
                returned_at=CURRENT_TIMESTAMP,
                returned_by=?
            WHERE id=?
        ''', (reason, session['user_id'], iid))
        db.execute('''
            INSERT INTO incident_logs (incident_id, action, detail, operator_id)
            VALUES (?, ?, ?, ?)
        ''', (iid, '退回', f'{inc["assigned_unit"] or ""}退回，原因：{reason}', session['user_id']))
        db.commit()
        flash(f'已标记为退回，原因：{reason}。请指挥平台重新派发给事故队。', 'warning')
    except Exception as e:
        flash(f'操作失败：{str(e)}', 'error')
    finally:
        pass

    return redirect(url_for('incident.incident_detail', iid=iid))

@bp.route('/incident/<int:iid>/forward', methods=['POST'])
def forward_incident(iid):
    """指挥平台将被退回的接警单转发给事故队"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('command', 'admin', 'reviewer')):
        return redirect(url_for('index'))

    forward_to = request.form.get('forward_to', '').strip()
    if not forward_to:
        flash('请选择转发目标单位', 'error')
        return redirect(url_for('incident.incident_detail', iid=iid))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc or inc['status'] != 'returned':
        flash('该接警单不处于退回状态', 'error')
        
        return redirect(url_for('incident.incident_detail', iid=iid))

    try:
        db.execute('''
            UPDATE incidents
            SET status='forwarded',
                forward_to=?,
                forwarded_at=CURRENT_TIMESTAMP,
                assigned_unit=?
            WHERE id=?
        ''', (forward_to, forward_to, iid))
        db.execute('''
            INSERT INTO incident_logs (incident_id, action, detail, operator_id)
            VALUES (?, ?, ?, ?)
        ''', (iid, '转发事故队', f'转发给 {forward_to}', session['user_id']))
        db.commit()
        flash(f'已成功转发给【{forward_to}】处理！', 'success')
    except Exception as e:
        flash(f'转发失败：{str(e)}', 'error')
    finally:
        pass

    return redirect(url_for('incident.incident_detail', iid=iid))

@bp.route('/incidents/returned')
def returned_incidents():
    """被退回接警单列表（指挥平台专用）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('command', 'admin', 'reviewer')):
        return redirect(url_for('index'))

    status_filter = request.args.get('status', 'returned')  # returned / forwarded / all

    db = get_db()
    sql = '''
        SELECT i.*,
               u1.username as creator_name,
               u2.username as officer_username,
               u3.username as returned_by_name,
               u3.unit as returned_by_unit
        FROM incidents i
        JOIN users u1 ON i.created_by = u1.id
        LEFT JOIN users u2 ON i.dispatched_to = u2.id
        LEFT JOIN users u3 ON i.returned_by = u3.id
        WHERE i.source = 'command'
    '''
    if status_filter == 'all':
        sql += " AND i.status IN ('returned', 'forwarded')"
    else:
        sql += " AND i.status = ?"
    sql += ' ORDER BY i.returned_at DESC LIMIT 200'

    if status_filter == 'all':
        incidents = db.execute(sql).fetchall()
    else:
        incidents = db.execute(sql, (status_filter,)).fetchall()

    returned_total = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE status='returned'"
    ).fetchone()['cnt']
    forwarded_total = db.execute(
        "SELECT COUNT(*) as cnt FROM incidents WHERE status='forwarded'"
    ).fetchone()['cnt']

    
    return render_template('returned_incidents.html',
                           incidents=incidents,
                           status_filter=status_filter,
                           returned_total=returned_total,
                           forwarded_total=forwarded_total)

@bp.route('/my_dispatches')
def my_dispatches():
    """我的派单（officer：自己收到的派单；dispatcher：派给本单位的派单）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    role = session.get('role')
    if role not in ('officer', 'dispatcher', 'admin', 'statistician'):
        return redirect(url_for('index'))
    
    # 事故队调度员不再需要我的派单（指挥中心已直接派发给办案组）
    if role == 'dispatcher':
        db_check = get_db()
        u = db_check.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
        if u and u['unit'] == '事故队':
            flash('事故队调度员已无需使用此页面，指挥中心已直接派发给办案组', 'info')
            return render_template('my_dispatches.html', incidents=[], status_counts={},
                                   role=role, status_filter='all',
                                   is_dispatcher=True, is_officer=False,
                                   my_unit='事故队')

    # 状态筛选参数：all-全部，pending-未派发，dispatched-已派单，processing-处理中，done-已完成
    # 调度员默认只看待派单，其他角色看全部
    if role == 'dispatcher':
        status_filter = request.args.get('status', 'pending').strip()
    else:
        status_filter = request.args.get('status', 'all').strip()
    
    db = get_db()
    
    # 获取调度员的单位
    my_unit = None
    if role == 'dispatcher':
        unit_result = db.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
        my_unit = unit_result['unit'] if unit_result else '290室'
    
    # 初始化 status_counts
    status_counts = {'pending': 0, 'outgoing': 0, 'dispatched': 0, 'processing': 0, 'done': 0}
    
    if role == 'admin' or role == 'statistician':
        # 管理员/统计员：看全部，支持按单位筛选
        unit = request.args.get('unit', '').strip()
        sql = '''
            SELECT i.*, u.username as creator_name, u2.username as dispatched_to_name,
                   u2.unit as dispatched_group_name,
                   (SELECT il.detail FROM incident_logs il WHERE il.incident_id = i.id AND il.action IN ('转派', '流转办案组') ORDER BY il.created_at DESC LIMIT 1) as reassign_detail
            FROM incidents i
            JOIN users u ON i.created_by=u.id
            LEFT JOIN users u2 ON i.dispatched_to=u2.id
            WHERE 1=1
        '''
        params = []
        if unit:
            sql += ' AND i.assigned_unit=?'
            params.append(unit)
        
        # 状态筛选
        if status_filter == 'dispatched':
            sql += " AND i.status IN ('dispatched', 'accepted')"
        elif status_filter == 'processing':
            sql += " AND i.status='case_created'"
        elif status_filter == 'done':
            sql += " AND i.status IN ('closed', 'archived')"
        elif status_filter == 'pending':
            sql += " AND i.status IN ('pending', 'unit_assigned')"
        
        sql += " AND i.received_at >= datetime('now', '-30 days')"
        sql += ' ORDER BY i.received_at DESC LIMIT 200'
        
        incidents = db.execute(sql, params).fetchall()
    elif role == 'dispatcher':
        # 调度员：只看派给本单位的（assigned_unit = 自己的单位）
        
        # 根据筛选条件构建查询
        sql = '''
            SELECT i.*, u.username as creator_name, u2.username as dispatched_to_name,
                   u2.unit as dispatched_group_name,
                   (SELECT il.detail FROM incident_logs il WHERE il.incident_id = i.id AND il.action IN ('转派', '流转办案组') ORDER BY il.created_at DESC LIMIT 1) as reassign_detail
            FROM incidents i
            JOIN users u ON i.created_by=u.id
            LEFT JOIN users u2 ON i.dispatched_to=u2.id
            WHERE i.assigned_unit=?
        '''
        params = [my_unit]
        
        # 状态筛选
        if status_filter == 'pending':
            # 待派单：仅显示指挥中心已派发到本单位，待派给办案组
            sql += " AND i.status='unit_assigned'"
        elif status_filter == 'outgoing':
            # 已派发待接单：已派给办案组但尚未接单
            sql += " AND i.status='dispatched'"
        elif status_filter == 'dispatched':
            # 已接单/已建案：民警已接单或已建案
            sql += " AND i.status IN ('accepted', 'case_created')"
        elif status_filter == 'processing':
            # 处理中：已建案但未结案
            sql += " AND i.status='case_created'"
        elif status_filter == 'done':
            # 已完成：已结案
            sql += " AND i.status IN ('closed', 'archived')"
        else:
            # 全部：显示所有非pending且已分配给本单位的案件
            sql += " AND i.status IN ('pending', 'unit_assigned', 'dispatched', 'accepted', 'case_created') AND i.received_at >= datetime('now', '-30 days')"

        sql += ' ORDER BY CASE WHEN i.dispatched_at IS NULL THEN 1 ELSE 0 END, i.dispatched_at DESC, i.received_at DESC LIMIT 200'
        incidents = db.execute(sql, params).fetchall()
    else:
        # 办案组民警：看派给自己或派给本组的
        my_unit = session.get('unit', '')
        if my_unit.startswith('事故队-'):
            incidents = db.execute('''
                SELECT i.*, u.username as creator_name, u2.username as dispatched_to_name,
                       u2.unit as dispatched_group_name
                FROM incidents i
                JOIN users u ON i.created_by=u.id
                LEFT JOIN users u2 ON i.dispatched_to=u2.id
                WHERE (i.dispatched_to=? OR (i.dispatched_unit=? AND i.dispatched_to IS NULL))
                  AND i.status NOT IN ('closed', 'archived')
                  AND i.received_at >= datetime('now', '-30 days')
                ORDER BY i.received_at DESC LIMIT 100
            ''', (session['user_id'], my_unit)).fetchall()
        else:
            incidents = db.execute('''
                SELECT i.*, u.username as creator_name, u2.username as dispatched_to_name,
                       u2.unit as dispatched_group_name
                FROM incidents i
                JOIN users u ON i.created_by=u.id
                LEFT JOIN users u2 ON i.dispatched_to=u2.id
                WHERE i.dispatched_to=?
                  AND i.status NOT IN ('closed', 'archived')
                  AND i.received_at >= datetime('now', '-30 days')
                ORDER BY i.received_at DESC LIMIT 100
            ''', (session['user_id'],)).fetchall()
    
    # 计算各状态数量（仅调度员需要），4种状态合并1次查询
    if role == 'dispatcher' and my_unit:
        counts = db.execute('''
            SELECT
                SUM(CASE WHEN status='unit_assigned' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN status='dispatched' THEN 1 ELSE 0 END) as outgoing,
                SUM(CASE WHEN status IN ('accepted','case_created') THEN 1 ELSE 0 END) as dispatched,
                SUM(CASE WHEN status='case_created' THEN 1 ELSE 0 END) as processing,
                SUM(CASE WHEN status IN ('closed','archived') THEN 1 ELSE 0 END) as done
            FROM incidents WHERE assigned_unit=?
        ''', (my_unit,)).fetchone()
        status_counts = {
            'pending': counts['pending'] or 0,
            'outgoing': counts['outgoing'] or 0,
            'dispatched': counts['dispatched'] or 0,
            'processing': counts['processing'] or 0,
            'done': counts['done'] or 0,
        }
    
    
    return render_template('my_dispatches.html', 
                           incidents=incidents, 
                           status_filter=status_filter,
                           status_counts=status_counts,
                           is_statistician=(role == 'statistician'))

@bp.route('/api/officers/<unit>')
def get_officers_by_unit(unit):
    """获取指定单位的民警列表（API）；事故队同时返回所有办案组"""
    if not session.get('logged_in'):
        return jsonify([])

    db = get_db()
    if unit.startswith('事故队'):
        # 事故队：只返回所有办案组（不含事故队调度员）
        officers = db.execute(
            "SELECT id, username, unit, role FROM users WHERE role IN ('officer','clerk') AND unit LIKE '事故队-%' ORDER BY CASE unit WHEN '事故队-三组' THEN 1 WHEN '事故队-四组' THEN 2 WHEN '事故队-五组' THEN 3 WHEN '事故队-六组' THEN 4 WHEN '事故队-七组' THEN 5 WHEN '事故队-八组' THEN 6 WHEN '事故队-九组' THEN 7 WHEN '事故队-追逃' THEN 8 WHEN '事故队-自报' THEN 9 END, username"
        ).fetchall()
    else:
        officers = db.execute(
            "SELECT id, username, unit, role FROM users WHERE role IN ('officer','clerk','dispatcher') AND unit=? ORDER BY username",
            (unit,)
        ).fetchall()
    
    return jsonify([dict(o) for o in officers])

@bp.route('/incident/<int:iid>/create_case', methods=['GET', 'POST'])
def create_case_from_incident(iid):
    """从接警单创建案件（民警接单后操作，或视频快处直接创建）"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('officer', 'video_officer', 'admin')):
        return redirect(url_for('index'))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc:
        flash('接警单不存在', 'error')
        
        return redirect(url_for('incident.incident_list'))

    if request.method == 'POST':
        data = request.form.to_dict()
        # 案号优先用接警单档案号
        case_number = re.sub(r'\s+', '', data.get('case_number', ''))
        if not case_number and inc['archive_no']:
            case_number = inc['archive_no']

        try:
            # 办案人员：优先用表单选择，为空则自动取接警单派发目标
            officer_name = data.get('officer_name', '').strip()
            if not officer_name and inc['dispatched_to']:
                officer_row = db.execute('SELECT username FROM users WHERE id=?', (inc['dispatched_to'],)).fetchone()
                if officer_row:
                    officer_name = officer_row['username']
            if not officer_name:
                officer_name = session.get('username', '')

            cursor = db.execute('''
                INSERT INTO cases
                    (case_number, accident_time, accident_location, case_status,
                     case_type, description, officer_name, vehicle_plates,
                     contact_info, vehicle_impounded, incident_id, weather, created_by)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            ''', (
                case_number,
                data.get('accident_time'),
                ('武汉市江汉区' + data.get('accident_location', '')),
                data.get('case_status', 'under_investigation'),
                data.get('case_type', 'collision'),
                data.get('description'),
                officer_name,
                data.get('vehicle_plates'),
                data.get('contact_info'),
                data.get('vehicle_impounded', 'no'),
                iid,
                data.get('weather', ''),
                session['user_id'],
            ))
            case_id = cursor.lastrowid
            # # 保存当事人信息（支持多方）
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
                vs = data.get(f'party_vehicle_status_{i}', '').strip()
                db.execute('''
                    INSERT INTO parties
                        (case_id, party_name, party_role, liability, contact_phone, vehicle_type,
                         vehicle_plate, identity_number, address, vehicle_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (case_id, name, role, liability, phone, vid, plate, id_num, address, vs))
                i += 1
            # 更新接警单状态为已建案
            db.execute('''
                UPDATE incidents SET status='case_created', case_id=?
                WHERE id=?
            ''', (case_id, iid))

            # 写入案件分配追踪记录
            if officer_name:
                db.execute('''
                    INSERT INTO case_transfer_log
                        (case_id, case_number, from_holder, to_holder, transfer_type, operator_id, operator_name)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    case_id,
                    case_number,
                    '接警单创建',
                    officer_name,
                    'assign',
                    session['user_id'],
                    session.get('username', '未知')
                ))
            db.commit()
            flash(f'案件 {case_number} 创建成功！', 'success')
            
            return redirect(url_for('case.edit_case', case_id=case_id))
        except sqlite3.IntegrityError:
            flash('案号已存在，请更换案号', 'error')
        except Exception as e:
            flash(f'创建失败：{str(e)}', 'error')
        finally:
            pass

        return redirect(url_for('incident.create_case_from_incident', iid=iid))

    # 自动生成案号：基于事故发生日期生成
    auto_case_number = gen_case_number(inc['received_at'], inc['archive_no'])

    # 办案人员只显示本组的2个人
    my_unit = db.execute('SELECT unit FROM users WHERE id=?', (session['user_id'],)).fetchone()
    if my_unit and my_unit['unit']:
        officers = db.execute(
            "SELECT id, username, role FROM users WHERE role IN ('officer','clerk','dispatcher') AND unit=? ORDER BY username",
            (my_unit['unit'],)
        ).fetchall()
    else:
        officers = []
    
    return render_template('case_from_incident.html',
                           inc=inc,
                           auto_case_number=auto_case_number,
                           officers=officers)

# ==================== 结案标注（指挥中心操作）====================

@bp.route('/incident/<int:iid>/mark_case_status', methods=['POST'])
def mark_case_status(iid):
    """指挥中心标注案件为已定责/已结案"""
    if not session.get('logged_in'):
        return jsonify({'success': False, 'message': '请先登录'}), 401
    if not require_role(('command', 'admin')):
        return jsonify({'success': False, 'message': '无权限操作'}), 403

    data = request.get_json() or request.form
    new_status = data.get('case_status', '')
    case_remark = (data.get('case_remark', '') or '').strip()
    if new_status not in ('assigned', 'closed'):
        return jsonify({'success': False, 'message': '无效状态，仅支持已定责/已结案'}), 400
    if not case_remark:
        return jsonify({'success': False, 'message': '请填写处置备注，如：私了、保险理赔等'}), 400

    db = get_db()
    inc = db.execute('SELECT id, assigned_unit, forward_to, case_status, case_id, '
                      'received_at, location, incident_type, description, archive_no, '
                      'dispatched_to, caller_info FROM incidents WHERE id=?', (iid,)).fetchone()
    if not inc:
        
        return jsonify({'success': False, 'message': '接警单不存在'}), 404

    # 只允许对一二三四中队和机动队的案件标注结案，事故队不允许
    unit = inc['assigned_unit'] or inc['forward_to'] or ''
    allowed_units = ['一中队', '二中队', '三中队', '四中队', '机动队']
    if unit not in allowed_units:
        
        return jsonify({'success': False, 'message': '该案件由事故队处理，指挥中心不能标注结案'}), 403

    try:
        # 如果接警单没有关联案件，自动创建案件
        if not inc['case_id'] or inc['case_id'] == 0:
            # 生成案号
            case_number = gen_case_number(inc['received_at'], inc['archive_no'])

            # 确定办案人员
            officer_name = ''
            if inc['dispatched_to']:
                officer = db.execute('SELECT username FROM users WHERE id=?', (inc['dispatched_to'],)).fetchone()
                if officer:
                    officer_name = officer['username']

            cursor = db.execute('''
                INSERT INTO cases
                    (case_number, accident_time, accident_location, case_status,
                     case_type, description, officer_name, contact_info,
                     incident_id, weather, created_by)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            ''', (
                case_number,
                inc['received_at'],
                inc['location'],
                new_status,
                inc['incident_type'] or 'collision',
                inc['description'] or '',
                officer_name,
                inc['caller_info'] or '',
                iid,
                '',
                session['user_id'],
            ))
            case_id = cursor.lastrowid
            # 回写接警单的 case_id
            db.execute('UPDATE incidents SET case_id=? WHERE id=?', (case_id, iid))
        else:
            case_id = inc['case_id']

        # 更新接警单的 case_status 和备注，同时同步 status 字段
        inc_new_status = 'closed' if new_status == 'closed' else ('archived' if new_status == 'assigned' else 'case_created')
        db.execute('UPDATE incidents SET case_status=?, case_remark=?, status=? WHERE id=?', (new_status, case_remark or None, inc_new_status, iid))
        # 同步更新 cases 表
        db.execute('UPDATE cases SET case_status=?, case_remark=? WHERE id=?', (new_status, case_remark or None, case_id))
        # 记录操作日志
        action_label = '已定责' if new_status == 'assigned' else '已结案'
        log_detail = '指挥中心标注：' + action_label
        if case_remark:
            log_detail += '，备注：' + case_remark
        db.execute('''
            INSERT INTO incident_logs (incident_id, action, detail, operator_id)
            VALUES (?, ?, ?, ?)
        ''', (iid, action_label, log_detail, session['user_id']))
        db.commit()
        
        return jsonify({'success': True, 'message': '已标注为' + action_label})
    except Exception as e:
        
        return jsonify({'success': False, 'message': str(e)}), 500

# ==================== 视频快处独立入口 ====================

