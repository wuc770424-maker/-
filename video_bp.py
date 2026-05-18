# video_bp.py - 视频快处蓝图
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import sqlite3
import os

bp = Blueprint('video', __name__, template_folder='templates')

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

@bp.route('/video/incidents')
def video_incident_list():
    """视频快处接警单列表"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('video_officer', 'reviewer', 'admin')):
        return redirect(url_for('index'))

    status_filter = request.args.get('status', '')
    sql = '''
        SELECT i.*, u.username as creator_name
        FROM incidents i
        JOIN users u ON i.created_by=u.id
        WHERE i.source='video'
    '''
    params = []
    # video_officer 只看自己的
    if session.get('role') == 'video_officer':
        sql += ' AND i.created_by=?'
        params.append(session['user_id'])
    if status_filter:
        sql += ' AND i.status=?'
        params.append(status_filter)
    sql += ' ORDER BY i.received_at DESC LIMIT 200'

    db = get_db()
    incidents = db.execute(sql, params).fetchall()
    
    return render_template('video_incidents.html',
                           incidents=incidents,
                           status_filter=status_filter)

@bp.route('/video/incident/<int:iid>/close', methods=['POST'])
def video_close_incident(iid):
    """视频快处直接结案"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('video_officer', 'admin')):
        return redirect(url_for('index'))

    case_remark = request.form.get('case_remark', '').strip()
    if not case_remark:
        flash('请选择处理结果', 'error')
        return redirect(url_for('video.video_incident_list'))

    db = get_db()
    inc = db.execute('SELECT * FROM incidents WHERE id=? AND source=?', (iid, 'video')).fetchone()
    if not inc:
        flash('接警单不存在', 'error')
        return redirect(url_for('video.video_incident_list'))

    now = datetime.datetime.now().isoformat()
    db.execute('''
        UPDATE incidents SET status='closed', case_status='closed', case_remark=?
        WHERE id=?
    ''', (case_remark, iid))
    db.commit()
    flash(f'接警单 {inc["incident_number"]} 已结案！', 'success')
    return redirect(url_for('video.video_incident_list'))


@bp.route('/video/incident/new', methods=['GET', 'POST'])
def video_new_incident():
    """视频快处接警录入"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('video_officer', 'admin')):
        return redirect(url_for('index'))

    if request.method == 'POST':
        data = request.form.to_dict()
        incident_number = gen_incident_number('video')
        description_lines = [data.get('description', '')]
        
        # 拼接双方当事人信息到描述末尾
        parties = []
        for role, label in [('a', '甲方'), ('b', '乙方')]:
            name = data.get(f'party_{role}_name', '').strip()
            phone = data.get(f'party_{role}_phone', '').strip()
            pid = data.get(f'party_{role}_id', '').strip()
            plate = data.get(f'party_{role}_plate', '').strip()
            if name or phone or pid or plate:
                info = [f'{label}：{name or ""}']
                if phone: info.append(f'电话：{phone}')
                if pid: info.append(f'证件：{pid}')
                if plate: info.append(f'车辆：{plate}')
                parties.append(' | '.join(info))
        if parties:
            description_lines.append('[当事人信息] ' + ' || '.join(parties))
        
        full_description = '\n'.join(description_lines)
        
        db = get_db()
        try:
            db.execute('''
                INSERT INTO incidents
                    (incident_number, received_at, location, incident_type,
                     caller_info, description, source, status, created_by)
                VALUES (?,?,?,?,?,?,?,?,?)
            ''', (
                incident_number,
                data.get('received_at'),
                data.get('location'),
                data.get('incident_type', 'collision'),
                data.get('caller_info'),
                full_description,
                'video',
                'accepted',  # 视频快处直接接警，无需派发
                session['user_id'],
            ))
            db.commit()
            flash(f'视频接警单 {incident_number} 已录入！', 'success')
            
            return redirect(url_for('video.video_incident_list'))
        except Exception as e:
            flash(f'录入失败：{str(e)}', 'error')
            

    now_str = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')
    return render_template('incident_form.html', mode='video', now_str=now_str, incident=None)

# ==================== 警情对账 ====================

