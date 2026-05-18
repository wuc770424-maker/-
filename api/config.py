"""
江汉区交通大队案件管理系统 - 配置管理
版本：v1.0.0
"""

# 数据库配置
DATABASE_PATH = str(__file__).replace("\\", "/") + "/../../database/case.db"

# FastAPI 服务配置
HOST = "127.0.0.1"
PORT = 8000

# 附件上传目录
UPLOAD_DIR = str(__file__).replace("\\", "/") + "/../../uploads"

# JWT Token 配置（生产环境请修改）
SECRET_KEY = "your-super-secret-key-change-in-production"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440  # 24 小时

# CORS 允许的原源（仅内网测试环境）
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://192.168.1.100:80",
    "http://192.168.1.101:80"
]

# 默认管理员账号（首次部署使用）
DEFAULT_ADMIN_USER = {
    "username": "admin",
    "password_hash": "$2b$12$LQv3c1yqUNVHkXJOnN0BwOWPzCm9rGdZLs8h7k8j9f0e1d2c3b4a5",  # Admin@123456
    "role": "管理员"
}

# 角色定义
ROLES = {
    "录入员": "submitter",
    "中队长": "auditor", 
    "管理员": "admin"
}
