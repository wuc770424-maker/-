"""
db.py - 数据库连接管理模块
集中管理 SQLite 连接，通过 flask.g 实现请求级连接复用
"""

import sqlite3
import os
from flask import g, current_app


def get_db():
    """
    获取当前请求的数据库连接（请求内复用）
    如果当前没有活跃请求（如脚本环境），则创建独立连接
    """
    try:
        # 优先使用 flask.g 实现请求级连接复用
        if 'db' not in g:
            g.db = _new_connection()
        else:
            # 处理被旧代码 db.close() 意外关闭的情况
            try:
                g.db.execute('SELECT 1')
            except (sqlite3.ProgrammingError, sqlite3.OperationalError):
                g.db = _new_connection()
        return g.db
    except (RuntimeError, AttributeError):
        # 无请求上下文时（脚本环境），创建独立连接
        db = sqlite3.connect(current_app.config.get('DATABASE', 'cases.db'), timeout=60)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        return db


def _new_connection():
    """创建一个新的数据库连接并配置优化参数"""
    db_path = current_app.config.get('DATABASE', 'cases.db')
    db = sqlite3.connect(db_path, timeout=60)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA synchronous=NORMAL')
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA cache_size=-16000')
    return db


def get_db_direct(db_path='cases.db'):
    """直接创建数据库连接（无 flask 上下文时使用）"""
    db = sqlite3.connect(db_path, timeout=60)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def close_db(error=None):
    """关闭当前请求的数据库连接（由 teardown_appcontext 自动调用）"""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_app(app):
    """在 Flask app 上注册关闭钩子"""
    app.teardown_appcontext(close_db)
