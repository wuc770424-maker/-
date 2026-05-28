# user - 用户管理蓝图
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import sqlite3
import logging
import os

bp = Blueprint('user', __name__, template_folder='templates')


def log_operation(action, message):
    """记录操作日志到 logs 表"""
    try:
        db = get_db()
        db.execute(
            'INSERT INTO logs (user_id, action, message) VALUES (?, ?, ?)',
            (session.get('user_id', 0), action, message)
        )
        db.commit()
    except Exception:
        logging.exception('log_operation() 日志写入失败')

@bp.route('/users')
def list_users():
    """用户列表"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))

    db = get_db()
    users = db.execute('SELECT id, username, role, unit, created_at FROM users ORDER BY id').fetchall()
    
    return render_template('users.html', users=users)

@bp.route('/user/add', methods=['GET', 'POST'])
def add_user():
    """新增用户"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        role = request.form.get('role', 'clerk')
        unit = request.form.get('unit', '')

        if not username or not password:
            flash('用户名和密码不能为空', 'error')
            return redirect(url_for('user.add_user'))
        db = get_db()
        try:
            db.execute('INSERT INTO users (username, password, role, unit) VALUES (?,?,?,?)',
                       (username, password, role, unit))
            db.commit()
            log_operation('新增用户', f'创建用户 {username}(角色:{role}, 单位:{unit})')
            flash(f'用户 {username} 创建成功！初始密码：{password}', 'success')
            return redirect(url_for('user.list_users'))
        except sqlite3.IntegrityError:
            flash(f'用户名 {username} 已存在！', 'error')
        finally:
            pass

        return redirect(url_for("user.add_user"))

    return render_template('user_form.html', user=None, action='add')

@bp.route('/user/<int:user_id>/edit', methods=['GET', 'POST'])
def edit_user(user_id):
    """编辑用户"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))

    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
    if not user:
        flash('用户不存在', 'error')
        return redirect(url_for('user.list_users'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        role = request.form.get('role', 'clerk')
        unit = request.form.get('unit', '')

        if not username:
            flash('用户名不能为空', 'error')
            
            return render_template('user_form.html', user=user, action='edit')

        # 检查用户名是否与其他用户重名
        existing = db.execute('SELECT id FROM users WHERE username=? AND id!=?',
                             (username, user_id)).fetchone()
        if existing:
            flash('用户名已存在，请使用其他名称', 'error')
            
            return render_template('user_form.html', user=user, action='edit')

        if password:
            db.execute('UPDATE users SET username=?, password=?, role=?, unit=? WHERE id=?',
                       (username, password, role, unit, user_id))
        else:
            db.execute('UPDATE users SET username=?, role=?, unit=? WHERE id=?',
                       (username, role, unit, user_id))
        db.commit()
        
        # 记录变更内容
        changes = []
        if str(user['username']) != username:
            changes.append(f'用户名: {user["username"]}→{username}')
        if str(user['role']) != role:
            changes.append(f'角色: {user["role"]}→{role}')
        if str(user['unit']) != unit:
            changes.append(f'单位: {user["unit"]}→{unit}')
        if password:
            changes.append('密码已修改')
        log_operation('编辑用户', f'修改用户 {username}(ID:{user_id}): {"; ".join(changes)}')
        
        flash('用户信息已更新！', 'success')
        return redirect(url_for('user.list_users'))

    
    return render_template('user_form.html', user=user, action='edit')

@bp.route('/user/<int:user_id>/delete', methods=['POST'])
def delete_user(user_id):
    """删除用户"""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if not require_role(('admin',)):
        return redirect(url_for('index'))

    if user_id == session.get('user_id'):
        flash('不能删除当前登录用户！', 'error')
        return redirect(url_for('user.list_users'))

    db = get_db()
    try:
        db.execute('DELETE FROM users WHERE id=?', (user_id,))
        db.commit()
        # 先查用户信息再删除（但已删，用已知数据）
        log_operation('删除用户', f'删除了用户(ID:{user_id})')
        flash('用户已删除！', 'success')
    except Exception as e:
        flash(f'删除失败：{str(e)}', 'error')
    finally:
        pass

    return redirect(url_for('user.list_users'))

    return redirect(url_for('user.list_users'))

# ==================== 系统统计分析 ====================

