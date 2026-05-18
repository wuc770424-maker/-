-- 交通事故案件管理系统 - 数据库初始化脚本

-- 用户表
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT DEFAULT 'admin',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 案件主表
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_number TEXT UNIQUE NOT NULL,  -- 案号，如：2026-001
    accident_time DATETIME NOT NULL,      -- 事故发生时间
    accident_location TEXT NOT NULL,    -- 事故地点
    case_status TEXT DEFAULT 'pending', -- 状态：pending/under_investigation/in_mediation/closed
    case_type TEXT DEFAULT 'property_damage', -- 类型：property_damage/injury/fatality/multi_vehicle/single_vehicle/pedestrian/hit_and_run/drunk_driving
    description TEXT,                   -- 案情描述
    settlement_number TEXT,           -- 定责书号
    officer_name TEXT,                  -- 办案人员
    vehicle_plates TEXT,                -- 涉事车辆牌照（多个用逗号分隔）
    created_by INTEGER,                 -- 录入人 ID
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- 当事人表（每案可多个当事人）
CREATE TABLE IF NOT EXISTS parties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,          -- 关联案件
    party_name TEXT NOT NULL,           -- 当事人姓名
    party_role TEXT NOT NULL,           -- 角色：原告/被告/证人
    identity_type TEXT DEFAULT 'id_card', -- 证件类型
    identity_number TEXT,               -- 证件号码
    contact_phone TEXT,                 -- 联系电话
    address TEXT,                       -- 地址
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

-- 证据材料表
CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,          -- 关联案件
    evidence_name TEXT NOT NULL,       -- 证据名称
    evidence_type TEXT DEFAULT 'photo', -- 类型：photo/report/video/document
    file_path TEXT,                    -- 文件存储路径
    description TEXT,                  -- 说明
    upload_date DATE,                  -- 上传日期
    created_by INTEGER,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

-- 时间线/提醒表
CREATE TABLE IF NOT EXISTS timelines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,          -- 关联案件
    event_date DATE,                   -- 事件日期
    event_type TEXT NOT NULL,          -- 类型：court_deadline/appeal_deadline/payment_due等
    event_desc TEXT NOT NULL,          -- 事件描述
    is_urgent INTEGER DEFAULT 0,       -- 是否紧急提醒
    created_by INTEGER,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

-- 调解记录表
CREATE TABLE IF NOT EXISTS mediation_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,          -- 关联案件
    record_date DATE NOT NULL,         -- 调解日期
    agreement TEXT,                    -- 协议内容
    status TEXT DEFAULT 'pending',     -- pending/signed/broken
    created_by INTEGER,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

-- 日志表
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,                   -- NULL 表示系统操作
    action TEXT NOT NULL,              -- 操作类型
    message TEXT NOT NULL,             -- 操作说明
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 修改申请审批表
CREATE TABLE IF NOT EXISTS modification_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,
    requester_id INTEGER NOT NULL,
    form_data TEXT NOT NULL,      -- JSON 格式，存储申请的修改字段和新值
    reason TEXT,                  -- 申请理由
    status TEXT DEFAULT 'pending', -- pending / approved / rejected
    reviewer_id INTEGER,
    reviewer_note TEXT,           -- 审批意见
    reviewed_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id) REFERENCES cases(id),
    FOREIGN KEY (requester_id) REFERENCES users(id),
    FOREIGN KEY (reviewer_id) REFERENCES users(id)
);

-- 初始化管理员账号（密码：admin123）
INSERT INTO users (username, password, role) VALUES ('admin', 'admin123', 'admin');
