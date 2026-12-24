# AI Red Team — 第一阶段（Phase 1）开发前就绪审计报告

- **审计日期**：2026-12-20
- **审计对象**：`/workspaces/MyRemote-Admin-1.0`
- **审计依据**：`PROJECT_ARCHITECTURE.md`（即 `PROJECT_FINAL_DEFINITION.md` 主体定义文件）、`PROJECT_DESCRIPTION.md`、`FINAL_STATE_DOCUMENT.md`、`AI_RED_TEAM_DEPLOYMENT_PLAN.md`
- **审计范围**：只读检查。未修改业务代码、未删除文件、未重建数据库、未覆盖 migration、未执行任何攻击测试。
- **审计方法**：目录遍历、文件内容读取、SQLite 实际查询、运行中进程与端口检查、实际 HTTP 请求探测（curl）、OpenAPI 路径枚举、Git 历史检查。
- **重要说明**：仓库根目录中不存在 `PROJECT_FINAL_DEFINITION.md` 文件；`PROJECT_ARCHITECTURE.md` 第 8 行声明“文档文件名：PROJECT_FINAL_DEFINITION.md”，即 `PROJECT_ARCHITECTURE.md` 就是该最高级主体定义文件，本次审计以其为最高依据。

---

## 0. 结论摘要（先看这里）

1. **AI Red Team 主项目目前没有任何持久化的后端 / 前端 / 测试代码。** 根目录下不存在 `backend/`、`frontend/`、`app/`、`main.py`、`requirements.txt`、`pyproject.toml`、`package.json` 或任何 `.py` 源文件。
2. **当前 8000 端口运行的是一个 `python3 -c` 内联临时进程**（PID 63187，工作目录 `/workspaces/MyRemote-Admin-1.0`），它不属于仓库代码、不可版本化、重启即丢失，仅提供 3 个占位路由。
3. **`test_database.db` 存在 30 张表，全部为 0 行数据。** 表结构无任何 ORM 模型或可执行 migration 与之对应。
4. **`migrations/` 只有 13 个 SQL 文件，且全部是钱包安全相关表**，SQL 方言混杂（PostgreSQL 的 `gen_random_uuid()/UUID/JSONB/NOW()` 与 MySQL 的 `COMMENT '...'`），无法在 SQLite 直接执行；且与 `test_database.db` 实际结构**不一致**。
5. **9 个第一阶段模块中，没有一个是“已实现并通过验证”。** 多数属于“只有文档规划”或“只有数据库表框架”，前端完全未开始。
6. **正面结论**：`llama.cpp` 没有被设为主程序依赖，符合“AI 非核心依赖”原则；当前后端占位进程也**不依赖**任何 AI 组件即可启动。

---

## 1. 实际项目目录结构

> 说明：`UDA-Manager/` 与 `llama.cpp/` 为独立子项目，不计入 AI Red Team 本体实现；下表已标注。

```
/workspaces/MyRemote-Admin-1.0
├── .agents/                      # 空目录（skills 子目录为空）
├── .clinerules/
│   └── gz.md                     # AI Agent 指令规则
├── .git/
├── .vscode/
│   └── settings.json
├── AI_RED_TEAM_DEPLOYMENT_PLAN.md   # 部署实施计划（文档）
├── FINAL_STATE_DOCUMENT.md          # 最终状态说明（文档）
├── LICENSE
├── MILESTONE_PROGRESS.md            # 里程碑进度（文档）
├── PROGRESS_GAP_ASSESSMENT.md       # 进度差距评估（文档）
├── PROJECT_ARCHITECTURE.md          # 最高级主体定义（文档，即 PROJECT_FINAL_DEFINITION）
├── PROJECT_DESCRIPTION.md           # 项目整体说明（文档）
├── migrations/                      # 13 个 SQL 迁移文件（仅钱包相关）
│   ├── 001_wallet_test_accounts.sql
│   ├── 002_wallet_test_chains.sql
│   ├── 003_wallet_contract_registry.sql
│   ├── 004_wallet_test_cases.sql
│   ├── 005_permit_test_cases.sql
│   ├── 006_permit2_test_cases.sql
│   ├── 007_wallet_signature_audits.sql
│   ├── 008_tron_permission_snapshots.sql
│   ├── 009_tron_permission_events.sql
│   ├── 010_clipboard_test_events.sql
│   ├── 011_message_integrity_events.sql
│   ├── 012_wallet_security_reports.sql
│   └── 013_wallet_allowance_snapshots.sql
├── test_database.db                 # SQLite 数据库（30 表，全部空表）
├── UDA-Manager/                     # 【独立子项目】防御方管理系统（非本项目本体）
│   ├── backend/app/{main.py,db.py,models.py,security.py,static/}
│   ├── backend/{cmd,internal,pkg,migrations,tests}  # Go 后端骨架（27 个 .go 文件）
│   ├── admin-web/                   # React + Vite 管理台（防御方）
│   ├── agent/                       # Python/Android/iOS/Windows Agent
│   ├── api-spec/                    # OpenAPI 规范
│   ├── deployment/                  # Docker/Postgres/Redis/Nginx 配置
│   ├── sdk/                         # Python/TypeScript/.NET SDK
│   ├── docs/
│   └── tests/
└── llama.cpp/                       # 【独立子项目】llama.cpp 源码 + build/（非本项目本体）
    ├── build/bin/                   # 已编译：llama-cli / llama-server / 共享库 等
    ├── models/                      # 仅 ggml-vocab-*.gguf 词表文件，无大模型权重
    └── src/ common/ ggml/ tools/ ...
```

**关键事实**：
- 根目录不存在 `backend/`、`frontend/`、`ai-engine/`、`tool-engine/`、`evidence-engine/`、`sandbox/`、`database/`、`docker/`、`config/`（这些仅在 `AI_RED_TEAM_DEPLOYMENT_PLAN.md` 的规划中）。
- Git 已跟踪的根目录文件仅为：3 份文档 + `.clinerules/gz.md` + `.vscode/settings.json` + `migrations/*.sql` + `LICENSE`。
- `MILESTONE_PROGRESS.md`、`PROGRESS_GAP_ASSESSMENT.md`、`PROJECT_DESCRIPTION.md`、`test_database.db`、`llama.cpp/` 目前为未跟踪状态（`git status` 显示 `??`）；`PROJECT_ARCHITECTURE.md` 处于已修改未提交状态（`M`）。
- Git 历史仅 5 次提交：`5da0c96 扩充`、`117ecc6 完善`、`a3f583d 优化`、`e7bbb4c Add files via upload`、`2a3bcc8 Initial commit`。

---

## 2. 当前技术栈

### 2.1 文档声明的目标技术栈（PROJECT_ARCHITECTURE 第七章）

| 层 | 声明技术 | 状态 |
|---|---|---|
| 前端 | React / Next.js / TypeScript | 未实现 |
| 后端 | Python / FastAPI / REST / WebSocket / 后台任务 | 仅内联占位 |
| 数据库 | 开发 SQLite；正式 PostgreSQL；Redis + Celery | 仅 SQLite 文件（无 ORM） |
| 执行环境 | Docker / 独立容器 / 独立节点 / 隔离网络 | 未实现 |
| AI（可选） | LangGraph / MCP / llama.cpp / GGUF / OpenHands / Gemini CLI | 未集成 |
| 证据 | SHA-256 / 事件日志 / 审计日志 / 独立存储 | 未实现 |

### 2.2 实际已安装 / 已存在的运行时

| 组件 | 实际情况 | 验证方式 |
|---|---|---|
| Python | 已安装，`fastapi 0.168.3`、`uvicorn 0.58.0`、`sqlalchemy 2.1.10`（系统环境） | `python3 -c import ...` |
| 后端代码 | **无仓库源文件**；仅 `python3 -c` 内联进程 | `ps aux` / `/proc/63187/cmdline` |
| SQLite | `test_database.db`（389 KB）存在 | `sqlite3` 查询 |
| 前端 | **AI Red Team 无前端**；`UDA-Manager/admin-web` 属防御方 | `find package.json` |
| 依赖清单 | 根目录无 `requirements.txt` / `pyproject.toml` | `ls` |
| UDA-Manager | 独立子项目（FastAPI 原型 + Go 骨架 + React 管理台），当前**未运行**（无 8080 监听） | `ss -ltnp` |
| llama.cpp | 源码 + 已编译二进制（`build/bin`），**无大模型权重**，**未运行** | `ls build/bin`、`ps aux` |

---

## 3. 数据库实际结构（SQLite: `test_database.db`）

- 对象总数：89（**30 张表** + 59 个自动索引）。
- **所有 30 张表行数均为 0**（无种子数据，无管理员账户，当前无法登录）。
- 无 `schema_migrations` / `alembic_version` 等迁移记录表。
- 主键统一为 `id TEXT PRIMARY KEY`；多处使用 `JSONB`（SQLite 中按类型亲和性存为文本）。

### 3.1 表清单（按域分组）

| 域 | 表名 | 行数 | 对应 migration |
|---|---|---|---|
| 用户/权限 | `users` | 0 | ❌ 无 |
| 用户/权限 | `roles` | 0 | ❌ 无 |
| 用户/权限 | `permissions` | 0 | ❌ 无 |
| 用户/权限 | `user_roles` | 0 | ❌ 无 |
| 项目/任务 | `test_campaigns` | 0 | ❌ 无 |
| 项目/任务 | `test_tasks` | 0 | ❌ 无 |
| 设备 | `devices` | 0 | ❌ 无 |
| 设备 | `device_authorizations` | 0 | ❌ 无 |
| 设备 | `device_sessions` | 0 | ❌ 无 |
| 防御情报 | `defense_products` | 0 | ❌ 无 |
| 防御情报 | `defense_versions` | 0 | ❌ 无 |
| 防御情报 | `defense_capabilities` | 0 | ❌ 无 |
| 证据/审计 | `evidence_records` | 0 | ❌ 无 |
| 证据/审计 | `network_evidence` | 0 | ❌ 无 |
| 证据/审计 | `audit_results` | 0 | ❌ 无 |
| AI | `ai_agent_runs` | 0 | ❌ 无 |
| AI | `ai_recommendations` | 0 | ❌ 无 |
| 钱包 | `wallet_test_accounts` | 0 | ✅ 001 |
| 钱包 | `wallet_test_chains` | 0 | ✅ 002 |
| 钱包 | `wallet_contract_registry` | 0 | ✅ 003（不一致） |
| 钱包 | `wallet_test_cases` | 0 | ✅ 004（不一致） |
| 钱包 | `permit_test_cases` | 0 | ✅ 005 |
| 钱包 | `permit2_test_cases` | 0 | ✅ 006 |
| 钱包 | `wallet_signature_audits` | 0 | ✅ 007（不一致） |
| 钱包 | `tron_permission_snapshots` | 0 | ✅ 008 |
| 钱包 | `tron_permission_events` | 0 | ✅ 009 |
| 钱包 | `clipboard_test_events` | 0 | ✅ 010 |
| 钱包 | `message_integrity_events` | 0 | ✅ 011 |
| 钱包 | `wallet_security_reports` | 0 | ✅ 012 |
| 钱包 | `wallet_allowance_snapshots` | 0 | ✅ 013（不一致） |

### 3.2 关键表结构摘要（实际 DDL）

- `users(id TEXT PK, username TEXT UNIQUE, email TEXT UNIQUE, password_hash TEXT, is_superuser BOOLEAN, is_active BOOLEAN, date_joined TIMESTAMP, last_login TIMESTAMP)`
- `roles(id TEXT PK, name TEXT UNIQUE, description TEXT, is_system_role BOOLEAN)`
- `permissions(id TEXT PK, name TEXT UNIQUE, codename TEXT UNIQUE, description TEXT)`
- `user_roles(user_id TEXT FK→users, role_id TEXT FK→roles, assigned_at, PK(user_id, role_id))`
- `test_campaigns(id TEXT PK, campaign_id VARCHAR(50) UNIQUE, name TEXT, description TEXT, scope JSONB, status VARCHAR(20) DEFAULT 'planned', start_date, end_date, created_by TEXT, created_at)`
- `test_tasks(id TEXT PK, task_id VARCHAR(50) UNIQUE, campaign_id TEXT FK→test_campaigns ON DELETE CASCADE, name TEXT, description TEXT, platform VARCHAR(20), scope JSONB, technique VARCHAR(100), status VARCHAR(20) DEFAULT 'pending', ai_agent_id TEXT, approved_at, approved_by, started_at, completed_at, evidence_requirements JSONB, priority INTEGER DEFAULT 5, created_at)`
- `devices(id TEXT PK, device_id VARCHAR(50) UNIQUE, platform VARCHAR(20), os_version VARCHAR(20), device_model VARCHAR(50), serial_number VARCHAR(100) UNIQUE, status VARCHAR(20) DEFAULT 'normal', license_status VARCHAR(20) DEFAULT 'unauthorized', defense_version VARCHAR(20), root_jailbreak_status VARCHAR(10) DEFAULT 'unknown', security_agent_status BOOLEAN, network_status VARCHAR(20) DEFAULT 'offline', last_seen, active_session, created_at, updated_at)`
- `device_authorizations(id TEXT PK, device_id TEXT FK→devices, authorization_type VARCHAR(20), scope TEXT, granted_at, granted_by, expires_at NOT NULL, is_revoked BOOLEAN, revoked_at, revoked_by, UNIQUE(device_id, authorization_type))`
- `evidence_records(id TEXT PK, evidence_id VARCHAR(50) UNIQUE, task_id TEXT FK→test_tasks ON DELETE CASCADE, event_id VARCHAR(50), marker_id VARCHAR(50), file_hash VARCHAR(64), file_size INTEGER, data_type VARCHAR(50), access_status VARCHAR(20) DEFAULT 'none', transfer_status VARCHAR(20) DEFAULT 'none', received_at, original_hash_at_capture VARCHAR(64), hash_verification_status VARCHAR(20) DEFAULT 'pending', source_platform VARCHAR(20), source_device_id TEXT, captured_at, captured_by VARCHAR(50), storage_location VARCHAR(100), storage_path VARCHAR(255))`
- `network_evidence(id TEXT PK, evidence_id VARCHAR(50) UNIQUE, task_id TEXT FK→test_tasks, event_id VARCHAR(50), request_method, request_url, request_headers JSONB, request_body_hash, response_status_code, response_headers JSONB, response_body_hash, received_at, received_data_hash, hash_match BOOLEAN, direction, destination_ip, destination_domain)`
- `audit_results(id TEXT PK, result_id VARCHAR(50) UNIQUE, campaign_id TEXT, task_id TEXT, detection_status VARCHAR(20), evidence_integrity VARCHAR(20), false_negative_reason, false_positive_evidence, details JSONB, audit_trail JSONB, generated_at, generated_by, status VARCHAR(20) DEFAULT 'pending')`
- `ai_agent_runs(...)` / `ai_recommendations(...)`（AI 相关表，可选模块用）

### 3.3 数据库缺失（相对于第一阶段需要的表）

- ❌ **测试环境表**（如 `test_environments`）——完全不存在
- ❌ **工具注册表**（如 `tool_registry` / `tools`）——完全不存在
- ❌ **Policy Engine 表**（策略、授权、审批）——完全不存在
- ❌ **测试报告表**（通用报告，仅有 `wallet_security_reports`）——不存在
- ❌ **统一事件表**（PROJECT_ARCHITECTURE 第九章 `event_id/campaign_id/task_id/...` 统一事件结构）——不存在
- ❌ **执行节点表**（`execution_nodes`）——不存在
- ❌ **统一审计日志表**（`audit_logs`）——不存在

### 3.4 migration 与实际数据库的一致性检查

| 检查项 | 结果 |
|---|---|
| migration 覆盖的表数 | 13（仅钱包域），数据库实际 30 张表 |
| 未覆盖的表 | 17 张（users/roles/permissions/user_roles/test_campaigns/test_tasks/devices/device_authorizations/device_sessions/defense_* /evidence_records/network_evidence/audit_results/ai_*） |
| SQL 方言 | 13/13 使用 `gen_random_uuid()`（PostgreSQL）；13/13 使用 `COMMENT '...'`（MySQL 列/表注释）——**SQLite 无法执行** |
| 与 DB 字段差异 | `wallet_allowance_snapshots` 缺 `previous_value`；`wallet_contract_registry` 缺 `test_purpose`；`wallet_test_cases` 缺 `setup_script/test_steps/expected_result/updated_at`；`wallet_signature_audits` 缺 `audited_by`；DB 中 `id` 为 `TEXT` 而非 `UUID`；DB 中无 `CHECK` 约束 |
| 结论 | migration 与 `test_database.db` 不是同一来源，不可直接重建数据库 |

---

## 4. API 实际实现情况

### 4.1 运行中服务的真实来源

- 进程：`python3 -c "from fastapi import FastAPI ... uvicorn.run(app, host='0.0.0.0', port=8000)"`，PID 63187，`/proc/63187/cwd -> /workspaces/MyRemote-Admin-1.0`。
- **该进程不是由仓库中的任何文件启动的**（仓库根目录无 `.py` 文件）。它是通过命令行内联脚本启动的临时服务，重启/容器重建后即消失。
- CORS 配置为 `allow_origins=['*']`；无认证、无数据库连接、无 ORM。

### 4.2 实际路由（OpenAPI `paths` 枚举结果）

OpenAPI 返回 `['/', '/health', '/api/v1/status']`，共 **3 个路由**，全部为只读占位。

| 方法 | 路径 | 实际响应（curl 验证） | 性质 |
|---|---|---|---|
| GET | `/` | `{"message":"AI Red Team Automation Platform is running","version":"1.0.0"}` | 占位 |
| GET | `/health` | `{"status":"healthy","database":"operational"}` | 占位（**虚假字段**：进程未连接任何数据库） |
| GET | `/api/v1/status` | `{"api_version":"v1","services":["ai","defense","link","tools","evidence","wallet"]}` | 占位（字符串列表，无实际服务） |

### 4.3 业务端点探测（全部 404）

| 探测路径 | HTTP 状态 | 结论 |
|---|---|---|
| `/api/v1/projects` | 404 | 测试项目管理 API 不存在 |
| `/api/v1/auth/login` | 404 | 登录 API 不存在 |
| `/api/v1/tasks` | 404 | 测试任务 API 不存在 |
| `/api/v1/tools` | 404 | Tool Registry API 不存在 |
| `/api/v1/evidence` | 404 | Evidence Center API 不存在 |
| `/api/v1/environments` | 404 | 测试环境 API 不存在 |
| `/api/v1/policies` | 404 | Policy Engine API 不存在 |

### 4.4 仓库内是否存在 FastAPI 主入口

| 检查 | 结果 |
|---|---|
| 根目录 `main.py` / `app.py` | ❌ 不存在 |
| `backend/` 目录 | ❌ 不存在 |
| `requirements.txt` / `pyproject.toml` | ❌ 不存在 |
| `APIRouter` 使用 | ❌ 全仓库 0 处（仅在 `UDA-Manager` 内为 0，UDA 用 `@app.get` 直接装饰） |
| 可复现启动命令 | ❌ 无 README/脚本/Procfile 描述本项目启动方式 |

> 说明：`UDA-Manager/backend/app/main.py` 是**防御方独立项目**的 FastAPI 原型（`uvicorn backend.app.main:app --port 8080`），不是 AI Red Team 主入口，且其数据模型（admins/devices/grants/tasks/audit_events）与本项目 30 表结构不同。

---

## 5. 功能实现状态分类（严格按代码/库/接口实测）

### 5.1 分类图例

- **A 已实现并通过验证**：有代码、有运行、经实测通过。
- **B 已实现但未通过验证**：有代码但未运行或未验证。
- **C 只有代码框架**：仅有表结构/占位进程/空壳，无业务逻辑。
- **D 只有文档规划**：仅文档描述，无表无代码。
- **E 尚未实现**：无表、无代码、无文档细节。

### 5.2 十四个检查项逐项判定

| # | 检查项 | 结论分类 | 实测依据 |
|---|---|---|---|
| 1 | FastAPI 主入口和启动方式 | **C 只有代码框架** | 仓库无 `main.py`；8000 端口为 `python3 -c` 内联临时进程，非持久化 |
| 2 | 当前 API 路由及实现状态 | **C 只有代码框架** | 仅 3 个占位路由（`/`、`/health`、`/api/v1/status`）；业务端点全 404 |
| 3 | SQLite 数据库实际表结构 | **C 只有代码框架** | 30 张表，全部 0 行；无 ORM 模型、无种子数据 |
| 4 | 所有 migration 文件 | **C 只有代码框架** | 13 个 SQL，仅钱包域；方言混杂不可在 SQLite 执行；与 DB 不一致；无迁移执行器 |
| 5 | 用户登录和权限体系 | **C 只有代码框架** | 有 `users/roles/permissions/user_roles` 表（0 行）；无登录/鉴权/角色代码；无管理员种子 |
| 6 | 测试项目管理功能 | **C 只有代码框架** | 有 `test_campaigns` 表（0 行）；无 API/服务/校验/前端 |
| 7 | 测试任务管理功能 | **C 只有代码框架** | 有 `test_tasks` 表（0 行）；无 API/服务/状态机/前端 |
| 8 | 测试环境管理功能 | **D 只有文档规划** | 无 `test_environments` 表、无代码、无 API；仅 `FINAL_STATE_DOCUMENT` 描述设备/环境 |
| 9 | Policy Engine 当前实现状态 | **D 只有文档规划** | 全仓库无 policy/tool 相关代码（grep 0 命中）；仅 `PROJECT_ARCHITECTURE` 第十章 |
| 10 | Tool Registry 当前实现状态 | **D 只有文档规划** | 无工具表、无代码、无 API；仅 `PROJECT_ARCHITECTURE` 3.6 与部署计划 |
| 11 | Evidence Center 当前实现状态 | **C 只有代码框架** | 有 `evidence_records`/`network_evidence` 表（0 行）；无 SHA-256 计算、无存储、无 API、无完整性验证代码 |
| 12 | 前端代码及页面实现情况 | **E 尚未实现** | AI Red Team 无任何前端文件；`UDA-Manager/admin-web` 属防御方，不满足本项目导航（16 项一级导航） |
| 13 | UDA-Manager 对接情况 | **E 尚未实现**（对接层） | AI Red Team 侧无任何 UDA API client；UDA 未运行（无 8080 监听）；仅文档约定只读 API |
| 14 | llama.cpp 当前目录及运行状态 | **B 已实现但未通过验证**（仅组件本身） | 源码完整、`build/bin` 已编译出 `llama-cli`/`llama-server` 等；**无大模型权重**（仅词表 gguf）；**未运行**；未与后端集成（符合“可选扩展”定位） |

### 5.3 九大子系统整体状态（补充视角）

| 子系统 | 表结构 | 后端代码 | 前端 | 结论分类 |
|---|---|---|---|---|
| Attack Simulation Center | 部分（test_campaigns/test_tasks） | 无 | 无 | C |
| Defense Intelligence | 部分（defense_products/versions/capabilities） | 无 | 无 | C |
| Link Simulation | 无 | 无 | 无 | D |
| Test Application Factory | 无 | 无 | 无 | D |
| Vulnerability Analysis | 无 | 无 | 无 | D |
| Tool Registry | 无 | 无 | 无 | D |
| Evidence Center | 部分（evidence_records/network_evidence） | 无 | 无 | C |
| Optimization Center | 无 | 无 | 无 | D |
| Blockchain & Wallet Security | 13 张表 + 13 migration | 无 | 无 | C |

---

## 6. 已实现功能（真实结论）

> 严格按“有可运行代码并经实测”标准，AI Red Team 本体的已实现功能为：

| 项目 | 状态 | 说明 |
|---|---|---|
| 根目录基础骨架 | ✅ 存在 | 目录与文档齐备（但业务目录未创建） |
| 文档体系 | ✅ 已完成 | `PROJECT_ARCHITECTURE.md`、`PROJECT_DESCRIPTION.md`、`FINAL_STATE_DOCUMENT.md`、`AI_RED_TEAM_DEPLOYMENT_PLAN.md`、`MILESTONE_PROGRESS.md`、`PROGRESS_GAP_ASSESSMENT.md` |
| SQLite 数据库文件 | ✅ 存在（空库） | 30 张表已建，0 行数据 |
| 钱包域 migration 文件 | ✅ 文件存在（不可执行） | 13 个 SQL，仅供规划参考 |
| 占位 HTTP 服务 | ⚠️ 运行中但非仓库代码 | 3 个只读占位路由，仅证明 FastAPI 运行时可启动 |
| 项目定位约束 | ✅ 已落实 | 未将任何 AI 组件设为必需依赖 |
| llama.cpp 可执行程序 | ⚠️ 已编译但未使用 | 独立子项目，可选扩展 |

**结论：AI Red Team 目前没有一项“业务功能”达到“已实现并通过验证”（A 类）。**

---

## 7. 未实现功能

### 7.1 第一阶段范围内全部未实现

1. 持久化的 FastAPI 主入口、配置加载、依赖清单、启动脚本。
2. 用户注册/登录/JWT/密码哈希、角色与权限校验、初始超级管理员。
3. 测试项目（Campaign）CRUD API、校验、状态流转。
4. 测试环境（Environment）模型、CRUD API、与设备/隔离网络关联。
5. 测试任务（Task）模型、CRUD API、审批与执行状态流转。
6. Policy Engine：策略模型、工具白名单、授权范围校验、人工审批、审计。
7. 隔离测试执行器：Docker/容器隔离、超时、资源限制、任务调度。
8. Evidence Center：证据落盘、SHA-256 计算、完整性验证、原始/分析分离存储、查询 API。
9. 基础测试报告：报告生成（JSON/Markdown/PDF）、任务与证据关联。
10. 统一事件结构（`event_id/campaign_id/task_id/device_id/...`）落库。
11. 前端管理后台（16 项一级导航全部缺失）。
12. 自动化测试（单元/集成/接口测试）——仓库内 0 个测试文件。

### 7.2 第二阶段及以后（不在本次第一阶段，但确认缺失）

- Link Simulation、Test Application Factory、Vulnerability Analysis、Optimization Center 的代码与表。
- UDA-Manager 只读 API 对接层。
- Android/iOS/Windows 测试适配器。
- 独立数据接收端、攻防对比中心、跨平台自动报告。
- AI Engine Center（可选扩展，非第一阶段必需）。

---

## 8. 当前问题（按严重程度排序）

### P0（阻塞第一阶段启动）

1. **无任何持久化后端代码**：根目录无 `.py`、无 `backend/`、无 `requirements.txt`。当前服务是 `python3 -c` 内联进程，不可复现、不可版本化、重启即失。
2. **无依赖清单**：`fastapi/uvicorn/sqlalchemy` 仅存在于系统环境，无法保证在目标“普通电脑”上可安装运行。
3. **数据库无来源**：30 张表既无 ORM 模型也无可用 migration；`migrations/` 仅 13 张钱包表且方言错误（PostgreSQL+MySQL 混用，SQLite 不可执行）；无迁移执行器与迁移记录表。
4. **无任何管理员种子数据**：`users` 表 0 行，无法登录。
5. **`/health` 虚假报告 `database: operational`**：进程未连接任何数据库，属于误导性健康检查。

### P1（影响第一阶段功能正确性）

6. **缺第一阶段必需的表**：`test_environments`、`tool_registry`、Policy 相关表、通用报告表、统一事件表、执行节点表、审计日志表。
7. **`/api/v1/status` 返回的 6 个 services 均为硬编码字符串**，无实际服务实现。
8. **无认证与授权**：无 JWT/Session、无角色校验；CORS 为 `*`。
9. **无前端**：无法完成“登录后创建项目/任务/环境”的端到端验证。
10. **无测试**：无单元/集成/接口测试，无法回归验证。
11. **UDA-Manager 未对接**：无只读 API client；UDA 原型也未运行。

### P2（工程化与合规）

12. **Git 状态不洁**：`PROJECT_ARCHITECTURE.md` 已修改未提交；多个关键文件（`test_database.db`、`llama.cpp/`、多份文档）未纳入版本控制。
13. **文档命名不一致**：`PROJECT_ARCHITECTURE.md` 内声明文件名为 `PROJECT_FINAL_DEFINITION.md`，但根目录无该文件，易造成后续工具/人员误判“缺少最高定义”。
14. **迁移文件含敏感设计注释（如“不存储私钥”）但无执行路径**，与实际 DB 脱节，存在误用风险。
15. **钱包 13 张表与 migration 字段不一致**，若后续直接执行 migration 会与现有 DB 冲突。

### P3（风险提示，不阻塞）

16. 8000 端口服务对 `0.0.0.0` 开放且 CORS `*`，仅适合本地开发，需在正式实现中收紧。
17. `llama.cpp/build` 产物体积大且未纳入 `.gitignore` 管理，可能污染版本库（目前为未跟踪状态）。

---

## 9. 第一阶段开发依赖

### 9.1 前置基础设施（所有模块共同依赖）

| 依赖项 | 内容 | 当前状态 |
|---|---|---|
| 后端工程骨架 | 建立 `backend/` 包结构（如 `app/main.py`、`app/core/config.py`、`app/db/`、`app/models/`、`app/api/v1/`、`app/services/`） | ❌ 未建 |
| 依赖清单 | `requirements.txt`（fastapi、uvicorn、sqlalchemy、pydantic、passlib/bcrypt、PyJWT、pytest、httpx 等） | ❌ 未建 |
| 配置管理 | 环境变量/配置文件（数据库 URL、JWT 密钥、管理员初始密码、证据存储路径、执行器模式） | ❌ 未建 |
| 数据库迁移体系 | 统一 SQLite/PostgreSQL 方言的迁移方案（Alembic 或自建 SQL runner + `schema_migrations` 表）；**不得覆盖已有 13 个 migration**，需新增或兼容 | ❌ 未建 |
| ORM 模型 | 与 30 张现有表对齐的 SQLAlchemy 模型 + 新增第一阶段表 | ❌ 未建 |
| 启动脚本 | 可复现启动命令（如 `uvicorn app.main:app`），替代 `python3 -c` | ❌ 未建 |
| 测试框架 | pytest + httpx/TestClient + 临时 SQLite 测试库 | ❌ 未建 |
| 统一事件结构 | `event_id/campaign_id/task_id/device_id/event_category/event_type/source/action/status/timestamp/evidence_ids`（PROJECT_ARCHITECTURE 第九章） | ❌ 未建 |
| 状态枚举 | PLANNED/APPROVED/ATTEMPTED/EXECUTED/DETECTED/BLOCKED/RECEIVED/FAILED/UNKNOWN | ❌ 未建 |
| 审计日志 | 统一 `audit_logs`（谁在何时对何对象做了什么） | ❌ 未建 |

### 9.2 模块间依赖关系

```
[1 启动与配置]
   ├─► [2 用户登录与权限]
   │        ├─► [3 测试项目管理]
   │        │        └─► [4 测试环境管理]
   │        │                 └─► [5 测试任务管理]
   │        │                          ├─► [6 Policy Engine]
   │        │                          │        └─► [7 隔离测试执行器]
   │        │                          │                 └─► [8 Evidence Center]
   │        │                          │                          └─► [9 基础测试报告]
   │        └─► [0 Tool Registry 最小登记] ──►（Policy Engine 工具白名单依赖）
   └─► [统一事件结构 / 审计日志 / 状态枚举]（贯穿全阶段）
```

### 9.3 依赖说明（重要）

- **Tool Registry 最小能力**：虽然不在本次 9 个模块清单中，但 `PROJECT_ARCHITECTURE` 第十二章“第一阶段验收”明确要求“能够管理测试工具”，且 Policy Engine 的工具白名单必须有工具登记数据。**建议在第一阶段内以“最小工具登记（名称/类别/平台/权限/风险/授权要求）”形式纳入，或由负责人明确是否推迟**——此项需批准确认，不擅自扩大范围。
- **测试环境**：`test_environments` 表当前不存在，需在开发前通过 migration 新增（不得覆盖已有 migration）。
- **AI 依赖**：第一阶段所有模块**不得**依赖 llama.cpp / OpenHands / Gemini CLI / 云端模型；AI 相关表（`ai_agent_runs`、`ai_recommendations`）保留但第一阶段不启用。
- **UDA-Manager 依赖**：第一阶段不依赖 UDA-Manager 运行；对接属第三阶段（`PROJECT_ARCHITECTURE` 第十二章）。
- **设备数据**：`devices` 表存在但为空，第一阶段测试环境可先支持“虚拟/手工登记环境”，不强制依赖真实设备。

---

## 10. 第一阶段开发顺序

> 原则：先打通“可启动 → 可登录 → 可建项目 → 可建环境 → 可建任务 → 可授权 → 可执行 → 可存证 → 可出报告”的最小闭环，每步可独立验收。

| 步骤 | 模块 | 目标 | 依赖 | 产出 |
|---|---|---|---|---|
| **S0** | 基础设施准备 | 建立 `backend/` 骨架、`requirements.txt`、配置、DB 连接、迁移执行器、`schema_migrations` 表、pytest 骨架 | 无 | 可复现工程骨架 |
| **S1** | ① 程序启动与配置 | 持久化 `main.py`、`/health` 真实探测 DB、`/api/v1/status` 反映真实服务、启动脚本 | S0 | 可独立启动 |
| **S2** | ② 用户登录和权限 | 密码哈希、登录、JWT、`/auth/me`、角色/权限依赖注入、初始超级管理员种子（仅创建，不硬编码明文） | S1 | 可登录、可鉴权 |
| **S3** | ③ 测试项目管理 | `test_campaigns` CRUD、编号生成、状态、授权范围字段、审计 | S2 | 可创建/查询项目 |
| **S4** | ④ 测试环境管理 | 新增 `test_environments` 表 + CRUD + 与项目关联 + 隔离类型/网络配置 | S3 | 可管理环境 |
| **S5** | ⑤ 测试任务管理 | `test_tasks` CRUD、审批字段、状态机、与项目/环境/设备关联、任务执行状态查询 | S4 | 可创建任务并查看状态 |
| **S6** | ⑥ Policy Engine | 策略模型（授权主体/目标/范围/允许与禁止操作/有效期/环境/节点）、工具白名单、审批流程、决策 API、拒绝原因、审计 | S5（+ 工具最小登记） | 所有执行前必经策略校验 |
| **S7** | ⑦ 隔离测试执行器 | 执行节点抽象、Docker/子进程隔离模式、超时/资源限制、任务调度、状态回写（PLANNED→APPROVED→ATTEMPTED→EXECUTED/FAILED）、可暂停/终止 | S6 | 可安全执行受控测试 |
| **S8** | ⑧ Evidence Center | 证据落盘（原始/分析分离）、SHA-256、完整性验证、`evidence_records`/`network_evidence` API、证据与任务/事件关联 | S7 | 可存证与校验 |
| **S9** | ⑨ 基础测试报告 | 报告生成（JSON/Markdown）、任务+证据汇总、检测/拦截/未验证区分、可追溯证据 ID | S8 | 可生成基础报告 |
| **S10** | 贯穿项收尾 | 统一事件表落库、审计日志、接口测试/集成测试、前端最小页面（登录+项目/环境/任务/证据/报告） | S1–S9 | 第一阶段可验收 |

> 说明：前端最小页面可作为 S10 与后端并行推进，但第一阶段验收以“实际功能可经 API 验证”为准（`PROJECT_ARCHITECTURE` 第十二章：不能仅以页面是否完成作为验收标准）。

---

## 11. 每个模块的验收标准

### 11.1 程序启动与配置（S1）

- [ ] 存在持久化入口 `backend/app/main.py`，可用文档化命令启动（不再依赖 `python3 -c`）。
- [ ] `requirements.txt` 完整，全新环境 `pip install -r` 后可启动。
- [ ] 配置从环境变量/配置文件读取（DB URL、JWT 密钥、证据路径），有 `.env.example`。
- [ ] `GET /health` 真实检查数据库连接；数据库不可用时返回非 200 或 `database: unavailable`（不得虚假报告 operational）。
- [ ] `GET /api/v1/status` 反映真实已注册服务，不硬编码。
- [ ] 不依赖任何 AI 组件即可启动（关闭/未安装 llama.cpp、OpenHands、Gemini CLI 时正常启动）。
- [ ] 启动日志与错误信息可读，端口与主机可配置。

### 11.2 用户登录和权限（S2）

- [ ] 存在初始超级管理员创建机制（种子脚本/首次启动引导），密码以 bcrypt 哈希存储，**不硬编码明文**。
- [ ] `POST /api/v1/auth/login` 校验用户名/密码，返回 JWT（或等价令牌），错误返回 401。
- [ ] `GET /api/v1/auth/me` 返回当前用户与角色/权限。
- [ ] 所有业务端点强制鉴权，未登录返回 401、无权限返回 403。
- [ ] 角色/权限模型落地（`users/roles/permissions/user_roles` 有数据与校验）。
- [ ] 登录成功/失败写入审计日志。
- [ ] 单元/接口测试覆盖：正确登录、错误密码、过期令牌、越权访问。

### 11.3 测试项目管理（S3）

- [ ] `POST/GET/PUT/DELETE /api/v1/projects`（或 `/campaigns`，命名需与文档一致并记录）可用。
- [ ] 支持项目名称、编号（唯一）、描述、测试范围（scope）、状态、负责人、创建时间。
- [ ] 创建时校验必填与唯一性，非法输入返回 400/422。
- [ ] 项目状态流转符合统一状态枚举。
- [ ] 仅授权角色可创建/修改/删除；操作写审计日志。
- [ ] 接口测试覆盖 CRUD 与权限边界。

### 11.4 测试环境管理（S4）

- [ ] 新增 `test_environments` 表（通过新 migration，不覆盖已有 migration）。
- [ ] `POST/GET/PUT/DELETE /api/v1/environments` 可用。
- [ ] 支持环境名称、类型（本地/容器/独立节点/隔离网络）、关联项目、状态、配置摘要。
- [ ] 环境与项目关联校验（环境必须属于有效项目）。
- [ ] 删除/停用有保护（被任务引用时不可直接删除或需级联策略）。
- [ ] 接口测试覆盖 CRUD 与关联校验。

### 11.5 测试任务管理（S5）

- [ ] `POST/GET/PUT /api/v1/tasks` 可用，支持按项目/状态/环境过滤。
- [ ] 任务字段覆盖：任务编号、项目、场景/技术、目标、授权范围、工具、执行节点、开始/结束时间、状态、结果、关联证据。
- [ ] 状态机正确：PLANNED → APPROVED → ATTEMPTED → EXECUTED / FAILED / UNKNOWN，非法跃迁被拒绝。
- [ ] 任务创建后未审批不得进入执行（与 Policy Engine 联动）。
- [ ] `GET /api/v1/tasks/{id}/status` 可查看执行状态与时间线。
- [ ] 支持暂停/终止（状态记录准确，不把“尝试执行”记为“已执行”）。
- [ ] 接口测试覆盖状态机与权限。

### 11.6 Policy Engine（S6）

- [ ] 策略模型落地：授权主体、测试目标、测试范围、允许操作、禁止操作、有效时间、测试环境、执行节点。
- [ ] 工具白名单：未登记/未授权工具被拒绝。
- [ ] 提供统一决策接口（如 `POST /api/v1/policies/evaluate`），返回允许/拒绝 + 原因。
- [ ] 所有任务执行与工具调用路径强制经过 Policy Engine（不可绕过，符合第十三章 13.5）。
- [ ] 高风险操作（真实账户/资产/权限变更/生产环境/扩大范围）触发人工审批，未审批则拒绝。
- [ ] 授权过期自动失效。
- [ ] 每次决策写审计日志。
- [ ] 测试覆盖：允许、拒绝（范围外/过期/未授权工具/未审批）、审计记录。

### 11.7 隔离测试执行器（S7）

- [ ] 执行器以隔离方式运行受控测试（Docker 容器或受控子进程），**默认不授予无限终端/文件/网络权限**。
- [ ] 支持超时、资源限制（CPU/内存/磁盘）、执行目录隔离。
- [ ] 任务执行前调用 Policy Engine 校验，拒绝则不执行。
- [ ] 执行状态准确回写（ATTEMPTED/EXECUTED/FAILED/UNKNOWN 区分）。
- [ ] 执行输出/日志被采集并交给 Evidence Center。
- [ ] 支持暂停/终止，终止后不留孤儿进程/容器。
- [ ] 测试覆盖：授权任务可执行、未授权任务被拒绝、超时被终止、状态准确。

### 11.8 Evidence Center（S8）

- [ ] 证据落盘到独立证据存储目录，原始证据与分析结果分离存储。
- [ ] 每条证据生成唯一 `evidence_id`，计算并保存 SHA-256。
- [ ] 提供 `POST/GET /api/v1/evidence` 及完整性校验接口（`verify`）。
- [ ] 证据字段覆盖：所属项目、所属任务、类型、来源、产生/保存时间、摘要、SHA-256、完整性状态。
- [ ] 证据不可被 AI 或普通接口覆盖/删除/修改（仅追加 + 校验）。
- [ ] 篡改检测：修改原始文件后完整性校验返回失败。
- [ ] 测试覆盖：写入→哈希→校验通过→篡改→校验失败。

### 11.9 基础测试报告（S9）

- [ ] 提供 `POST/GET /api/v1/reports` 生成与查询报告。
- [ ] 报告汇总：项目、任务、执行状态、证据列表（含 SHA-256）、检测/拦截/未验证区分。
- [ ] 明确区分“已检测 ≠ 已拦截”“执行失败 ≠ 防御成功”。
- [ ] 报告可追溯到原始证据 ID。
- [ ] 报告生成不依赖 AI（AI 仅可选增强）。
- [ ] 测试覆盖：报告生成、字段完整性、证据可追溯。

### 11.10 贯穿项（S10）

- [ ] 统一事件表落库，字段符合 PROJECT_ARCHITECTURE 第九章。
- [ ] 统一审计日志覆盖登录、CRUD、策略决策、任务执行、证据操作。
- [ ] 全量接口测试 + 集成测试在 CI 中可运行（pytest）。
- [ ] 前端最小页面可完成：登录 → 查看/创建项目 → 环境 → 任务 → 证据 → 报告。
- [ ] 文档更新：`MILESTONE_PROGRESS.md`、`PROGRESS_GAP_ASSESSMENT.md` 同步实际进度。

---

## 12. 审计验证证据附录（可复现）

| 验证项 | 命令 / 方法 | 实际结果 |
|---|---|---|
| 根目录文件 | `ls -A /workspaces/MyRemote-Admin-1.0` | 仅文档、migrations、test_database.db、UDA-Manager、llama.cpp |
| 根目录无源码 | `ls *.py *.txt *.toml *.json` / `find -name package.json` | 均不存在 |
| 运行进程 | `ps aux` + `/proc/63187/cmdline` | 内联 `python3 -c` FastAPI 进程 |
| 端口 | `ss -ltnp` | 8000(python3 pid 63187)；无 8080 |
| OpenAPI 路径 | `curl /openapi.json \| python3 ...` | `['/', '/health', '/api/v1/status']` |
| 业务端点 | `curl -o /dev/null -w '%{http_code}' ...` | 全 404 |
| `/health` | `curl /health` | `{"status":"healthy","database":"operational"}`（虚假 DB 状态） |
| SQLite 表 | python `sqlite3` 查询 `sqlite_master` | 89 对象 / 30 表 / 全部 0 行 |
| migration | 逐文件 `cat` + grep | 13 文件；13/13 gen_random_uuid；13/13 COMMENT |
| 代码关键词 | grep `policy.e?ngine|tool.?registry|evidence.?center` | 0 命中（排除 llama.cpp/node_modules） |
| llama.cpp 二进制 | `ls llama.cpp/build/bin` | llama-cli / llama-server / 共享库存在 |
| llama.cpp 模型 | `find -name '*.gguf' -size +10M` | 无（仅词表 gguf） |
| llama.cpp 运行 | `ps aux \| grep llama` | 无进程 |
| Git | `git log --oneline` / `git status --short` | 5 次提交；多个未跟踪文件 |

---

## 13. 审计结论与待批准事项

### 13.1 结论

- 第一阶段 **不具备直接开工的代码基础**，但具备清晰的文档定义、空数据库表和目录。
- 首要工作是补齐 **S0 基础设施**（持久化入口、依赖清单、配置、迁移体系、ORM、测试框架），再按 S1→S10 顺序推进。
- 当前所有“已存在”的数据库表与 migration **只能作为参考**，不得视为可运行实现；**不得直接对 `test_database.db` 执行现有 migration**（方言错误且字段不一致）。
- AI 组件（llama.cpp 等）保持**可选**，第一阶段不接入，符合项目最高定义。

### 13.2 需项目负责人批准/确认的事项（进入第一阶段开发前）

1. **数据库迁移方案选型**：Alembic（SQLAlchemy）还是自建 SQL runner（`schema_migrations` 表）？现有 13 个钱包 SQL 是保留原样并新增迁移，还是标注为“PostgreSQL 参考脚本”另建 SQLite 兼容迁移？
2. **是否重建/新建开发数据库**：现有 `test_database.db` 为空库且与 migration 不一致；建议新建开发库并由迁移体系生成，但**需负责人批准**（本次未改动数据库）。
3. **Tool Registry 最小登记是否纳入第一阶段**（见 9.3）。
4. **API 路由命名规范**：项目实体使用 `/projects` 还是沿用表中的 `/campaigns`？（文档同时出现 TestCampaign / 项目）
5. **前端范围**：第一阶段是否必须交付最小前端页面，还是以 API 验收 + 前端延后？
6. **首批初始管理员创建方式**（由环境变量引导，或由 CLI 一次性生成）。
7. **执行器隔离实现**：Docker 容器（需确认目标环境具备 Docker）还是受控子进程（普通电脑模式）。
8. **`PROJECT_ARCHITECTURE.md` 与 `PROJECT_FINAL_DEFINITION.md` 命名**：是否需要在根目录补一份指向/重命名的说明（不改变内容），避免后续工具误判缺文件。

> 本报告仅完成只读审计，未修改任何业务代码、数据库、migration 或 AI 组件配置。等待项目负责人批准后再进入第一阶段开发。

