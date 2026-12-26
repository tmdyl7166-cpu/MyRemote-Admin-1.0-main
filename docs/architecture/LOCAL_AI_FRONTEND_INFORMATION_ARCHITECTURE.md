# LOCAL_AI 前端信息架构（Frontend Information Architecture）

- 文档编号：`ARCH-LOCAL-AI-007`
- 阶段：`TASK-LOCAL-AI-P1-001`
- 版本：1.0（2026-12-26）
- 关联：`LOCAL_AI_PLATFORM_ARCHITECTURE.md` / `LOCAL_AI_API_CONTRACT.md` / `LOCAL_AI_PERMISSION_MATRIX.md` / `LOCAL_AI_DATABASE_DESIGN.md`
- 实测现状：`frontend/src/router/index.tsx` 68 条路由；`frontend/src/pages/` 61 个页面；`frontend/src/config/navigation.tsx` 62 个导航项（12 个 preview）；200 条 `apiRequest` 调用全部匹配后端（P0 证据 `local_ai_p0_frontend_inventory.json`）。
- **P1 只定义目标导航与页面结构，不修改路由/导航/页面代码；完整重构在 P2 执行。** 当前运行中的前端仍是旧“五工作区 + 观察方”导航，P2 之前下文“目标信息架构”不代表已上线。
- **P2 实施结果（2026-12-26）**：`TASK-LOCAL-AI-P2-001` 已按任务书 §三 落地 **12 个一级导航**（将 Provider 服务中心独立为 03，其余模块顺延；详见 §7 与 `docs/status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md`）。下文 §1–§6 为 P1 阶段原始 11 导航设计合同，保留作历史依据；当前运行导航/页面能力/旧路由映射以 `frontend/src/config/{navigationData,pageCapabilities,legacyRoutes}.ts` 与 `docs/status/evidence/local_ai_p2_frontend_audit.json` 为准。

---

## 1. 目标一级导航（LOCAL AI CONTROL CENTER）

| 编号 | 一级导航 | 功能目标 | 对应后端领域 | 当前状态 | 计划阶段 |
|---|---|---|---|---|---|
| 01 | AI 系统总览 | 运行状态、模型/服务/Worker/任务总览、资源监控、统一事件与调用链总览 | D10 Observability（+ 各领域状态聚合） | `PARTIAL` | P2（壳）+ P10（事件/资源） |
| 02 | 本地模型中心 | 模型仓库/GGUF 文件、llama.cpp 服务实例、加载/卸载、参数与上下文、路由、Embedding/Reranker、日志与性能 | D02 Model（+ D03 路由） | `PLANNED` | P3（+ P4 路由） |
| 03 | Agent 智能体中心 | Agent 创建/配置/角色/版本/能力绑定/规划/协作/运行状态/记忆 | D04 Agent | `PLANNED` | P5 |
| 04 | DAG 工作流中心 | 工作流模板、可视化 DAG 编辑器、节点/版本/并行/条件/子流程、实时执行图、节点详情/审批 | D08 Workflow | `PARTIAL` | P2（导航壳）/ P6（完整） |
| 05 | 工具与能力中心 | 工具注册/发现/生命周期/版本依赖/健康/执行记录 + 统一能力档案/能力验证/性能 | D05 Tool + D06 Capability | `PARTIAL` | P2（导航）/ P7（统一档案） |
| 06 | 知识库中心 | 文档/代码/项目/标准/研究资料/漏洞/爬虫规则知识库、向量索引、检索、版本管理 | D07 Knowledge | `PLANNED` | P8 |
| 07 | AI 开发工作台 | 自然语言开发任务、源码理解、分析/生成、修改计划与 Diff、确认/备份/应用/测试/回滚 | D04 Agent + D06 + D08 + D09（+ D07） | `PLANNED`（仅有项目扫描/执行控制基础件） | P2（导航）/ P7（闭环） |
| 08 | 专业研究能力 | 红蓝对抗、靶场、目标分析、爬虫、内容匹配、设备测试、出口、载体、漏洞/逆向、风控/钱包等能力包 | 专业研究能力包（旧业务域，ISOLATE） | `PARTIAL` | P2（归位）/ P9（整理） |
| 09 | 执行与实验环境 | 任务队列、Worker/执行节点、执行控制（预算/取消/超时）、本地/隔离/浏览器环境、执行器、结果与证据 | D09 Execution | `PARTIAL` | P2（导航）/ P10（隔离/扩展） |
| 10 | 能力评估中心 | 模型基准、Agent 成功率、工具调用成功率、DAG 完成率、检索准确度、代码测试通过率、失败案例/退化 | D11 Evaluation | `PLANNED` | P10/P11 |
| 11 | 系统管理中心 | 用户与权限、项目管理、资源管理、服务配置、系统日志、操作审计、备份恢复 | D01 Identity & Project（+ 平台配置） | `PARTIAL` | P2（收敛导航）；P12（备份恢复） |

---

## 2. 页面状态口径（全平台统一）

| 状态 | 含义 | 页面表现要求 |
|---|---|---|
| `REAL_IMPLEMENTED` | 有真实表/接口/后端逻辑/数据（前端真实绑定） | 可展示真实数据；标注 `Real · /api/v1/...`；禁止硬编码假数据 |
| `PARTIAL` | 部分真实，存在明确能力/数据缺口 | 展示真实已有部分；缺口明确可见（不把缺失包装为完成） |
| `INTERFACE_ONLY` | 只有页面/目录或接口声明，无真实后端业务对象 | 必须显示“仅界面/未接入/占位”；统计位显示 `—`；禁用会误导的执行按钮 |
| `PREVIEW` | 预览/窗口层（无数据源/无后端执行） | 顶部预览标识；不生成真实文件/链接；不伪造数据 |
| `PLANNED` | 仅有架构/计划，无页面/无接口 | 不在 P1/P2 前创建假页面；P2 导航可按需显示占位或隐藏，不得标“可用” |
| `UNAVAILABLE` | 环境不满足/未验证/被阻塞（如隔离环境、部分外部工具） | 明确显示不可用原因；不得用 mock 结果替代 |

**硬规则**：① 页面只展示/交互，业务规则在后端；② 页面状态必须来自真实 API；③ 不允许硬编码数字冒充系统状态；④ `PLANNED` 不得显示为 READY；⑤ 所有执行记录必须能追溯到后端真实 `run_id`（及 P10 后的 `trace_id`）；⑥ 需确认操作必须有确认流程（审批/二次确认+后端审批记录）。

---

## 3. 各一级导航详细定义

> “依赖 API”中标注 `现有` 为 P0 已实测存在的真实接口；标注 `PLANNED(P#)` 为尚未实现、P1 不注册不返回假数据的规划接口（完整合同见 `LOCAL_AI_API_CONTRACT.md` §7）。“数据来源”为真实表/存储或规划实体。

### 01 · AI 系统总览

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 总览仪表盘 | 系统状态、项目/任务/工具/工作流/模型/Agent 真实计数与待办 | `GET /api/v1/admin/dashboard`、`GET /api/v1/admin/system`、`GET /api/v1/status`、`GET /api/v1/developer-center/overview`（现有，管理员/观测）；后续聚合 `GET /api/v1/overview`（PLANNED） | D10 + 各领域聚合 | `audit_log`/`api_calls`/各领域表（真实计数） | SA 全局；项目成员按项目范围只读；observer 只读 | `PARTIAL`（现有控制中心/仪表盘真实，AI 指标缺） | P2 壳 / P10 聚合 |
| 服务与 Worker 状态 | Worker/节点/队列/任务队列/执行控制摘要 | `GET /api/v1/task-queue/summary`、`/api/v1/workers/summary`、`/api/v1/execution-nodes`、`/api/v1/executions/budgets`（现有） | D09 Execution | `workers`/`worker_events`/`execution_nodes`/`task_queue`/`execution_budgets` | SA / 项目成员只读项目范围；observer 只读 | `PARTIAL`（接口真实；AI 任务种类未接入） | P2/P10 |
| 资源监控 | CPU/RAM/磁盘/推理速度/GPU（可用时）资源指标 | `GET /api/v1/observability/metrics`（PLANNED P10） | D10 Observability | `observability_metrics`（PLANNED）；实际采集值 | SA / 项目成员只读；observer 只读 | `PLANNED` | P10 |
| 统一事件与调用链 | 按 `trace_id`/`run_id` 查看跨模块时间线、步骤耗时、错误摘要 | `GET /api/v1/observability/events`、`/api/v1/developer-center/calls`、`/call/{trace_id}`（PLANNED P10） | D10 | `api_calls`（现有）、`observability_events`（PLANNED）、旧事件表兼容 | 项目范围 READ；SA 全局；observer 只读 | `PLANNED`（现有 Developer Center 仅 API 观测，`PARTIAL`） | P10 |

### 02 · 本地模型中心

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 模型仓库（GGUF/制品） | 模型制品/版本列表、文件哈希/量化/上下文、导入登记（文件不上传进 Git） | `GET/POST /api/v1/models`（PLANNED P3）、`GET /api/v1/models/{ref}`（PLANNED） | D02 Model | `model_artifacts`/`model_versions`（PLANNED）+ 受控模型存储 | GLOBAL 元数据 READ；PROJECT 成员按范围；管理/创建需权限；observer 只读 | `PLANNED` | P3 |
| 模型服务管理（llama.cpp） | 加载/卸载实例、端口/运行状态、健康、启停 | `POST /api/v1/models/{version_ref}/instances`、`/instances/{ref}/start|stop`（PLANNED P3） | D02 Model | `model_instances`（PLANNED）+ ModelRuntime | EXECUTE/管理权限；SA 全局 | `PLANNED` | P3 |
| 模型参数与能力 | 模型参数（temperature/上下文/量化）、能力声明与验证结果 | `GET/PATCH /api/v1/models/{ref}`、`POST /api/v1/models/{ref}/test-runs`（PLANNED P3） | D02 Model | `model_capabilities`/`model_test_runs`（PLANNED） | 管理权限；observer 只读 | `PLANNED` | P3 |
| 模型路由 | Provider 模型映射与路由策略（默认模型/任务分配） | `GET /api/v1/providers`、`/providers/model-bindings`（PLANNED P4） | D03 Provider | `provider_model_bindings`（PLANNED） | 管理权限；observer 只读 | `PLANNED` | P4 |
| Embedding / Reranker 管理 | Embedding/Reranker 模型绑定、维度/状态/测试 | `GET /api/v1/models?capability=embedding` 等（PLANNED P3） | D02/D03 | `model_capabilities`/`embedding_model_bindings`（PLANNED） | 管理权限；observer 只读 | `PLANNED` | P3/P8 |
| 日志与性能测试 | 模型测试记录、延迟/吞吐/资源占用 | `GET /api/v1/models/{ref}/test-runs`（PLANNED P3） | D02 + D10 | `model_test_runs`（PLANNED）+ 事件 | 项目范围 READ；observer 只读 | `PLANNED` | P3 |

### 03 · Agent 智能体中心

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| Agent 列表与配置 | 列表/创建/编辑 Agent 定义（角色、可见性、所有者） | `GET/POST /api/v1/agents`、`PATCH /api/v1/agents/{ref}`（PLANNED P5） | D04 Agent | `agent_definitions`（PLANNED） | 项目成员 READ；管理权限写；observer 只读 | `PLANNED` | P5 |
| 专业角色与版本 | Agent 专业角色、版本冻结/发布、提示与策略 | `POST /api/v1/agents/{ref}/versions`、`/publish`（PLANNED P5） | D04 | `agent_versions`（PLANNED） | 管理/PUBLISH 权限；observer 只读 | `PLANNED` | P5 |
| 能力绑定 | 绑定模型/工具/知识库/能力档案并检查可用性 | `GET/PUT /api/v1/agents/{ref}/versions/{v}/bindings`（PLANNED P5） | D04 + D02/D05/D06/D07 | `agent_model_bindings`/`agent_tool_bindings`/`agent_knowledge_bindings`/`agent_capability_bindings` | 管理权限；依赖资源 READ；observer 只读 | `PLANNED` | P5 |
| 任务规划与运行 | 发起 Agent 执行、查看规划步骤/状态/预算/结果 | `POST /api/v1/agents/{ref}/executions`、`GET /api/v1/agent-executions/{ref}`（PLANNED P5） | D04 + D09 + D06 | `agent_executions`、`task_queue`、事件 | EXECUTE 权限 + 项目范围；observer 只读 | `PLANNED` | P5 |
| 协作与调度 | 多 Agent 协作/调度视图与运行状态 | 规划：`/api/v1/agent-executions` 筛选/编排（P5 后续） | D04/D08 | `agent_executions` + `workflow_runs` | 项目范围 READ；observer 只读 | `PLANNED` | P5 |
| 记忆与上下文 | 记忆摘要/引用/过期策略（不展示敏感原文） | `GET /api/v1/agent-executions/{ref}/memory`（PLANNED P5） | D04 | `agent_memory_records`（PLANNED） | 项目范围 READ；observer 只读 | `PLANNED` | P5 |

### 04 · DAG 工作流中心

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 工作流模板/列表 | 定义列表、版本、当前发布状态、创建草稿 | `GET/POST /api/v1/workflows`、`GET/PATCH /api/v1/workflows/{ref}`（现有） | D08 Workflow | `workflow_definitions`/`workflow_versions` | `task.*` + 项目范围；observer 只读 | `PARTIAL`（现有 `/range/workflows` 真实列表，模板库未建） | 现有 / P6 |
| 可视化 DAG 编辑器 | 节点/边拖拽、图校验、条件/并行/循环/子工作流/Agent 节点 | 现有图校验 + 新节点类型 `GET /api/v1/workflows/node-types`（现有 4 类；P6 扩展） | D08 | `workflow_versions.graph` | 创建/更新权限 + 项目范围；observer 不可见写操作 | `PLANNED`（当前仅 JSON 图编辑/校验） | P6 |
| 版本/发布/审批 | 版本冻结/发布、审批节点挂起与决策、幂等运行 | `POST /versions/{no}/freeze`、`./publish`、`/runs/{run}/approvals/{approval}`（现有）；新节点审批沿用 | D08 + D01 | `workflow_versions`/`workflow_approvals`/`audit_log` | `task.create/update` 冻结发布；`task.approve` 审批（非发起人） | `PARTIAL`（现有真实；新节点扩展待 P6） | P6 |
| 运行监控与节点详情 | 运行列表/详情、节点状态、耗时、工具调用 ref、重试/错误、取消、预算 | `GET /api/v1/workflows/runs`、`/runs/{ref}`、`/runs/{ref}/budget`、`POST /runs/{ref}/cancel`（现有） | D08 + D09 + D10 | `workflow_runs`/`workflow_node_runs`/`workflow_events`/`execution_budgets`/`tool_execution_runs` | 项目范围 READ；发起/取消需权限；observer 只读 | `PARTIAL`（真实运行/节点明细/tool_run_ref/审批/事件已有；模型/Agent/资源/重试详情 PLANNED P6） | P6 |
| 结果比较（局部重跑/对比） | 运行间结果对比、局部重新执行 | 规划 `/api/v1/workflows/runs/{ref}/compare`（PLANNED P6） | D08 | 运行/节点/证据结果 | 项目范围 READ/EXECUTE；observer 只读 | `PLANNED` | P6 |

### 05 · 工具与能力中心

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 工具注册与发现 | 工具台账、分组、本机真实探测、导入审查 | `GET /api/v1/tools`、`/tools/runners`、`GET/POST /api/v1/attack-tools`、`POST /attack-tools/detect`、`GET/POST /api/v1/tools/imports`（现有） | D05 Tool | `attack_tools`（39 行）/`test_tools`/`tool_imports` | `tool.read`；管理/探测 `tool.manage`；observer 只读 | `REAL_IMPLEMENTED`（现有工具台账/探测/导入真实） | 现有（P7 扩展通用工具类型） |
| 工具生命周期与健康 | 15 态状态机、合法迁移动作、状态事件、健康检查历史 | `GET /tools/state-machine`、`GET/POST /tools/{key}/state`、`GET/POST /tools/health-checks`、`GET /tools/lifecycle`（现有） | D05 | `attack_tools.lifecycle_state`/`tool_state_events`/`tool_health_checks` | 状态迁移按现有策略/管理权限；observer 只读 | `REAL_IMPLEMENTED` | 现有 / P7 |
| 工具执行记录 | 工具调用运行列表/详情、参数/结果摘要、证据、状态/错误 | `GET /api/v1/tools/runs`、`/tools/runs/{run_ref}`、`POST /tools/{key}/runs`（现有） | D05 + D09 | `tool_execution_runs`（7 行）/`evidence_records` | `execution.read` / `execution.run`；observer 只读 | `REAL_IMPLEMENTED` | 现有 / P7 |
| 统一能力档案 | 统一能力 Profile（模型/Agent/工具/知识库/工作流/专业能力）、依赖、Schema、状态、最近调用、性能/版本 | `GET /api/v1/capabilities`（现有旧目录，P7 迁移扩展）、`GET /api/v1/capabilities/{ref}`（现有旧路径，P7 扩展） | D06 Capability | `capability_catalog`（17 行 legacy）→ `capability_profiles` 等（PLANNED P7） | 项目范围 READ；管理/验证权限写；observer 只读 | `PARTIAL`（现有旧攻方能力目录真实；AI 统一档案 PLANNED） | P7 |
| 能力验证与指标 | 测试用例/验证结果/最近执行/成功率/耗时/资源 | `POST /api/v1/capabilities/{ref}/verifications`、`GET .../metrics`（PLANNED P7） | D06 + D09 + D10 | `capability_verifications`/`capability_invocations`/`capability_metrics`（PLANNED） | EXECUTE/VERIFY 权限；observer 只读 | `PLANNED` | P7 |
| 工具版本/依赖/Schema | 工具版本、依赖检测（Python/Node/二进制/服务）、参数 Schema | 规划 `/api/v1/tools/{key}/versions` 等（PLANNED P7） | D05 | `tool_versions`/`tool_dependencies`（PLANNED） | 管理权限；observer 只读 | `PLANNED` | P7 |

### 06 · 知识库中心

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 知识库列表/总览 | 全部知识库、类型、状态、文档/索引统计 | `GET/POST /api/v1/knowledge-bases`（PLANNED P8） | D07 Knowledge | `knowledge_bases`（PLANNED） | 项目成员 READ；observer 只读；管理写 | `PLANNED` | P8 |
| 文档知识库 | 文档导入/登记、版本、解析状态 | `GET/POST /knowledge-bases/{kb}/documents`（PLANNED P8） | D07 | `knowledge_documents`/`knowledge_document_versions` | 管理/更新权限；observer 只读 | `PLANNED` | P8 |
| 代码/项目知识库 | 项目源码索引（复用 project_profile 静态扫描作输入） | `POST /knowledge-bases/{kb}/indexes`（PLANNED P8）；现有 `GET/POST /api/v1/projects/{id}/profile`、`/source-scans`（基础输入） | D07 + 既有 project_profile | `project_profiles`/`project_source_scans`（现有）+ 知识库表 | 项目范围 READ/管理；observer 只读 | `PLANNED`（仅项目扫描基础件现有） | P8 |
| 技术标准/研究资料/漏洞知识/爬虫规则库 | 分类知识库管理（文档+版本+标签） | `GET/POST /knowledge-bases`（PLANNED P8） | D07 | `knowledge_bases`/`knowledge_documents` | 项目范围 READ；管理写 | `PLANNED` | P8 |
| 向量索引与检索 | 索引构建/重建状态、检索测试、引用来源/分数、延迟 | `POST /knowledge-bases/{kb}/indexes`、`POST .../retrievals`（PLANNED P8） | D07 + D09 + D02 | `knowledge_indexes`/`knowledge_chunks`/`knowledge_retrievals` + 向量存储（不入 Git） | EXECUTE/READ + 项目过滤；observer 只读 | `PLANNED` | P8 |
| 知识版本管理 | 文档版本/索引版本/Embedding 模型绑定与重建历史 | `GET /knowledge-bases/{kb}/versions`（PLANNED P8） | D07 | `knowledge_document_versions`/`knowledge_indexes`/`embedding_model_bindings` | READ；管理写 | `PLANNED` | P8 |

### 07 · AI 开发工作台

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 自然语言开发任务 | 输入任务目标/项目/分支范围，创建开发任务并查看计划 | 规划 `/api/v1/dev-tasks`（PLANNED P7）；由 Agent/Workflow 驱动 | D04/D08 | `agent_executions`/`workflow_runs`（PLANNED） | 项目成员 + 执行/审批；observer 只读 | `PLANNED` | P2/P7 |
| 项目源码理解 | 项目画像、技术栈、依赖/入口/模块/风险静态扫描 | 现有 `GET /api/v1/projects/{id}/profile`、`GET/POST /projects/{id}/source-scans`、`GET /projects/{id}/source-scans/{scan_ref}` | 既有 project_profile（EXTEND） | `project_profiles`/`project_source_scans`（现有，0 行） | 项目成员 READ；管理写；observer 只读 | `PARTIAL`（现有 ProjectProfilePage 真实；无 AI 理解） | P7 扩展 |
| 代码分析与生成 | 基于模型/知识库的分析、生成结果与引用 | 规划 `/api/v1/dev-tasks/{ref}/plan`、`/diff`（PLANNED P7） | D04/D02/D07 | `agent_executions`/`provider_requests` 摘要/知识检索 | 管理/执行权限；observer 只读 | `PLANNED` | P7 |
| 修改计划与 Diff 确认 | 计划 → Diff 展示 → 人工确认（审批）→ 再应用 | 规划 `/api/v1/dev-tasks/{ref}/diff`、`POST .../confirm`（PLANNED P7）；复用审批/审计 | D08/D09 + D01 | `workflow_approvals`/`audit_log` + 计划/Diff 记录（PLANNED） | EXECUTE + APPROVE（非发起人）；observer 不可写 | `PLANNED` | P7 |
| 自动测试与质量检查 | 运行测试/质量检查，展示真实结果与失败原因 | 规划 `/api/v1/dev-tasks/{ref}/checks`（PLANNED P7）；执行走 D09 | D09 + D06 | `tool_execution_runs`/`evidence_records`/测试结果（PLANNED） | 执行权限；observer 只读 | `PLANNED` | P7 |
| 构建/错误诊断 | 构建日志摘要、错误诊断与修复建议 | 规划 `/api/v1/dev-tasks/{ref}/diagnosis`（PLANNED P7） | D09 + D04 | 执行结果/证据/模型输出摘要 | 项目范围 READ；observer 只读 | `PLANNED` | P7 |
| 修改历史与回滚 | 修改历史、备份点、回滚（需确认/审批） | 规划 `/api/v1/dev-tasks/{ref}/history`、`POST .../rollback`（PLANNED P7） | D09 + D01 | 修改记录/备份引用/证据（PLANNED） | 权限 + 审批；observer 只读 | `PLANNED` | P7 |

### 08 · 专业研究能力

| 二级页面/能力包 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 红方测试（总览/活动台账/设备测试中心/信息获取/软件档案） | 红方总览、活动台账、设备测试（合成样本/同意优先）、12 类信息目录、跨平台软件档案 | 现有 `/api/v1/redteam/*`、`/redteam/activity-ledger`、`/redteam/info/capabilities` 等；现有页面 `/redteam/*` | 旧专业域（ISOLATE） | `lab_devices`/`lab_consents`/`lab_tasks`/`lab_events`/`info_capability_records` 等 | 既有 `redteam` 项目角色/权限 + 项目范围；observer 只读 | `REAL_IMPLEMENTED`（设备/台账/信息目录真实；部分软件档案未构建） | P9 归位到 08 |
| 蓝方防御工作台 | 资产/日志/告警/事件/规则/响应/验证/红蓝对照 8 区域窗口 | 现有页面 `/blueteam/*`；当前 0 张蓝方表、0 专用写接口；读 `/api/v1/platform/catalog` 声明 | 旧专业域（ISOLATE） | 无蓝方业务数据（窗口层） | 既有权限；observer 只读 | `PREVIEW`（8 区域窗口，无数据） | P9 评估补后端或保持 preview |
| 靶场与目标分析/爬虫/内容匹配 | 远程靶场目标/检查/授权/任务/证据/报告；目标分析执行；爬虫采集；图片/名称匹配 | 现有 `/api/v1/range/*`、`/analysis/*`、`/crawler/*`、`/content/*`、`/egress/*`；页面 `/range/*`、`/target-analysis`、`/crawler`、`/content-match`、`/egress` | 旧专业域（ISOLATE） | `range_targets`/`range_checks`/`analysis_runs`/`crawl_runs`/`content_jobs`/`content_matches`/`egress_profiles` | 既有项目角色/权限；observer 只读 | `PARTIAL`（大部分真实；靶场执行节点/隔离能力未齐） | P9 归位 |
| 测试载体中心（4 页面） | 载体生成向导、HTML 预览、载体记录、测试会话（均不生成真实文件/链接） | 无后端调用（0 表/0 专用接口） | 旧专业域（ISOLATE） | 无数据 | 导航 preview 标注；只读展示 | `PREVIEW`（4 页面，仅界面） | P9 评估 |
| 漏洞研究 / 逆向工程 / 金融风控与钱包分析 | 漏洞分析、逆向分析、区块链钱包分析等能力包入口 | 当前 `VulnerabilityAnalysisPage`/`BlockchainWalletPage` 无后端调用；`attack_tools` 相关工具台账可查（现有 `/attack-tools`） | 旧专业域（ISOLATE）/ 工具依赖 | 对应专业表（若存在）/工具台账；钱包 13 个 SQL 未纳管不执行 | 既有权限；observer 只读 | `INTERFACE_ONLY` / `UNAVAILABLE`（无独立后端） | P9 评估 |
| 观察方（跨工作区只读） | 全局总览/红蓝/证据报告只读视角 | 现有 `/api/v1/range/observer-summary`、既有只读接口 | 横切视图 | 既有各域只读数据 | observer 只读；后端强制只读中间件 | `REAL_IMPLEMENTED`（现有 5 页签只读；蓝方无数据如实不可判定） | P2 归入全局只读或 08 辅助 |

> 08 区的所有旧功能保留、绝不删除；P2 只做导航归位和 preview/不可用标注；P9 再做专业能力包整理（补后端/保持 preview/退役评估均需用户确认）。旧前端五工作区中“控制中心/工具调用中心”对应的通用能力迁入 01–07/09，旧红蓝/靶场等归入 08（当前 P2 前路由保持旧地址不变）。

### 09 · 执行与实验环境

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 任务队列 | 队列任务列表/详情/取消/重试/摘要 | 现有 `GET /api/v1/task-queue/jobs`、`/jobs/{ref}`、`POST .../cancel|retry`、`GET /task-queue/summary` | D09 Execution | `task_queue`（0 行）/`worker_events` 等 | 项目范围 READ；操作 `execution.*`/队列管理；observer 只读 | `REAL_IMPLEMENTED`（接口真实，主库 0 行、AI 任务未接入） | 现有 / P10 |
| Worker 与执行节点 | Worker/节点列表、注册、心跳、能力、令牌、事件 | 现有 `GET/POST /api/v1/workers`、`/workers/{ref}`、`/workers/{ref}/events`、`/execution-nodes*` | D09 | `workers`/`worker_events`/`execution_nodes`/`execution_node_events` | `node.read`/`node.manage` + 项目范围；observer 只读 | `REAL_IMPLEMENTED`（接口真实，主库 0 行） | 现有 / P10 |
| 执行控制与预算 | 预算（node/run/project）、进程台账、取消请求、超时、执行事件 | 现有 `GET/PUT /api/v1/executions/budgets`、`/executions/cancel`、`/cancel-requests`、`/processes`、`/events` | D09（0035） | `execution_budgets`/`execution_budget_usage`/`execution_processes`/`execution_cancel_requests`/`execution_control_events` | 项目范围 READ；管理/执行动作需权限；observer 只读 | `REAL_IMPLEMENTED`（0035 已有真实数据；AI Token 预算未接入） | 现有 / P10 |
| 本地执行环境（Python/Node.js） | 本地运行环境检测、版本、可用性、环境变量/隔离限制（不展示密钥） | 规划 `GET /api/v1/environments/runtime`（PLANNED P10）；现有 environments 接口仅测试环境登记 | D09 + D01 | 本地环境探测（运行时采集，不存密钥） | 项目范围 READ/管理；observer 只读 | `PLANNED` | P10 |
| 隔离测试环境 / 浏览器自动化 | Docker/VM 隔离、浏览器自动化执行器状态与可用性 | 规划 `/api/v1/environments/isolated`（PLANNED P10）；现有 `ENABLE_ISOLATED_EXECUTION=false` | D09 | 实际探测结果（Docker/VM/浏览器） | 管理权限；observer 只读 | `UNAVAILABLE`（未验证；P10 前禁止声称可用） | P10 |
| 研究任务执行器与结果证据 | 执行适配器/研究工具执行、结果证据下载/校验、报告 | 现有 `/api/v1/tools/runs`、`/api/v1/evidence`、`/evidence/{ref}/verify|download`、`/api/v1/reports` | D09 + D05 + 证据 | `tool_execution_runs`/`evidence_records`/`reports` | `evidence.read`/`report.read` + 项目范围；observer 只读 | `REAL_IMPLEMENTED`（现有证据/报告/工具执行真实） | 现有 / P10 扩展 |

### 10 · 能力评估中心

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 评估总览/套件 | 评估套件列表、目标领域、最近运行、通过率/退化概览 | `GET /api/v1/evaluations`（PLANNED P10/P11） | D11 Evaluation | `evaluation_suites`/`evaluation_runs`/`evaluation_results`（PLANNED） | 项目范围 READ；observer 只读 | `PLANNED` | P10/P11 |
| 模型基准测试 | 模型延迟/吞吐/资源/任务基准 | 规划 `/api/v1/evaluations/suites` + runs；数据来自 `model_test_runs`/`provider_requests` | D11 + D02/D03 | `evaluation_*` + `model_test_runs`/`provider_requests` | 执行需 EXECUTE；observer 只读 | `PLANNED` | P10/P11 |
| Agent/工具/DAG 成功率 | Agent 成功率、工具调用成功率、DAG 完成率 | 规划 `/api/v1/evaluations/runs`（PLANNED） | D11 + D04/D05/D08/D10 | `agent_executions`/`tool_execution_runs`/`workflow_runs`/统一事件 | 项目范围 READ；observer 只读 | `PLANNED` | P10/P11 |
| 知识检索准确度 / 代码测试通过率 | 检索准确率、代码测试通过率 | 规划 `/api/v1/evaluations/runs`；数据来自 `knowledge_retrievals`/工具/测试执行 | D11 + D07/D05/D09 | `knowledge_retrievals`/`tool_execution_runs`/`evidence_records` | 项目范围 READ；observer 只读 | `PLANNED` | P10/P11 |
| 失败案例与退化分析 | 失败用例、版本对比、退化趋势 | 规划 `/api/v1/evaluations/{run}/results`、`/compare`（PLANNED） | D11 + D10 | `evaluation_results`/事件 | 项目范围 READ；observer 只读 | `PLANNED` | P10/P11 |

### 11 · 系统管理中心

| 二级页面 | 页面职责 | 依赖 API | 后端领域 | 数据来源 | 权限（逻辑） | 当前状态 | 阶段 |
|---|---|---|---|---|---|---|---|
| 用户与权限 | 用户列表/创建/更新、角色/权限矩阵、项目成员分配 | 现有 `GET/POST /api/v1/admin/users`、`PATCH /admin/users/{username}`、`GET /admin/permissions`、`GET /admin/roles`、`GET/POST/PATCH /admin/members*`、`/admin/project-scope/*`；页面 `AccessControlPage`/`ProjectMembersPage` | D01 | `users`/`roles`/`permissions`/`role_permissions`/`user_roles`/`project_memberships` | 现有 `user.*`/`role.*`/`permission.*`/`project.manage_members`；SA 全局 | `REAL_IMPLEMENTED`（现有真实；`project_memberships` 0 行需管理员显式授权） | 现有 |
| 项目管理 | 项目列表/创建/编辑/授权范围/项目画像 | 现有 `GET/POST /api/v1/projects`、`GET/PUT/DELETE /projects/{id}`、`/projects/{id}/authorization*`、`/projects/{id}/profile` | D01 + project_profile | `test_campaigns`/`project_profiles` | 现有 `project.read/create/update` + 项目范围；observer 只读 | `REAL_IMPLEMENTED`（现有真实；`project_profiles` 0 行） | 现有 |
| 资源与服务配置 | 平台限制、凭据引用、服务/Provider 配置、模型路径配置 | 现有 `GET/PATCH /admin/limits`、`POST /admin/limits/reset`、`GET/POST /api/v1/credentials*`；Provider/模型配置 PLANNED P3/P4 | D01 + D02/D03 | `platform_limits`/`credentials`（引用，0 行）+ 配置表（PLANNED） | SA / 授权管理员；Secret 不回显 | `PARTIAL`（Settings 页当前无后端调用；限制/凭据接口真实） | P2/P3/P4 |
| 系统日志与操作审计 | API 调用、模块统计、审计查询 | 现有 `GET /api/v1/developer-center/overview|calls|audit|modules|endpoints`；`GET /api/v1/developer-center/project/*` | D10/D01 | `api_calls`（2765）/`audit_log`（13）/`api_endpoints`（185 旧快照） | `developer.center.read` / `audit.read`；SA/管理员；项目范围 | `REAL_IMPLEMENTED`（现有 Developer Center 真实；统一事件/项目追踪 PLANNED P10） | 现有 / P10 |
| 备份与恢复 | 数据库备份/恢复、迁移状态、系统诊断 | 规划 `/api/v1/system/backups`（PLANNED P12）；现有脚本 `backend/db/migrate.py` 自动备份/verify（非 HTTP） | D01/D09（P12 工具） | 备份文件（本地运行产物，不入 Git） | SA only | `PLANNED`（仅有迁移脚本备份能力） | P12 |

---

## 4. 当前前端现状与目标架构的映射（P2 执行清单）

| 当前旧导航工作区（`navigation.tsx`） | 目标归属 | 说明 |
|---|---|---|
| 01 开发与运维控制中心（控制中心总览、系统总览、项目管理、测试环境、账号与权限、授权与策略、攻防模式、全局任务、证据、报告、开发管理中心、平台结构、API 表、设置） | 01 AI 系统总览 / 09 执行与实验环境 / 11 系统管理中心 / 08 专业研究能力（授权与策略/攻防模式归 08） | 现有 15 项 control 导航拆分归位；`SettingsPage` 当前无后端调用，P2 如保留必须真实绑定或明确标注 PLANNED，不得继续作为“设置可用”展示 |
| 02 红方测试工作区（18 项，含载体 4） | 08 专业研究能力（红蓝对抗/目标分析/爬虫/设备等）+ 蓝方/载体 preview | 红蓝不再主导航；旧路由保留（P9 再评估） |
| 03 蓝方工作区（11 项，7 preview） | 08 专业研究能力（蓝方能力包，PREVIEW） | 0 张蓝方表/0 写接口；页面对应状态 `PREVIEW`，P9 再评估 |
| 04 工具调用中心（工具目录、能力中心、出口与证书） | 05 工具与能力中心（工具/能力）+ 08 专业研究能力（出口与证书） | 现有工具/能力页面真实；P2 归位，不重写后端 |
| 05 远程靶场（13 项） | 08 专业研究能力（靶场与目标） | 保留靶场功能与路由；不再是平台一级导航主体 |
| 观察方（1 项） | 08 专业研究能力辅助只读视角（或全局观察） | 只读边界不变 |

**P2 前端重构约束**：

1. 新导航 11 区按本文档生成（建议配置 `frontend/src/config/navigation.tsx` 替换旧五区配置）；保留旧路由 path 到新页面的重定向/兼容入口，不破坏现有链接与既有测试。
2. **不删除**任何旧页面/旧服务/旧测试；未实现新区的页面在 P2 只做导航壳/占位时必须标注 `PLANNED`，不能显示假数据或可点击的假执行。
3. 旧 `TestApplicationFactoryPage.tsx`（无引用页面）与 `SettingsPage.tsx`（无后端调用）在 P2 处理：归档/移除路由前确认；不得直接当已完成功能展示。
4. 前端服务层继续通过 `frontend/src/services/` 调用真实 API，禁止页面内散写 fetch；新 API 客户端等待对应阶段后端实现后再接入。
5. 当前 68 路由/61 页面/62 导航项/200 调用基线保留在 P0 证据；P2 完成时需更新 `docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md`（旧 IA）与 `docs/status/CURRENT_PROJECT_STATE.md` 数字并保留证据。

---

## 5. 页面权限与数据来源规则

- **权限**：前端隐藏菜单不构成安全边界；所有页面数据/操作由后端 `AuthzContext` 鉴权（见权限矩阵）。前端可按角色隐藏无权限操作，但后端必须独立拒绝（403/404）。
- **项目范围**：所有项目内页面（模型/Agent/知识库/工作流/执行/评估等）必须能明确当前 `project_ref`，数据请求带项目上下文；无项目选择时不展示跨项目聚合（除 SA 全局管理页）。
- **状态真实**：页面上每个 `StatCard`/列表/状态标签必须来自真实 API；空数据显示空态/0 或 `—`，不得填演示数字；未实现能力显示 `PLANNED`/`PREVIEW`/`UNAVAILABLE` 及原因。
- **证据/追踪**：执行详情必须展示真实 `run_ref`（及 P10 后 `trace_id`、`model_ref`/`agent_ref`/`tool_run_ref`/`node_run_id` 等），可跳转至对应详情；无数据时明确空态。
- **确认流程**：高风险操作（发布、审批、应用 Diff、删除、共享、执行未授权工具）必须有确认弹窗 + 后端审批/权限校验；前端确认不能替代后端。

---

## 6. 验收检查（P1 自动化）

- 本文档存在且包含 11 个一级导航标题（01 AI 系统总览 … 11 系统管理中心）与 6 个状态枚举（REAL_IMPLEMENTED/PARTIAL/INTERFACE_ONLY/PREVIEW/PLANNED/UNAVAILABLE）。
- 每个一级导航至少包含一个二级页面行、依赖 API/领域/数据来源/权限/当前状态/计划阶段列。
- 明确 P1 不改前端代码、P2 才实施；检查 `frontend/` 相对 `8831e4e` 未修改。
- 旧页面/旧路由未删除（61 页面/68 路由仍在，由 P0 证据 + 现有前端代码校验）。

---

## 7. P2 实施结果与口径对齐（2026-12-26，12 个一级导航）

P2 任务书 `TASK-LOCAL-AI-P2-001` §三 要求 12 个一级导航；相比 P1 11 导航设计，**Provider 服务中心独立为一级模块 03**，Agent 及之后模块编号顺延，内容与 P1 目标一致。P2 真实落地如下（源码与 JSON 证据为准）：

| 编号 | P2 一级导航 | 路由 | 状态 | 二级数 | 说明 |
|---|---|---|---|---:|---|
| 01 | AI 系统总览 | `/ai-overview` | `PARTIAL` | 6 | 真实工具/工作流/任务/队列/Worker 聚合；模型/Provider/Agent/资源未接入显示“尚未接入” |
| 02 | 本地模型中心 | `/models` | `INTERFACE_ONLY` | 9 | 总览入口 `INTERFACE_ONLY` + 8 子页 `PLANNED`；后端 `/models*` 不存在（P3） |
| 03 | Provider 服务中心 | `/providers` | `INTERFACE_ONLY` | 8 | 总览入口 + 7 子页 `PLANNED`；后端 `/providers*` 不存在（P4）；凭据页只在 12 系统管理，只读脱敏 |
| 04 | Agent 智能体中心 | `/agents` | `INTERFACE_ONLY` | 10 | 总览入口 + 9 子页 `PLANNED`；后端 `/agents*` 不存在（P5） |
| 05 | DAG 工作流中心 | `/workflows` | `PARTIAL` | 8 | 复用真实 `RangeWorkflowsPage`/Workflow API；节点目录真实展示当前 4 类节点，未来节点标 `PLANNED · 尚未支持执行`（P6） |
| 06 | 工具与能力中心 | `/capabilities` | `PARTIAL` | 11 | 复用 `ToolRegistryPage`/`ToolLifecyclePage`/`CapabilityCenterPage`；能力组合/验证等 5 子页 `PLANNED`（P7） |
| 07 | 知识库中心 | `/knowledge` | `INTERFACE_ONLY` | 10 | 总览入口 + 9 子页 `PLANNED`；后端 `/knowledge-bases*` 不存在（P8） |
| 08 | AI 开发工作台 | `/ai-workbench` | `PARTIAL` | 11 | 整合真实项目/任务/仓库画像；生成/修改/Agent 协作等 9 子页 `PLANNED`（P7） |
| 09 | 专业研究能力 | `/research` | `PARTIAL` | 10 | 9 个研究分类；44 个旧专业研究页面全部归位复用，原 API 保留；安全约束不变（P9） |
| 10 | 执行与实验环境 | `/execution` | `PARTIAL` | 14 | 复用队列/Worker/节点/环境/执行控制/审批/证据/报告；不改第二套调度；沙箱 `PLANNED`（P10） |
| 11 | 能力评估中心 | `/evaluations` | `INTERFACE_ONLY` | 9 | 总览入口 + 8 子页 `PLANNED`；后端 `/evaluations*` 不存在（P10） |
| 12 | 系统管理中心 | `/system` | `PARTIAL` | 14 | 用户/角色/权限/项目/成员/凭据/设置/审计/安全策略/健康/Developer Center/平台/API 矩阵/维护；10 个管理员页 `adminOnly` |

**P2 实施口径**：
- 页面能力注册 **170**（169 受保护 + 1 公开 `/login`）：`REAL_IMPLEMENTED` 51 / `PARTIAL` 37 / `INTERFACE_ONLY` 25 / `PLANNED` 57；所有 `PLANNED` 用统一 `PlannedModulePage`，`allowOperations=false`、`backendApis=[]`。
- 二级导航 **121**，统一由 `navigationData.ts` 派生；旧 **65** 个唯一受保护路由全部兼容（64 重定向 + 1 原位保留 `/capabilities`）。
- 统一状态 6 态功能状态 + 9 态 `UnifiedStatus`（`READY/RUNNING/STOPPED/FAILED/DEGRADED/NOT_CONFIGURED/NOT_IMPLEMENTED/PLANNED/PERMISSION_DENIED`）；不改写后端状态原值。
- 详细清单/审计/测试/验收：`docs/status/LOCAL_AI_P2_ROUTE_INVENTORY.md`、`LOCAL_AI_P2_PAGE_INVENTORY.md`、`LOCAL_AI_P2_MIGRATION_REPORT.md`、`LOCAL_AI_P2_PERMISSION_VALIDATION.md`、`LOCAL_AI_P2_API_MAPPING.md`、`LOCAL_AI_P2_TEST_REPORT.md`、`LOCAL_AI_P2_ACCEPTANCE_REPORT.md`、`docs/status/evidence/local_ai_p2_frontend_audit.json`。
- 状态数字与阶段口径以 `docs/status/CURRENT_PROJECT_STATE.md` 与 `docs/status/LOCAL_AI_EXECUTION_TRACKER.md` 为准；P3–P12 仍 `NOT_STARTED`。

（完）