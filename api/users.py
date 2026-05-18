"""
江汉区交通大队案件管理系统 - 用户管理模块
版本：v1.0.0 (基础版)
功能：登录、注册、权限验证、用户列表
"""

import sqlite3
from pathlib import Path
from typing import List, Dict, Any, Optional
import hashlib
import json
from datetime import datetime

# 数据库文件路径
DB_PATH = str(Path(__file__).resolve().parent.parent / "database" / "case.db")

class UserManager:
    """用户管理业务逻辑封装"""
    
    def __init__(self):
        self.connection = None
    
    def connect(self):
        """连接数据库（自动创建，如果不存在）"""
        try:
            Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
            self.connection = sqlite3.connect(
                DB_PATH, 
                check_same_thread=False, 
                timeout=60
            )
            self.connection.row_factory = sqlite3.Row
            return True
        except Exception as e:
            print(f"用户管理模块 - 数据库连接失败：{e}")
            return False
    
    def disconnect(self):
        """关闭数据库连接"""
        if self.connection and not self.connection.closed:
            self.connection.close()
    
    # ========== 用户认证操作 ==========
    
    def login(self, username: str, password: str) -> Dict[str, Any]:
        """用户登录（验证用户名密码）"""
        if not self.connect():
            return {"success": False, "message": "系统错误"}
        
        try:
            # 使用 bcrypt 风格的简单哈希（生产环境请替换为 passlib bcrypt）
            # 这里使用简单的 SHA256 用于演示
            password_hash = hashlib.sha256(password.encode()).hexdigest()[:32]
            
            sql = "SELECT * FROM users WHERE username = ? AND password_hash = ?"
            self.connection.execute(sql, (username, password_hash))
            user = self.connection.fetchone()
            
            if user:
                row_dict = dict(user)
                # 返回用户信息（不含密码哈希）
                return {
                    "success": True,
                    "message": "登录成功",
                    "user": {
                        "id": row_dict["id"],
                        "username": row_dict["username"],
                        "role": row_dict["role"],
                        "department": row_dict["department"],
                        "status": row_dict["status"]
                    }
                }
            else:
                return {
                    "success": False, 
                    "message": "用户名或密码错误"
                }
        except Exception as e:
            print(f"用户登录失败：{e}")
            return {"success": False, "message": "系统错误"}
    
    def register_user(
        self, 
        username: str, 
        password: str, 
        role: str,
        department: Optional[str]
    ) -> Dict[str, Any]:
        """注册新用户（仅管理员操作）"""
        if not self.connect():
            return {"success": False, "message": "系统错误"}
        
        try:
            # 检查用户名是否已存在
            sql_check = "SELECT id FROM users WHERE username = ?"
            self.connection.execute(sql_check, (username,))
            if self.connection.fetchone():
                return {
                    "success": False, 
                    "message": f"用户名 '{username}' 已存在"
                }
            
            # 生成用户哈希（简单演示用 SHA256，生产环境请用 bcrypt）
            import hashlib
            password_hash = hashlib.sha256(password.encode()).hexdigest()[:32]
            
            sql = """
                INSERT INTO users (username, password_hash, role, department, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """
            self.connection.execute(sql, (username, password_hash, role, department))
            self.connection.commit()
            
            return {
                "success": True,
                "message": f"用户 '{username}' 创建成功",
                "user": {
                    "id": 0,  # SQLite 无 lastrowid，实际部署可用序列化工具
                    "username": username,
                    "role": role,
                    "department": department
                }
            }
        except Exception as e:
            print(f"注册用户失败：{e}")
            return {"success": False, "message": str(e)}
    
    # ========== 用户列表查询 ==========
    
    def get_all_users(self) -> List[Dict[str, Any]]:
        """获取所有用户（用于管理员查看用户列表）"""
        if not self.connect():
            return []
        
        try:
            sql = "SELECT id, username, role, department, status, created_at FROM users ORDER BY id DESC"
            self.connection.execute(sql)
            rows = self.connection.fetchall()
            
            users = []
            for row in rows:
                users.append({
                    "id": row["id"],
                    "username": row["username"],
                    "role": row["role"],
                    "department": row["department"],
                    "status": 1 if row["status"] == 1 else "禁用",
                    "created_at": row["created_at"]
                })
            return users
        except Exception as e:
            print(f"查询用户列表失败：{e}")
            return []
    
    # ========== 权限验证方法 ==========
    
    def has_permission(self, user_id: int, required_role: str) -> bool:
        """检查用户是否有指定角色的权限"""
        if not self.connect():
            return False
        
        try:
            sql = "SELECT role FROM users WHERE id = ?"
            self.connection.execute(sql, (user_id,))
            result = self.connection.fetchone()
            
            if result:
                return result["role"] in required_role or required_role in result["role"]
            return False
        except Exception as e:
            print(f"权限验证失败：{e}")
            return False
    
    def is_admin(self, user_id: int) -> bool:
        """检查是否为管理员"""
        if not self.connect():
            return False
        
        try:
            sql = "SELECT role FROM users WHERE id = ?"
            self.connection.execute(sql, (user_id,))
            result = self.connection.fetchone()
            
            if result and result["role"] == "管理员":
                return True
            return False
        except Exception as e:
            print(f"检查管理员权限失败：{e}")
            return False
    
    def is_auditor(self, user_id: int) -> bool:
        """检查是否为中队长"""
        if not self.connect():
            return False
        
        try:
            sql = "SELECT role FROM users WHERE id = ?"
            self.connection.execute(sql, (user_id,))
            result = self.connection.fetchone()
            
            if result and result["role"] == "中队长":
                return True
            return False
        except Exception as e:
            print(f"检查中队长权限失败：{e}")
            return False


# 全局实例（单例模式）
user_manager = UserManager()
