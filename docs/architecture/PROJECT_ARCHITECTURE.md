# PROJECT_ARCHITECTURE · 当前真实架构与目标架构映射

- 文档编号：`ARCH-SYSTEM-OVERVIEW`
- 版本：2.0（2026-12-26，`TASK-LOCAL-AI-P1-001` P1-03 产出；替代旧“AI Red Team 最终主体定义”）
- 适用基线：`main` @ `8831e4e773438fb69c04cc88c779551ddb940e2a`；Alembic head `0035_execution_control`
- **权威关系**：本文档提供“当前真实架构（As-Is）+ 向目标架构（To-Be）的映射总览”。目标架构的完整合同以 `docs/architecture/LOCAL_AI_*.md` 七份文档为准；当前状态数字以 `docs/status/CURRENT_PROJECT_STATE.md` 与 P0/P1 证据 JSON 为准。出现冲突时：目标合同看 `LOCAL_AI_*`，现状数字看 `CURRENT_PROJECT_STATE` 与证据文件，本文档随阶段更新。
- 旧版 1233 行“AI Red Team 项目最终主体定义与落地效果说明”已由本文档和 P1 架构合同替代，原文保留在 Git 提交历史中（P1 未删除旧代码/旧专业功能）。

---

## 1. 产品定位（与 ADR-001 一致）

**Local AI Development & Research Platform / 本地 AI 开发与专业研究平台**（控制台 `LOCAL AI CONTROL CENTER`）运行于用户本地环境，目标是统一管理本地模型/Provider/Agent/工具与能力/知识库/DAG 工作流/执行与观测评估。原红蓝对抗、靶场、设备测试、目标分析、爬虫、内容匹配、测试载体、漏洞/逆向、金融风控与钱包分析等保留为**专业研究能力包**，不再是整个平台的主定位；导航归位在 P2，完整整理在 P9。

---

## 2. 当前真实架构（As-Is，P0/P1 实测）

### 2.1 运行时与入口

| 组件 | 技术/入口 | 真实规模/职责 | 状态 |
|---|---|---|---|
| 后端 API | FastAPI `backend/main.py`（OpenAPI 标题当前仍为旧名，P2 统一）+ 30 个 `backend/api/v1/` 路由文件 | 244 API 操作 / 206 唯一路径；`/api/v1/*`、`/health`、`/api/v1/health`；应用启动包含 lifespan/启动引导与 `/api/v1/status` 等 | `REAL_IMPLEMENTED`（P1 未改） |
| 后端分层 | `backend/api/v1/`（路由）→ `backend/services/`、`backend/redteam/`、`backend/range/`、`backend/developer_center/`、`backend/platform/` → `backend/db/models.py`（67 ORM） | 旧业务与通用服务混合；目标 `domains/` 目录尚未创建（P3+ 按阶段引入，P1 不大规模移动文件） | 现状真实；目标结构见 §3 |
| 前端 | React 18 + Vite 7 + TypeScript + Ant Design 5（`frontend/`） | 68 条路由 / 61 页面 / 62 导航项（12 preview）/ 200 条 `apiRequest` 全部匹配后端；当前导航 `frontend/src/config/navigation.tsx` 仍为旧“五工作区 + 观察方”；登录页 `/login`，默认落地页 `/control/overview` | `REAL_IMPLEMENTED`（旧 IA）；目标 11 导航 P2 实施 |
| 数据库 | SQLite `test_database.db`；Alembic `0001`→`0035_execution_control`；迁移入口 `backend/db/migrate.py`（支持 upgrade/verify/自动备份） | 实际 69 表 / ORM 67 模型；主库 SHA-256 `6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3`；`network_evidence` 无 ORM（0 行，ADR-013）；13 个钱包裸 SQL 未纳管未执行（ADR-014） | `REAL_IMPLEMENTED`；P1 零迁移 |
| 独立 Worker | `worker-agent/` 纯标准库独立 Worker；`backend/services/worker_runtime.py`；执行节点令牌/心跳 | 任务领取/心跳/完成协议；主库 `workers`/`task_queue`/`execution_nodes` 当前 0 行（接口真实，尚无真实任务数据） | `PARTIAL`（接口/代码真实，数据未初始化） |
| 设备代理 | `clients/windows/agent.py`（红方设备测试中心，合成样本模式） | 设备登记→用户显式授权范围→合成样本任务→设备领取回传→证据 sha256 落库 | `REAL_IMPLEMENTED`（旧专业能力，保留） |
| 开发监控 | `development-monitor/` 独立 FastAPI + WebSocket + SQLite + 本地采集 Agent + React，默认 `127.0.0.1:8787` | 开发期辅助工具：非主平台 AI 监控后端，不合并 SQLite、不重复任务队列/模型注册中心；其依赖/产物被 Git 跟踪属 P0 卫生风险 G-14 | `REAL_IMPLEMENTED`（辅助工具，ADR-010） |

### 2.2 既有核心基础设施（P1 必须保留复用）

| 基础设施 | 代码/数据位置 | 关键事实 | P1 策略 |
|---|---|---|---|
| 用户认证与权限 | `backend/core/authz.py`、`rbac_catalog.py`；表 `users`/`roles`/`permissions`/`role_permissions`/`user_roles`/`project_memberships` | 4 角色 `superadmin`(GLOBAL)/`redteam`/`blueteam`/`observer`(PROJECT)；51 权限码；`AuthzContext.require/has/ensure_project/ensure_campaign/scope_query/campaign_ids/ensure_task_access`；旧 `users.role` + `is_superuser`；观察方只读中间件；主库 users 5/roles 4/permissions 51/role_permissions 105/user_roles 2/project_memberships 0 | 保留复用，不新建第二套认证/RBAC（ADR-002）；AI 资源权限见权限矩阵；P1 不改 authz/rbac_catalog/种子 |
| 项目/测试活动模型 | 表 `test_campaigns`（9 行）、`test_tasks`（3 行）、`test_environments` 等；`project_memberships.campaign_id → test_campaigns.id` | 旧业务项目/测试任务语义；`project_memberships` 当前 0 行 | 保持旧业务语义；AI 数据不写入 `test_tasks`/`test_campaigns`（ADR-003）；项目标识兼容映射 ADR-015 |
| 工具注册与生命周期 | `backend/services/tool_state.py`、`tool_lifecycle.py`、`tool_run.py`、工具适配器（9 个）；表 `attack_tools`、`tool_state_events`、`tool_execution_runs`、`tool_health_checks`、`tool_imports`、`test_tools` | `attack_tools` 39 行（REGISTERED 34/INSTALLED 4/READY 1）；15 态生命周期审计式迁移；统一 `tool_run`（`tool_execution_runs` 7 行）；健康检查历史；导入审查 | 保留 15 态与统一执行（ADR-004）；P7 扩展通用工具类型/版本/依赖；P1 不改 |
| 执行控制 | `backend/services/execution_control.py` + 0035 迁移；表 `execution_budgets`/`execution_budget_usage`/`execution_processes`/`execution_cancel_requests`/`execution_control_events`（以实际表名为准） | 预算、进程台账、取消请求、超时/取消、执行控制事件（主库 `execution_control_events` 64 行）；`ENABLE_ISOLATED_EXECUTION` 默认 false（隔离未验证） | 保留并作为 AI 执行统一控制层；P10 接入 AI 任务与隔离验证 |
| 任务队列/Worker | `backend/services/task_queue.py`、`worker_runtime.py`、`worker_events`、`workers`、`execution_nodes`、`execution_node_events`；`worker-agent/` | 队列任务、Worker 领取/完成/取消/重试、心跳、节点令牌与轮换；主库队列/Worker/节点 0 行 | 保留；AI 任务复用队列，不写入 `test_tasks`；P10 扩展 AI 执行关联 |
| 工作流引擎 | `backend/services/workflow_engine.py` + `workflow_definitions`/`workflow_versions`/`workflow_runs`/`workflow_node_runs`/`workflow_events`/`workflow_approvals`；API `/api/v1/workflows*` 13 操作 | 4 类节点 `start`/`tool`/`approval`/`end`；拓扑排序/环检测、版本冻结/发布、tool 节点复用 `tool_run`、审批挂起恢复、取消/超时、幂等 `(definition_id, idempotency_key)`、执行预算；主库 `workflow_runs` 5 行 | 保留，不重写（ADR-005）；P6 扩展条件/并行/循环/子工作流/Agent/模型节点，保持旧 4 节点行为；P1 不改 |
| Developer Center / 观测审计 | `backend/developer_center/`；表 `api_endpoints`（185 行旧快照）、`api_calls`（2765 行）、`audit_log`（13 行）等 | API 注册/端点扫描/调用观测/模块目录/项目活动/审计查询；`/api/v1/developer-center/*` 真实 | 保留并作为统一观测基础；P10 建统一 Event Envelope/Observability；旧事件表不删（ADR-007） |
| 项目画像 | `backend/services/project_profile/`；表 `project_profiles`、`project_source_scans` | 静态扫描项目画像/源码；表在主库 0 行；现有 API `/api/v1/projects/{id}/profile`、`/source-scans` | 保留复用（P7 AI 开发工作台 / P8 代码知识库输入） |
| 证据/报告/发现项 | 表 `evidence_records`（4 行）、`reports`、`findings`、`finding_events`；`backend/services/evidence_service.py` 等 | 证据 sha256/下载/校验、报告列表/下载、发现项生命周期与事件；`findings`/`finding_events` 0 行 | 保留；所有新 AI 执行结果可引用/产出证据，不另建第二套证据中心 |
| 凭据管理 | `credentials` 表（0 行）、`/api/v1/credentials*` | 凭据引用/受控管理能力已存在；Provider Secret 必须走 `credential_ref`（ADR-008） | 保留并作为 Provider Secret 引用来源（P4 真实接入） |

### 2.3 当前后端 API 模块分布（现状，P1 不改）

- 既有：认证/管理（`/auth`、`/admin/*`、`/projects`）、任务/执行（`/tasks`、`/task-queue`、`/workers`、`/execution-nodes`、`/executions/*` 控制面）、证据/报告/发现项（`/evidence`、`/reports`、`/findings`）、工具/能力（`/tools*`、`/capabilities*`）、工作流（`/workflows*`）、Developer Center（`/developer-center/*`）、平台/项目画像/凭据/环境等，以及旧专业模块（红方、靶场、目标分析、爬虫、内容匹配、出口、设备测试、信息能力、蓝方只读/窗口目录、观察方等）。
- **当前不存在** `/api/v1/models`、`/api/v1/providers`、`/api/v1/agents`、`/api/v1/knowledge-bases`、`/api/v1/evaluations` 路由；`GET /api/v1/executions` 无统一执行列表（`/api/v1/executions/*` 仅控制面子路径）。规划与现状逐项对照见 `LOCAL_AI_API_CONTRACT.md` §7；P1 不注册任何假接口。

### 2.4 当前数据与存储边界（实测）

- **关系型元数据**：SQLite 69 表（67 ORM 映射）：身份/角色权限、项目/环境/凭据、旧测试任务/工具、证据/报告/发现项、能力目录、旧专业模块（红蓝/靶场/设备/信息/出口等）、工作流、队列/Worker/执行控制、观测审计等；分组归属与 PLANNED 表见 `LOCAL_AI_DATABASE_DESIGN.md` §1–§3。
- **文件/模型/向量（目标）**：模型文件（GGUF）、知识原文/分块/Embedding/向量索引独立受控存储，**不入 Git**（ADR-009）；当前尚无真实模型/知识库存储实现。
- **运行事件/历史**：现有 8 类事件表保留；目标统一事件 `observability_events` 为 PLANNED（P10），通过兼容字段（`legacy_event_table`/`legacy_event_id`/`source_system`）关联旧记录，P1 不做历史事件迁移。
- **兼容策略**：旧表旧字段不删除；新领域独立表统一 `project_ref`；P1 零迁移（ADR-012）；`network_evidence` 方案 A（P2 补 ORM，无新迁移，ADR-013）；13 裸 SQL 原样保留、不执行、候选归档（ADR-014）。

### 2.5 当前旧专业功能边界（保留，归入 08 专业研究能力）

| 能力组 | 当前真实情况（P0 盘点） | 目标状态/阶段 |
|---|---|---|
| 红方测试工作区 | 目标分析、爬虫、内容匹配、出口配置、设备测试中心（同意优先/合成样本）、12 类信息目录、活动台账、软件档案等有真实接口/页面/表或部分真实；跨平台软件档案 3 平台“未构建” | 保留归入专业研究能力（P2 导航归位）；P9 逐项整理为能力包 |
| 远程靶场 | 目标/检查/授权/测试配置/任务/成果/证据/报告/节点页面与接口，部分为窗口层 | 同上；不删除 |
| 蓝方工作区 | 8 区域均为窗口层（`PREVIEW`）：0 张蓝方业务表、0 专用写接口、0 行数据；页面如实显示“未接入/不可判定” | 保持如实；P9 评估补后端或继续 preview |
| 测试载体中心 | 4 个预览页面（向导/HTML 预览/记录/会话），无后端调用，不生成真实文件/链接 | 保持 preview（除非用户另行确认定位）；P9 整理 |
| 漏洞研究/逆向/金融风控与钱包 | 页面仅界面/无独立后端；钱包 13 个裸 SQL 未纳管/未执行，表不存在于当前库 | `INTERFACE_ONLY`/`UNAVAILABLE`；P9 评估为专业能力包（不执行裸 SQL） |
| 观察方 | 跨工作区只读 5 页签，真实接口 + 后端只读中间件 | 保留为只读视角 |

> 旧五工作区导航（控制中心/红方/蓝方/工具/靶场 + 观察方）在 P2 前保持运行；P2 按 `LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` 映射到 11 个一级导航，旧路由保留兼容，不删除页面。

---

## 3. 目标架构（To-Be，P3–P10 分阶段落地）

### 3.1 分层与领域

```text
用户 / 前端 LOCAL AI CONTROL CENTER（11 个一级导航，P2）
        │  HTTPS / JSON（/api/v1；统一响应、分页、错误码、权限、审计、trace_id）
API Gateway / FastAPI 路由层（薄路由：Schema 校验 + AuthzContext + 调用领域服务）
        │
领域服务层（D01–D11，目标目录 backend/domains/<domain>/ + 既有 backend/services/ 适配）
  D01 Identity & Project   D02 Model   D03 Provider   D04 Agent   D05 Tool
  D06 Capability   D07 Knowledge   D08 Workflow   D09 Execution   D10 Observability   D11 Evaluation
        │
集成适配层（模型运行时 llama.cpp、Provider 适配、向量存储、工具适配器、MCP 等）
        │
基础设施（SQLite/关系型元数据 + 受控文件/向量存储 + 任务队列/Worker + 事件/审计 + 证据）
```

- 目标目录结构（规划，不要求 P1 移动）：`backend/api/v1/*.py`、`backend/domains/{identity,projects,models,providers,agents,tools,capabilities,knowledge,workflows,execution,observability,evaluation}/`、`backend/services/`（保留既有）、`backend/integrations/{model_runtimes,providers,vector_stores,tool_adapters}/`、`backend/core/`、`backend/db/`。
- 约束：同一业务逻辑不在 `domains/` 与 `services/` 各写一套；保留旧 API 路由兼容；路由不写复杂业务逻辑；ORM 不放执行流程；Agent 不直接访问数据库绕过业务服务。
- 领域职责/实体/生命周期/依赖见 `LOCAL_AI_PLATFORM_ARCHITECTURE.md`、`LOCAL_AI_DOMAIN_MODEL.md`；数据库设计见 `LOCAL_AI_DATABASE_DESIGN.md`；事件见 `LOCAL_AI_EVENT_CONTRACT.md`；权限见 `LOCAL_AI_PERMISSION_MATRIX.md`；API 见 `LOCAL_AI_API_CONTRACT.md`；前端 IA 见 `LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`。

### 3.2 运行时目标链路

用户请求 → API Gateway → 身份认证与项目权限校验 → AI Orchestrator → 任务理解/计划生成 → Model Router → Agent / Workflow Scheduler → Capability Registry → Tool / Knowledge / Model → Task Queue → Worker → Result Validation → Evidence / Result Storage → Observability → 前端实时展示。

- 同一用户任务从发起至结果/证据使用同一 `trace_id`；各独立步骤有 `span_id` 与 `parent_span_id`；关联 `run_id`/`node_run_id`/`task_id`/`worker_id`。
- 模型不直接拥有宿主机执行权限；Agent 不能绕过工具注册中心/权限/预算；Worker 受执行预算与权限限制；知识库检索遵守项目权限；代码修改必须先生成计划与 Diff，需人工确认的操作经过审批；所有结果可追溯。
- 详细逐环节输入/输出/失败状态/关联 ID 见 `LOCAL_AI_PLATFORM_ARCHITECTURE.md` §4。

### 3.3 目标数据流（典型 AI 任务）

1. 用户在项目上下文提交任务（`project_ref`、`trace_id`、目标/输入）；API 鉴权并写审计/生成执行记录。
2. AI Orchestrator（P5）调用 Model Router → Provider（P4）→ 本地模型实例（P3）或外部 Provider；每次请求记录 `provider_requests`（脱敏摘要）。
3. 计划步骤中如果需要工具：通过 Capability Registry（P7）/Tool Registry（D05）选择 READY 且被授权的工具，重新校验发起者/Agent 权限后交给 `tool_run`（复用 15 态/适配器/执行控制/证据）。
4. 如果需要知识：Knowledge Engine（P8）在项目权限范围内检索并返回引用/分数（`knowledge_retrievals`）。
5. 如果需要编排：DAG 工作流（P6 扩展 D08）调度节点（条件/并行/审批等），或 Agent 调度器生成动态步骤；执行经统一队列/Worker/执行控制（D09）。
6. 结果写入对应领域执行表/证据/报告；Event Envelope（P10）记录事件；前端通过真实 API 展示并按 `run_id`/`trace_id` 追溯；评估中心（P10/P11）按能力档案运行评估并保留失败案例。

---

## 4. 新旧映射摘要（不改变 P0 36 项映射统计）

P0 迁移矩阵 36 项：`KEEP` 4、`EXTEND` 16、`MIGRATE` 3、`ISOLATE` 12、`RETIRE` 1、`MERGE` 0（+ 5 项 NEW 新建能力）；完整列表与依据见 `docs/status/LOCAL_AI_P0_MIGRATION_MATRIX.md` 与 `docs/status/evidence/local_ai_p0_migration_matrix.json`（P1 未改 P0 证据 JSON）。

| 分类 | 处理 | 代表项 | P1/后续动作 |
|---|---|---|---|
| KEEP（4） | 原样保留复用 | 审批与策略、凭据管理、证据中心、前端基础外壳 | P1 不改；新领域通过合同复用 |
| EXTEND（16） | 基于原实现扩展 | AI 开发工作台基础件、用户认证和权限、Developer Center、Findings、执行环境、项目管理、项目画像、报告中心、Worker、工具适配器、统一工具执行、工具生命周期、DAG、API 观测、项目数据隔离、现有能力目录 | 按 P3–P10 阶段在既有模块/表上扩展，不重建 |
| MIGRATE（3） | 迁移映射为统一能力来源 | 原 `capability_catalog`、旧红蓝业务中的通用能力定义、需转成新领域对象的历史业务配置 | P7 以 `CapabilityProfile` 为唯一事实来源，`capability_catalog` 保留为 legacy 来源；P1 只定义映射 |
| ISOLATE（12） | 归入专业研究能力包 | 红蓝对抗、靶场、目标分析、设备测试、内容匹配、出口配置等及相关历史业务 | P2 导航归位（不删）；P9 能力包化 |
| RETIRE（1；13 项候选） | 候选退役、不擅自删除 | 根目录 13 个钱包裸 SQL 相关 | P1 原位保留、不执行、清单+归档建议（ADR-014）；待用户确认 |
| NEW（5） | 从零设计 | 本地模型中心、Provider 调用层、Agent 引擎、知识库和向量索引、能力评估中心 | P1 仅架构/实体/合同；P3/P4/P5/P8/P10 实现 |

---

## 5. 架构约束与红线

1. 不删除任何旧业务模块/旧表/旧文件（除非用户明确确认）；不重建认证/RBAC；不重建第二套工具生命周期；不重写工作流引擎；不把 AI 数据写进 `test_tasks`/`test_campaigns`（工具定义按 ADR-004 复用 `attack_tools` 扩展）。
2. P1 零新增迁移、不改 `backend/db/models.py`；P3 起每阶段迁移必须有需求依据、只增不破、副本 upgrade/downgrade 往返、ORM 同步、备份回滚、测试、不预置假数据。
3. 不提前实现 P3–P12：无假接口/假页面/空表/假模型/假 Agent/假知识库/假评估；不以 mock 数据证明架构完成。
4. Provider Secret 仅 `credential_ref`；API/日志/审计/事件/错误不回显；`SECRET_KEY` 开发/生产隔离（正式运行禁止默认占位值，轮换待用户确认）；模型文件/知识索引不入 Git。
5. 统一事件合同与权限矩阵是 P2–P12 的强制约束；新接口必须经 `AuthzContext`、带 `trace_id`、遵守项目隔离、写审计。
6. 不可逆操作（Git 历史清理、索引批量清理、删 token/session、密钥/账号轮换、数据库破坏性操作）必须单独用户确认；方案见 `docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`。

---

## 6. 现有架构专题文档（保留，P1 未改内容）

| 文档 | 主题 | 与当前基线关系 |
|---|---|---|
| `DATABASE_SCHEMA.md` | 旧版逐表/列说明与迁移手册 | 顶部已加基线提示；当前表数/ORM 以 `LOCAL_AI_DATABASE_DESIGN.md` 与 `CURRENT_PROJECT_STATE.md` 为准，旧 64 表数字已过期 |
| `WORKFLOW_ENGINE_ARCHITECTURE.md` | 现有工作流引擎 4 节点设计/接口/存储 | 仍为现状权威；P6 扩展前需增补新节点设计 |
| `EXECUTION_CONTROL_ARCHITECTURE.md` | 0035 执行控制（预算/进程/取消/事件） | 仍为现状权威；P10 接入 AI 执行与观测 |
| `TOOL_ADAPTER_ARCHITECTURE.md` | 工具适配器/统一执行/15 态生命周期 | 仍为现状权威；P7 扩展通用工具类型 |
| `WORKER_DISTRIBUTED_ARCHITECTURE.md` | Worker/执行节点分布式协议 | 仍为现状权威；P10 扩展隔离与观测 |
| `docs/status/LOCAL_AI_P0_*.md` | P0 只读审计/能力盘点/映射/缺口/验收 | 保留原始证据与结论，数字以 P0 证据 JSON 为准 |
| `docs/status/LOCAL_AI_P1_DECISION_LOG.md` | P1 ADR-001～ADR-016 | 目标架构决策依据 |
| `docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md` | G-14/G-15/G-18 风险与操作手册 | P1 只读方案；待用户确认执行 |

（完）