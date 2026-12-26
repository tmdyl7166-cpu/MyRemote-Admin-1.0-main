# LOCAL_AI 平台总体架构（Platform Architecture）

- 文档编号：`ARCH-LOCAL-AI-001`
- 阶段：`TASK-LOCAL-AI-P1-001`（P1 架构合同）
- 版本：1.0（2026-12-26）
- 状态：**架构已定稿**；平台功能实现状态见各章节与 `docs/status/LOCAL_AI_EXECUTION_TRACKER.md`
- 关联：`LOCAL_AI_DOMAIN_MODEL.md` / `LOCAL_AI_DATABASE_DESIGN.md` / `LOCAL_AI_EVENT_CONTRACT.md` / `LOCAL_AI_PERMISSION_MATRIX.md` / `LOCAL_AI_API_CONTRACT.md` / `LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`

---

## 1. 产品定义

**正式名称**：`Local AI Development & Research Platform`（本地 AI 开发与专业研究平台）。  
**控制台名称**：`LOCAL AI CONTROL CENTER`。

**定义**：一个运行于用户本地环境的 AI 模型管理、智能体开发、工具调用、知识库管理、DAG 工作流编排、专业能力开发和执行监控平台。平台通过统一的模型调用层、Agent 引擎、工具注册中心、知识库、工作流引擎和执行系统，把不同的 AI 模型、工具及专业能力组织成**可配置、可组合、可验证**的任务系统。

**不是什么**：

- 不是单纯的 AI 聊天应用；
- 不是只显示任务状态的管理面板；
- 不是以红蓝攻防为产品主体的安全平台（旧红蓝/爬虫/漏洞/设备测试/靶场等保留为**专业研究能力包**）。

**产品能做什么（目标能力，按阶段交付）**：管理本地模型与模型服务；统一管理不同模型 Provider；创建、配置和调度 Agent；管理工具、依赖与调用权限；建立并验证统一 AI 能力档案；管理文档/代码/专业知识库；设计、执行和监控 DAG 工作流；管理 Worker 与本地执行环境；统一记录 AI 调用、任务执行与事件；评估模型、Agent、工具、知识库与工作流的实际能力。

**核心原则**：

1. 能力必须可验证：界面显示“支持某能力”时，必须能追溯到模型、工具、知识库、测试用例、最近执行和实际结果（P7 统一能力档案落地）。
2. 模型不直接拥有宿主机执行权限；Agent 不能绕过工具注册中心；Worker 受预算与权限约束；代码修改必须经过计划、Diff、确认、备份、应用、测试、回滚。
3. 复用既有底座（RBAC、项目隔离、任务队列、Worker、工具生命周期、工作流引擎、执行控制、审计、证据），不重建第二套平行系统。
4. 旧专业能力不删除，改为可配置、可安装、可调用、可评估的能力包。

---

## 2. 产品核心组成（目标架构）

| # | 组成 | 英文 | 目标职责 | 主要阶段 | 当前真实状态（2026-12-26） |
|---|---|---|---|---|---|
| 1 | 本地模型管理 | Model Management | 模型仓库、GGUF/文件、版本、运行实例、健康、测试、性能 | P3 | `NOT_EXIST`（仅 Settings 页 disabled 占位） |
| 2 | 统一模型调用 | AI Provider | Provider 注册/配置/健康/映射/统一调用/日志/路由 | P4 | `NOT_EXIST`（`ai_inference=NOT_IMPLEMENTED`） |
| 3 | 智能体管理 | Agent Management | Agent 定义/版本/模型·工具·知识库绑定/规划/记忆/执行 | P5 | `NOT_EXIST` |
| 4 | 工具注册和调用 | Tool Registry | 统一工具/版本/依赖/权限/调用；复用 15 态生命周期与统一执行 | P7 | 部分存在：`attack_tools` 39、15 态、9 适配器、`tool_run` 真实 |
| 5 | 统一能力管理 | Capability Registry | 统一 CapabilityProfile（模型/Agent/工具/知识库/工作流/专业能力）+ 验证+指标 | P7 | 仅有旧 `capability_catalog` 17 行（攻方能力）；AI 能力档案 `NOT_EXIST` |
| 6 | 知识库和索引 | Knowledge Engine | 文档/代码/项目知识库、分块、Embedding、向量索引、检索、重排、版本 | P8 | `NOT_EXIST`（仅有静态项目扫描 `project_profile`） |
| 7 | DAG 工作流 | Workflow Engine | 图定义、版本冻结发布、节点执行、审批、取消/超时；后续条件/并行/子工作流 | P6 | `PARTIAL`：可执行基础真实（4 节点），缺条件/并行/动态规划 |
| 8 | 任务执行和 Worker | Execution Runtime | 队列、Worker、节点、执行预算、取消/超时、证据、结果验证 | P10 | `PARTIAL`：队列/Worker/执行控制真实，隔离环境未验证 |
| 9 | 运行观测和事件追踪 | Observability | 统一 Event Envelope、trace_id/span_id、API/Provider/Agent/Tool/Knowledge/Workflow/Worker 事件 | P10 | `PARTIAL`：多套旧事件表 + Developer Center；缺统一 trace_id |
| 10 | 能力评估 | Evaluation | 基准测试、成功率、DAG 完成率、检索准确度、代码测试通过率、退化分析 | P10/P11 | `NOT_EXIST` |
| 11 | 专业研究能力 | Professional Research Capabilities | 红蓝对抗、爬虫、漏洞研究、逆向、风控、软件工程等能力包 | P9 | 部分真实：爬虫/目标分析/设备测试/靶场等；蓝方/载体仅界面 |

---

## 3. 总体分层架构

```mermaid
flowchart TB
  subgraph L1["体验层（Frontend · 11 个一级区域，P2 重构）"]
    UI["LOCAL AI CONTROL CENTER · React + Vite + Ant Design"]
  end

  subgraph L2["接入与身份层（现有底座，复用）"]
    GW["FastAPI /api/v1 · 路由兼容"]
    AUTH["Auth / RBAC / Project Scope · AuthzContext"]
    AUD["审计 audit_log · 请求观测 api_calls · X-Request-ID"]
  end

  subgraph L3["编排层（P5/P6 建设）"]
    ORC["AI Orchestrator · 任务理解 / 计划生成"]
    ROUTER["Model Router · 模型/Provider 选择"]
    SCHED["Agent / Workflow Scheduler"]
  end

  subgraph L4["领域服务层（独立演进，统一走服务接口）"]
    D_MODEL["Model Domain"]
    D_PROVIDER["Provider Domain"]
    D_AGENT["Agent Domain"]
    D_TOOL["Tool Domain（既有 attack_tools / lifecycle / adapters）"]
    D_CAP["Capability Domain（统一能力档案）"]
    D_KB["Knowledge Domain"]
    D_WF["Workflow Domain（既有 workflow_* + engine）"]
    D_EVAL["Evaluation Domain"]
  end

  subgraph L5["执行层（现有底座 + P10 扩展）"]
    Q["task_queue · workers · execution_nodes"]
    EXEC["tool_run · execution_control · process_control · worker-agent"]
    ISO["隔离执行环境 / 浏览器自动化（P10）"]
  end

  subgraph L6["数据与存储层"]
    RDB[("关系型数据库（SQLite 本地 / 目标 PostgreSQL）")]
    OBJ[("文件/对象存储：证据、模型文件、知识文档、索引文件（不入 Git）")]
    VEC[("向量索引（P8，不入 Git）")]
    EVT[("统一事件存储（P10，逻辑合同见 Event Contract）")]
  end

  subgraph X["横切能力（贯穿所有层）"]
    PERM["项目隔离 · 权限 · 审批"]
    EVID["Evidence · 可追溯 ID"]
    OBS["Observability · trace_id / span_id"]
    SEC["Secret 引用（credentials）"]
  end

  UI --> GW --> AUTH --> ORC
  ORC --> ROUTER --> D_PROVIDER
  ORC --> SCHED --> D_AGENT
  ORC --> D_WF
  SCHED --> D_CAP
  D_CAP --> D_TOOL
  D_CAP --> D_KB
  D_CAP --> D_MODEL
  D_TOOL --> Q
  D_AGENT --> Q
  D_WF --> Q
  D_KB --> Q
  Q --> EXEC --> ISO
  EXEC --> OBJ
  D_MODEL --> OBJ
  D_KB --> VEC
  D_KB --> OBJ
  D_WF --> RDB
  D_EVAL --> RDB
  D_AGENT --> RDB
  D_MODEL --> RDB
  D_PROVIDER --> RDB
  D_CAP --> RDB
  EXEC --> RDB
  L2 --> RDB
  EVT -.事件合同.-> X
  L1 -.展示/交互.-> L4
```

---

## 4. 十一个核心领域与依赖

| 编号 | 领域 | 核心职责 | 上游依赖 | 下游被谁使用 | 是否新建 |
|---|---|---|---|---|---|
| D01 | Identity & Project | 用户、角色、权限、项目、成员、资源授权、审计 | 无 | 全部领域 | 复用既有（`users`/`roles`/`permissions`/`project_memberships`/`test_campaigns`） |
| D02 | Model | 模型登记、文件、版本、能力、运行实例、健康、测试、性能 | D01、D09、D03（运行/调用） | D04/D06/D07/D11 | 新建（P3） |
| D03 | Provider | Provider 定义、配置、连接、健康、能力声明、模型映射、调用日志 | D01、D02、D09、凭据引用 | D04/D06/D09/D10 | 新建（P4） |
| D04 | Agent | Agent 定义/版本、绑定、记忆、执行 | D01、D02、D03、D05、D06、D07、D09 | D06/D08/D10/D11 | 新建（P5） |
| D05 | Tool | 工具定义/版本、依赖、权限、调用 | D01、D06、D09 | D04/D06/D08 | 扩展既有（`attack_tools`、15 态、适配器） |
| D06 | Capability | 统一能力档案、版本、依赖、验证、调用、指标 | D01、D02~D08 | D04/D08/D10/D11 | 迁移既有 `capability_catalog` + 新建（P7） |
| D07 | Knowledge | 知识库、文档/版本、分块、索引、检索、Embedding 绑定 | D01、D02、D09 | D04/D06/D10 | 新建（P8） |
| D08 | Workflow | DAG 定义/版本/运行/节点/审批/事件（现 4 节点；P6 扩展） | D01、D05、D09（未来 D04） | D06/D10/D11 | 扩展既有（`workflow_*`、`workflow_engine.py`） |
| D09 | Execution | 队列、Worker、节点、预算、进程、取消/超时、证据、结果验证 | D01、D05（工具执行器） | D02/D03/D04/D06/D07/D08 | 扩展既有（`task_queue`/`workers`/`execution_*`/`tool_run`） |
| D10 | Observability | 统一事件、trace、指标、运行观测 | 所有领域（只读事件） | D11、前端 | 扩展既有观测 + 统一合同（P10 实现） |
| D11 | Evaluation | 套件、用例、运行、结果、能力评估与退化 | D01、D02~D08、D10 | 管理/用户 | 新建（P10/P11） |

> 领域详细对象、生命周期与映射见 `LOCAL_AI_DOMAIN_MODEL.md`。核心注册中心唯一性：Tool 的唯一注册中心 = Tool Domain（现有 `attack_tools` + 生命周期）；Capability 的唯一事实来源 = Capability Domain `capability_profiles`（P7 落地，旧 `capability_catalog` 迁移后降级为来源适配器）；Model/Provider/Agent/Knowledge 各只有一个领域服务，不允许并行第二套注册中心。

---

## 5. 运行时架构（目标统一 AI 任务链路）

P1 只定义运行链路合同，**不实现 AI Orchestrator / Agent / Model Router**（P4/P5/P6 才实现）。

```text
用户请求
  ↓
API Gateway（FastAPI /api/v1）
  ↓
身份认证与项目权限校验（AuthzContext / ensure_project / scope_query）
  ↓
AI Orchestrator（任务理解与计划生成）
  ↓
Model Router（模型与 Provider 选择）
  ↓
Agent / Workflow Scheduler（Agent 执行或 DAG 调度）
  ↓
Capability Registry（能力存在性、依赖、版本与权限校验）
  ↓
Tool / Knowledge / Model（具体执行或检索）
  ↓
Task Queue（持久化派发）
  ↓
Worker（受预算、权限、租约约束）
  ↓
Result Validation（契约/状态/证据校验）
  ↓
Evidence / Result Storage（结果、证据、引用）
  ↓
Observability（事件、trace、指标；非阻塞）
  ↓
前端实时展示（真实 run_id / trace_id / 状态，禁止硬编码）
```

### 5.1 各环节输入、输出、失败状态与关联 ID

| 环节 | 输入 | 输出 | 典型失败状态 | 必须携带 ID |
|---|---|---|---|---|
| 用户请求 | 自然语言指令/结构化请求、`project_ref`、调用者身份 | 请求对象 | `BAD_REQUEST` | `trace_id`（API 入口生成/透传）、`span_id`（根 span） |
| API Gateway | HTTP 请求、Bearer/设备令牌 | 规范化请求、`trace_id`、响应 `X-Request-ID` | `401`、`422`、`429` | `trace_id`、`request_id`、`actor_id` |
| 身份与项目权限校验 | 令牌、`project_ref`、所需权限码 | `AuthzContext` + 项目范围 | `403`、`404`（无权按不存在处理） | `trace_id`、`actor_type=user/agent/worker`、`actor_id`、`project_ref` |
| AI Orchestrator | 目标、上下文、项目、权限、预算 | 计划 JSON（步骤/依赖/所需能力）或 DAG 草案；`plan_id`/`run_id` | `PLAN_FAILED`、`NEED_CLARIFICATION`、`NO_ELIGIBLE_MODEL` | `trace_id`、`run_id`、`span_id` |
| Model Router | 步骤要求、模型能力/健康、预算、Provider 可用性 | 选中的 Provider + ModelVersion + 参数 | `MODEL_UNAVAILABLE`、`PROVIDER_UNHEALTHY`、`BUDGET_EXCEEDED` | `trace_id`、`span_id`、`provider_request_id` |
| Agent / Workflow Scheduler | 计划/DAG、绑定关系、调度策略 | `agent_execution` 或 `workflow_run` + 节点运行记录 | `SCHEDULE_REJECTED`、`GRAPH_INVALID`、`WAITING_APPROVAL` | `trace_id`、`run_id`、`node_run_id`、`agent_execution_id` |
| Capability Registry | 能力 key/版本、所需工具/模型/知识库、调用者权限 | 已解析能力档案、依赖检查结果 | `CAPABILITY_NOT_READY`、`CAPABILITY_UNAUTHORIZED`、`CAPABILITY_DEPENDENCY_MISSING` | `trace_id`、`capability_ref`、`capability_version`、`span_id` |
| Tool / Knowledge / Model | 校验过的参数、凭据引用、上下文 | 结果摘要、证据引用、引用来源/分数、Token 用量 | `TOOL_FAILED`、`KNOWLEDGE_EMPTY`、`MODEL_ERROR`、`PROVIDER_ERROR` | `trace_id`、`span_id`、`parent_span_id`、`invocation_id`/`retrieval_id`/`provider_request_id` |
| Task Queue | 已授权的任务请求、优先级、预算 | 持久化任务、租约、`task_id` | `QUEUE_FULL`、`QUEUE_REJECTED` | `trace_id`、`task_id`、`project_ref` |
| Worker | 任务、租约、Worker 令牌、能力标签 | 领取确认、心跳、结果/证据、终态 | `WORKER_LOST`、`LEASE_EXPIRED`、`CANCELLED`、`TIMEOUT` | `trace_id`、`task_id`、`worker_id`、`execution_ref` |
| Result Validation | Worker 结果、输出 Schema、证据要求 | 校验通过/失败、规范化结果 | `VALIDATION_FAILED`、`EVIDENCE_MISSING` | `trace_id`、`run_id`、`evidence_ref` |
| Evidence / Result Storage | 结果、证据文件、哈希 | 不可变证据记录（双 SHA-256 习惯沿用） | `STORAGE_ERROR` | `trace_id`、`evidence_ref` |
| Observability | 各环节事件、指标、耗时 | 统一事件/指标、可查询时间线 | 不阻塞主流程；丢失可告警 | `trace_id`、`span_id`、`parent_span_id`、`source_system` |
| 前端展示 | 运行状态、节点/事件、结果、证据 | 渲染真实状态（禁止硬编码） | `UNAVAILABLE` 明确提示，不显示假数据 | `run_id`、`trace_id`、`run_ref` |

**同一用户任务**从 `用户请求 → Agent → Model Provider → Tool → Workflow → Worker → Evidence → Result` 使用**同一个 `trace_id`**；每个独立步骤可有自己的 `span_id`，父子步骤使用 `parent_span_id`（详见 `LOCAL_AI_EVENT_CONTRACT.md`）。

### 5.2 关键运行原则

1. **最小权限**：模型与 Agent 运行在受限上下文内，不直接访问数据库或任意 shell；所有工具调用经 Tool/Capability 校验与 D09 执行。
2. **统一审批**：需要人工确认的操作（代码应用、发布、高风险工具调用、工作流审批节点）必须经过现有审批/策略机制（`task_approvals`/`workflow_approvals`/Policy Engine 及后续扩展），不能只靠前端按钮。
3. **统一证据**：执行结果、模型请求摘要、工具调用参数摘要、DAG 节点输出均可追溯到 Evidence/Event，原始敏感内容按脱敏规则处理。
4. **预算与熔断**：Worker/模型调用受执行预算（现有 `execution_budgets` 三级预算思路）限制；失败可按策略重试或重新规划（P6/P10 落地）。
5. **审计**：所有写操作（创建/修改/发布/删除/授权/运行/审批）必须有权限检查、审计记录与错误处理。

---

## 6. 系统边界

### 6.1 平台核心 vs 专业研究能力包

| 边界 | 平台核心（本架构 11 领域） | 专业研究能力包（旧业务） |
|---|---|---|
| 产品定位 | 模型/Provider/Agent/工具/能力/知识库/DAG/执行/观测/评估 | 红蓝对抗、靶场、目标分析、设备测试、出口配置、爬虫、内容匹配、钱包/载体等 |
| 入口 | 新 11 区导航（P2 重构） | “08 专业研究能力”下的能力包（P9 整理） |
| 数据模型 | 新领域表（P3–P10 按需建） | 旧表保留（`test_campaigns`/`test_tasks`/`attack_tools`/`lab_*`/`range_*` 等） |
| 权限 | 统一 RBAC + 项目范围 + AI 资源授权矩阵（P7 落地） | 现有权限与项目成员关系；不扩大权限 |
| 可配置/可安装/可验证 | P7 统一能力档案接入 | 通过 CapabilityProfile 登记为专业能力；不删除旧模块 |

- **旧红蓝不再主导**首页、导航、权限模型和领域模型，但所有旧功能/数据/路由在 P1 均保留，不删除。
- `development-monitor/` 定位为**开发期辅助工具**（独立 FastAPI + WebSocket + SQLite + React），不是平台运行监控后端、不与主库合并、不重复任务队列、不拥有第二套模型注册中心；主平台 Observability API 向前端提供运行数据（见 `LOCAL_AI_EVENT_CONTRACT.md §8`）。

### 6.2 存储与安全边界

- 模型权重/GGUF/Embedding 索引/知识库文件/向量数据/密钥/运行日志/大型执行产物**不进 Git**，由受控本地存储路径承载；数据库中只存元数据、引用、哈希与版本信息。
- Provider Secret 不存普通业务表、不进日志、不经详情 API 回显；复用现有 `credentials` 凭据引用机制（`provider=env/file/windows_credential_manager/external`，仅保存引用）。
- 事件 payload 只保留必要摘要和受控资源引用，禁止密码/Token/私钥/API Secret/未脱敏认证头/不必要原始敏感输入。

---

## 7. 后端模块边界与目标目录

### 7.1 当前结构（实测，P1 不改代码）

```text
backend/
├── api/v1/            30 个路由文件（244 操作 / 206 路径），含旧业务 + 工作流/工具/队列/执行控制
├── core/              authz.py、rbac_catalog.py、config.py、security.py 等
├── db/                models.py（67 ORM 表）、session、migrate.py
├── services/          workflow_engine.py、tool_state.py、tool_lifecycle.py、tool_run.py、
│                      execution_control.py、task_queue.py、worker_runtime.py、
│                      project_profile/、tool_adapters/、crawler/、probes/、runners/ 等
├── developer_center/  API 注册/请求观测/审计（复用）
├── platform/ range/ redteam/   既有专业能力/平台目录
├── alembic/versions/  35 个迁移（0001→0035_execution_control）
└── tests/             48 个测试文件
```

### 7.2 目标结构（P2 之后逐步演进，**P1 不移动任何旧文件**）

```text
backend/
├── api/v1/                      现有文件全部保留兼容；新领域按路由新增
│   ├── models.py providers.py agents.py knowledge.py evaluations.py   （PLANNED：P3/P4/P5/P8/P10）
│   └── tools.py capabilities.py workflows.py executions.py ...         （已有，逐步扩展）
├── domains/                     （PLANNED 目标：新领域服务层）
│   ├── identity/ projects/ models/ providers/ agents/ tools/
│   ├── capabilities/ knowledge/ workflows/ execution/ observability/ evaluation/
├── services/                    现有服务继续存在，不重复实现；通过领域适配器调用
├── integrations/                （PLANNED）
│   ├── model_runtimes/          llama.cpp / GGUF 适配（P3）
│   ├── providers/               统一 Provider 适配（P4）
│   ├── vector_stores/           向量存储适配（P8）
│   └── tool_adapters/           现有 tool_adapters 后续迁移/复用（P7）
├── core/                        认证、授权、配置、安全（复用）
└── db/                          ORM、会话、迁移
```

**边界规则**：

1. 同一业务逻辑只能有一处实现：已有 `backend/services/*`（如 workflow_engine、task_queue、execution_control、tool_run）是唯一实现，`domains/` 下只做领域编排与适配，不复制第二套。
2. 路由层只做参数校验、权限上下文获取、调用 service/domain，不写复杂业务逻辑；ORM 模型不包含执行流程。
3. Agent/Worker 不得直接访问数据库绕过业务服务；所有领域服务必须在入口接收 `AuthzContext` 或明确的系统上下文并强制项目范围检查。
4. 旧 API 路由全部保留兼容（P1 不改任何路径/方法/响应语义）；新领域 API 使用 `/api/v1/` 前缀，合同见 `LOCAL_AI_API_CONTRACT.md`。
5. 迁移目录不批量搬移旧文件；新领域代码在 P3–P10 对应阶段新建，先服务后路由再页面。

---

## 8. 新旧模块关系（索引）

P0 的 36 项映射是唯一迁移矩阵：`docs/status/LOCAL_AI_P0_MIGRATION_MATRIX.md` / `evidence/local_ai_p0_migration_matrix.json`。分类统计保持：KEEP 4 / EXTEND 16 / MIGRATE 3 / MERGE 0 / RETIRE 1 / ISOLATE 12；NEW 5 项（本地模型中心、Provider 调用层、Agent 引擎、知识库、能力评估中心）。

| 类别 | 领域归属（P1 架构解释） | P1 动作 |
|---|---|---|
| KEEP | 审批策略、凭据管理、证据中心、前端基础外壳 | 架构上保持复用，不改实现 |
| EXTEND | Auth/RBAC/项目管理/Developer Center/Findings/Worker/工具生命周期/执行控制/工作流/能力目录/观测等 | 定义扩展边界与依赖，不动现有代码 |
| MIGRATE | `capability_catalog`、旧红蓝领域模型通用化、旧五区前端导航 | 明确唯一事实来源与新实体映射；P7/P2 实施 |
| ISOLATE | 红蓝/靶场/设备/爬虫/内容匹配/分析/出口/载体/蓝方/UDA-Manager/development-monitor | 归入“专业研究能力”能力包与开发辅助工具，不删不改 |
| RETIRE | 13 个钱包裸 SQL | 列为候选退役；P1 不删不执行，逐文件清单与建议见 `LOCAL_AI_P1_DECISION_LOG.md` ADR-014 |
| NEW | Model/Provider/Agent/Knowledge/Evaluation 领域 | P1 定义领域、实体、数据合同、接口约定；P3–P10 实现 |

---

## 9. 阶段交付与当前状态

| 阶段 | 交付目标 | 当前状态（本 P1 完成后） |
|---|---|---|
| P0 | 全仓代码审计和能力盘点 | `VERIFIED`（2026-12-26，8/8） |
| P1 | 产品定位与整体架构重构（本架构合同） | 见 `LOCAL_AI_P1_ACCEPTANCE.md`（执行完成并经检查通过后为 `VERIFIED`） |
| P2 | 前端整体重构（11 区导航/页面） | `NOT_STARTED` |
| P3 | 本地模型中心（llama.cpp / GGUF） | `NOT_STARTED` |
| P4 | AI Provider 与调用层 | `NOT_STARTED` |
| P5 | Agent 核心引擎 | `NOT_STARTED` |
| P6 | DAG 工作流升级 | `NOT_STARTED` |
| P7 | 工具与能力中心（统一能力档案） | `NOT_STARTED` |
| P8 | 知识库与索引 | `NOT_STARTED` |
| P9 | 专业研究能力 | `NOT_STARTED` |
| P10 | 执行环境与监控（统一事件/trace、隔离） | `NOT_STARTED` |
| P11 | 全平台集成验收 | `NOT_STARTED` |
| P12 | Windows 本地部署交付 | `NOT_STARTED` |

完整总计划见 `docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`；执行状态见 `docs/status/LOCAL_AI_EXECUTION_TRACKER.md`。

---

## 10. 架构约束（P2 起必须遵守的合同）

1. **不破坏现有代码约束**：`backend/db/models.py` 现有实体、`authz.py`、15 态生命周期、`tool_run`/`execution_control`、`workflow_engine`、`task_queue`/`worker_runtime`、`developer_center`、`project_profile` 全部保留。
2. **AI 数据不进旧表**：AI Project/Agent/Model/Knowledge/AI Execution 不得写入 `test_campaigns`、`test_tasks`、`attack_tools` 之外的旧业务语义；新领域按 `LOCAL_AI_DATABASE_DESIGN.md` 在对应阶段建表，通过 `project_ref`/`execution_ref`/`trace_id` 关联旧系统。
3. **一个注册中心**：工具走 Tool Domain（旧生命周期），能力走 Capability Domain（统一档案），模型/Provider/Agent/Knowledge 各自唯一领域服务；旧 `capability_catalog` 最终成为来源适配器，不是第二套能力中心。
4. **统一事件合同**：任何新模块产生的事件必须符合 `LOCAL_AI_EVENT_CONTRACT.md` 的 Envelope（含 `trace_id`、`span_id`、`source_system`、`project_ref`），同时保留旧事件表兼容关联；P10 前允许使用兼容包装，不允许私造另一套字段规范。
5. **权限不绕过**：新 AI 资源必须按 `LOCAL_AI_PERMISSION_MATRIX.md` 校验作用域与动作；Agent 权限是调用者权限 ∩ 绑定资源 ∩ 项目范围；Provider Secret 不回显。
6. **P1 边界**：不新增迁移、不建空表、不写假接口、不提前实现 P3–P12、不改前端导航页面、不清 Git 历史/不删文件/不轮换密钥。

---

## 11. 相关文档

| 文档 | 用途 |
|---|---|
| `LOCAL_AI_DOMAIN_MODEL.md` | 11 领域对象、生命周期、依赖、新旧实体映射 |
| `LOCAL_AI_DATABASE_DESIGN.md` | 逻辑实体、ER、存储类型、项目隔离、版本、迁移/回滚策略、`network_evidence` 与 13 SQL 决策 |
| `LOCAL_AI_EVENT_CONTRACT.md` | Event Envelope、trace/span、事件类型、旧事件表兼容、脱敏 |
| `LOCAL_AI_PERMISSION_MATRIX.md` | 资源 × 作用域 × 操作 × 角色矩阵、Agent/Secret/审批规则 |
| `LOCAL_AI_API_CONTRACT.md` | API 规范、错误码、分页、权限、审计、trace_id、未来端点规划 |
| `LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` | 11 个一级导航、二级页面、API 依赖、权限、状态、阶段 |
| `LOCAL_AI_P1_DECISION_LOG.md` | ADR-001～ADR-015 架构决策记录 |
| `docs/status/LOCAL_AI_P1_BASELINE.md` | P1 执行前基线 |

> 本文档是 LOCAL AI 平台架构的唯一正式说明；旧 `PROJECT_ARCHITECTURE.md` / `PROJECT_DESCRIPTION.md` 已同步重写为新定位，历史阶段定义保留在 git 历史与 `docs/reports/phases/`。

---

## P3-A 实施追加（2026-12-26，`TASK-LOCAL-AI-P3-001`）

- **本地模型中心（P3-A）**：新增 `backend/domains/models/`（存储/生命周期服务）、`backend/domains/model_runtimes/`（正式 `LlamaCppRuntimeAdapter` + 受控进程管理；Mock 仅测试注入）、`backend/api/v1/models.py`（23 端点）、5 张模型表/`0036_local_ai_models`（主库未迁移）、`frontend` `/models` 9 页真实 API 接入；架构详述见 `docs/architecture/LOCAL_AI_MODEL_ARCHITECTURE.md`。
- **依赖与硬件边界**：当前 Windows 10 主机无 llama-server/GGUF/GPU；P3-A 禁止自动下载与 Windows 阶段真实推理；真实运行时 POC `NOT_RUN`，运行验证 `RUNTIME_NOT_TESTED`，阶段状态 `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（非 `VERIFIED`）。
- **复用既有平台能力**：JWT/AuthzContext/RBAC（54 权限/112 角色权限）、审计、项目成员关系、统一 `apiRequest`、P2 导航/页面能力注册表；不建第二套 RBAC/任务队列/审计/执行控制。
- **未进入**：P4 Provider/Model Router、P5 Agent、P6 新 DAG 节点、P8 RAG/向量库等保持 `NOT_STARTED`；P3-A 完成后停止。证据：`docs/status/evidence/local_ai_p3_verification.json`、`local_ai_p3_runtime_poc.json`、`local_ai_p3_environment.json`。