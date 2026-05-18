"""
江汉区交通大队案件管理系统 - 数据库连接模块
版本：v1.0.0 (基础版)
依赖：SQLite + SQLAlchemy ORM
"""

import sqlite3
from pathlib import Path
from typing import List, Dict, Any, Optional
import time

# 数据库文件路径
DB_PATH = str(Path(__file__).resolve().parent.parent / "database" / "case.db")

class CaseManager:
    """案件管理业务逻辑封装"""
    
    def __init__(self):
        self.connection = None
        self.cursor = None
    
    def connect(self):
        """连接数据库（自动创建，如果不存在）"""
        try:
            # 检查目录是否存在
            Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
            
            # 建立连接（只读模式：check_same_thread=False，支持多线程）
            self.connection = sqlite3.connect(
                DB_PATH, 
                check_same_thread=False, 
                timeout=60
            )
            self.cursor = self.connection.cursor()
            return True
        except Exception as e:
            print(f"数据库连接失败：{e}")
            return False
    
    def disconnect(self):
        """关闭数据库连接"""
        if self.connection and not self.connection.closed:
            self.connection.close()
    
    # ========== 案件查询操作 ==========
    
    def get_pending_cases(self, limit: int = 50) -> List[Dict[str, Any]]:
        """获取待审核案件列表（分页）"""
        if not self.connect():
            return []
        
        try:
            sql = """
                SELECT 
                    c.*,
                    u.username as submitter_name,
                    u.department as submitter_dept
                FROM cases c
                JOIN users u ON c.submit_user_id = u.id
                WHERE c.case_status = 'submitted'
                ORDER BY c.created_at DESC
                LIMIT ?
            """
            self.cursor.execute(sql, (limit,))
            rows = self.cursor.fetchall()
            
            # 转换为字典格式
            cases = []
            for row in rows:
                cases.append({
                    "id": row[0],
                    "case_no": row[1],
                    "time": row[2],
                    "location": row[3],
                    "accident_type": row[4],
                    "case_status": row[5],
                    "submit_user_id": row[6],
                    "submitter_name": row[7],
                    "submitter_dept": row[8]
                })
            return cases
        except Exception as e:
            print(f"查询待审核案件失败：{e}")
            return []
    
    def get_case_by_id(self, case_id: int) -> Optional[Dict[str, Any]]:
        """根据 ID 获取案件详情"""
        if not self.connect():
            return None
        
        try:
            sql = "SELECT * FROM cases WHERE id = ?"
            self.cursor.execute(sql, (case_id,))
            row = self.cursor.fetchone()
            
            if row:
                return {
                    "id": row[0],
                    "case_no": row[1],
                    "time": row[2],
                    "location": row[3],
                    "accident_type": row[4],
                    "case_status": row[5],
                    "submit_user_id": row[6],
                    "approved_by_user_id": row[7],
                    "audit_result": row[8],
                    "created_at": row[9],
                    "updated_at": row[10]
                }
            return None
        except Exception as e:
            print(f"查询案件详情失败：{e}")
            return None
    
    def get_all_cases(self) -> List[Dict[str, Any]]:
        """获取所有案件（用于管理员查看所有记录）"""
        if not self.connect():
            return []
        
        try:
            sql = "SELECT * FROM cases ORDER BY created_at DESC"
            self.cursor.execute(sql)
            rows = self.cursor.fetchall()
            
            cases = []
            for row in rows:
                cases.append({
                    "id": row[0],
                    "case_no": row[1],
                    "time": row[2],
                    "location": row[3],
                    "accident_type": row[4],
                    "case_status": row[5],
                    "submit_user_id": row[6],
                    "approved_by_user_id": row[7],
                    "audit_result": row[8],
                    "created_at": row[9],
                    "updated_at": row[10]
                })
            return cases
        except Exception as e:
            print(f"查询所有案件失败：{e}")
            return []
    
    # ========== 案件提交操作 ==========
    
    def submit_new_case(
        self, 
        time: str, 
        location: str, 
        accident_type: Optional[str],
        submit_user_id: int
    ) -> Dict[str, Any]:
        """提交新案件（录入员操作）"""
        if not self.connect():
            return {"success": False, "message": "数据库连接失败"}
        
        try:
            # 生成案件编号：CASE-YYYYMM-XXXXX
            now = time.strftime("%Y%m")
            case_num = f"{now}-{abs(hash(time) % 10000):05d}"
            
            sql = """
                INSERT INTO cases (case_no, time, location, accident_type, case_status, submit_user_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'submitted', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """
            self.cursor.execute(sql, (case_num, time, location, accident_type, submit_user_id))
            case_id = self.cursor.lastrowid
            
            # 记录审计日志
            self._log_audit_action(submit_user_id, case_id, "submit", None, "")
            
            return {
                "success": True,
                "case_id": case_id,
                "case_no": case_num,
                "message": "案件提交成功"
            }
        except Exception as e:
            print(f"提交新案件失败：{e}")
            return {"success": False, "message": str(e)}
    
    # ========== 案件审核操作 ==========
    
    def audit_case(
        self, 
        case_id: int, 
        result: str,  # 'approved' 或 'rejected'
        audit_result: Optional[str],
        auditor_user_id: int
    ) -> Dict[str, Any]:
        """审核案件（中队长操作）"""
        if not self.connect():
            return {"success": False, "message": "数据库连接失败"}
        
        try:
            # 更新案件状态
            status = 'approved' if result == 'approved' else 'rejected'
            sql = """
                UPDATE cases 
                SET case_status = ?, audit_result = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE id = ?
            """
            self.cursor.execute(sql, (status, audit_result, case_id))
            
            # 记录审计日志
            action_type = 'audit_approve' if result == 'approved' else 'audit_reject'
            self._log_audit_action(auditor_user_id, case_id, action_type, result, audit_result)
            
            return {
                "success": True,
                "case_id": case_id,
                "result": result,
                "message": f"案件审核完成 ({action_type})"
            }
        except Exception as e:
            print(f"审核案件失败：{e}")
            return {"success": False, "message": str(e)}
    
    # ========== 审计日志记录方法 ==========
    
    def _log_audit_action(
        self, 
        action_user_id: int, 
        target_case_id: int, 
        action: str, 
        result: Optional[str],
        notes: Optional[str]
    ):
        """记录审计日志"""
        if not self.connect():
            return
        
        try:
            sql = """
                INSERT INTO audit_logs (action_user_id, target_case_id, action, result, notes, created_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """
            self.cursor.execute(sql, (action_user_id, target_case_id, action, result, notes))
            self.connection.commit()
        except Exception as e:
            print(f"记录审计日志失败：{e}")
    
    # ========== 删除操作（仅管理员）==========
    
    def delete_case(self, case_id: int) -> Dict[str, Any]:
        """删除案件（仅管理员权限）"""
        if not self.connect():
            return {"success": False, "message": "数据库连接失败"}
        
        try:
            sql = "DELETE FROM cases WHERE id = ?"
            self.cursor.execute(sql, (case_id,))
            self.connection.commit()
            
            return {
                "success": True,
                "message": "案件已删除"
            }
        except Exception as e:
            print(f"删除案件失败：{e}")
            return {"success": False, "message": str(e)}


# 全局实例（单例模式）
case_manager = CaseManager()
