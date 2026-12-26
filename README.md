# Local AI Development & Research Platform

**本地 AI 开发与专业研究平台**（控制台名称：`LOCAL AI CONTROL CENTER`）

> 重点标记（执行准则）：本项目是独立实验室开发的本地优先平台，以“真实可执行、真实可验证”为第一准则——每个功能必须有真实页面、接口、存储、业务逻辑、测试与人工验收，禁止用占位页、模拟数据或空接口冒充完成。安全测试相关能力仅限**明确授权的隔离测试环境或合成数据**；不采集、不展示密码、Token、私钥等敏感信息；不开发真实凭据窃取、隐蔽持久化或规避防御的能力。

---

## 1. 产品定位

这是一个运行于用户本地环境的 **AI 模型管理、智能体开发、工具调用、知识库管理、DAG 工作流编排、专业能力开发和执行监控平台**。

平台通过统一的模型调用层、Agent 引擎、工具注册中心、知识库、工作流引擎和执行系统，将不同的 AI 模型、工具及专业能力组织成可配置、可组合、可验证的任务系统。它不是单纯的 AI 聊天应用，也不是只显示任务状态的管理面板——最终必须能够真正管理模型、创建 Agent、调用工具、检索知识、执行工作流、追踪结果和验证能力。

**产品边界**：平台本身负责管理、编排、执行和验证 AI 能力；具体专业功能通过能力包接入，不把单一业务领域写死在核心架构中。原有的红蓝对抗、爬虫、漏洞研究、逆向分析、金融风控与钱包分析等是**专业研究能力包**（可配置、可调用、可评估，保留不删除），不再是整个平台的主定位；它们不再主导首页、导航与领域模型（导航归位在 P2 执行，P1 只完成架构与文档重构）。

**核心组成（目标架构，P3–P10 分阶段实现）**：Model Management · AI Provider · Agent Management · Tool Registry · Capability Registry · Knowledge Engine · Workflow Engine · Execution Runtime · Observability · Evaluation（+ 专业研究能力包）。

## 2. 当前真实状态（2026-12-26，唯一可信基线）

> 唯一当前状态事实来源：[`docs/status/CURRENT_PROJECT_STATE.md`](docs/status/CURRENT_PROJECT_STATE.md)。下方表格是 P0/P1 基线快照；**P3-A（本地模型中心，2026-12-26）最新同步**：阶段状态 `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（非 `VERIFIED`，真实 GGUF/llama.cpp POC `NOT_RUN`）；代码 Alembic head `0036_local_ai_models`、ORM 72 表、权限 54 / 角色权限 112、OpenAPI 224 paths / 267 operations；**主库 `test_database.db` 仍为 `0035_execution_control` / 69 表 / SHA-256 `6f9f1612…e1b3` 未迁移**（部署前备份后迁移）；`/models` 9 页真实 API 接入（`PARTIAL`）；详见 [`docs/status/LOCAL_AI_P3_ACCEPTANCE.md`](docs/status/LOCAL_AI_P3_ACCEPTANCE.md)、[`docs/status/LOCAL_AI_P3_TEST_REPORT.md`](docs/status/LOCAL_AI_P3_TEST_REPORT.md)、[`docs/status/evidence/local_ai_p3_verification.json`](docs/status/evidence/local_ai_p3_verification.json)。P3-A 完成后停止，P4–P12 保持 `NOT_STARTED`。

| 项目 | 当前真实值 |
|---|---|
| Git 当前基线 | `main` @ `8831e4e773438fb69c04cc88c779551ddb940e2a`（P0 交付提交；P0 审计时代码基线为 `73bda8651ad3da50e602a73d055f756247bf8465`） |
| 数据库迁移 head | `0035_execution_control`（Alembic 链 `0001`→`0035`） |
| 数据库表 / ORM 模型 | 实际 **69** 张表 / SQLAlchemy ORM **67** 个模型 |
| 后端 API | **244** 操作 / **206** 唯一路径 / 30 个路由文件（`app.openapi()` 实测） |
| 前端 | **68** 条路由 / **61** 个页面 / **62** 个导航项（其中 12 个 `preview`）/ 200 条 `apiRequest` 全部匹配后端 |
| 测试（静态统计与 P1 实测） | 静态：后端 48 个测试文件 / 508 个 `test` 函数，前端 20 个测试文件 / 121 个用例。P1 实测回归：后端全量 `pytest` **556 passed**（含参数化，30 warnings，642.92s）；前端 `npx tsc --noEmit` 与 `npm run build` 通过（见 P1 验收报告） |
| P0 能力盘点 / 迁移映射 / 缺口 | 41 项能力 / 36 项新旧映射 / 20 项缺口（P0 级 6、P1 级 10、P2 级 4） |
| 主库 | `test_database.db`，SHA-256 `6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3`（P1 全程不得变化） |

### 已真实存在（平台基础设施与旧专业功能）

- **身份/项目/权限**：Users / Roles(4) / Permissions(51) / RolePermissions / UserRoles / ProjectMemberships；`AuthzContext` 统一鉴权；观察方只读中间件；JWT 登录；项目隔离测试（P0 盘点：用户认证与权限、项目隔离为可复用资产）。
- **工具与执行基础设施**：工具台账 `attack_tools`（39 条：REGISTERED 34 / INSTALLED 4 / READY 1）；15 态工具生命周期、9 个工具适配器、健康检查历史、统一工具执行 `tool_run`（`tool_execution_runs` 7 条）；`tool_state_events`/`tool_health_checks` 表存在。
- **执行与调度**：任务队列 `task_queue`、Worker 协议、执行节点、执行控制 0035（预算、进程台账、取消请求、事件、超时）；`worker-agent` 独立 Worker；主库当前 `task_queue`/`workers`/`execution_nodes` 均为 0 行（接口真实，尚无真实任务数据）。
- **工作流引擎**：`workflow_*` 表与 `workflow_engine.py` 真实存在，支持 `start` / `tool` / `approval` / `end` 四类节点、拓扑排序/环检测、版本冻结发布、运行/节点运行、审批、取消/超时、预算与幂等；主库 `workflow_runs` 5 行。
- **Developer Center 与观测**：API 注册/调用观测（`api_endpoints` 185 行旧快照、`api_calls` 2765 行）、审计 `audit_log`（13 行）、模块目录、项目活动日志。
- **项目画像/证据/报告/发现项**：项目资料与源码静态扫描（`project_profiles`/`project_source_scans` 表在、0 行）、统一证据中心（`evidence_records` 4 行）、报告模板、`findings`/`finding_events` 表。
- **旧专业研究功能（保留并归入专业研究能力包）**：
  - 红方能力：目标分析、爬虫采集、内容匹配（图片/名称）、攻击方出口与证书、红方设备测试中心（同意优先、仅合成样本、不采真实照片/联系人；`lab_devices`/`lab_consents` 等真实）、12 类信息获取能力目录（I01–I12，永久脱敏/SAMPLE 规则）、活动台账、跨平台软件档案。
  - 远程靶场：目标登记、四阶段连接检查（DNS/TCP/TLS/HTTP）、授权范围、测试配置、任务/证据/报告、执行节点等页面与接口（部分为窗口/预览）。
  - 蓝方工作区：8 区域（资产/日志/监控/告警/事件/规则/响应/验证），**当前为窗口层 `PREVIEW`**：无蓝方业务表、无写接口，页面如实显示“未接入/不可判定”，不伪造日志/告警。
  - 测试载体中心：4 个预览页面（生成向导/HTML 预览/记录/会话），**不生成真实文件或链接**。
  - 漏洞研究/逆向工程/金融风控与钱包分析：仅有能力目录/页面占位或工具台账条目，**无独立后端**（`INTERFACE_ONLY`/`UNAVAILABLE`）；钱包相关 13 个裸 SQL 未纳管、未执行。
  - 观察方只读视角（跨工作区只读，后端强制只读）。

### 尚未真实实现（`NOT_EXIST` / `PLANNED`）

- **本地 GGUF 模型加载与 llama.cpp 服务**：**P3-A 已实现模型中心逻辑**（5 表/0036 迁移、受控存储、正式 `LlamaCppRuntimeAdapter`、23 个 `/api/v1/models*` 端点、`/models` 9 页真实 API）；真实 GGUF 加载/llama-server 推理 **`RUNTIME_NOT_TESTED` / POC `NOT_RUN`**（无 llama.cpp/GGUF/GPU，Windows 阶段未执行真实推理）。
- **统一模型 Provider 与模型路由**（P4）。
- **Agent 引擎、Orchestrator、规划/记忆/工具选择/多 Agent 协作**（P5）。
- **DAG 条件/并行/循环/子工作流/Agent 节点**（P6，现有仅 4 类基础节点）。
- **统一能力档案与自动注册**（P7；现有 `capability_catalog` 17 条为旧攻方能力目录）。
- **知识库、文档分块、Embedding、向量索引与检索**（P8）。
- **专业研究能力包完整化**（P9；大量 preview/界面项）。
- **Worker 隔离执行（Docker/VM）、浏览器自动化、统一事件/追踪、能力评估中心**（P10）。
- **Windows 一键安装/升级/恢复**（P12）。
- 页面上的 `SettingsPage` 本地模型占位、`VulnerabilityAnalysisPage`/`BlockchainWalletPage` 等无可调用后端；`api_inference` 在项目接口中标为 `NOT_IMPLEMENTED`；**不要把这些占位当作已实现 AI 能力**。

### 当前阶段进度

- **P0（全仓只读审计与基线）**：`VERIFIED` — 8/8 验收通过（`docs/status/LOCAL_AI_P0_ACCEPTANCE.md`），交付 5 份 P0 文档、10 个机器证据 JSON、3 个只读审计脚本，已提交 `8831e4e`。
- **P1（产品定位与整体架构重构）**：`VERIFIED`（2026-12-26，A–H 验收通过；P1 自动化架构检查 **24/24 PASS**；后端全量 pytest **556 passed**；前端 `tsc`/`build` 通过；主库 SHA-256 与 69 表/`0035_execution_control` 不变；见 [`docs/status/LOCAL_AI_P1_ACCEPTANCE.md`](docs/status/LOCAL_AI_P1_ACCEPTANCE.md)）。P1 只产出架构合同/产品定位/状态与决策文档、P1 只读自动化检查与验收，不改业务代码、不新增数据库迁移、不删除旧模块、不执行不可逆清理。
- **P2–P12**：`NOT_STARTED`（未开始，详见路线）。P1 验收通过并获得用户确认前不得进入 P2。

## 3. 系统架构概览（目标架构 + 现状映射）

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                 LOCAL AI CONTROL CENTER（前端 · 11 个一级导航，P2 落地）      │
│ 01 总览 · 02 本地模型 · 03 Agent · 04 DAG 工作流 · 05 工具与能力 · 06 知识库   │
│ 07 AI 开发工作台 · 08 专业研究能力 · 09 执行与实验环境 · 10 能力评估 · 11 系统管理 │
└─────────────────────────────────────────────────────────────────────────────┘
                                   │ /api/v1（统一 API 合同：鉴权/项目隔离/审计/trace）
┌─────────────────────────────────────────────────────────────────────────────┐
│                       领域层 D01–D11（P3–P10 分阶段真实落地）                  │
│ D01 Identity & Project │ D02 Model │ D03 Provider │ D04 Agent │ D05 Tool      │
│ D06 Capability │ D07 Knowledge │ D08 Workflow │ D09 Execution                  │
│ D10 Observability │ D11 Evaluation                                             │
└─────────────────────────────────────────────────────────────────────────────┘
                                   │ 统一复用既有基础设施（不重建）
┌─────────────────────────────────────────────────────────────────────────────┐
│ RBAC / AuthzContext · 项目成员与隔离 · Task Queue · Worker · 15 态 Tool Lifecycle │
│ 工作流引擎（4 节点→P6 扩展）· 执行控制 0035 · 证据/报告/发现项 · 审计 · Developer Center │
└─────────────────────────────────────────────────────────────────────────────┘
```

**领域边界**（完整合同见 [`docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md`](docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md)、[`LOCAL_AI_DOMAIN_MODEL.md`](docs/architecture/LOCAL_AI_DOMAIN_MODEL.md)、[`LOCAL_AI_DATABASE_DESIGN.md`](docs/architecture/LOCAL_AI_DATABASE_DESIGN.md)）：

- 身份与项目（D01）复用既有 Users/Roles/Permissions/ProjectMemberships/AuthzContext；新 AI 领域资源统一以 `project_ref` 隔离（兼容映射 `legacy_project_ref → canonical_project_ref`，初始 `canonical_project_ref = test_campaigns.campaign_id`，未来独立 AI 项目通过 `project_ref_aliases` 显式映射，不改变旧权限行为）。
- 模型（D02）与 Provider（D03）：模型文件与数据库元数据分离（GGUF/索引不入 Git）；Provider Secret 只通过 `credentials` 引用、永不明文回显。
- Agent（D04）：Agent 不能绕过统一工具注册中心/执行权限/预算；知识库绑定到 P8 才可用。
- 工具（D05）保留 `attack_tools` + 15 态生命周期 + `tool_run`；能力（D06）P7 统一为 `CapabilityProfile`，旧 `capability_catalog` 迁移为 legacy 来源；知识（D07）独立知识与向量存储；工作流（D08）保留现有 `workflow_*` 引擎并 P6 扩展。
- 执行（D09）复用 `task_queue`/`workers`/`execution_nodes`/`execution_control`；AI 数据**不写入** `test_tasks`/`test_campaigns`/`attack_tools` 旧业务语义（工具定义按 ADR-004 在 `attack_tools` 上扩展）。
- 观测与评估（D10/D11）：统一 Event Envelope（22 字段、21 类事件、`trace_id` + `span_id`/`parent_span_id`、脱敏、旧 8 张事件表保留兼容），P10 实现生产者/查询/评估中心；`development-monitor` 仅是开发期辅助工具，不合并 SQLite、不重复队列/模型注册中心（见 `docs/architecture/LOCAL_AI_EVENT_CONTRACT.md`）。

**统一运行时链路（目标）**：用户请求 → API Gateway → 身份认证与项目权限校验 → AI Orchestrator → 任务理解/计划生成 → Model Router → Agent / Workflow Scheduler → Capability Registry → Tool / Knowledge / Model → Task Queue → Worker → Result Validation → Evidence / Result Storage → Observability → 前端实时展示；同一任务使用同一 `trace_id`，各步骤使用 `span_id`/`parent_span_id`。

**关键架构决策**：见 [`docs/status/LOCAL_AI_P1_DECISION_LOG.md`](docs/status/LOCAL_AI_P1_DECISION_LOG.md)（ADR-001～ADR-016，含产品定位、保留 RBAC/工作流/工具生命周期、独立数据模型、Event Envelope、Secret 安全、独立存储、`development-monitor` 定位、专业能力包化、P1 零迁移、`network_evidence` 方案 A、13 SQL 处置、项目标识映射、卫生边界）。

## 4. 技术栈

| 层 | 技术（以仓库实际代码/依赖为准） |
|---|---|
| 后端 | Python + FastAPI + SQLAlchemy 2 + Alembic + Pydantic 2；JWT（python-jose）/passlib bcrypt；httpx；Pillow；pytest |
| 前端 | React 18 + Vite 7 + TypeScript + Ant Design 5 + axios + vitest |
| 数据库 | SQLite（`test_database.db`，迁移 `backend/db/migrate.py` + Alembic 链 `0001`→`0035_execution_control`） |
| Worker | `worker-agent/` 独立 Worker；`clients/windows/agent.py` 设备代理 |
| 开发监控（非产品） | `development-monitor/`：独立 FastAPI + WebSocket + SQLite + React（开发期辅助工具，不并入主平台） |
| 桌面/浏览器测试 | pytest；vitest；脚本化审计 `scripts/audit/` |

## 5. 主要目录结构

```text
backend/                后端 FastAPI 服务
  api/v1/               现有 30 个路由文件（244 操作/206 路径）；P1 不改
  core/                 config.py / authz.py / rbac_catalog.py 等
  db/                   models.py（67 ORM）/ migrate.py
  alembic/versions/     0001→0035_execution_control（P1 零新增）
  services/             tool_state / tool_lifecycle / tool_run / execution_control /
                        workflow_engine / task_queue / worker_runtime / project_profile ...
  developer_center/     API 注册、调用观测、模块目录、审计
  redteam/ range/ platform/   旧专业能力/靶场/平台目录
  tests/                后端测试（48 文件/508 test 函数静态统计）
frontend/               前端 React + TypeScript（68 路由/61 页面/62 导航/200 apiRequest）
  src/config/navigation.tsx   当前仍为旧五区 + 观察方（P2 重构）
  src/router/index.tsx        当前路由
worker-agent/           独立 Worker 运行时
clients/                Windows 设备代理（合成样本模式）
development-monitor/    开发期独立监控辅助工具（非产品后端）
migrations/             13 个钱包相关裸 SQL（未纳入 Alembic，当前库无对应表；P1 不执行不删除）
scripts/audit/          P0/P1 只读审计与架构一致性检查脚本
docs/                   全部文档（索引见 docs/README.md；架构合同在 docs/architecture/，状态在 docs/status/）
UDA-Manager/            防御侧关联项目目录（当前无集成代码接入）
evidence/ var/ 等         本地运行产物/证据目录（Git 忽略；P1 不清理）
```

> 根目录遗留文件/运行产物及卫生风险见 `docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`（P1 仅只读盘点与方案，未做任何清理）。

## 6. 快速启动（本地开发，真实命令）

> 依赖：Windows PowerShell；Python venv 在 `backend/venv`；Node.js 依赖在 `frontend/node_modules`。P1 未修改任何启动脚本；首次使用请按 `backend/requirements.txt`（如有）安装依赖。切勿在文档/仓库写入真实密码或密钥。

```powershell
# 1) 进入仓库
Set-Location D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH = "."

# 2) 数据库迁移校验（只读校验，不修改现有数据；升级前 migrate.py 会自动备份）
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify

# 3) 启动后端（默认 8000；健康检查 GET /health 或 GET /api/v1/health）
.\backend\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 4) 另起终端启动前端（Vite 默认 5173；登录页 /login）
Set-Location D:\D\MyRemote-Admin-1.0-main\frontend
npm run dev
```

- 本地账号/密码只存在数据库（`users` 5 行）并由管理员维护，**不在仓库文档写明文默认账号密码**；管理员可通过现有接口 `PATCH /api/v1/admin/users/{username}` 重置（见现有 API 文档）。
- `development-monitor`（可选，仅开发辅助）：`cd development-monitor; .\.venv\Scripts\python.exe run_server.py` → `http://127.0.0.1:8787`；**它不是产品后端**，数据不并入主平台。
- 公网/云端启动脚本（`scripts/start_cloud.sh`、`.devcontainer/`）属于旧部署方式，P12 将统一 Windows 本地安装/升级/恢复；P1 未改。

## 7. 后续开发路线（P0–P12）

完整路线与每阶段目标/模块/依赖/交付物/验收条件见 [`docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`](docs/planning/NEXT_DEVELOPMENT_ROADMAP.md) 和 [`docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`](docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md)。摘要：

| 阶段 | 目标 | 状态（截至 2026-12-26） |
|---|---|---|
| P0 | 全仓只读审计与基线 | `VERIFIED`（8/8） |
| P1 | 产品定位与整体架构重构（架构合同、领域/数据/事件/权限/API/IA、ADR、检查） | `VERIFIED`（2026-12-26，A–H 验收通过，见 P1 验收报告） |
| P2 | 产品入口统一与前端 IA 重构（11 导航、旧路由兼容、状态如实） | `NOT_STARTED` |
| P3 | 本地模型中心与模型运行时（GGUF + llama.cpp，真实加载/测试） | `NOT_STARTED` |
| P4 | 统一模型 Provider 与模型路由（Secret 引用、健康、请求日志） | `NOT_STARTED` |
| P5 | Agent 引擎与 Orchestrator（规划/绑定/工具选择/执行/记忆） | `NOT_STARTED` |
| P6 | DAG 工作流中心升级（条件/并行/循环/子工作流/Agent/模型节点，保留旧 4 节点） | `NOT_STARTED` |
| P7 | 工具与能力中心统一 + AI 开发工作台闭环（能力档案、工具扩展、计划→Diff→确认→测试→回滚） | `NOT_STARTED` |
| P8 | 知识库与向量索引（文档/代码/项目/标准/研究/漏洞/爬虫规则知识库、Embedding、检索） | `NOT_STARTED` |
| P9 | 专业研究能力包整理（红蓝/靶场/目标分析/设备/内容匹配/载体/漏洞/风控等，状态如实） | `NOT_STARTED` |
| P10 | 执行环境、可观测性与能力评估中心（隔离验证、浏览器自动化、统一事件/trace、评估） | `NOT_STARTED` |
| P11 | 全平台集成验收（端到端真实跑通、全量回归、性能/安全/备份） | `NOT_STARTED` |
| P12 | Windows 本地部署、升级与恢复（安装/诊断/备份/恢复/迁移） | `NOT_STARTED` |

## 8. 文档索引（入口）

完整索引与阅读顺序见 [`docs/README.md`](docs/README.md)。核心入口：

- 当前状态（唯一事实来源）：[`docs/status/CURRENT_PROJECT_STATE.md`](docs/status/CURRENT_PROJECT_STATE.md)
- P0 审计： [`LOCAL_AI_P0_REPOSITORY_AUDIT.md`](docs/status/LOCAL_AI_P0_REPOSITORY_AUDIT.md) · [`MODULE_INVENTORY`](docs/status/LOCAL_AI_P0_MODULE_INVENTORY.md) · [`MIGRATION_MATRIX`](docs/status/LOCAL_AI_P0_MIGRATION_MATRIX.md) · [`GAP_LIST`](docs/status/LOCAL_AI_P0_GAP_LIST.md) · [`ACCEPTANCE`](docs/status/LOCAL_AI_P0_ACCEPTANCE.md) · 证据 [`docs/status/evidence/`](docs/status/evidence/)
- P1 文档：基线 [`LOCAL_AI_P1_BASELINE.md`](docs/status/LOCAL_AI_P1_BASELINE.md) · 验收 [`LOCAL_AI_P1_ACCEPTANCE.md`](docs/status/LOCAL_AI_P1_ACCEPTANCE.md) · 决策 [`LOCAL_AI_P1_DECISION_LOG.md`](docs/status/LOCAL_AI_P1_DECISION_LOG.md) · 执行台账 [`LOCAL_AI_EXECUTION_TRACKER.md`](docs/status/LOCAL_AI_EXECUTION_TRACKER.md) · 安全手册 [`LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`](docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md)
- 架构合同（7 份）：[`LOCAL_AI_PLATFORM_ARCHITECTURE.md`](docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md) · [`LOCAL_AI_DOMAIN_MODEL.md`](docs/architecture/LOCAL_AI_DOMAIN_MODEL.md) · [`LOCAL_AI_DATABASE_DESIGN.md`](docs/architecture/LOCAL_AI_DATABASE_DESIGN.md) · [`LOCAL_AI_EVENT_CONTRACT.md`](docs/architecture/LOCAL_AI_EVENT_CONTRACT.md) · [`LOCAL_AI_PERMISSION_MATRIX.md`](docs/architecture/LOCAL_AI_PERMISSION_MATRIX.md) · [`LOCAL_AI_API_CONTRACT.md`](docs/architecture/LOCAL_AI_API_CONTRACT.md) · [`LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`](docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md)
- 路线/计划：[`NEXT_DEVELOPMENT_ROADMAP.md`](docs/planning/NEXT_DEVELOPMENT_ROADMAP.md) · [`LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`](docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md)
- 现有系统架构/数据/工作流/前端当前说明：[`PROJECT_ARCHITECTURE.md`](docs/architecture/PROJECT_ARCHITECTURE.md) · [`PROJECT_DESCRIPTION.md`](docs/architecture/PROJECT_DESCRIPTION.md) · [`DATABASE_SCHEMA.md`](docs/architecture/DATABASE_SCHEMA.md) · [`WORKFLOW_ENGINE_ARCHITECTURE.md`](docs/architecture/WORKFLOW_ENGINE_ARCHITECTURE.md) · [`docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md`](docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md) · API 体系 [`docs/api/README.md`](docs/api/README.md)
- 历史归档：`docs/reports/phases/`（9 份历史阶段报告，只读存档，数字可能过期）、`docs/_archive/`（只读）。

## 9. 参与与维护约定

- 根目录只保留本 `README.md` 作为 Markdown 入口（根目录现存的 `项目最终效果全说明.md`、`红方实时内容呈现系统md` 为待归档遗留文件，P1 未删除/未移动）；新增文档按类型放入 `docs/`，并登记到 `docs/README.md`。
- 架构变更先更新 ADR/设计文档再改代码；阶段完成后更新 `CURRENT_PROJECT_STATE.md`、`LOCAL_AI_EXECUTION_TRACKER.md`、缺口清单、路线与验收报告；不把未实现能力写成 READY/VERIFIED。
- 安全红线：不把 `SECRET_KEY`、API Key、Token、密码、私钥写入代码/文档/日志；Provider Secret 只允许 `credential_ref` 引用；`backend/.env` 不入库。卫生/轮换方案见 `docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`（需用户确认后独立执行）。
- 阶段停止点：P1 完成后**停止并等待用户确认**，不自动进入 P2。