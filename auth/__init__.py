# auth/__init__.py - 权限管理
# 从 app.py 提取，提供登录检查、角色校验、办案组判断等工具

from flask import session, flash, redirect, url_for
from db import get_db
import re


def login_required(f=None):
    """登录检查：未登录则跳转到登录页（可用作装饰器或直接调用）"""
    if not session.get('logged_in'):
        flash('请先登录', 'warning')
        return redirect(url_for('login'))
    return None


def require_role(allowed_roles):
    """检查当前用户角色是否在允许列表中，否则跳转并提示"""
    user_role = session.get('role', '')
    if user_role not in allowed_roles:
        flash('权限不足，无法执行此操作', 'error')
        return False
    return True


def is_case_group_officer():
    """判断当前登录用户是否属于办案组（办案一组至办案八组）"""
    role = session.get('role', '')
    unit = session.get('unit', '')
    if role != 'officer':
        return False
    return bool(re.match(r'^办案[一二三四五六七八]组$', unit))


def can_edit_case(case_creator_id, case_status=None, officer_name=None):
    """判断当前用户是否可以编辑该案件

    - admin: 始终可以编辑所有案件
    - 已结案(closed): admin 和 dispatcher 可以直接编辑，其他角色需走审批流程
    - officer/reviewer/command/dispatcher: 可以编辑未结案案件
    - 办案组/中队/机动队的 officer: 只能编辑本组未结案案件
    - clerk/video_officer: 只能编辑自己创建的案件
    """
    user_role = session.get('role', '')
    user_id = session.get('user_id', 0)
    # 已结案：admin 和 dispatcher 可以直接编辑
    if case_status == 'closed' and user_role not in ('admin', 'dispatcher', '事故队接警', '事故队审核'):
        return False
    if user_role in ('admin', 'command', 'dispatcher', 'reviewer', '事故队接警', '事故队审核'):
        return True
    if user_role == 'officer':
        user_unit = session.get('unit', '')
        if user_unit and (user_unit.startswith('事故队-') or user_unit.endswith('中队') or user_unit == '机动队'):
            if not officer_name:
                return False
            db = get_db()
            match = db.execute(
                "SELECT 1 FROM users WHERE username=? AND unit=?",
                (officer_name, user_unit)
            ).fetchone()
            return bool(match)
        return True
    if user_role in ('clerk', 'video_officer'):
        return user_id == case_creator_id
    return False
