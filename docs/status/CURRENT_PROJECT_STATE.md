# 当前项目状态（CURRENT_PROJECT_STATE）

> **产品**：**Local AI Development & Research Platform**（本地 AI 开发与专业研究平台，控制台 `LOCAL AI CONTROL CENTER`）
> **本文件是项目“当前状态”的唯一事实来源。** 快照日期：**2026-12-26**（UTC+8） · 仓库：`D:\D\MyRemote-Admin-1.0-main`
> 本文件只记录有证据、可复核的事实；每个关键数字给出日期、证据文件与验证方法。历史阶段报告、旧版本文件快照与 `docs/reports/phases/` 中的数字不再作为当前事实（原文保留在 Git 历史），若与本文件冲突以本文件及对应 P0/P1 证据 JSON 为准。
> 文档索引：`docs/README.md`；路线/计划：`docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`、`docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`；执行台账：`docs/status/LOCAL_AI_EXECUTION_TRACKER.md`；P1 决策：`docs/status/LOCAL_AI_P1_DECISION_LOG.md`；P1 验收：`docs/status/LOCAL_AI_P1_ACCEPTANCE.md`；**P2 验收：`docs/status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md`**；**P3-A 验收：`docs/status/LOCAL_AI_P3_ACCEPTANCE.md`**。

---

## 1. 阶段状态（唯一口径）

| 阶段 | 状态 | 日期 | 说明 |
|---|---|---|---|
| P0 全仓只读审计与基线（`TASK-LOCAL-AI-P0-001`） | `VERIFIED` | 2026-12-26 | 8/8 验收通过；5 份 P0 文档 + 10 个证据 JSON + 3 个审计脚本；交付提交 `8831e4e`；见 `LOCAL_AI_P0_ACCEPTANCE.md` |
| P1 产品定位与整体架构重构（`TASK-LOCAL-AI-P1-001`） | `VERIFIED` | 2026-12-26 | A–H 验收通过；基线/7 份架构合同/决策/总计划/路线/状态/安全手册/P1 检查脚本与 JSON/验收报告已落盘；P1 自动化架构检查 **24/24 PASS**（连续两次运行结构一致）；后端全量 pytest **556 passed**；前端 `npx tsc --noEmit` + `npm run build` 通过；主库 SHA-256 `6F9F1612…E1B3`、69 表、`0035_execution_control` 不变；业务代码 diff 为空；未删除文件/未新增迁移/未做不可逆清理；见 `LOCAL_AI_P1_ACCEPTANCE.md` |
| P2 产品入口与前端 IA 重构（`TASK-LOCAL-AI-P2-001`） | `VERIFIED` | 2026-12-26 | 12 一级导航 / 121 二级导航 / 170 页面能力（REAL 51 / PARTIAL 37 / INTERFACE_ONLY 25 / PLANNED 57）/ 64 旧路由重定向 + 1 原位保留（覆盖 P0 65 旧受保护路由）/ 9 专业研究分类 / 74 页面文件；审计 18/18 PASS；`tsc --noEmit` 与 `npm run build` 通过；前端全量测试通过（结果见 `LOCAL_AI_P2_TEST_REPORT.md`）；主库 SHA-256 与后端 diff 不变；P2 文档/JSON 证据已落盘；见 `LOCAL_AI_P2_ACCEPTANCE_REPORT.md` |
| P3 本地模型中心与模型运行时（`TASK-LOCAL-AI-P3-001`，**P3-A 阶段**） | `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（**非 `VERIFIED`**） | 2026-12-26 | P3A-01～P3A-11 完成：5 张模型表 ORM + 0036 迁移（隔离临时库往返回归通过，**主库仍 0035 未迁移**）、受控存储、正式 `LlamaCppRuntimeAdapter`（非占位）、生命周期服务、`/api/v1/models*` 23 端点、`/models` 9 页真实 API 接入、专项+全量回归测试；真实 GGUF/llama-server 运行 POC **`NOT_RUN`**（Windows 无 llama.cpp/GGUF/GPU 且边界禁止 Windows 真实推理），真实推理 `RUNTIME_NOT_TESTED`；见 `LOCAL_AI_P3_ACCEPTANCE.md`、`LOCAL_AI_P3_TEST_REPORT.md`、`LOCAL_AI_P3_RUNTIME_POC.md`、`local_ai_p3_verification.json` |
| P4 统一模型 Provider 与模型路由 | `NOT_STARTED` | — | — |
| P5 Agent 引擎与 Orchestrator | `NOT_STARTED` | — | — |
| P6 DAG 工作流中心升级 | `NOT_STARTED` | — | — |
| P7 工具与能力中心统一 + AI 开发工作台闭环 | `NOT_STARTED` | — | — |
| P8 知识库与向量索引 | `NOT_STARTED` | — | — |
| P9 专业研究能力包整理 | `NOT_STARTED` | — | — |
| P10 执行环境、可观测性与能力评估 | `NOT_STARTED` | — | — |
| P11 全平台集成验收 | `NOT_STARTED` | — | — |
| P12 Windows 本地部署、升级与恢复 | `NOT_STARTED` | — | — |

**状态枚举**：阶段用 `NOT_STARTED`/`IN_PROGRESS`/`BLOCKED`/`IMPLEMENTED`/`VERIFIED`（仅 P11 可用 `INTEGRATED`）；能力/页面用 `REAL_IMPLEMENTED`/`PARTIAL`/`INTERFACE_ONLY`/`DISABLED`/`BLOCKED`/`PLANNED`（旧 P1 文档保留 `PREVIEW`/`UNAVAILABLE` 历史口径）；P2 统一运行态 9 态 `READY`/`RUNNING`/`STOPPED`/`FAILED`/`DEGRADED`/`NOT_CONFIGURED`/`NOT_IMPLEMENTED`/`PLANNED`/`PERMISSION_DENIED`。禁止把未实现能力写成 READY/VERIFIED。

---

## 2. Git / 分支 / 基线标识（2026-12-26 实测）

| 项 | 真实值 | 证据/验证方法 |
|---|---|---|
| 当前分支 | `main` | `git rev-parse --abbrev-ref HEAD`（P1 基线读取） |
| 当前 HEAD（P2 开始前） | `1f9e575f9fc5af31df18b476c6d9d5e59959d857`（`main`，提交信息“P1更新”；工作区含 P2 未提交改动，尚未提交） | `git rev-parse HEAD`；审计 JSON `baseline.git_head` |
| 当前 HEAD（P1 开始前） | `8831e4e773438fb69c04cc88c779551ddb940e2a`（P0 交付提交） | `git log -1` |
| P0 审计时代码基线 | `73bda8651ad3da50e602a73d055f756247bf8465` | `LOCAL_AI_P0_ACCEPTANCE.md` / `LOCAL_AI_P0_REPOSITORY_AUDIT.md`；P0 交付提交 `8831e4e` 仅改 20 个文档/证据/脚本文件，未改业务代码，P0 数字对代码仍有效 |
| P1 开始前工作区 | clean（无未提交变更） | P1-01 读取 `git status --short` 为空；证据 `LOCAL_AI_P1_BASELINE.md` |
| P1 本轮改动范围（已复核） | 仅 `README.md`、`docs/**`、`scripts/audit/local_ai_p1_architecture_check.py`、`docs/status/evidence/local_ai_p1_architecture_check.json`（实际 `git status --short` 共 24 项，全部位于此范围）；**未改** `backend/`、`frontend/`、`worker-agent/`、`clients/`、`migrations/`、Alembic revisions、P0 证据 JSON、P0 脚本、其他 P0 文档（仅按要求追加 `LOCAL_AI_P0_GAP_LIST.md` §5） | `git status --short` + `git diff --name-only 8831e4e -- backend frontend worker-agent clients migrations development-monitor UDA-Manager` 实测为空（2026-12-26 P1 验收复核） |
| P2 改动范围（2026-12-26 实测，未提交） | 仅 `frontend/**`（P2 前端代码/测试/`package.json` 的 `test:ci` 并发参数）与 `docs/**`、`scripts/audit/local_ai_p2_frontend_audit.py`；**未改** `backend/`、`worker-agent/`、`clients/`、`migrations/`、`development-monitor/`、`UDA-Manager/`、Alembic revisions、P0/P1 证据 JSON；最终文件计数与清单见 `LOCAL_AI_P2_ACCEPTANCE_REPORT.md` §2 | `git status --short`；`git diff --name-only HEAD -- backend worker-agent clients migrations` 为空；审计 JSON `boundaries.protected_dirs_diff_vs_head=[]` |
| 主库 SHA-256 | `6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3` | P1 基线只读查询 + P2 结束复核一致未变（`local_ai_p2_frontend_audit.json` `baseline.db_unchanged_vs_p1=true`）；只读 SQLite 查询：69 表、`alembic_version=0035_execution_control`、`test_tasks=3`、`network_evidence=0` |
| 数据库迁移入口 | `backend/db/migrate.py`（upgrade/verify/downgrade 包装 Alembic；自动备份） | `.\backend\venv\Scripts\python.exe -m backend.db.migrate verify`（只读校验） |

---

## 3. 当前基线数字（全部实测；日期 2026-12-26）

| 项目 | 当前真实值 | 证据文件 | 验证方法 |
|---|---:|---|---|
| 后端 API 操作 / 唯一路径 / 路由文件 | P0 基线 **244 / 206 / 30**；**P3-A 当前 267 / 224 / 31** | `local_ai_p3_verification.json`（P3-A 脚本实测 `app.openapi()`）；P0 历史 `local_ai_p0_backend_inventory.json` | P3-A 新增 `backend/api/v1/models.py`（23 个 `/api/v1/models*` 端点）；OpenAPI 224 paths / 267 operations |
| 数据库实际表数 / ORM 模型数 | **69 / 67** | `docs/status/evidence/local_ai_p0_database_inventory.json` | 只读 `sqlite3 test_database.db` 查 `sqlite_master` 过滤表 + 导入 `backend.db.models.Base.metadata.tables` 计数；差额来源：`network_evidence`（17 列 0 行无 ORM，ADR-013）与另一差额表（P2 复核，见数据库设计 §1） |
| Alembic head | `0035_execution_control` | `local_ai_p0_database_inventory.json`；`backend/alembic/versions/0035_execution_control.py` | 只读查 `alembic_version` 表 / `alembic heads`；`migrate verify` 校验 |
| 迁移链 | 0001 → 0035（35 个 revision；`0035_execution_control` 最新） | `backend/alembic/versions/` | 列目录 + 读取 `down_revision` 链（P0 证据） |
| 前端路由 / 页面 / 导航项 / preview 导航 | **68 / 61 / 62 / 12** | `docs/status/evidence/local_ai_p0_frontend_inventory.json` | 解析 `frontend/src/router/index.tsx` 路由、`frontend/src/pages/*.tsx` 文件、`frontend/src/config/navigation.tsx` 导航项/preview 标记（P0 脚本） |
| 前端 `apiRequest` 调用 / 全部匹配后端（P0 基线，只读保留） | **200 / 200** | `local_ai_p0_frontend_inventory.json`、`local_ai_p0_backend_inventory.json` | 提取前端调用路径与后端 206 路径模板匹配核对（P0 脚本） |
| **P2 当前前端信息架构（2026-12-26 实测）** | **12 一级导航 / 121 二级导航 / 170 页面能力 / 74 页面文件 / 64 重定向 + 1 原位保留** | `docs/status/evidence/local_ai_p2_frontend_audit.json`；`LOCAL_AI_P2_ROUTE_INVENTORY.md`、`LOCAL_AI_P2_PAGE_INVENTORY.md` | `scripts/audit/local_ai_p2_frontend_audit.py`（纯 TS 配置导入 + 只读文件/Git/DB 检查）18/18 PASS；页面状态 REAL 51 / PARTIAL 37 / INTERFACE_ONLY 25 / PLANNED 57 |
| **P2 当前前端 API 映射** | **88 页声明真实 API / 140 唯一真实 API；63 页声明规划 API / 50 唯一规划 API** | 同上 `api_mapping`；`LOCAL_AI_P2_API_MAPPING.md` | 对 `pageCapabilities.ts` 页面 `backendApis`/`plannedApis` 去重计数；缺 API 领域 `/models`、`/providers`、`/agents`、`/knowledge-bases`、`/evaluations` 均未伪造 |
| 后端测试（静态） | **48 个测试文件 / 508 个 `test` 函数** | `local_ai_p0_codebase_metrics.json` | 扫描 `backend/tests/` 统计（静态计数；P1 实际回归结果见 `LOCAL_AI_P1_ACCEPTANCE.md`） |
| 前端测试（静态） | **20 个测试文件 / 121 个用例** | `local_ai_p0_codebase_metrics.json` | 扫描 `frontend/src/**/*.test.*` / `frontend/src/test/` 统计（静态） |
| P0 能力盘点 / 映射 / 缺口 | **41 / 36 / 20** | `local_ai_p0_module_inventory.json`、`local_ai_p0_migration_matrix.json`、`local_ai_p0_gap_list.json` | P0 只读盘点 JSON；36 映射分类 KEEP 4 / EXTEND 16 / MIGRATE 3 / ISOLATE 12 / RETIRE 1 / MERGE 0（+NEW 5）；20 缺口严重度 P0 6 / P1 10 / P2 4 |
| P0 仓库卫生跟踪总数 | 总跟踪 20,523 文件；`development-monitor/frontend/node_modules` 19,759；P0 `build_dist` 类别 149（含根 dist 3 + `node_modules/*/dist/` 路径，统计与 node_modules 重叠）；`tsconfig.tsbuildinfo` 1；根遗留 9（含 4 个 token/session）；根目录 27 个 DB 备份、36 个日志 | `local_ai_p0_repo_hygiene.json` | `git ls-files` 统计 + 磁盘 `Get-ChildItem` 计数（P0 脚本）；详见 `LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md` §1 |

**已过期/不再使用的数字（统一标记）**：旧 `CURRENT_PROJECT_STATE.md` 快照中的 64 表、124/143/150/168/236 等 API 数字、50 页面、旧文档中的 0024/0026/0034 迁移 head 等，均为历史阶段数字，**不是当前事实**；`docs/api/02_API_INTERFACE_CATALOG.md` 等脚本生成的旧快照（168 操作等）**P2 阶段未重生成**（P2 零后端修改且未执行旧生成脚本），仍为历史快照；如需刷新应按对应脚本只读重生成并单独复核；旧版 `DATABASE_SCHEMA.md` 的 64 表说明已加顶部基线提示，表清单/列细节以实际库与迁移文件为准。

---

## 4. 当前数据库关键数据（只读查询快照，2026-12-26 P1-01）

| 表/指标 | 行数/值 | 说明 |
|---|---|---|
| `users` / `roles` / `permissions` / `role_permissions` / `user_roles` | 主库 5 / 4 / 51 / 105 / 2；**代码 head（0036）54 / 112** | 现有身份/权限数据真实存在；**主库未迁移 0036 仍 51/105**；`rbac_catalog.py` 与 0036 种子新增 `model.read/manage/execute`（+7 角色权限）→ 54/112；主库不展示密码 |
| `project_memberships` | 0 | 项目成员关系当前无人被显式授权；项目隔离测试仍有效（P0/P1 回归），非项目成员不可见属预期；P2 起通过管理界面真实配置 |
| `test_campaigns` / `test_tasks` | 9 / 3 | 旧业务项目/测试任务数据，AI 数据不得写入这两表（ADR-003） |
| `attack_tools` | 39（REGISTERED 34 / INSTALLED 4 / READY 1） | 既有工具台账；P7 在其上扩展通用工具类型（ADR-004） |
| `tool_execution_runs` / `tool_health_checks` / `tool_state_events` | 7 / 0 / 0 | 既有统一工具执行有真实数据；健康检查/状态事件表已在（0 行） |
| `capability_catalog` | 17（available 10 / planned 7） | 旧攻方能力目录；P7 迁移为统一能力档案 legacy 来源 |
| `workflow_runs` / `workflow_approvals` | 5 / 0 | 现有工作流引擎有 5 条真实运行；审批表空；扩展在 P6 |
| `task_queue` / `workers` / `execution_nodes` / `worker_events` / `execution_node_events` | 0 / 0 / 0 / 0 / 0 | 队列/Worker/节点接口与表存在，尚无真实任务数据（G-20，不预置假数据） |
| `execution_budgets` / `execution_processes` / `execution_cancel_requests` / `execution_control_events` | 以 P0 证据为准（`execution_control_events` 64 行） | 0035 执行控制已真实落表 |
| `evidence_records` / `findings` / `finding_events` / `credentials` | 4 / 0 / 0 / 0 | 证据/发现项/凭据表存在；凭据表当前 0 行（Provider Secret 仅引用） |
| `api_calls` / `audit_log` / `api_endpoints` | 2765 / 13 / 185（旧启动快照） | 观测与审计真实存在；**P3-A 未启动真实后端/未改主库，`api_endpoints` 仍为旧快照 185**（当前代码 OpenAPI 267 操作）；下次真实启动重扫后核对（G-02 建议） |
| `project_profiles` / `project_source_scans` | 0 / 0 | 项目画像/静态扫描表存在，无真实扫描数据 |
| `network_evidence` | 0 行，17 列，无 ORM | ADR-013 方案 A 原计划 P2 补 `NetworkEvidence` ORM 映射（无新迁移）；**P2 按任务书零后端修改约束未实施**，主库/后端未变，保持待管理员确认（G-16） |
| 蓝方业务表 / 测试载体后端表 | 0 / 0 | 蓝方 8 区域当前 `PREVIEW`（窗口层）；测试载体中心 4 页 `PREVIEW`（不生成文件/链接） |

> 以上行数来自 `local_ai_p0_database_inventory.json` 与 P1-01 基线只读查询；P1 未执行任何数据库写入/迁移；主库 SHA-256 在 P1 全部验证结束后复核一致（见 §2）。

---

## 5. 能力/模块状态（当前真实，按 6 态口径）

| 领域/模块 | 当前状态 | 真实依据/缺口 | 目标阶段 |
|---|---|---|---|
| 身份/认证/RBAC/项目隔离（D01） | `REAL_IMPLEMENTED`（边界见备注） | Users/Roles/Permissions/AuthzContext 真实；`project_memberships` 0 行；`project_memberships.campaign_id → test_campaigns.id`；`refresh token` 历史问题不在 P1 范围 | 保留复用（P1 合同，P2 UI 归位） |
| 现有工具注册/15 态生命周期/统一执行（D05 基础） | `REAL_IMPLEMENTED` | `tool_state.py` 15 态、`tool_lifecycle.py`、`tool_run.py`、9 适配器、`attack_tools` 39 行、`tool_execution_runs` 7 行；P7 扩展通用工具类型/版本/依赖为 `PLANNED` | 既有 / P7 扩展 |
| 执行控制 0035（D09 基础） | `REAL_IMPLEMENTED` | 预算/进程/取消/控制事件真实（`execution_control_events` 64 行）；隔离执行 `ENABLE_ISOLATED_EXECUTION=false` 未验证（`UNAVAILABLE`） | 既有 / P10 接入 AI |
| 任务队列/Worker/执行节点（D09 基础） | `PARTIAL` | 代码/API/表存在，主库 0 行；Worker 协议真实；尚无真实 AI/队列任务数据 | 既有 / P10 |
| 工作流引擎（D08 基础） | `PARTIAL`（基础真实，能力有限） | 4 节点 `start`/`tool`/`approval`/`end` 真实（12/13 操作、5 条运行）；条件/并行/循环/子工作流/Agent/模型节点 `PLANNED`（P6）；旧 4 节点行为不得改变 | 既有 / P6 |
| Developer Center / API 观测 / 审计（D10 基础） | `REAL_IMPLEMENTED` | `/api/v1/developer-center/*` 与 `api_calls` 2765 行、`audit_log` 13 行、`api_endpoints` 185 旧快照；统一事件/trace `PLANNED`（P10） | 既有 / P10 |
| 项目画像静态扫描 | `REAL_IMPLEMENTED`（代码/API 真实） | `project_profile/scanner.py`、`/projects/{id}/profile`、`/source-scans`；主库表 0 行 | 既有 / P7/P8 复用 |
| 证据/报告/发现项 | `REAL_IMPLEMENTED` | `evidence_records` 4 行；报告模板/下载；`findings`/`finding_events` 表存在（0 行） | 既有 |
| 凭据管理 | `REAL_IMPLEMENTED`（表空） | `credentials` 0 行、`/api/v1/credentials*` 存在；Provider Secret 将走 `credential_ref` | 既有 / P4 |
| **本地模型中心（D02）** | **P3-A `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（非 `VERIFIED`）** | 真实落地：5 表 ORM/0036（主库未迁移）、受控存储（默认 `~/.local-ai/models`，拒绝仓库内/穿越/符号链接逃逸）、正式 llama.cpp 适配器（未配置/缺失依赖如实 `NOT_CONFIGURED`/`UNAVAILABLE`）、23 个 `/api/v1/models*` 端点、`/models` 9 页 `PARTIAL` 真实 API 页面；真实 GGUF 加载/推理 `RUNTIME_NOT_TESTED`/POC `NOT_RUN`（无 llama-server/GGUF/GPU + Windows 阶段禁止真实推理）；见 `LOCAL_AI_P3_ACCEPTANCE.md` | P3（后续在具备 llama.cpp 的环境执行真实 POC 后再评估 `VERIFIED`） |
| **Provider 与模型路由（D03）** | `PLANNED` / `NOT_EXIST` | 无 `/api/v1/providers`、无 provider 表/服务；统一模型调用层未实现 | P4 |
| **Agent 引擎/Orchestrator（D04）** | `PLANNED` / `NOT_EXIST` | 无 Agent 表/服务/API/页面/规划代码 | P5 |
| **DAG 扩展（D08 新能力）** | `PLANNED` | 条件/并行/循环/子工作流/Agent/模型节点、可视化编辑、局部重跑/对比未实现 | P6 |
| **统一能力档案（D06）** | `PARTIAL`（仅旧目录） / 统一档案 `PLANNED` | `capability_catalog` 17 条旧攻方能力；`POST /api/v1/capabilities/{key}/invoke` 仅 `web_security_runner` 可直连，其余 blocked/not_implemented；无版本/依赖/验证/调用/指标统一模型 | P7 |
| **AI 开发工作台闭环（07）** | `PLANNED`（仅基础件） | 基础件：project_profile 扫描、执行控制、工作流、证据；缺 LLM 代码分析/生成、计划→Diff→确认→备份→应用→测试→回滚闭环 | P7 |
| **知识库/Embedding/向量索引（D07）** | `PLANNED` / `NOT_EXIST` | 无知识库表/API/页面/向量存储/检索；仅项目静态扫描 | P8 |
| **统一事件/跨模块 trace（D10 目标）** | `PLANNED`（旧事件表分散） | 8 类旧事件表保留（api_calls/audit_log/task_events/workflow_events/worker_events/execution_control_events/tool_state_events/finding_events）；无统一 Envelope/`trace_id` 全链路 | P10（合同 P1） |
| **隔离执行/浏览器自动化（D09 目标）** | `UNAVAILABLE`（未验证） | `ENABLE_ISOLATED_EXECUTION=false`；无 Docker/VM 隔离实测；无浏览器自动化环境 | P10 |
| **能力评估中心（D11）** | `PLANNED` / `NOT_EXIST` | 无评估套件/用例/运行/结果/退化分析/API/页面 | P10/P11 |
| **专业研究能力（旧业务）** | 混合：见下 | 红方多项 `REAL_IMPLEMENTED`/`PARTIAL`；远程靶场 `PARTIAL`；蓝方 8 区域 `PREVIEW`；测试载体 4 页 `PREVIEW`；漏洞/逆向/钱包 `INTERFACE_ONLY`/`UNAVAILABLE`；观察方只读 `REAL_IMPLEMENTED`；不删除 | P2 归位 / P9 整理 |
| **前端新 IA（P2：12 一级导航）** | **已实施（`VERIFIED`）；P3-A 更新 `/models` 9 页** | P2 已落地 12 个一级导航 / 121 个二级导航 / 170 页面能力 / 74 页面文件；旧 65 受保护路由 64 重定向 + 1 原位保留；旧 61 页面文件全部保留。**P3-A（2026-12-26）**：`/models` 9 页由原 `INTERFACE_ONLY/PLANNED` 改为真实组件 `PARTIAL` 并接入 `/api/v1/models*`（`ModelsOverview/Library/Files/Versions/Instances/Runtime/Capabilities/TestRuns/Resources`，`backendApis` 全部 `/api/v1/models*`、`plannedApis=[]`）；providers/agents/knowledge/evaluations 仍 `PLANNED/INTERFACE_ONLY`；页面能力总数仍 170（`/models` 9 页状态由原 `INTERFACE_ONLY/PLANNED` 变更为 `PARTIAL`；未重跑 P2 审计脚本，P2 审计 JSON 保留 P2 时点快照不手改） | P2 完成；P3-A 本地模型中心完成（非 VERIFIED），P4+ 后续功能按阶段授权 |
| **Windows 部署/升级/恢复** | `PLANNED` / `NOT_EXIST` | `scripts/` 只有 `start_cloud.sh` 与审计/探针/测试辅助脚本；`migrate.py` 有自动备份/verify；无一键安装/诊断/升级/恢复脚本 | P12 |

**旧专业能力逐项现状（P0 模块盘点摘要，不包装为 READY）**：
- 红方：目标分析、爬虫采集、内容匹配、出口与证书、设备测试中心（同意优先、合成样本）、12 类信息能力目录、活动台账、总览等真实/部分真实；跨平台软件档案 3 平台“未构建”；部分旧页面仅界面。
- 靶场：目标/检查/授权/配置/任务/证据/报告/节点接口与页面为 `PARTIAL`（部分窗口/执行节点未实现）。
- 蓝方 8 区域：`PREVIEW`（0 表/0 写接口/统计位 `—`/结论不可判定）。
- 测试载体中心 4 页：`PREVIEW`（无后端调用，不生成真实文件/链接）。
- 漏洞研究/逆向工程/金融风控与钱包分析：`INTERFACE_ONLY`/`UNAVAILABLE`（无独立后端；钱包 13 个裸 SQL 未纳管未执行）。
- 观察方：`REAL_IMPLEMENTED`（跨工作区只读，后端只读中间件强制）。

**P0 缺口状态**：20 项缺口在 P1 的处理结果（文档闭合/方案决策/待用户确认/留待后续阶段）见 `docs/status/LOCAL_AI_P0_GAP_LIST.md` §P1 状态表；P0 JSON 证据不改；P1 未新增数据库迁移、未改业务代码、未执行不可逆清理。

---

## 6. 当前运行/验证事实与限制

- 主库 `test_database.db` 存在且被 Git 忽略（`*.db`）；根目录存在 27 个 DB 备份（P0 卫生数据，P1 未清理）。
- `backend/venv`（85.38 MB）、`frontend/node_modules`（191.48 MB）、`development-monitor/frontend/node_modules`（126.37 MB，部分被 Git 跟踪）为本地依赖（P0 卫生数据，P1 未删）；`backend/.env` 当前不存在（配置迁移见 runbook）。
- 旧启动日志（`p1_*.log` 等 36 个根日志）存在但为历史产物，P1 未读取/未清理；其中可能含旧令牌/敏感输出，**不得作为证据打印或提交**；P1 只读验证以当前实测与 P0/P1 脱敏证据 JSON 为准。
- **P1 检查与回归结果**：见 `docs/status/LOCAL_AI_P1_ACCEPTANCE.md`（P1 架构检查 24/24 PASS、后端 pytest 556 passed、前端 tsc/build 通过、主库 SHA-256 不变）。
- **P2 检查与回归结果**：见 `docs/status/LOCAL_AI_P2_TEST_REPORT.md` 与 `docs/status/evidence/local_ai_p2_verification.json`（只读审计 18/18 PASS、TypeScript、Build、前端全量测试、旧功能回归；主库 SHA-256 不变、后端目录 diff 为空）。**浏览器真实登录/菜单/权限实测未执行**：原因与可复现命令见 `LOCAL_AI_P2_TEST_REPORT.md` §5；替代证据为 3 个新增 P2 测试文件（架构/路由/DOM，共用 `p2TestUtils.tsx`）+ `http.test.ts` 扩展 + 既有旧测试全量回归。
- **当前限制**：模型/Provider/Agent/知识库/评估/资源监测/Git 历史卫生等仍为后续阶段或待管理员确认；未因 P2 改变。

---

## 7. 待确认事项 / 风险（P1/P2 均未执行）

1. 凭据与仓库卫生（G-14/G-15）：`SECRET_KEY` 允许在什么窗口轮换、是否重置相关账号/令牌、是否清理 Git 索引/历史、是否改写 `smoke_live_api.py` 凭据读取方式 — 详见 `docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md` §7（H-01～H-05）；P1 未读明文、未删除、未轮换、未执行 `git rm --cached`/`git filter-repo`。
2. `network_evidence`（G-16）：P1 采用方案 A（P2 补 ORM 映射，无新迁移）；如用户要求删除表，需另立迁移/备份/回滚确认 — ADR-013。
3. 13 个钱包裸 SQL（G-17）：原位保留、不执行；候选归档到 `docs/_archive/legacy-wallet-sql/` 需用户确认 — ADR-014。
4. 根目录遗留文件/运行产物（G-18）：有价值历史文档候选归档到 `docs/_archive/`；不擅自删除/移动；运行产物清理需用户确认 — runbook。
5. P1 H-01～H-07（凭据轮换、Git 索引/历史清理、`smoke_live_api.py` 凭据改写、`network_evidence` 方案 A、13 个裸 SQL 归档、根目录遗留清理）仍待管理员确认；P2 与 P3-A 均未执行其中任何一项。P2 与 P3-A 未获授权启动真实后端 + 临时数据库副本做浏览器登录实测；P3-A 未执行真实 GGUF/llama-server 推理（`NOT_RUN`）。**P3-A 已完成（`IMPLEMENTED`+`LOGIC_VERIFIED`+`RUNTIME_NOT_TESTED`，非 `VERIFIED`）；P3-A 完成后停止，P4 进入需管理员在真实环境完成 POC 并明确授权；P4–P12 保持 `NOT_STARTED`。**

---

## 8. 证据与复核命令

**权威证据文件（2026-12-26）**：
- P0（10 个，未改动）：`docs/status/evidence/local_ai_p0_{backend_inventory,frontend_inventory,database_inventory,repo_hygiene,codebase_metrics,http_probe,module_inventory,migration_matrix,gap_list,summary}.json`
- P1：`docs/status/evidence/local_ai_p1_architecture_check.json`（P1-18 脚本生成，24 项检查 24 PASS / 0 FAIL）；`docs/status/LOCAL_AI_P1_BASELINE.md`、`docs/status/LOCAL_AI_P1_ACCEPTANCE.md`
- P1 验收实测（2026-12-26）：后端全量 `pytest backend/tests -q` → `556 passed, 30 warnings in 642.92s`；前端 `npx tsc --noEmit` → exit 0、`npm run build` → exit 0（vite 29.56s，3155 modules；仅既有非致命 chunk 警告）；主库 SHA-256 未变（`6F9F1612…E1B3`）；业务目录相对 `8831e4e` diff 为空
- P2：`docs/status/evidence/local_ai_p2_frontend_audit.json`（P2 审计脚本生成，18/18 PASS，含 170 页面能力/旧路由映射/API/权限/边界）；`docs/status/evidence/local_ai_p2_verification.json`（tsc/build/前端全量测试/审计/DB/后端边界的命令实测记录）；`docs/status/LOCAL_AI_P2_BASELINE.md`、`LOCAL_AI_P2_ROUTE_INVENTORY.md`、`LOCAL_AI_P2_PAGE_INVENTORY.md`、`LOCAL_AI_P2_MIGRATION_REPORT.md`、`LOCAL_AI_P2_PERMISSION_VALIDATION.md`、`LOCAL_AI_P2_API_MAPPING.md`、`LOCAL_AI_P2_TEST_REPORT.md`、`LOCAL_AI_P2_ACCEPTANCE_REPORT.md`
- 文档索引：`docs/README.md`

**只读复核命令（PowerShell，不修改数据库/业务代码）**：

```powershell
Set-Location D:\D\MyRemote-Admin-1.0-main

# Git 基线（P2 当前 HEAD 与工作区）
git rev-parse --abbrev-ref HEAD; git rev-parse HEAD; git status --short
git diff --name-only HEAD -- backend worker-agent clients migrations

# 主库哈希（只读；P2 未变）
Get-FileHash -Algorithm SHA256 test_database.db
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify

# P2 只读审计（生成/核对 docs/status/evidence/local_ai_p2_frontend_audit.json）
.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p2_frontend_audit.py

# 前端类型检查、生产构建与全量测试（产物不提交）
Set-Location frontend; npx tsc --noEmit; npm run build; npm run test:ci
```

> 说明：P1 的 `local_ai_p1_architecture_check.py` 对应 P1 阶段门禁（要求 P2–P12 为 `NOT_STARTED`），P2 完成后该历史检查不再重跑覆盖 P1 JSON 证据；P1 证据文件只读保留。P2 当前门禁以 `local_ai_p2_frontend_audit.py`（18/18 PASS）与 `local_ai_p2_verification.json` 为准（P2 证据 JSON 保留 P2 时点快照）。**P3-A 门禁以 `scripts/audit/local_ai_p3_verification.py` 生成的 `local_ai_p3_verification.json`、`local_ai_p3_runtime_poc.json` 与 `LOCAL_AI_P3_TEST_REPORT.md` 为准：P3-A 状态 `IMPLEMENTED`+`LOGIC_VERIFIED`+`RUNTIME_NOT_TESTED`（非 `VERIFIED`），真实 POC `NOT_RUN`；P4–P12 全部 `NOT_STARTED`；P3-A 完成后停止，不进入 P4。**

> 历史说明：旧版本文件（2026-12-25～12-26 早间快照）的旧数字与旧快照段落已由本文件替代；旧内容仍可在 Git 历史查看。`FEATURE_ACCEPTANCE_MATRIX.md`、`DEVELOPMENT_GAP_ANALYSIS.md`、`FINAL_DECLARATION_COMPLIANCE.md`、`FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md` 等为旧路线阶段文档，其数字不覆盖本文件，保留为历史/专项记录。

（完）
## P4 Status Update (2026-12-26)

- TASK-LOCAL-AI-P4-001: IMPLEMENTED + LOGIC_VERIFIED + REAL_PROVIDER_VERIFIED
- Real Provider call verified: local llama.cpp, health HEALTHY, chat "Hey!", 5 tokens, 316ms
- Migration 0037: upgrade/downgrade/upgrade PASS
- P5-P12: NOT_STARTED
