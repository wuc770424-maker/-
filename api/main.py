"""
江汉区交通大队案件管理系统 - FastAPI 服务入口
版本：v1.0.0 (基础版)
作者：OpenClaw Assistant
创建时间：2026-04-30
"""

import sys
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import uvicorn

# 项目根目录（支持本地部署）
BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))

# ========== FastAPI 应用初始化 ==========
app = FastAPI(
    title="江汉区交通大队案件管理系统",
    description="本地化部署的案件录入、审核与权限管理 Web 系统",
    version="1.0.0",
)

# 配置 CORS（仅限内网访问）
origins = ["http://localhost:3000"]  # 可根据需要添加其他内网 IP
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ========== 路由组定义 ==========
cases_router = FastAPI(prefix="/api/v1/cases", tags=["案件管理"])
users_router = FastAPI(prefix="/api/v1/users", tags=["用户管理"])
auth_router = FastAPI(prefix="/api/v1/auth", tags=["认证"])
uploads_router = FastAPI(prefix="/api/v1/attachments", tags=["附件管理"])

# ========== 基础 Pydantic Schema 定义 ==========
class Token(BaseModel):
    access_token: str
    token_type: str

class UserLogin(BaseModel):
    username: str
    password: str

class BaseResponse(BaseModel):
    code: int
    message: str
    data: Optional[dict] = None


# ========== 通用响应工具函数 ==========
def success_response(data: Optional[dict] = None) -> dict:
    return {"code": 200, "message": "success", "data": data or {}}

def error_response(code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=code,
        content={"code": code, "message": message}
    )


# ========== 认证路由组 ==========
@app.get("/health", tags=["系统状态"])
async def health_check():
    """健康检查接口"""
    return {"status": "ok", "service": "江汉区交通大队案件管理系统 v1.0.0"}

@app.post("/api/v1/auth/login", tags=["认证"])
async def login(user_data: UserLogin):
    """用户登录（模拟验证）"""
    # 实际部署时，从 database/ 读取 SQL 连接并验证密码
    if user_data.username == "admin" and user_data.password == "Admin@123456":
        return success_response({
            "access_token": "mock_jwt_token_here",
            "token_type": "bearer",
            "username": user_data.username
        })
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Basic"},
        )


# ========== 案件管理路由组 ==========
@app.get("/api/v1/cases", tags=["案件管理"])
async def list_cases():
    """列出所有案件（仅管理员/中队长可见）"""
    # 实际部署时，需认证且权限验证
    return success_response({
        "count": 0,
        "cases": []  # 实际数据来自 SQLite cases 表
    })

@app.get("/api/v1/cases/{case_id}", tags=["案件管理"])
async def get_case_details(case_id: int):
    """获取案件详情"""
    return success_response({
        "id": case_id,
        "case_no": "CASE-2026-XXXX",
        "time": "2026-04-30 14:00",
        "location": "江汉区 XX 街道",
        "status": "submitted"
    })

@app.post("/api/v1/cases", tags=["案件管理"])
async def submit_case(case_data: dict):
    """提交新案件（需录入员权限）"""
    # 实际部署时：
    # 1. 验证当前用户角色是否为'录入员'或'管理员'
    # 2. 生成 case_no = f"CASE-{datetime.now().strftime('%Y%m')}-{case_id:05d}"
    # 3. 写入 SQLite cases 表
    return success_response({
        "message": "案件提交成功",
        "case_no": "CASE-2026-XXXX"
    })

@app.put("/api/v1/cases/{case_id}/audit", tags=["案件管理"])
async def audit_case(case_id: int, audit_data: dict):
    """审核案件（需中队长权限）"""
    # 实际部署时：
    # 1. 验证当前用户角色是否为'中队长'或'管理员'
    # 2. 更新案件状态为 approved/rejected
    # 3. 写入 audit_logs 表记录操作
    return success_response({
        "message": f"案件 {case_id} 审核完成",
        "result": audit_data.get("result", "approved")
    })


# ========== 用户管理路由组 ==========
@app.get("/api/v1/users", tags=["用户管理"])
async def list_users():
    """列出所有用户（仅管理员可见）"""
    return success_response({
        "count": 0,
        "users": []  # 实际数据来自 SQLite users 表
    })

@app.post("/api/v1/users", tags=["用户管理"])
async def create_user(user_data: dict):
    """创建新用户（仅管理员可见）"""
    return success_response({
        "message": "用户创建成功"
    })


# ========== 附件上传路由组 ==========
@app.post("/api/v1/attachments/upload", tags=["附件管理"])
async def upload_attachment(file_info: dict):
    """上传附件到案件（需录入员/中队长权限）"""
    # 实际部署时：
    # 1. 验证用户权限
    # 2. 保存到 uploads/{case_id}/ 目录
    # 3. 记录 attachments 表
    return success_response({
        "message": "附件上传成功",
        "filename": file_info.get("filename", "")
    })

# ========== 服务启动日志 ==========
@app.on_event("startup")
async def startup_event():
    print("=" * 60)
    print("江汉区交通大队案件管理系统 v1.0.0 正在启动...")
    print(f"数据库路径：{BASE_DIR / 'database' / 'case.db'}")
    print("API 接口文档：http://[HOST]:8000/docs")
    print("=" * 60)

# ========== 主入口（FastAPI 服务） ==========

if __name__ == "__main__":
    # 配置服务运行参数
    PORT = 8000
    HOST = "127.0.0.1"  # 内网环境使用局域网 IP
    
    uvicorn.run(app, host=HOST, port=PORT)
