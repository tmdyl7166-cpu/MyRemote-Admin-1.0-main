# LOCAL_AI P0 模块能力盘点（Module Inventory）

- 任务编号：`TASK-LOCAL-AI-P0-001`
- 盘点日期：2026-12-26
- 机器可读证据：`docs/status/evidence/local_ai_p0_module_inventory.json`（每条证据均已通过文件/接口/表/测试存在性校验，`validation.missing=[]`）
- 关联：`LOCAL_AI_P0_REPOSITORY_AUDIT.md` / `LOCAL_AI_P0_MIGRATION_MATRIX.md` / `LOCAL_AI_P0_GAP_LIST.md`

## 1. 分类口径

**实现状态（任务书 7 类）**：

| 状态 | 含义 | 本次数量 |
|---|---|---:|
| `REAL_IMPLEMENTED` | 代码、接口、表/逻辑真实存在且可运行（有测试/实测佐证） | 23 |
| `INTERFACE_ONLY` | 只有页面/接口声明/目录，无真实后端业务实现 | 2 |
| `PARTIAL` | 部分实现，存在明确能力缺口 | 8 |
| `MOCK` | 模拟数据 | 0 |
| `UNUSED` | 代码存在但未接入主产品调用 | 3 |
| `BROKEN` | 实际运行失败 | 0 |
| `NOT_EXIST` | 不存在 | 5 |

> 合计 41 项。`MOCK`/`BROKEN` 为 0：未发现用模拟数据冒充后端的业务模块；前端 preview/占位页均如实显示“未接入/未实现”，归入 `INTERFACE_ONLY` 或列在缺口清单。

**建议动作（对已存在模块）**：`KEEP` 4 / `EXTEND` 16 / `MIGRATE` 3 / `ISOLATE` 12 / `RETIRE` 1 / `MERGE` 0；`NEW` 5 表示当前不存在、需新建的 AI 核心能力（不参与旧模块六类统计）。

---

## 2. 能力盘点总表（41 项）

### 2.1 管理底座与平台基础

| Key | 模块 | 状态 | 动作 | 真实证据（代码/接口/表/测试） | 结论与缺口 |
|---|---|---|---|---|---|
| `auth_rbac_project_scope` | 用户认证 / RBAC / 项目成员与隔离 | REAL_IMPLEMENTED | EXTEND | `backend/core/authz.py`、`rbac_catalog.py`、`security.py`；`/api/v1/auth/login`、`/auth/me`、`/admin/permissions`、`/admin/members`；表 `users`(5)/`roles`(4)/`permissions`(51)/`role_permissions`(105)/`project_memberships`(0)；测试 `test_authz_rbac_isolation.py` | 底座可复用；缺 Agent/模型身份主体与能力级授权；项目成员表 0 行待初始化 |
| `project_management` | 项目管理与项目范围授权 | REAL_IMPLEMENTED | EXTEND | `backend/api/v1/projects.py`；`/api/v1/projects`、`/admin/project-scope/unassigned`；表 `test_campaigns`(9)、`test_environments`(9)；测试 `test_project_scope_extensions.py` | 项目隔离真实；领域名仍是 `test_campaigns`，需旧新映射 |
| `credentials` | 凭据管理 | REAL_IMPLEMENTED | KEEP | `backend/services/credentials.py`、`api/v1/credentials.py`；表 `credentials`(0)；测试 `test_credentials.py` | 可作 AI Provider 密钥引用底座；需加 Provider 密钥类型 |
| `approvals_policy` | 审批流程 / 策略引擎 / 攻防模式 | REAL_IMPLEMENTED | KEEP | `policy_engine.py`、`operation_modes.py`、`platform_limits.py`；`/tasks/{ref}/approve`、`/workflows/runs/{run}/approvals/{ref}`、`/operation-modes`、`/admin/limits`；表 `task_approvals`(4)/`workflow_approvals`(0)/`policy_evaluations`(14)；测试 `test_policy_engine.py` | 可直接承载 AI 写操作审批闸门 |
| `frontend_shell_components` | 前端外壳（布局/守卫/组件/HTTP 封装） | REAL_IMPLEMENTED | KEEP | `frontend/src/layouts/AdminLayout.tsx`、`services/http.ts`、`contexts/AuthContext.tsx`；61 页面中 51 个绑定后端 | 外壳复用；导航需替换 |
| `frontend_navigation_ia` | 前端导航信息架构（红/蓝/工具/靶场/观察方） | REAL_IMPLEMENTED | MIGRATE | `frontend/src/config/navigation.tsx`、`router/index.tsx`；62 导航项 / 5 工作区 / 12 preview | 需迁移为 11 区 LOCAL AI CONTROL CENTER 导航 |
| `legacy_test_domain` | 旧红蓝任务领域模型（`test_campaigns`/`test_tasks`/`attack_tools` 等） | REAL_IMPLEMENTED | MIGRATE | `backend/db/models.py`、`api/v1/tasks.py`、`services/execution_runner.py`；表 `test_campaigns`(9)/`test_tasks`(3)/`task_executions`(2)/`task_steps`(8)/`task_events`(29)/`attack_scenarios`(8) | 保留给专业研究能力；AI 新领域另建模型，不塞旧表 |
| `bare_sql_migrations` | 根目录 13 个钱包裸 SQL（未纳管 Alembic） | UNUSED | RETIRE | `migrations/001_wallet_test_accounts.sql` … `013_wallet_allowance_snapshots.sql`（13 个）；对应表均不在当前库 | 候选退役（需用户确认；P0 未删除） |

### 2.2 工具、执行与观测

| Key | 模块 | 状态 | 动作 | 真实证据 | 结论与缺口 |
|---|---|---|---|---|---|
| `developer_center` | Developer Center（API 注册/调用观测/审计） | REAL_IMPLEMENTED | EXTEND | `backend/developer_center/{registry,monitoring,security}`；`/api/v1/developer-center/overview|calls|audit|endpoints|modules`；表 `api_endpoints`(185)/`api_calls`(2765)/`audit_log`(13)；测试 `test_developer_center.py` | 可作 AI 总览与观测入口；只覆盖 HTTP 级，缺模型/Agent/DAG 统一 trace |
| `tool_registry` | 工具注册中心 | REAL_IMPLEMENTED | EXTEND | `api/v1/tools.py`、`attack_tools.py`、`tool_intake.py`；表 `attack_tools`(39：REGISTERED 34/INSTALLED 4/READY 1)、`test_tools`(3)、`tool_imports`(1) | 已具备台账；缺参数 Schema 版本、依赖声明与 AI 调用策略 |
| `tool_lifecycle` | 工具生命周期（15 态 + 健康检查） | REAL_IMPLEMENTED | EXTEND | `services/tool_state.py`、`tool_lifecycle.py`、`tool_health.py`；`/tools/state-machine`、`/tools/{tool_key}/state`、`/tools/health-checks`；表 `tool_state_events`(0)/`tool_health_checks`(0)；测试 `test_tool_state_and_runs.py` | 状态机可复用为 AI 工具/执行器管理 |
| `tool_adapters` | 工具适配器（9 个） | REAL_IMPLEMENTED | EXTEND | `services/tool_adapters/__init__.py` 等 9 个适配器：`nmap/zap/syft/grype` + `http_probe/dns_probe/tls_probe/host_audit/proc_probe` | 偏安全研究；缺代码解析/静态分析/测试执行器/浏览器执行器 |
| `tool_execution_control` | 统一工具执行引擎 + 执行控制（预算/进程/取消/超时） | REAL_IMPLEMENTED | EXTEND | `services/tool_run.py`、`execution_control.py`、`process_control.py`；`/tools/runs`、`/executions/{cancel,budgets,processes}`；表 `tool_execution_runs`(7)/`execution_budgets`(18)/`execution_processes`(7)/`execution_control_events`(64)；测试 `test_execution_control.py` | 执行/证据/预算底座可复用；未接模型 Token 预算与代码回滚 |
| `task_queue_workers` | 任务队列 / Worker / 执行节点 / worker-agent | REAL_IMPLEMENTED | EXTEND | `services/task_queue.py`、`worker_runtime.py`、`api/v1/task_queue.py`、`worker-agent/worker_agent/main.py`；表 `task_queue`(0)/`workers`(0)/`execution_nodes`(0)；测试 `test_task_queue_dispatch.py` | 基础设施真实（CAS/租约/代次/能力匹配）；主库 0 行、未承接 AI 任务类型 |
| `unified_observability` | 统一事件与链路追踪 | PARTIAL | EXTEND | `call_log.py`、`audit.py`、`workflow_engine.py`、`events.py`；表 `api_calls`(2765)/`audit_log`(13)/`task_events`(29)/`workflow_events`(36)/`execution_control_events`(64)/`worker_events`(0)/`tool_state_events`(0) | 多套事件表并存，`correlation_id` 仅 HTTP/审计侧；缺跨模块 trace_id |

### 2.3 编排、项目理解与结果

| Key | 模块 | 状态 | 动作 | 真实证据 | 结论与缺口 |
|---|---|---|---|---|---|
| `workflow_engine` | DAG 工作流引擎 | **PARTIAL** | EXTEND | `services/workflow_engine.py`、`api/v1/workflows.py`、`RangeWorkflowsPage.tsx`；表 `workflow_definitions`(6)/`workflow_versions`(6)/`workflow_runs`(5)/`workflow_node_runs`(16)/`workflow_events`(36)；测试 `test_workflow_engine.py` | 真实有图校验/拓扑/版本冻结发布/tool 节点/审批/取消超时/幂等/事件；**HTTP 实测节点类型仅 `start/tool/approval/end`**；缺条件、并行、循环、子工作流、动态规划、节点重试、局部重跑、结果对比 |
| `project_profile_scan` | 项目扫描/项目画像/静态识别 | REAL_IMPLEMENTED | EXTEND | `services/project_profile/{scanner,profile,detectors,git_reader}.py`；`/projects/{id}/profile`、`/source-scans`；表 `project_profiles`(0)/`project_source_scans`(0)；测试 `test_project_profile.py` | 无 LLM/向量索引；可作 P7/P8 的代码理解输入 |
| `findings` | 统一发现项 | REAL_IMPLEMENTED | EXTEND | `services/findings.py`、`api/v1/findings.py`、`FindingsPage.tsx`；表 `findings`(0)/`finding_events`(0)；测试 `test_findings.py` | 真实实现，主库暂无数据；需关联能力档案与 DAG |
| `reports` | 报告中心 | REAL_IMPLEMENTED | EXTEND | `services/reports.py`、`api/v1/reports.py`、`ReportsPage.tsx`；表 `reports`(1)；测试 `test_reports.py` | 模板面向攻防报告；需 AI 评估报告模板 |
| `evidence` | 证据中心与哈希校验 | REAL_IMPLEMENTED | KEEP | `services/evidence_service.py`、`api/v1/evidence.py`；`/evidence/{ref}/verify`；表 `evidence_records`(4)；测试 `test_evidence_service.py` | 可承载 AI 执行证据；需扩展模型请求/节点输出类型 |
| `capability_catalog` | 现有能力目录与统一调用（攻方能力） | **PARTIAL** | MIGRATE | `services/capabilities.py`、`api/v1/capabilities.py`；`/capabilities`、`/capabilities/inventory`、`/capabilities/{key}/invoke`；表 `capability_catalog`(17：available 10/planned 7)；测试 `test_capability_registry.py` | 字段面向攻防能力；无模型/工具/知识库依赖、Schema、验证结果、最近调用、性能、版本；需迁移为统一 AI 能力档案 |

### 2.4 专业研究能力（旧红蓝/爬虫/靶场等）

| Key | 模块 | 状态 | 动作 | 真实证据 | 结论与缺口 |
|---|---|---|---|---|---|
| `crawler` | 爬虫与网页研究 | REAL_IMPLEMENTED | ISOLATE | `services/crawler/*`、`api/v1/crawler.py`、`CrawlerPage.tsx`；表 `crawl_runs`(6)；测试 `test_crawler.py` | 保留为专业研究能力包 |
| `content_match` | 内容匹配 | REAL_IMPLEMENTED | ISOLATE | `services/content_match.py`、`api/v1/content_match.py`；表 `content_jobs`(3)/`content_matches`(10)；测试 `test_egress_and_content_match.py` | 保留为内容分析能力包 |
| `target_analysis` | 目标分析与方案（规则驱动） | REAL_IMPLEMENTED | ISOLATE | `services/plan_analysis.py`、`interpret.py`、`api/v1/analysis.py`；表 `analysis_runs`(15)；测试 `test_attack_tools_and_plans.py` | 非 LLM 代码分析；作为专业能力/工具接入 |
| `crawler`/`analysis` 之外的 `egress` | 出口与证书配置 | REAL_IMPLEMENTED | ISOLATE | `services/egress.py`、`api/v1/egress.py`；表 `egress_profiles`(2) | 研究环境配置保留 |
| `redteam_device_lab` | 红方设备测试中心（同意优先） | REAL_IMPLEMENTED | ISOLATE | `api/v1/redteam.py`、`redteam/device_manager/registration.py`；表 `lab_devices`(1)/`lab_consents`(2)/`lab_tasks`(2)/`lab_events`(11)；测试 `test_redteam_lab.py` | 保留为红蓝对抗能力包，不再主导航/首页 |
| `redteam_info_capability` | 红方信息获取能力目录与记录 | PARTIAL | ISOLATE | `redteam/info_capability.py`、`api/v1/redteam_info.py`；表 `info_capability_records`(0) | 目录/记录结构存在，无采集器与 0 行记录 |
| `redteam_activity_ledger` | 红方活动台账 | REAL_IMPLEMENTED | ISOLATE | `redteam/activity_ledger.py`、`/api/v1/redteam/activity-ledger`；测试 `test_redteam_activity_ledger.py` | 作为红方工作台内部台账保留 |
| `range_registry` | 远程靶场目标/检查/授权 | PARTIAL | ISOLATE | `range/registry.py`、`api/v1/range.py`；表 `range_targets`(3)/`range_checks`(2)；测试 `test_range_registry.py` | 目标/检查/授权具备；无完整远程执行闭环 |
| `carrier_center` | 测试载体生成中心 | **INTERFACE_ONLY** | ISOLATE | `CarrierCenterPage/RecordsPage/SessionsPage/HtmlPreviewPage.tsx`、`config/carrier.ts`；无后端表/接口 | 4 个预览页、无后端调用；P0 不删，P9 再评估 |
| `blueteam` | 蓝方防御工作台 | **INTERFACE_ONLY** | ISOLATE | `BlueTeamPage/LogsPage/AreaPage/CorrelationPage.tsx`；读 `/api/v1/platform/catalog` 声明；无蓝方业务表 | 0 张蓝方表、0 专用写接口；页面如实显示未接入 |
| `development_monitor` | development-monitor 独立开发监控子项目 | **UNUSED** | ISOLATE | `development-monitor/README.md`、`server/api/routes.py`、`agent/run.py`；独立测试 10 文件/49 用例 | 结论：**开发期辅助工具**，非主产品运行监控模块；主后端未引用，独立 SQLite |
| `uda_manager` | UDA-Manager 外部关联项目 | **UNUSED** | ISOLATE | `UDA-Manager/README.md`、`docker-compose.yml` 等 | 主后端无 import，无集成代码；不并入主构建 |

### 2.5 AI 核心能力（当前缺失或仅基础件）

| Key | 模块 | 状态 | 动作 | 真实证据 | 结论与缺口 |
|---|---|---|---|---|---|
| `ai_model_runtime` | 本地模型中心（llama.cpp/GGUF/Embedding/Reranker） | **NOT_EXIST** | NEW | 全仓无相关代码；`backend/api/v1/projects.py` 标 `ai_inference=NOT_IMPLEMENTED`；`SettingsPage.tsx` 仅 disabled 占位 | P3/P4 从零建设：模型仓库、GGUF、服务管理、加载/卸载、参数、性能 |
| `ai_provider_call_layer` | AI Provider 与统一调用层 | **NOT_EXIST** | NEW | 无 OpenAI/本地 Provider 调用、模型路由、请求日志 | P4 新建 Provider、统一调用、路由、日志与性能指标 |
| `ai_agent_engine` | Agent 核心引擎 / Orchestrator | **NOT_EXIST** | NEW | 无 Agent 表/服务/API/页面；无规划/记忆/工具选择/协作代码 | P5 新建 Agent 定义、能力绑定、运行状态、记忆与规划链 |
| `knowledge_base` | 知识库与向量索引 | **NOT_EXIST** | NEW | 无知识库/分块/Embedding/向量检索/RAG 代码与表；只有静态项目扫描 | P8 新建文档/代码/项目知识库、检索与版本管理 |
| `ai_dev_workspace` | AI 开发工作台（计划/Diff/备份/应用/测试/回滚） | **PARTIAL** | EXTEND | 已有 `project_profile/scanner.py`、`execution_control.py`、`workflow_engine.py`、`evidence_service.py` 可复用；无代码生成/Diff/回滚链路 | P2/P7 在现有执行/审批/证据之上补齐 7 步闭环 |
| `capability_evaluation` | 能力评估中心（基准/成功率/退化） | **NOT_EXIST** | NEW | 无基准/成功率/退化分析接口；仅有 `workflow_runs`/`tool_execution_runs`/`api_calls` 原始数据 | P10/P11 基于能力档案与统一事件建立评估 |
| `local_execution_env` | 执行与实验环境（隔离/浏览器自动化） | **PARTIAL** | EXTEND | `process_control.py`、`worker_runtime.py`、`execution_runner.py`；`ENABLE_ISOLATED_EXECUTION=false`；测试 `test_environment_isolation.py` | 本地 Worker+进程控制已有；Docker/VM/浏览器环境未验证 |
| `win_local_deployment` | Windows 本地部署/备份/升级/恢复 | **PARTIAL** | EXTEND | `scripts/start_cloud.sh`、`backend/db/migrate.py`（自动备份+verify）、`worker-agent/Dockerfile` | 无 Windows 一键安装/启动/诊断/升级/恢复脚本（P12） |

---

## 3. 盘点结论

1. **管理底座与安全研究执行基础设施是真实且可复用的**：RBAC、项目隔离、工具注册/15 态生命周期/9 个适配器、统一工具执行控制（0035）、队列/Worker、Developer Center、项目扫描、审批/证据/报告均达到 `REAL_IMPLEMENTED`。
2. **新平台最核心的 AI 能力 5 项完全缺失**：本地模型运行时、Provider 调用层、Agent 引擎、知识库、能力评估；AI 开发工作台只有基础件。这是 P3–P8、P10 的主要建设对象。
3. **DAG 引擎是“可执行基础”而非完整 Agent 编排平台**：`start/tool/approval/end` 四节点已通过真实 HTTP 验证；条件/并行/动态规划等须在既有引擎上扩展（P6），不得另建不兼容引擎。
4. **能力档案必须新建统一模型**：现有 `capability_catalog` 是攻方能力目录，不能直接冒充 AI 能力档案；P7 需 `MIGRATE` 并合并模型/工具/知识库/Agent/工作流依赖。
5. **旧红蓝模块全部有明确分类**：23 项真实实现中 12 项 `ISOLATE` 为专业研究能力包，不删除、不再主导航与首页；蓝方/载体中心仅为 `INTERFACE_ONLY`，已如实标注。

完整逐项依据（`summary` / `gap_to_target` / 证据路径）见 `docs/status/evidence/local_ai_p0_module_inventory.json`。