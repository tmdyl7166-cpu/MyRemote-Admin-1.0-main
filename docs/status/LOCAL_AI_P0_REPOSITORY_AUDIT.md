# LOCAL_AI P0 全仓代码审计报告

- 任务编号：`TASK-LOCAL-AI-P0-001`（总任务书 `TASK-LOCAL-AI-TRANSFORMATION-001`）
- 审计日期：2026-12-26（UTC+8）
- 审计对象：`D:\D\MyRemote-Admin-1.0-main`，分支 `main`，HEAD `73bda865`
- 审计性质：**只读审计**。未修改业务代码、未改数据库结构、未删除任何模块/文件、未启动会写主库的服务
- 状态：`VERIFIED`（本阶段审计产物与只读验证通过；不等于 P1–P12 功能阶段完成）

> 说明：本报告与同目录其余 4 份 P0 文档、`docs/status/evidence/local_ai_p0_*.json` 共同构成 P0 交付。所有数字来自本次实际运行，不沿用旧文档中的过期数字。

---

## 1. 结论摘要

| 维度 | 实测结果 |
|---|---|
| Git | `main` @ `73bda865`；审计开始时工作区干净；P0 仅新增审计脚本/文档/证据（未提交） |
| 后端 | **244 个 API 操作 / 206 条唯一路径**，30 个 `backend/api/v1/*.py` 路由文件（243 条在 `/api/v1` 下，1 条为根 `/health`） |
| 前端 | **68 条前端路由 / 61 个页面文件 / 62 个导航项 / 33 个服务文件**；`apiRequest` 调用 **200 条，200 条全部匹配到后端路由**（0 条方法错配、0 条路径缺失） |
| 数据库 | 迁移 head **`0035_execution_control`**；**35 个迁移文件，线性链、无断链**；**实际 69 张表 / 67 个 ORM 表**；无缺表、无列差异，仅多出 1 张无 ORM 的 `network_evidence`（0 行） |
| AI 相关实现 | 全仓**无** llama.cpp / GGUF / Embedding / 向量库 / Provider / Agent / 知识库 实现；`ai_inference` 明确为 `NOT_IMPLEMENTED` |
| 可复用底座 | Workflow Engine、Tool Lifecycle（15 态）、Tool Adapters（9 个）、任务队列/Worker、执行控制/预算、Developer Center、项目画像扫描、RBAC/项目隔离、审批/策略、Findings/Reports/Evidence 均真实存在 |
| 安全/卫生 | Git 跟踪了 **19,759 个 `node_modules` 文件 + 149 个 `dist` 文件**（几乎全在 `development-monitor/`）；跟踪了 **3 个 JWT 令牌文件 + 1 个 session 文件**（高风险，报告不复制密文）；根目录有 27 个 DB 备份（58 MB）、36 个日志 |
| 真实 HTTP 探测 | 在 **临时 DB 副本** 上用 TestClient 实测 18 步，**18/18 PASS**；主库 `test_database.db` SHA-256 前后完全一致 |

---

## 2. 审计方法与只读保证

### 2.1 新增的可复跑脚本

| 脚本 | 作用 | 产物 |
|---|---|---|
| `scripts/audit/local_ai_p0_audit.py` | 后端路由（运行时路由 + AST + OpenAPI Schema）、前端路由/导航/API 映射、数据库副本迁移链与 ORM 对比、仓库卫生与凭据扫描、代码规模与测试清单 | `local_ai_p0_backend_inventory.json` / `frontend_inventory` / `database_inventory` / `repo_hygiene` / `codebase_metrics` / `summary` |
| `scripts/audit/local_ai_p0_http_probe.py` | 复制主库到临时目录 → 设 `DATABASE_URL` 指向副本 → `TestClient(backend.main:app)` 走真实 ASGI 请求（lifespan、路由、鉴权、权限、序列化） | `local_ai_p0_http_probe.json` |
| `scripts/audit/local_ai_p0_assessment.py` | 基于上述证据做 41 项能力盘点、36 项新旧模块映射、20 项缺口清单；**校验每条引用的文件/接口/表/测试真实存在**，校验失败即退出码 1 | `local_ai_p0_module_inventory.json` / `migration_matrix` / `gap_list` |

### 2.2 对既有审计脚本的复用说明（任务书要求）

| 既有脚本 | 处理方式 | 原因 |
|---|---|---|
| `scripts/audit/phase0_facts.py` | **已直接执行复用** | 只读打印 OpenAPI/前端/DB 基线；本次运行得到 244 操作/206 路径/69 表/`0035_execution_control`，与正式审计一致 |
| `scripts/audit/p0_audit.py` | **复用其路由遍历、AST 权限/DB 读写推断思路**，在 `local_ai_p0_audit.py` 中重写并修正 | 原脚本运行会覆盖旧产物 `docs/status/developer-center-p0-audit.json`；且其路由遍历未拼接 `include_router` 前缀（会把 `/api/v1/...` 截断），本次已修正为完整路径 |
| `scripts/audit/p1_acceptance.py` | **不直接执行**，仅参考其中“从库签发内存令牌”的做法 | 它要求 127.0.0.1:8011 已有真实服务，且会写审计/调用记录（改数据）；断言绑定 `0021` 与 Developer Center，不适合只读 P0 |

### 2.3 只读保证

- `local_ai_p0_audit.py` / `local_ai_p0_http_probe.py` 均在导入 `backend.main` 之前，用 SQLite **只读 URI（`mode=ro`）+ backup** 把 `test_database.db` 复制到临时目录，并把 `DATABASE_URL`、`EVIDENCE_STORAGE_PATH` 指向临时目录；`ENVIRONMENT=test`、关闭 Developer Center 注册/观测与本地 Worker。
- 运行前后对主库计算 SHA-256：`6F9F1612…E1B3` → 同一哈希，**主库未被写入**。
- 审计脚本不发送邮件、不调用外部平台、不读取或输出任何密码/令牌明文。
- P0 仅有的既有文件修改：`docs/README.md`（登记 P0 文档与证据）与 `.gitignore`（增加 `docs/status/evidence/` 例外，避免文档证据被 `evidence/` 规则连带忽略）；未改任何业务代码/数据库。

---

## 3. 仓库基线与代码规模

### 3.1 目录与 Git 跟踪

- 跟踪文件总数：**20,523**。按顶层目录：`development-monitor/` 19,809、`backend/` 234、`frontend/` 156、`docs/` 143、`UDA-Manager/` 90、`scripts/` 30、根目录 14、`migrations/` 13、`worker-agent/` 13、`.clinerules/` 12、`.skills/` 6、`.devcontainer/` 2。
- `development-monitor/` 的 19,809 个跟踪文件中，**19,759 个是 `frontend/node_modules`**、**149 个是 `frontend/dist`**、1 个是 `tsconfig.tsbuildinfo`——源码极少、构建产物占绝大多数（见 §8）。
- 根目录有 9 个遗留跟踪文件：`full_rename.py`、`rename_project.py`、`image.png`、`项目最终效果全说明.md`、`红方实时内容呈现系统md`、`p1c_token.txt`、`p2c_token.txt`、`p2d_token.txt`、`p1c_session.json`。

### 3.2 代码与测试规模（实测，未运行全量测试）

| 范围 | 文件数 | 行数 | 说明 |
|---|---:|---:|---|
| `backend/` Python（排除 venv/缓存） | 232 | 62,778 | 含 30 个 API v1 路由文件、62 个 service 文件、35 个迁移文件 |
| `frontend/src`（ts/tsx/css） | 147 | 37,943 | 61 个页面、33 个 service、20 个测试文件 |
| `worker-agent` | 6 | 682 | 纯标准库外部 Worker，独立部署包 |
| `scripts/`（py/ps1/sh） | 31 | 8,296 | 其中 30 个在 `scripts/audit/` |
| `development-monitor`（排除 node_modules/.venv/dist） | 37 | 4,581 | 独立子项目，未接入主后端 |
| `UDA-Manager`（排除构建/依赖） | 12 | 750 | 外部关联项目 |

测试清单（仅静态清点，P0 未执行全量 pytest/vitest，旧文档中的通过数不作为本次结论）：

- 后端 `backend/tests/`：**48 个测试文件 / 508 个 `test_*` 函数**（conftest 使用临时 SQLite + 迁移到 head，不碰主库）。
- 前端 `frontend/src/test/`：**20 个测试文件 / 121 个 `it/test` 用例**。
- `development-monitor/tests/`：**10 个测试文件 / 49 个用例**。

---

## 4. 后端审计

### 4.1 路由概览（全量 244 条在 `local_ai_p0_backend_inventory.json`）

| 指标 | 数值 |
|---|---|
| API 操作（方法+路径） | **244** |
| 唯一路径 | **206** |
| OpenAPI 操作/路径 | 244 / 206 |
| 路由文件数 | 30（`backend/api/v1/*.py`） |
| 方法分布 | GET 135 / POST 90 / PUT 8 / PATCH 7 / DELETE 4 |
| 静态权限级别推断 | user 206 / public 17 / superuser 16 / admin 5 |
| 静态 DB 访问推断 | 读 176 / 写 54 / 无 DB 参数 14 |
| 前端静态调用方覆盖 | **199 条有前端调用方** / 45 条无静态调用方 |

> 权限级别是静态推断（Depends 依赖名 + 函数体 `authz.require("...")` 等），最终以真实 403 实测为准；本次 HTTP 探测已抽测匿名 401、管理员 200、非超管 403。
> 45 条无前端静态调用方并不等于孤立接口，包括：Worker 协议（claim/start/finish/heartbeat）、`/api/v1/health`、`/auth/register`、`credentials` 部分接口、`developer-center/project/*`、`evidence/{ref}/download` 等；完整名单见证据 JSON 的 `frontend_callers=[]` 条目。

### 4.2 路由模块分布

| 路由文件 | 操作数 | 路由文件 | 操作数 |
|---|---:|---|---:|
| `backend/api/v1/tasks.py` | 20 | `backend/api/v1/content_match.py` | 6 |
| `backend/api/v1/admin.py` | 17 | `backend/api/v1/crawler.py` | 6 |
| `backend/api/v1/task_queue.py` | 17 | `backend/api/v1/executions.py` | 6 |
| `backend/api/v1/redteam.py` | 16 | `backend/api/v1/operation_modes.py` | 6 |
| `backend/api/v1/workflows.py` | 15 | `backend/api/v1/scenarios.py` | 5 |
| `backend/api/v1/environments.py` | 14 | `backend/api/v1/tool_intake.py` | 5 |
| `backend/api/v1/tools.py` | 14 | `backend/api/v1/auth.py` | 4 |
| `backend/api/v1/projects.py` | 13 | `backend/api/v1/capabilities.py` | 4 |
| `backend/api/v1/developer_center.py` | 11 | `backend/api/v1/evidence.py` | 4 |
| `backend/api/v1/range.py` | 10 | `backend/api/v1/findings.py` | 4 |
| `backend/api/v1/egress.py` | 8 | `backend/api/v1/platform.py` | 4 |
| `backend/api/v1/credentials.py` | 7 | `backend/api/v1/reports.py` | 4 |
| `backend/api/v1/execution_nodes.py` | 7 | `backend/api/v1/attack_tools.py` | 3 |
| `backend/api/v1/analysis.py` | 6 | `backend/api/v1/redteam_info.py` | 3 |
| `backend/main.py`（health/status） | 3 | `backend/api/v1/events.py` | 2 |

合计 30 个文件 / 244 操作。

每条路由的字段：`method / path / name / file / line / tags / auth_level_static / permission_codes_static / deps / db_access_static / request_schema / response_schema / summary / frontend_callers`。

### 4.3 关键既有实现的事实（代码级）

- **工作流引擎** `backend/services/workflow_engine.py`：`NODE_TYPES = ("start", "tool", "approval", "end")`；`FAILURE_POLICIES = ("block", "skip_downstream", "continue")`；支持 Kahn 拓扑排序/环检测、`graph_hash`、版本 `DRAFT→FROZEN→publish`、`tool` 节点复用 `tool_run.enqueue_run/wait_for_run`、审批挂起/决定后恢复、run 取消/超时（接 0035 执行控制）、`(definition_id, idempotency_key)` 幂等、事件账本。**无条件分支/并行扇出/循环/子工作流/Agent 动态规划/节点重试/局部重跑/结果对比**。
- **工具生命周期** `backend/services/tool_state.py` / `tool_lifecycle.py` / `tool_health.py`：15 态状态机、仅 `READY` 可执行、非法迁移写 `rejected` 账本、健康检查与历史。
- **工具适配器** `backend/services/tool_adapters/__init__.py`：9 个注册适配器——`nmap / zaproxy / syft / grype`（CLI/服务型）+ `http_probe / dns_probe / tls_probe / host_audit / proc_probe`（内置 Python）。
- **统一执行与执行控制** `backend/services/tool_run.py` + `execution_control.py` + `process_control.py`：预检→`QUEUED`→执行→契约校验→证据双 SHA-256→终态；三级预算（node/run/project）、受监督进程台账、取消/超时/中断恢复。
- **任务队列/Worker** `backend/services/task_queue.py` + `worker_runtime.py`：CAS 领取、租约、代次栅栏、能力匹配、死信、取消/重试、Worker 令牌轮换；`worker-agent/` 为纯标准库外部 Worker。
- **Developer Center** `backend/developer_center/`：启动路由快照、请求观测 `api_calls`、审计 `audit_log`、模块统计与管理员守卫。
- **项目画像** `backend/services/project_profile/`：只读 Git/目录扫描、12 类技术栈识别、依赖/入口/模块/风险静态扫描 + 证据留存。
- **AI 相关代码**：全仓扫描 `llama.cpp|gguf|openai|ollama|embedding|faiss|chroma|qdrant|milvus|knowledge_base|rag|litellm|model_router|agent_engine|orchestrator|prompt_template` **无任何真实实现命中**；仅命中：
  - `backend/api/v1/projects.py:350` 将 `ai_inference` 列项标为 `NOT_IMPLEMENTED`；
  - `frontend/src/pages/SettingsPage.tsx` 的「本地模型服务（llama.cpp）」`Select disabled` 占位；
  - `frontend/src/pages/DashboardPage.tsx:132` 写明“可选 AI 能力未启用”；
  - `worker-agent` 是通用任务 Worker，不是 LLM Agent。

---

## 5. 前端审计

### 5.1 路由 / 页面 / 导航

- 路由：`frontend/src/router/index.tsx` 共 **68 条 `<Route>`**（含登录、布局父路由与 2 条 `*` 兜底）；未登录守卫 `RequireAuth`；默认落地 `/control/overview`。
- 页面文件：`frontend/src/pages/*.tsx` **61 个**。未被路由或组件引用的页面：**1 个** `TestApplicationFactoryPage.tsx`。
- 导航：`frontend/src/config/navigation.tsx` 共 **62 个导航项**：control 15、redteam 18、range 13、blueteam 11、tools 4、observer 1；其中 **`preview: true` 12 项**（载体中心 4、软件档案 1、蓝方 7）。

### 5.2 页面 ↔ 接口映射

- 静态提取 `apiRequest(...)` 调用 **200 条**（GET 114 / POST 69 / PUT 8 / PATCH 6 / DELETE 3），**200 条全部匹配到后端已注册路由**（按模板路径归一化与本次调用括号范围解析，避免跨调用误判）。
- 通过页面 import 递归（最多 3 跳）解析页面到服务/上下文/组件的调用：**51 / 61 个页面绑定了至少一个后端接口**。
- **10 个页面无任何后端调用**（占位/预览/静态壳）：
  `BlockchainWalletPage`、`CarrierHtmlPreviewPage`、`CarrierRecordsPage`、`CarrierSessionsPage`、`DefenseIntelligencePage`、`LinkSimulationPage`、`OptimizationCenterPage`、`SettingsPage`、`TestApplicationFactoryPage`、`VulnerabilityAnalysisPage`。
- 34 个页面文本中出现“未实现/未接入/占位/未构建/未回传/演示数据/模拟数据/仅界面预览”等静态标记（例如蓝方页“未接入/未回传”、载体页“未实现/占位”、`CapabilityCenterPage` 的 `not_implemented`）；这些标记多数是**如实声明缺后端**，不是后端返回假数据。
- 未使用组件 0 个；未使用 service 0 个（测试文件 `http.test.ts`/`services.test.ts` 已从 service 统计排除）。
- 备注：`frontend/src/services/api.ts` 的 `checkBackend()` 直接 `fetch(${API_BASE}/health)`，不在 `apiRequest` 统计口径内；实际 `/api/v1/health` 存在。

完整 68 条路由、62 个导航项、61 个页面的导入服务/接口/标记、200 条调用明细见 `local_ai_p0_frontend_inventory.json`。

---

## 6. 数据库审计

### 6.1 迁移链（在临时副本上验证）

- 迁移文件：**35 个**（`backend/alembic/versions/0001_baseline_core.py` → `0035_execution_control.py`）。
- 结构：**单根（`0001_baseline_core`）、单头（`0035_execution_control`）、35 节点全部在链上、无断链、无多分支/合并节点**。
- 数据库 `alembic_version`：**`0035_execution_control`**，与代码 head 一致（`db_matches_head=true`）。
- 根目录 `migrations/*.sql` 共 **13 个钱包相关裸 SQL**：不属于 Alembic 链，声明的表在当前 69 张表中**全部不存在**。

### 6.2 模型 vs 实际表

| 项 | 结果 |
|---|---|
| 实际表 | **69**（含 `alembic_version`） |
| ORM 模型表 | **67** |
| 模型有、库里缺 | 0 |
| 库里有、模型没有 | **1：`network_evidence`**（17 列，0 行，仅定义于 `0001_baseline_core.py`，无 ORM 类） |
| 同表列差异 | **0** |

### 6.3 主库关键业务数据（只读副本统计，不含任何凭据内容）

- 权限：users 5、roles 4、permissions 51、role_permissions 105、user_roles 2、**project_memberships 0**。
- 工具：attack_tools **39**（lifecycle_state：REGISTERED 34 / INSTALLED 4 / READY 1；status：installed 8 / not_installed 31）；test_tools 3；tool_imports 1；tool_execution_runs 7；tool_state_events 0；tool_health_checks 0。
- 能力目录：capability_catalog 17（available 10 / planned 7）。
- 观测/审计：api_endpoints **185**（**落后于当前 244 操作**，为上次真实启动快照）、api_calls 2,765、audit_log 13。
- 工作流：workflow_definitions 6、workflow_versions 6、workflow_runs 5、workflow_node_runs 16、workflow_events 36、workflow_approvals 0。
- 执行控制：execution_budgets 18、execution_budget_usage 18、execution_control_events 64、execution_processes 7、execution_cancel_requests 0。
- 队列/Worker/节点：task_queue 0、workers 0、worker_events 0、execution_nodes 0、execution_node_events 0（无预置假数据）。
- 旧红蓝域：test_campaigns 9、test_tasks 3、task_executions 2、task_steps 8、task_events 29、attack_scenarios 8、test_environments 9、environment_targets 4、environment_checks 8、policy_evaluations 14、task_approvals 4、reports 1、evidence_records 4、analysis_runs 15、crawl_runs 6、content_jobs 3、content_matches 10、range_targets 3、range_checks 2、lab_devices 1、lab_consents 2、lab_tasks 2、lab_events 11、egress_profiles 2、info_capability_records 0、findings/finding_events 0、project_profiles/project_source_scans 0、credentials 0。
- 全部 69 表列名、索引、外键、行数见 `local_ai_p0_database_inventory.json`。

---

## 7. 安全与仓库卫生审计

### 7.1 高风险：Git 跟踪了令牌/会话文件（不复制密文）

| 路径（tracked） | 形态判定 | 风险 |
|---|---|---|
| `p1c_token.txt` | 内容为 3 段 JWT 形状（188 字符） | **high** |
| `p2c_token.txt` | JWT 形状（188 字符） | **high** |
| `p2d_token.txt` | JWT 形状（188 字符） | **high** |
| `p1c_session.json` | JSON 含 `token`、`user`、`role` 等字段（407 字符） | **high** |

- 另有 1 处非测试路径的硬编码凭据赋值命中（medium）：`backend/scripts/smoke_live_api.py:34`（需人工确认是否真实口令）。
- 其余命中均在测试夹具中（`development-monitor/tests/test_redaction.py` 的 AWS 示例键、`frontend/src/services/http.test.ts`、`services.test.ts`、`frontend/src/test/auth.test.tsx` 的测试口令），不构成真实凭据。
- **处置建议（需确认后再执行，P0 未删除/未改写历史）**：
  1. 立即轮换 `SECRET_KEY`（当前开发占位值可伪造 JWT）及相关账号密码/令牌；确认这些令牌是否仍可重放；
  2. 在用户确认后 `git rm --cached` 并清理历史（如 `git filter-repo`）后强推——属于不可逆写操作，必须先获批；
  3. 检查 `smoke_live_api.py` 凭据来源，改为环境变量；
  4. 保持 `backend/.env` 不入库（当前 `backend/.env` 不存在，`.env.example` 只有占位键名）。

### 7.2 Git 跟踪的依赖与构建产物

| 类别 | 跟踪数量 | 说明 |
|---|---:|---|
| `node_modules` | **19,759** | 全部位于 `development-monitor/frontend/node_modules/` |
| `dist/build` | **149** | `development-monitor/frontend/dist/`（含 9.9 MB `esbuild.exe` 等大型二进制） |
| `.gitignore` 缺口 | — | 只忽略 `frontend/node_modules/` 与 `frontend/dist/`，**未覆盖 `development-monitor/`**；`.venv` 仅匹配根级 `.venv/` 模式，不匹配子目录 `development-monitor/.venv`（当前该目录也未跟踪） |
| 最大跟踪文件 | 9.9 MB / 9.1 MB / 7.6 MB… | 均为 `node_modules` 内依赖 |

### 7.3 本地运行产物（未跟踪/被忽略，但占磁盘）

- 根目录：`test_database.db` 3.98 MB + **27 个备份 58.00 MB**；**36 个 `*.log` 0.36 MB**。
- 依赖/缓存：`backend/venv` 3,573 文件 / 85.38 MB；`frontend/node_modules` 23,397 文件 / 191.48 MB；`development-monitor/.venv` 1,731 文件 / 27.50 MB；`var/` 633 文件 / 9.04 MB；`evidence/` 19 文件；根 `.pytest_cache`。
- 遗留根目录跟踪文件（见 §3.1）：`image.png`（389 KB）、rename 脚本 2 个、根 Markdown 2 个（其中一个扩展名为 `红方实时内容呈现系统md`）、4 个 token/session 文件。

### 7.4 未发现的问题

- 未发现 `venv`、`.env`、`*.db`、`*.log`、`__pycache__` 被 Git 跟踪（`database_files=0`、`log_files=0`、`virtualenv=0`、`python_cache=0`）。
- 未发现真实私钥文件/云 AccessKey（除测试夹具中的示例字符串）。

---

## 8. 真实 HTTP 探测（临时 DB 副本）

`local_ai_p0_http_probe.py` 结果：**PASS，18 步全部符合预期**（主库 SHA-256 前后一致）：

| 步骤 | 角色 | 结果 |
|---|---|---|
| `GET /health` | 匿名 | 200，`database=ok`，`schema_revision=0035_execution_control` |
| `GET /api/v1/status` | 匿名 | 200 |
| `GET /openapi.json` | 匿名 | 200，含路径/操作 |
| `GET /api/v1/auth/me`、`GET /api/v1/tools` | 匿名 | **401** |
| `POST /api/v1/auth/login`（错误账号） | 匿名 | 401（被拒，不泄露账号是否存在） |
| `GET /api/v1/auth/me` | 超管 | 200 |
| `GET /api/v1/workflows`、`/workflows/node-types`、`/tools`、`/capabilities/inventory`、`/findings`、`/task-queue/jobs`、`/developer-center/overview`、`/admin/permissions` | 超管 | 全部 200 |
| `GET /api/v1/workflows/node-types` 内容 | 超管 | **实测仅 `['approval','end','start','tool']`** |
| `GET /api/v1/auth/me` | 非超管 | 200 |
| `GET /api/v1/admin/permissions`、`GET /api/v1/developer-center/overview` | 非超管 | **403 / 403** |

说明：探测用的 JWT 仅在内存生成，不写入任何文件；临时数据库副本在脚本结束时删除。

---

## 9. 已知限制（如实声明）

1. 静态权限级别/DB 读写为 AST 与依赖推断，未对所有 244 条路由逐一做真实 403/写操作验证；P0 只做了 18 步关键路径真实 HTTP 探测。
2. 前端 API 映射提取的是 `apiRequest(...)` 字面量/模板调用；动态拼接 URL 或直接 `fetch` 可能未被统计（已发现 `api.ts` 的 `/health` 探测不在 200 条内）。
3. 数据库审计基于仓库 `test_database.db` 的副本（SQLite），未连接 PostgreSQL 实测；主库 `api_endpoints` 为上次启动快照（185），与当前代码 244 操作存在差距，需下次真实启动自动重扫。
4. P0 未执行全量 pytest/vitest/构建（只读审计范围；全量测试可能写入临时库并耗时）；测试数量仅为静态清点，旧文档中的通过数未作为本次结论。
5. 凭据扫描为模式匹配，可能漏报非典型格式；报告中刻意不包含任何密文内容。

---

## 10. 复现命令

```powershell
Set-Location D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH="."
# 1) 静态 + DB 副本审计（只读主库）
.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p0_audit.py
# 2) 真实 HTTP 探测（临时 DB 副本）
.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p0_http_probe.py
# 3) 能力盘点 / 新旧映射 / 缺口（校验证据引用）
.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p0_assessment.py
# 4) 既有基线脚本（复用）
.\backend\venv\Scripts\python.exe scripts\audit\phase0_facts.py
```

产物：`docs/status/evidence/local_ai_p0_*.json`（10 个文件）。全部脚本可重复执行，输出结构稳定（列表排序/固定键）。

## 11. 关联文档

- `docs/status/LOCAL_AI_P0_MODULE_INVENTORY.md` — 41 项能力盘点
- `docs/status/LOCAL_AI_P0_MIGRATION_MATRIX.md` — 36 项新旧模块映射
- `docs/status/LOCAL_AI_P0_GAP_LIST.md` — 20 项缺口清单
- `docs/status/LOCAL_AI_P0_ACCEPTANCE.md` — P0 验收报告