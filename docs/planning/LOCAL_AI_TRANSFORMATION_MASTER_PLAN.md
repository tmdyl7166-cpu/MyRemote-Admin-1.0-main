# LOCAL_AI 平台转型总计划（P0–P12 Master Plan）

- 文档编号：`PLAN-LOCAL-AI-MASTER`
- 版本：1.1（2026-12-26，P2 完成后同步状态）
- 产品：**Local AI Development & Research Platform**（本地 AI 开发与专业研究平台）
- 适用仓库：`MyRemote-Admin-1.0-main`（P1 归档基线 `8831e4e773438fb69c04cc88c779551ddb940e2a`；P2 执行 HEAD `1f9e575f9fc5af31df18b476c6d9d5e59959d857`，P2 改动尚未提交）
- 关联：`docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`（路线总览）、`docs/status/LOCAL_AI_P1_DECISION_LOG.md`（ADR）、`docs/status/LOCAL_AI_EXECUTION_TRACKER.md`（执行台账）、`docs/status/CURRENT_PROJECT_STATE.md`（唯一状态事实来源）、`docs/status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md`（P2 验收）。
- 状态只用：`NOT_STARTED` / `IN_PROGRESS` / `BLOCKED` / `IMPLEMENTED` / `VERIFIED`（全平台集成阶段可增加 `INTEGRATED`，仅 P11 使用；不得把 P1 标 INTEGRATED）。

---

## 1. 总原则（所有阶段必须遵守）

1. **真实可执行、证据驱动**：P1 属架构阶段，其 `VERIFIED` 以架构合同 + 自动化架构检查 + 回归/不变量证据为准；功能实现阶段（P2–P12）没有真实表/接口/页面/测试/关键路径证据，不得把阶段标 `VERIFIED`，仅有设计文档只能标 `IMPLEMENTED` 或“设计完成”。
2. **阶段边界**：P1 只做架构/产品合同，P2–P12 严格按批准顺序推进；每个阶段开始前重读 `CURRENT_PROJECT_STATE.md`/`EXECUTION_TRACKER.md` 与本计划；完成后更新状态/决策/缺口/证据并等待用户确认进入下一阶段。
3. **不破坏旧系统**：不删除旧模块/旧表/旧文件（除非用户明确确认）；不重建认证/RBAC/工作流/工具生命周期；`test_tasks`/`test_campaigns`/`attack_tools` 保持旧业务语义；新领域独立表/兼容适配。
4. **零假实现**：P1 禁止提前实现 P3–P12 的任何能力；不提前建空接口/空表/假页面，严禁用模拟数据或假状态证明架构/能力完成；未实现能力显示 `PLANNED`/`PREVIEW`/`UNAVAILABLE`/`INTERFACE_ONLY`，不标 READY；开发监控 `development-monitor` 不合并为第二套产品后端。
5. **安全与不可逆操作**：密钥轮换、Git 索引/历史清理、删文件、删表、数据库破坏性操作必须单独用户确认；不在日志/文档/对话输出凭据。
6. **项目隔离与统一追踪**：所有新领域表带 `project_ref`；新 API 经 `AuthzContext`；新执行/事件使用 `trace_id` + `span_id`/`parent_span_id`（Event Contract）。
7. **文档同步**：每阶段更新 `CURRENT_PROJECT_STATE.md`、`LOCAL_AI_EXECUTION_TRACKER.md`、`LOCAL_AI_P0_GAP_LIST.md`（缺口状态）、`docs/README.md`、本计划/路线状态、API/架构文档，并产出该阶段验收报告（`docs/status/LOCAL_AI_P{n}_ACCEPTANCE.md`）与机器证据（`docs/status/evidence/`，脱敏）。

---

## 2. 阶段总览

| 阶段 | 名称 | 前置依赖 | 当前状态 | 核心产出 | 验收关口 |
|---|---|---|---|---|---|
| P0 | 全仓只读审计与基线 | — | `VERIFIED`（8/8，2026-12-26） | 5 份审计文档 + 10 个证据 JSON + 3 个只读脚本 | 已通过（`LOCAL_AI_P0_ACCEPTANCE.md`） |
| P1 | 产品定位与整体架构重构 | P0 | `VERIFIED`（2026-12-26；架构检查 24/24 PASS、后端 pytest 556 passed、前端 tsc/build 通过、主库哈希/表数/迁移 head 不变；见 `LOCAL_AI_P1_ACCEPTANCE.md`） | 7 份架构合同 + 基线/决策/总计划/跟踪/安全手册 + 文档入口重写 + P1 自动检查 | 用户 P1 验收标准 A–H（见 §4.2）；已通过，停止等待用户确认进入 P2 |
| P2 | 产品入口统一与前端 IA 重构 | P1 | `VERIFIED`（2026-12-26；审计 18/18 PASS、tsc/build 通过、前端全量测试通过；见 `LOCAL_AI_P2_ACCEPTANCE_REPORT.md`） | 12 一级/121 二级导航；170 页面能力（REAL 51/PARTIAL 37/INTERFACE_ONLY 25/PLANNED 57）；64 旧重定向 + 1 原位保留（覆盖 65 旧受保护路由）；统一布局/状态/API 映射；P2 文档与 JSON 证据 | 前端 tsc/build/测试通过；旧功能不删/旧路由兼容；未实现如实标注；无假数据；DB/后端不变；P3–P12 保持 `NOT_STARTED` |
| P3 | 本地模型中心与模型运行时 | P2 | `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（P3-A 完成；2026-12-26；**非 `VERIFIED`**） | `model_artifacts`/`model_versions`/`model_instances`/`model_capabilities`/`model_test_runs`（0036，主库未迁移）；受控 GGUF 存储；正式 `LlamaCppRuntimeAdapter`；23 个 `/api/v1/models*` 端点；`/models` 9 页真实 API（`PARTIAL`）；专项+全量测试与 P3 文档/证据 | 真机加载真实 GGUF 模型/推理 **`NOT_RUN`/`RUNTIME_NOT_TESTED`**（Windows 无 llama.cpp/GGUF/GPU + 边界禁止真实推理）；迁移副本往返 PASS；逻辑/权限/隔离测试 PASS；文件不入 Git；无假状态 |
| P4 | 统一模型 Provider 与模型路由 | P3 | `NOT_STARTED` | `provider_definitions`/`provider_configurations`（只存 `credential_ref`）/`provider_model_bindings`/`provider_health_checks`/`provider_requests`；统一调用层与路由；Secret 零明文 | 健康检查/真实调用/请求日志；Secret 不出现在响应/日志/审计；权限与项目隔离测试 |
| P5 | Agent 引擎与 Orchestrator | P3, P4, P2（Agent 中心 UI 阶段） | `NOT_STARTED` | Agent 定义/版本/模型/工具/知识库/能力绑定/执行/记忆；任务规划、工具选择、执行预算；Agent API+UI | 真实自然语言任务→规划→绑定工具调用；Agent 权限公式强制；越权/跨项目拒绝；审批/预算可追溯 |
| P6 | DAG 工作流中心升级 | P5, P4, P2 | `NOT_STARTED` | 扩展既有 `workflow_*` 与 `workflow_engine.py`：条件/并行/循环/子工作流/Agent/模型节点/节点重试/局部重跑/结果对比；可视化 DAG 编辑器与运行监控 | 原 `start/tool/approval/end` 行为与旧测试不回归；新节点真实执行+取消/超时/预算/幂等/审批回归；无重写第二引擎 |
| P7 | 工具与能力中心统一 + AI 开发工作台闭环 | P5, P6, P3, P4 | `NOT_STARTED` | ToolDefinition 扩展（`attack_tools` 保留 + `tool_versions`/`tool_dependencies`）支持 Python/Node/HTTP/MCP/内置/专业工具；统一 `capability_profiles/versions/dependencies/verifications/invocations/metrics`，`capability_catalog` 迁为 legacy 来源；AI 开发工作台闭环（计划→Diff→确认→备份→应用→测试→回滚） | 旧 15 态/工具执行不回归；旧能力目录兼容迁移；统一能力档案唯一事实来源；真实工具/能力验证+指标；工作台真实变更可追溯可回滚 |
| P8 | 知识库与向量索引 | P7（能力档案）, P3/P4（Embedding） | `NOT_STARTED` | `knowledge_bases`/`knowledge_documents`/`knowledge_document_versions`/`knowledge_chunks`/`knowledge_indexes`/`knowledge_retrievals`/`embedding_model_bindings`；文档/代码/项目/标准/研究/漏洞/爬虫规则知识库；切分/Embedding/向量检索/重排/版本 | 真实文档索引与检索；项目权限过滤；索引/向量文件不入 Git；Embedding 模型不可用如实报错；可重建/回滚 |
| P9 | 专业研究能力包整理 | P7, P2 | `NOT_STARTED` | 红蓝/靶场/目标分析/爬虫/内容匹配/设备/出口/载体/漏洞/逆向/风控等能力包整理：保留可用功能、补必要后端或如实标注 preview/不可用；能力包注册/调用/评估接入 | 不删除旧功能；每项能力状态真实（REAL/PARTIAL/PREVIEW/INTERFACE_ONLY/UNAVAILABLE）；能力包真实可调用/可评估；无假数据 |
| P10 | 执行环境、可观测性与能力评估 | P3–P9 | `NOT_STARTED` | 统一事件生产/查询（`observability_events`/Event Envelope/trace 全链路）；执行环境验证（隔离 Docker/VM、Python/Node、浏览器自动化）；Worker 运行监控；AI 执行关联；`evaluation_suites`/`evaluation_cases`/`evaluation_runs`/`evaluation_results`；评估中心 API+UI；资源/调用/成功率/退化分析 | 真实环境检测（无环境如实 UNAVAILABLE/BLOCKED）；trace 跨模块可串联；评估跑真实模型/Agent/工具/工作流/知识库；零敏感字段泄漏 |
| P11 | 全平台集成验收 | P10 | `NOT_STARTED` | 端到端全链路验收：本地模型→Provider→Agent/工作流→工具/知识→Worker→结果/证据→观测/评估→前端展示；全量后端/前端回归；性能/安全/备份演练；集成验收报告与证据 | 所有关键路径真实跑通（真机/真实数据）；旧系统不回归；文档/目录/证据一致；可由用户按手册复跑 |
| P12 | Windows 本地部署、升级与恢复 | P11 | `NOT_STARTED` | Windows 安装/启动/诊断/升级/备份/恢复脚本与打包；迁移/回滚部署手册；最终交付与操作文档；模型/知识库/环境配置向导 | 全新 Windows 环境按文档安装启动成功；升级/回滚/恢复实测；不依赖开发者本机路径；最终用户验收 |

> 阶段状态唯一事实来源：`docs/status/CURRENT_PROJECT_STATE.md` 与 `LOCAL_AI_EXECUTION_TRACKER.md`；本表随阶段验收更新。

---

## 3. 各阶段任务分解（WBS）

### P2 — 产品入口统一与前端 IA 重构（`TASK-LOCAL-AI-P2-001`，已 `VERIFIED`）

- **目标**：按 P2 任务书将旧红蓝前端重构为 Local AI Development & Research Platform 的产品入口与信息架构：12 个一级模块、统一导航/布局/状态体系、页面能力注册表、旧路由兼容与旧专业研究模块归位；不修改业务后端、不新增 DB 迁移、不删除旧功能、不提前进入 P3。
- **模块**：`frontend/src/config/*`（status/navigationData/navigation/pageCapabilities/legacyRoutes/researchCategories/identities）、`frontend/src/router/index.tsx`、`frontend/src/layouts/AdminLayout.tsx`、`frontend/src/contexts/{ThemeContext,ProjectContext}.tsx`、`frontend/src/components/{PlannedModulePage,UnifiedStatusTag,PageStates}.tsx`、新增页面、`frontend/src/services/{http,credentials}.*`、`frontend/src/index.css`、`frontend/index.html`、`frontend/package.json`（仅 `test:ci` 并发参数）、前端测试与 `scripts/audit/local_ai_p2_frontend_audit.py`。
- **工作包（实际完成）**：
  1. 建 12 个一级导航、121 个二级导航（Provider 服务中心独立为 03；与 P1 11 导航目标的对应见 `LOCAL_AI_P2_BASELINE.md` §3）。
  2. 旧 65 个唯一受保护路由全部兼容（64 重定向 + 1 原位保留 `/capabilities`），保留 query/hash/动态参数与项目上下文；无重定向循环；权限检查穿透旧路由继续生效。
  3. 品牌/入口元数据前端统一：`LoginPage`、`AdminLayout`、`index.html` 标题、`SettingsPage` 可见名称；后端 `backend/main.py` 与 `package.json` 包名未改（P2 禁止改后端；包名非 P2 任务必需）。
  4. 页面能力注册 170 条 + 统一状态 6+9 态 + 统一状态组件/空错误加载态；`PLANNED` 57 页全部 `PlannedModulePage` 且 `allowOperations=false`、`backendApis=[]`；`INTERFACE_ONLY` 25 页无可用操作。
  5. 旧专业研究模块按 9 个研究分类归位（55 页含 44 个旧页面复用），不删除旧页/旧 API；旧前端 IA 文档改为历史归档并指向新 IA §7。
  6. 卫生/数据小项：按 P2 任务书禁止改后端与管理员未确认，`network_evidence` ORM（ADR-013）未实施；`.gitignore`/Git 索引（ADR-016）未改；13 裸 SQL 与根目录遗留未动 —— 均为待管理员确认，不在 P2 擅自执行。
- **验收（实测）**：审计 `local_ai_p2_frontend_audit.json` 18/18 PASS；`npx tsc --noEmit` exit 0；`npm run build` exit 0；前端全量测试通过（`local_ai_p2_verification.json`）；主库 SHA-256 不变、后端/迁移目录 diff 为空；其余任务书验收项见 `LOCAL_AI_P2_ACCEPTANCE_REPORT.md`。**浏览器真实登录实测未执行**（无临时后端/DB 副本授权），已在测试报告诚实记录原因与复现命令。

### P3 — 本地模型中心与模型运行时

- **目标**：真实管理本地 GGUF 模型与服务实例，能加载/卸载/测试；这是 AI 平台第一个真实核心能力（闭合 G-03 模型部分）。
- **数据**：`model_artifacts`、`model_versions`、`model_instances`、`model_capabilities`、`model_test_runs`（PLANNED 表名，实现时按需评审）。
- **服务/接口/UI**：Model domain service、`/api/v1/models*`（合同见 API Contract §7）；ModelRuntime（llama.cpp 进程/端口/健康/加载/卸载）；模型中心 API；前端模型仓库/实例/测试页（导航 02）。
- **前置核实**：llama.cpp/GGUF 真实存在与可用性（不得虚构路径/命令）；本机硬件/CPU/GPU 约束；模型文件存放目录（不入 Git）；权限码评审（复用或新增需评审）。
- **迁移**：仅在功能开发需要时新增 Alembic revision（只增不破，副本 upgrade/downgrade/upgrade 往返、备份回滚、ORM 同步）；不得预置假模型记录。
- **验收**：真实模型文件登记/哈希校验；真实服务启动→健康→推理测试→卸载；缺失文件/不可用后端明确错误码；权限/项目隔离；模型文件不进 Git；旧测试不回归。
- **P3-A 实际完成（2026-12-26，`TASK-LOCAL-AI-P3-001`）**：
  - 数据/迁移：5 表 ORM（ORM 72 表）+ `0036_local_ai_models`（3 权限码 seed；权限 54 / 角色权限 112）；隔离临时库 `upgrade→downgrade→upgrade` 通过；**主库 `test_database.db` 保持 0035/69 表/SHA-256 不变**（部署前备份迁移）。
  - 存储/Runtime：`ModelStorageService`（默认 `~/.local-ai/models`；拒绝仓库内根/穿越/符号链接逃逸；GGUF/SHA-256/大小上限/扫描）；正式 `LlamaCppRuntimeAdapter`（`detect_runtime`/`validate_model`/argv 白名单/启动/健康/推理/停止/进程身份；未配置/缺失依赖如实 `NOT_CONFIGURED`/`UNAVAILABLE`）；Mock 仅测试注入。
  - 服务/API/前端：生命周期服务；`/api/v1/models*` 23 端点（OpenAPI 224 paths / 267 operations）；`/models` 9 页 `PARTIAL` 真实 API 接入、`backendApis` 全部 `/api/v1/models*`、`plannedApis=[]`。
  - 验证边界：自动化逻辑/安全/权限/回归测试通过（见 `LOCAL_AI_P3_TEST_REPORT.md` 与 `local_ai_p3_verification.json`）；真实 GGUF/llama-server POC **`NOT_RUN`**、真实运行 **`RUNTIME_NOT_TESTED`**；不把 P3 标为 `VERIFIED`；P3-A 完成后停止，不进入 P4（详见 `docs/status/LOCAL_AI_P3_ACCEPTANCE.md`）。

### P4 — 统一模型 Provider 与模型路由

- **目标**：统一不同模型 Provider（本地 OpenAI 兼容接口、远程 API、其他兼容后端）的注册、配置、调用、健康与路由（闭合 G-03 Provider 部分）。
- **数据**：`provider_definitions`、`provider_configurations`（只存 `credential_ref`，不存明文）、`provider_model_bindings`、`provider_health_checks`、`provider_requests`。
- **服务/接口/UI**：Provider 抽象/适配器（local llama.cpp / OpenAI-compatible / 其他实际支持的）、统一 `chat/completions/embeddings` 调用入口（供 Agent/Workflow/知识库/Eval 调用）；路由策略（项目/任务/显式绑定）；Provider API（`/api/v1/providers*`）；模型中心/中心路由页面。
- **安全**：Provider 配置/响应/日志/审计/错误永不出现 Secret；只接受 `credential_ref`；真实健康检查失败如实返回 `PROVIDER_UNHEALTHY`。
- **验收**：真实 Provider 配置与健康检查；统一调用成功/失败/超时/重试；请求日志脱敏并带 `trace_id`；Secret 泄漏测试；权限/项目隔离/观察方拒绝；旧测试不回归。

### P5 — Agent 引擎与 Orchestrator

- **目标**：从零实现 Agent 定义/版本/能力绑定/任务规划/工具选择/执行/记忆（闭合 G-04）。
- **数据**：`agent_definitions`、`agent_versions`、`agent_model_bindings`、`agent_tool_bindings`、`agent_knowledge_bindings`、`agent_capability_bindings`、`agent_executions`、`agent_memory_records`。
- **服务/接口/UI**：Agent domain service、Orchestrator（任务理解/计划生成/步骤状态/失败重试/预算）、模型调用经 Provider 层、工具调用必须经现有 `tool_run`/注册中心（二次权限校验）、审批经现有审批/执行控制；Agent API（`/api/v1/agents*`、`/agent-executions*`）；前端 Agent 中心页面（导航 03）。
- **约束**：Agent 不能绕过工具注册中心/权限/预算；不能直接 DB 写；知识库绑定在 P8 前只校验存在性并明确不可用，不造假检索；自然语言任务必须真实调用模型（P3/P4），无模型时明确不可用。
- **验收**：真实模型下执行简单任务：自然语言→计划→绑定的真实工具调用→结果/证据；未绑定/未授权工具拒绝；跨项目/观察方写拒绝；预算/取消/超时；记忆不泄漏敏感值；旧测试不回归。

### P6 — DAG 工作流中心升级

- **目标**：在既有引擎上扩展，不重写（ADR-005，闭合 G-05 及 G-20 相关工作流空表初始化策略由真实操作产生数据）。
- **模块**：`backend/services/workflow_engine.py`、`workflow_*` 表扩展、工作流 API（现有 13 操作兼容扩展）、前端 DAG 编辑器/运行监控（导航 04）。
- **能力**：条件分支、并行扇出、循环、子工作流、Agent/模型/工具/审批/开始/结束节点；节点级重试/超时/预算；局部重跑/结果对比；可视化图/节点详情/实时事件（先通过既有事件/轮询，P10 接统一事件）。
- **约束**：现有 `start/tool/approval/end` 节点行为/响应/测试不回归；新节点用真实服务，不 mock；不预置假 workflow 记录。
- **验收**：旧 4 节点回归（拓扑/环检测/冻结发布/审批/取消/超时/幂等/预算/事件）；新条件/并行/子流程/Agent 节点真实执行；循环有上限/取消；前端图编辑校验+运行详情；全量后端测试/前端 tsc/build。

### P7 — 工具与能力中心统一 + AI 开发工作台闭环

- **目标**：统一能力档案（闭合 G-06）并扩展工具类型（ADR-004）；落地 AI 开发工作台真实闭环（闭合 G-08 主体，预期在 P8 后可增强检索）。
- **数据**：`tool_versions`、`tool_dependencies`（`ToolDefinition` 复用 `attack_tools`，`ToolInvocation` 复用 `tool_execution_runs`）；`capability_profiles`、`capability_versions`、`capability_dependencies`、`capability_verifications`、`capability_invocations`、`capability_metrics`；`capability_catalog` 保留并标记 legacy 来源。
- **功能**：工具类型扩展（Python/Node.js/HTTP API/MCP 适配/内置/专业研究工具）与依赖检测、版本/参数 Schema；统一能力档案汇聚模型/Agent/工具/知识库/工作流/专业研究能力及验证/调用/指标；旧 `/api/v1/capabilities` 兼容迁移；AI 开发工作台：计划→Diff→人工确认→备份→应用→自动测试→结果展示→回滚。
- **约束**：15 态状态机/`tool_run`/`tool_state_events` 不重建；工具执行必须重新校验调用者权限；AI 改代码必须先生成计划与 Diff、确认后应用、可回滚、全链路审计/`run_id`；不直接改仓库生产代码而不留证据。
- **验收**：旧工具/能力端点与测试不回归；新类型工具真实注册/调用/健康/依赖检测；能力档案为唯一事实来源且旧数据映射完整；真实完成一个示例开发任务（计划→Diff→确认→应用→测试→回滚）；错误/无依赖/未就绪如实报错。

### P8 — 知识库与向量索引

- **目标**：从零实现知识库/文档/代码索引/Embedding/向量检索（闭合 G-07）。
- **数据**：`knowledge_bases`、`knowledge_documents`、`knowledge_document_versions`、`knowledge_chunks`、`knowledge_indexes`、`knowledge_retrievals`、`embedding_model_bindings`；向量索引/分块大内容独立存储不入 Git。
- **功能**：文档导入/版本/解析/分块；代码/项目知识库复用 `project_profile` 静态扫描作输入；Embedding 模型绑定（真实本地 Embedding 模型或 Provider）；向量存储选型（需实测后写 ADR）；检索/重排/引用/分数/延迟；索引重建/版本/失败重试；知识库 API/UI（导航 06）；Agent/工作台可绑定检索（带项目权限过滤）。
- **约束**：检索严格遵守项目权限；无 Embedding/索引模型时明确错误；不伪造向量/检索结果；不预置假知识记录。
- **验收**：真实文档索引与检索（带来源/分数/引用）；跨项目隔离测试；索引重建/切换/回滚；Embedding 模型不可用/空库/超大文件边界；旧测试不回归；前端 tsc/build。

### P9 — 专业研究能力包整理

- **目标**：把红蓝、靶场、目标分析、爬虫、内容匹配、设备测试、出口、载体、漏洞/逆向、风控/钱包等旧业务整理为专业研究能力包（ADR-011，改善 G-09）。
- **功能**：逐项盘点 41 项能力与 36 项映射（P0）；对每个能力包明确真实状态（REAL/PARTIAL/PREVIEW/INTERFACE_ONLY/UNAVAILABLE）与后端/API/工具依赖；补齐可真实落地的缺口（如必要后端服务或绑定现有工具/执行）；把能力包接入 P7 CapabilityProfile 与 P10 评估；前端归位到导航 08，preview 页面保持如实标注。
- **约束**：不删除旧模块/页面/数据；不把 preview 包装为 READY；不执行 13 个钱包裸 SQL；不删除钱包/风控历史页面；蓝方 0 表场景保持如实（可评估补后端或继续 preview）；测试载体中心不生成真实文件/链接（保持预览或经用户确认改变定位）。
- **验收**：能力包清单与 P0 映射一致；每项状态有代码/接口/数据/测试证据；保留旧路由/旧测试不回归；专业能力可被能力档案登记、调用（真实可用者）与评估；无假实现。

### P10 — 执行环境、可观测性与能力评估

- **目标**：补齐统一事件/追踪、真实隔离执行环境验证与能力评估中心（闭合 G-10、G-11、G-12 及 G-20 初始化策略）。
- **数据**：`observability_events`（统一事件）、`ai_execution_links`（如需关联旧执行表）、`evaluation_suites`、`evaluation_cases`、`evaluation_runs`、`evaluation_results`；旧事件表全部保留。
- **功能**：
  1. 统一事件生产接入（API/Provider/Agent/Tool/Knowledge/Workflow/Worker/审批/执行取消/评估）与 Event Envelope 字段/脱敏/trace 关联；Observability 查询 API 与前端实时事件/调用链视图（导航 01/09）；`development-monitor` 不合并。
  2. 环境真实验证：Docker/VM 隔离、Python/Node 运行环境、浏览器自动化；无环境时检测结果 `UNAVAILABLE`/`BLOCKED`，不伪造通过；执行预算/权限/审批用于 AI 任务。
  3. 评估中心：模型基准、Agent 成功率、工具调用成功率、DAG 完成率、知识检索准确度、代码测试通过率、失败案例/退化分析；真实运行评估并写 `evaluation_*` 与事件。
- **验收**：trace 跨模块串联（同一任务同一 `trace_id`，span/parent_span 正确）；脱敏测试（密码/Token/Secret 不入事件/日志）；真实隔离环境检测记录与未验证项说明；评估套件真实跑通并可复跑；旧事件表兼容不回归；前端 tsc/build；全量回归。

### P11 — 全平台集成验收

- **目标**：在真实环境验证完整平台，不新增主要功能（修复阻塞缺陷除外），形成可复跑交付证据。
- **范围**：端到端链路（本地模型/Provider → Agent/工作流 → 工具/知识库 → Worker → 结果/证据 → 观测/评估 → 前端）；旧红蓝专业功能回归；数据库迁移链/备份恢复/权限/安全（密钥未泄漏/Secret 不回显）；性能（并发/长任务/预算/取消）；前后端全量测试/构建；文档与目录/证据一致性检查。
- **验收**：形成 `LOCAL_AI_P11_ACCEPTANCE.md` + 证据 JSON；所有关键路径真机/真实数据跑通（无法验证项如实标注）；无未关闭 P0/P1 缺陷；用户按文档复跑关键验证通过；根目录/文档/命令可迁移。

### P12 — Windows 本地部署、升级与恢复

- **目标**：Windows 本地交付安装/启动/诊断/升级/备份/恢复（闭合 G-13），不依赖开发者本机路径。
- **功能**：环境检测（Python/Node/模型/存储/端口）；一键安装/启动/停止/诊断；数据库备份/恢复与迁移升级/回滚（基于 `backend/db/migrate.py` 扩展并保留既有 verify）；版本升级与回滚；最终用户操作文档/故障排查；凭据首次设置向导（生成随机 SECRET_KEY 写入本地 .env，不使用默认占位密钥）。
- **验收**：在干净 Windows（或隔离副本）按手册执行安装→启动→登录→真实模型测试→备份→升级→恢复→回滚；日志/诊断不含密钥；不删除旧数据；Windows 脚本真实可复跑；最终交付报告 `LOCAL_AI_P12_ACCEPTANCE.md`。

---

## 4. 阶段门禁与验收口径

### 4.1 通用门禁（每阶段完成时必须）

1. 阶段报告 `docs/status/LOCAL_AI_P{n}_ACCEPTANCE.md` 状态只能是 `IMPLEMENTED`（真实实现待集成）或 `VERIFIED`（满足全部验收条件且有实测证据）；不得跳过 `VERIFIED` 条件直接宣布。
2. 代码/迁移/文档/证据四同步；有迁移则副本 upgrade/downgrade/upgrade 往返 + 备份回滚记录；无假数据/空表占位。
3. 回归：后端核心测试通过、前端 tsc/build/测试通过（若前端有改动）；旧功能不回归。
4. 更新 `CURRENT_PROJECT_STATE.md`、`LOCAL_AI_EXECUTION_TRACKER.md`、`LOCAL_AI_P0_GAP_LIST.md`（缺口状态）、`docs/README.md`、`NEXT_DEVELOPMENT_ROADMAP.md`。
5. 安全：无新明文凭据/密钥进入仓库或文档；未批准不做不可逆操作；新接口权限/项目隔离/脱敏测试覆盖。

### 4.2 P1 验收标准（用户任务书 A–H，摘要）

- A 产品定位：README/docs README/PROJECT_DESCRIPTION/CURRENT_PROJECT_STATE/NEXT_DEVELOPMENT_ROADMAP 已统一新定位；旧红蓝重新归类未删除。
- B 领域架构：11 领域职责/实体/依赖完整；无竞争注册中心；新旧边界清楚；AI 数据模型与旧测试任务分离。
- C 数据库架构：逻辑实体/ER/项目隔离/版本/存储边界/迁移回滚/网络证据/13 SQL 方案齐全。
- D 权限：现有 RBAC 保留；AI 权限矩阵/项目授权/Agent 工具权限/Secret 边界完整；旧权限测试不回归。
- E 事件：Envelope、trace/span、旧表兼容、脱敏、development-monitor 定位完整。
- F API 与前端：API 合同、11 导航+二级页面、领域映射、状态一致、无未实现标 READY。
- G 工程质量：P0 文件/36 映射完整；P0 缺口同步；P1 自动检查通过；docs 索引无失效链接；无未批准删除/DB 变更；后端核心测试/前端 tsc+build 不回归。
- H 阶段边界：P2–P12 NOT_STARTED；不伪造能力；不清 Git 历史/不轮换密钥/不破坏数据库。

---

## 5. 风险与假设

| 风险 | 影响阶段 | 缓解 |
|---|---|---|
| 本机硬件/模型文件/llama.cpp 可用性未知 | P3/P4 | 阶段开始前实测环境；不可用则记录 BLOCKED，不伪造 |
| `SECRET_KEY` 仍为默认值/旧 token 在 Git 历史 | 全程（P4 前必须处理） | 按 `LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md` 请用户确认轮换；P4 前验证非弱密钥 |
| `development-monitor` 依赖被跟踪导致仓库大/操作慢 | P2/P12 | 用户确认后按 runbook 清索引；不删本地文件，不改历史除非书面确认 |
| P0 能力盘点存在大量 preview/无后端页面 | P2/P9 | 状态如实标注；P9 逐项决策，不包装 READY |
| 现有 `project_memberships` 为 0 行 | P2+ | 管理页面引导真实授权；测试创建项目成员验证隔离，不预置假业务数据 |
| 新领域表在 P3+ 才建，P1 设计可能与实现微调 | P3–P10 | 变更必须更新设计文档+ADR，不静默偏离 |
| 向量存储/Embedding 方案未定 | P8 | P8 开始前做技术选型与真实 POC，写 ADR 后再建表 |
| 阶段范围膨胀 | 全程 | 严守本计划阶段边界；每次完成后停下等用户确认下一阶段 |

---

## 6. 文档与证据产物规范

- 架构合同：`docs/architecture/LOCAL_AI_*.md`（P1 七份）；领域实施变更同步更新对应文档。
- 状态：`docs/status/LOCAL_AI_P{n}_BASELINE.md`（各阶段）、`LOCAL_AI_P{n}_ACCEPTANCE.md`、`LOCAL_AI_EXECUTION_TRACKER.md`、`LOCAL_AI_P0_GAP_LIST.md`、`LOCAL_AI_P1_DECISION_LOG.md`。
- 机器证据：`docs/status/evidence/local_ai_p{n}_*.json`（脱敏、可复跑、脚本生成；不手改）。
- 审计脚本：`scripts/audit/local_ai_p0_*.py`（保留）、`scripts/audit/local_ai_p1_architecture_check.py`（P1）、后续阶段按需新增，不破坏旧脚本。
- 历史文档：`docs/_archive/`（只读存档；迁移需用户确认）；阶段报告 9 份保留为历史。

（完）