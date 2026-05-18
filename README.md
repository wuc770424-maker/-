# 江汉区交通大队案件管理系统

## 项目简介

基于 Flask 的本地化交通事故案件管理系统，支持案件录入、审批流程、附件管理、当事人管理和权限控制。

**技术栈：** Python 3.10 + Flask 2.x + SQLite 3 + Bootstrap 5

**部署环境：** Windows 内网环境，无需外部网络

---

## 功能特性

| 模块 | 功能 |
|------|------|
| 案件管理 | 录入、编辑、删除、查重、列表查看 |
| 审批流程 | 录入员申请修改 → 中队长审批（差异高亮） |
| 当事人管理 | 添加/查看案件当事人信息 |
| 证据管理 | 上传/预览/删除附件（图片、视频、文档） |
| 案件查询 | 多条件组合查询（案号、地点、状态、类型、时间范围等） |
| 统计分析 | 案件类型分布、状态分布、趋势分析、办案人员统计 |
| 用户管理 | 管理员可增删改用户，分配角色 |
| 权限控制 | 四级角色：录入员 / 办案员 / 中队长 / 管理员 |
| 防重复录入 | 相同时间+相同车牌自动提示疑似重复 |
| 超时提醒 | 待处理超过7天的案件在首页高亮提示 |

---

## 用户角色说明

| 角色 | 权限 |
|------|------|
| `clerk`（录入员） | 录入案件、申请修改（需审批）、查看案件 |
| `officer`（办案员） | 录入、编辑所有案件、上传证据 |
| `reviewer`（中队长） | 以上全部 + 审批修改申请 |
| `admin`（管理员） | 以上全部 + 用户管理、删除案件 |

---

## 快速部署

### 环境要求
- Windows 10/11
- Python 3.10+
- 无需外网连接

### 步骤

```bash
# 1. 进入项目目录
cd D:\case

# 2. 安装依赖
pip install flask

# 3. 启动系统
python app.py

# 4. 浏览器访问
http://localhost:5000
```

### 默认账号

| 用户名 | 密码 | 角色 |
|--------|------|------|
| admin | 123456 | 管理员 |
| reviewer | 123456 | 中队长 |
| officer1 | 123456 | 办案员 |
| clerk1 | 123456 | 录入员 |

> ⚠️ 首次登录后请修改密码！

---

## 项目结构

```
D:\case\
├── app.py                  # Flask 主程序（路由、业务逻辑）
├── cases.db                # SQLite 数据库（自动创建）
├── init.sql                # 数据库初始化脚本
├── README.md               # 本文档
├── 使用说明.md             # 用户使用手册
├── api\
│   ├── config.py           # 配置（预留）
│   ├── database.py         # 数据库操作（预留）
│   ├── main.py             # API 入口（预留）
│   └── users.py            # 用户 API（预留）
├── static\
│   └── badge.png          # 侧边栏警徽图片
├── templates\
│   ├── base.html          # 基础模板（侧边栏、导航）
│   ├── index.html          # 首页（案件列表）
│   ├── cases.html          # 录入案件表单
│   ├── case_edit.html      # 编辑案件 + 证据管理
│   ├── parties.html        # 当事人管理
│   ├── evidence.html       # 证据上传页面
│   ├── search.html         # 案件查询
│   ├── stats.html          # 统计分析
│   ├── login.html          # 登录页
│   ├── modification_requests.html  # 修改审批页
│   ├── request_edit_form.html     # 录入员修改申请表
│   ├── users.html          # 用户列表
│   └── user_form.html     # 用户新增/编辑表单
├── uploads\               # 附件存储目录
│   └── {case_id}\        # 按案件 ID 分目录存储
└── database\
    └── schema.sql         # 数据库设计文档（参考）
```

---

## 数据库表结构

| 表名 | 说明 |
|------|------|
| `users` | 用户表（用户名、密码、角色） |
| `cases` | 案件主表（案号、时间、地点、状态、类型等） |
| `parties` | 当事人表（关联案件 ID） |
| `evidence` | 证据附件表（关联案件 ID、文件路径） |
| `modification_requests` | 修改申请表（录入员提交，中队长审批） |

### cases 表主要字段

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER | 主键 |
| case_number | TEXT | 案号（唯一） |
| accident_time | TEXT | 事故时间 |
| accident_location | TEXT | 事故地点 |
| case_status | TEXT | 状态（pending/under_investigation/in_mediation/closed） |
| case_type | TEXT | 类型（property_damage/injury/fatality/...） |
| officer_name | TEXT | 办案人员 |
| vehicle_plates | TEXT | 涉事车辆牌照（逗号分隔） |
| contact_info | TEXT | 双方联系方式 |
| vehicle_impounded | TEXT | 车辆状态（no/impounded/released） |
| created_by | INTEGER | 创建人用户 ID |

---

## API 接口

| 路径 | 方法 | 说明 |
|------|------|------|
| `/api/check_duplicate` | GET | 查重（按时间+车牌） |
| `/api/similar_cases` | GET | 相似案件查询 |
| `/api/cases.json` | GET | 获取所有案件 JSON |
| `/api/health` | GET | 健康检查 |

---

## 配置文件说明

### app.py 中的配置项

```python
app.secret_key = 'your-secret-key-change-in-production'  # 生产环境请更换
app.config['DATABASE'] = 'cases.db'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
SKIP_AUTH = False  # True=跳过登录（调试用），False=启用登录
```

### 修改监听端口

编辑 `app.py` 最后一行：

```python
app.run(host='0.0.0.0', port=5000, debug=True)
```

- `host='0.0.0.0'` 允许局域网其他电脑访问
- `port=5000` 修改端口号

---

## 注意事项

1. **密码安全**：当前密码为明文存储，生产环境建议改为 bcrypt 哈希
2. **文件上传**：默认最大 16MB，可在 `app.py` 中修改 `MAX_CONTENT_LENGTH`
3. **数据库备份**：定期备份 `cases.db` 文件
4. **局域网访问**：将 `host` 改为 `'0.0.0.0'`，其他电脑访问 `http://[本机IP]:5000`
5. **调试模式**：生产环境将 `debug=True` 改为 `debug=False`

---

## 版本历史

| 版本 | 日期 | 说明 |
|------|------|------|
| v1.0 | 2026-04 | 基础功能（录入、审批、查询、统计） |
| v1.1 | 2026-05 | 查重修复、差异高亮、字段中文化、侧边栏美化 |

---

## 维护联系

系统维护：Heyi
部署环境：192.168.1.119（OpenClaw + LM Studio）
