"""
config.py - 应用配置中心
所有共享配置集中管理，app.py 和蓝图模块统一引用
"""

import os
import secrets

# === 基础配置 ===
APP_VERSION = 'CASE1.6'
SECRET_KEY = '7bcc35b4ed1a1253f5810fff30b6e031706e686fefb72cb3cbdb891131471fc7'  # 生产环境请更换
DATABASE = 'cases.db'
UPLOAD_FOLDER = 'uploads'
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB

# === 调试模式 ===
SKIP_AUTH = False  # 权限系统已就绪，关闭调试模式

# === 页面配置 ===
PER_PAGE = 20       # 分页每页条数
STALE_DAYS = 7      # 案件超时天数
INCIDENT_PENDING_HOURS = 48  # 接警单待派发超时小时数
DISPATCH_PENDING_HOURS = 24  # 派单未接超时小时数

# === 使用期限控制 ===
LICENSE_WARNING_DAYS = 90
LICENSE_KEY_SECRET = 'case1.6-local-license-key-change-before-release'

# === 默认用户（首次初始化使用）===
# 格式：(username, password, role, unit)
DEFAULT_USERS = [
    ('admin', '123456', 'admin', '指挥中心'),
    ('dispatcher', '123456', 'dispatcher', '指挥中心'),
    ('officer1', '123456', 'officer', '事故处理中队'),
    ('officer2', '123456', 'officer', '事故处理中队'),
    ('reviewer', '123456', 'reviewer', '法制科'),
    ('clerk', '123456', 'clerk', '事故处理中队'),
    ('video_officer', '123456', 'video_officer', '视频巡查'),
]

# === 角色权限定义 ===
ROLES = {
    'admin':         '系统管理员',
    'command':       '指挥员',
    'dispatcher':    '调度员',
    'officer':       '办案民警',
    'reviewer':      '审核员',
    'statistician':  '统计员',
    'clerk':         '办案员',
    'video_officer': '视频员',
}
