-- ============================================================================
-- 江汉区交通大队案件管理系统 - SQLite 数据库设计
-- 版本：v1.0.0 (基础版)
-- 创建时间：2026-04-30
-- ============================================================================

-- 1. 用户管理表（RBAC 权限控制）
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(50) UNIQUE NOT NULL,  -- 登录账号
    password_hash TEXT NOT NULL,           -- bcrypt 加密后的密码
    role VARCHAR(20) NOT NULL,             -- 角色：'录入员' / '中队长' / '管理员'
    department VARCHAR(100),               -- 所属部门
    status INTEGER DEFAULT 1,              -- 1:启用 0:禁用
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. 案件主表
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_no VARCHAR(50) UNIQUE NOT NULL,      -- 案件编号 (自动生成)
    time TEXT NOT NULL,                        -- 案发时间
    location TEXT NOT NULL,                    -- 事发地点
    accident_type VARCHAR(50),                 -- 事故类型（追尾/碰撞/剐蹭等）
    case_status VARCHAR(20) DEFAULT 'submitted', -- 状态：'submitted'(待审核) / 'approved'(已批准) / 'rejected'(驳回)
    submit_user_id INTEGER,                   -- 提交人用户 ID（外键引用 users.id）
    approved_by_user_id INTEGER NULL,         -- 审核人用户 ID
    audit_result TEXT NULL,                    -- 审核意见/备注
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (submit_user_id) REFERENCES users(id),
    FOREIGN KEY (approved_by_user_id) REFERENCES users(id)
);

-- 3. 人员信息表（案件涉及的当事人）
CREATE TABLE IF NOT EXISTS case_persons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,                 -- 外键引用 cases.id
    name VARCHAR(100) NOT NULL,               -- 人员姓名
    person_type VARCHAR(20),                  -- 类型：'当事人' / '证人' / '驾驶员'
    phone VARCHAR(20),                        -- 联系电话（可选）
    id_card VARCHAR(20),                      -- 身份证号（可选）
    role_in_accident TEXT,                    -- 在事故中的角色描述（可选）
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id) REFERENCES cases(id)
);

-- 4. 车辆信息表（涉案车辆）
CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,                 -- 外键引用 cases.id
    plate_no VARCHAR(20),                     -- 车牌号码
    vehicle_type VARCHAR(50),                 -- 类型：'受损车辆' / '涉案车辆'
    brand_model TEXT,                         -- 品牌型号（可选）
    color VARCHAR(30),                        -- 颜色（可选）
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id) REFERENCES cases(id)
);

-- 5. 附件表（案件相关文件）
CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,                 -- 外键引用 cases.id
    filename VARCHAR(200) NOT NULL,           -- 原始文件名
    file_path TEXT NOT NULL,                  -- 存储路径（相对于 uploads/目录）
    file_size INTEGER,                        -- 文件大小（字节）
    mime_type VARCHAR(100),                   -- MIME 类型（自动识别）
    uploaded_by_user_id INTEGER,              -- 上传人用户 ID
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id) REFERENCES cases(id),
    FOREIGN KEY (uploaded_by_user_id) REFERENCES users(id)
);

-- 6. 审核日志表（完整审计跟踪）
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_user_id INTEGER NOT NULL,          -- 操作人 ID（外键引用 users.id）
    target_case_id INTEGER NULL,              -- 目标案件 ID
    action VARCHAR(50) NOT NULL,              -- 操作类型：'submit', 'audit_approve', 'audit_reject', 'upload_attachment', etc.
    result TEXT,                              -- 操作结果
    notes TEXT,                               -- 备注信息
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (action_user_id) REFERENCES users(id),
    FOREIGN KEY (target_case_id) REFERENCES cases(id)
);

-- 创建索引以提升查询性能
CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(case_status);
CREATE INDEX IF NOT EXISTS idx_cases_time ON cases(time);
CREATE INDEX IF NOT EXISTS idx_cases_location ON cases(location);
CREATE INDEX IF NOT EXISTS idx_attachments_case_id ON attachments(case_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action_user ON audit_logs(action_user_id, created_at);

-- ============================================================================
-- 插入默认管理员账号（首次部署使用）
-- 密码：Admin@123456 (bcrypt 哈希后存储)
-- ============================================================================
INSERT INTO users (username, password_hash, role, department, status) 
VALUES ('admin', '$2b$12$LQv3c1yqUNVHkXJOnN0BwOWPzCm9rGdZLs8h7k8j9f0e1d2c3b4a5', '管理员', '江汉区交通大队', 1);

-- ============================================================================
-- 创建视图：待审核案件列表
-- ============================================================================
CREATE VIEW IF NOT EXISTS pending_cases_view AS
SELECT 
    c.id,
    c.case_no,
    c.time,
    c.location,
    c.accident_type,
    c.created_at as submit_time,
    u.username as submitter_name,
    u.department as submitter_dept,
    CASE 
        WHEN strftime('%s','now') - strftime('%s',c.created_at) > 86400 THEN '逾期'
        ELSE '正常'
    END as status_flag
FROM cases c
JOIN users u ON c.submit_user_id = u.id
WHERE c.case_status = 'submitted';

-- ============================================================================
-- 创建视图：案件统计信息
-- ============================================================================
CREATE VIEW IF NOT EXISTS case_stats AS
SELECT 
    (SELECT COUNT(*) FROM cases WHERE case_status='approved') as total_approved_cases,
    (SELECT COUNT(*) FROM cases WHERE case_status='submitted') as pending_cases,
    (SELECT COUNT(*) FROM users WHERE role='录入员') as total_submitters,
    (SELECT COUNT(*) FROM users WHERE role='中队长') as total_auditors;
