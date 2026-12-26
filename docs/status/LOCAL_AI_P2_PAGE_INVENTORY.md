# LOCAL_AI P2 页面清单（LOCAL_AI_P2_PAGE_INVENTORY）

- 任务：`TASK-LOCAL-AI-P2-001`
- 阶段：P2
- 状态：`VERIFIED`
- 口径日期：2026-12-26（UTC+8）
- 页面能力注册表：`frontend/src/config/pageCapabilities.ts`（`PAGE_CAPABILITIES` 170 条）
- 机器证据：`docs/status/evidence/local_ai_p2_frontend_audit.json` → `page_capabilities`
- 旧基线对照（只读）：`docs/status/evidence/local_ai_p0_frontend_inventory.json`（旧 61 页面文件 / 68 路由 / 62 导航）

---

## 1. 页面能力注册表字段（P2-04）

每条页面能力包含以下字段（TypeScript 类型 `PageCapability`）：

| 字段 | 含义 | 来源/约束 |
|---|---|---|
| `id` | 页面能力唯一 ID | 全局唯一；审计 `duplicate_ids=[]` |
| `route` | 路由模式（支持 `:param`） | 全局唯一；`duplicate_routes=[]` |
| `moduleId` / `moduleLabel` | 所属一级模块 | 12 模块之一，或公开页 `auth`；审计 `unknown_module_refs=[]` |
| `title` | 页面标题 | 页头、面包屑、能力卡展示 |
| `businessDescription` | 业务说明 | 说明页面在平台中的职责 |
| `featureStatus` | 真实功能状态 | 6 态之一：`REAL_IMPLEMENTED` / `PARTIAL` / `INTERFACE_ONLY` / `PLANNED` / `DISABLED` / `BLOCKED` |
| `dataSources[]` | 数据来源描述 | `name` / `kind` / `endpoint`（仅声明，不伪造数据） |
| `permission` / `adminOnly` | 所需权限 | `authenticated`（159）/ `admin`（10）/ `public`（1） |
| `backendApis[]` | 已接入的真实后端 API | 与 `frontend/src/services`、既有后端对齐 |
| `plannedApis[]` | 后续阶段规划 API（缺口声明） | 只展示为“规划”，P2 不请求、不绑定按钮 |
| `dependencies[]` | 依赖的后续阶段 | 如 `P3`、`P4`、`P5`、`P6`、`P7`、`P8`、`P10` |
| `allowOperations` | 是否允许执行写操作 | 所有 `PLANNED`（57）与 `INTERFACE_ONLY`（25）均为 `false` |
| `projectScoped` | 是否受当前项目上下文约束 | 项目选择器/请求作用域使用 |
| `navVisible` | 是否在导航中可见 | 动态详情页等可为 `false` |
| `component` | 实际 React 组件名 | 必须存在对应页面文件或共享组件 |
| `emptyState` | 空状态说明 | 统一空状态文案 |
| `plannedFeatures[]` / `entityFields[]` | 规划能力范围 / 字段与信息结构 | 仅作规划说明，不代表已可用 |
| `legacyRoutes[]` | 对应旧路由 | 与 `legacyRoutes.ts` 对照 |

路由 / 菜单 / 面包屑 / 页面标题 / 导航搜索全部从同一份导航配置与能力注册表派生，不维护互相冲突的菜单定义。

---

## 2. 页面总量与状态分布（实测）

| 指标 | 数值 | 说明 |
|---|---:|---|
| 页面能力注册总数 | **170** | 169 受保护 + 1 公开 `/login` |
| `REAL_IMPLEMENTED` | **51** | 已有真实后端 API 且页面真实使用（含公开登录页 1 个） |
| `PARTIAL` | **37** | 页面/API 真实但能力范围或后续扩展未完整 |
| `INTERFACE_ONLY` | **25** | 总览级入口页（统一 `PlannedModulePage` 或既有只读占位页） |
| `PLANNED` | **57** | 全部由 `PlannedModulePage` 渲染，`allowOperations=false`、`backendApis=[]` |
| `DISABLED` / `BLOCKED` | 0 / 0 | P2 未登记禁用/阻塞页面 |
| 允许写操作（`allowOperations=true`） | 59 | 全部为既有真实/部分实现的页面；沿用既有后端授权（44 REAL + 15 PARTIAL） |
| 不允许操作 | 111 | 57 PLANNED + 25 INTERFACE_ONLY + 22 PARTIAL + 7 REAL（只读聚合/兼容页） |
| `frontend/src/pages/*.tsx` 页面文件 | **74** | 能力注册表引用 75 个不同组件（含共享组件 `PlannedModulePage` 不在 `pages/`） |
| 缺失组件文件 / 孤儿页面文件 | 0 / 0 | 审计 `missing_component_files=[]`、`orphan_page_files=[]` |
| 页面 ID / 路由重复 | 0 / 0 | 审计 `duplicate_ids=[]`、`duplicate_routes=[]` |

### 2.1 按模块分布（来自 `page_capabilities.by_module` 与页面清单）

| 模块 ID | 总数 | REAL | PARTIAL | INTERFACE_ONLY | PLANNED |
|---|---:|---:|---:|---:|---:|
| `ai-overview` | 8 | 0 | 7 | 1 | 0 |
| `models` | 9 | 0 | 0 | 1 | 8 |
| `providers` | 8 | 0 | 0 | 1 | 7 |
| `agents` | 10 | 0 | 0 | 1 | 9 |
| `workflows` | 8 | 0 | 8 | 0 | 0 |
| `capabilities` | 11 | 5 | 1 | 0 | 5 |
| `knowledge` | 10 | 0 | 0 | 1 | 9 |
| `ai-workbench` | 12 | 0 | 3 | 0 | 9 |
| `research` | 55 | 23 | 13 | 19 | 0 |
| `execution` | 14 | 11 | 2 | 0 | 1 |
| `evaluations` | 9 | 0 | 0 | 1 | 8 |
| `system` | 15 | 11 | 3 | 0 | 1 |
| `auth`（公开 `/login`） | 1 | 1 | 0 | 0 | 0 |
| **合计** | **170** | **51** | **37** | **25** | **57** |

> 真实功能整合口径：`REAL_IMPLEMENTED 51 + PARTIAL 37 = 88` 个已有真实/部分真实页面（含 `/login` 1 个）；其余 `INTERFACE_ONLY 25 + PLANNED 57 = 82` 个均为后续阶段入口，不伪装已运行。

---

## 3. 本阶段新增/重构的主要前端页面与组件

### 3.1 新增页面（`frontend/src/pages/`，13 个）

| 页面文件 | 主要路由 | 状态 | 说明 |
|---|---|---|---|
| `AiOverviewPage.tsx` | `/ai-overview` 及其 5 个已接入子页 | `PARTIAL` | 平台真实运行总览：工具/工作流/任务/队列/Worker 真实计数；模型/Provider/Agent/资源缺口显示“尚未接入”；可选管理员聚合 |
| `AiWorkbenchHomePage.tsx` | `/ai-workbench` | `PARTIAL` | 工作台首页：复用项目列表、任务入口、仓库画像入口；不请求模型/Agent 执行接口 |
| `CapabilitiesOverviewPage.tsx` | `/capabilities`（原位保留旧路径） | `PARTIAL` | 工具与能力中心总览：区分工具（可调用执行单元）与能力（可复用功能组合），提供真实工具/能力/生命周期入口 |
| `CredentialsPage.tsx` | `/system/credentials` | `PARTIAL` | Provider 凭据管理：只显示脱敏状态，不输出完整凭据引用/密钥；仅 `GET /credentials` 与 `GET /credentials/{id}/availability` |
| `ExecutionControlPage.tsx` | `/execution/budgets`、`/execution/logs` | `PARTIAL` | 复用现有执行控制/预算/日志接口，保留原真实能力 |
| `ExecutionOverviewPage.tsx` | `/execution` | `PARTIAL` | 执行与实验环境总览：队列/Worker/任务/执行控制真实聚合 |
| `ExecutionResultsPage.tsx` | `/execution/results` | `PARTIAL` | 执行结果/证据/报告统一入口 |
| `RepositoryAnalysisPage.tsx` | `/ai-workbench/repository-analysis` | `PARTIAL` | 仓库分析入口：展示真实项目列表并链接到项目仓库画像 |
| `ResearchCenterPage.tsx` | `/research` | `PARTIAL` | 9 个专业研究分类入口与旧模块迁移归位统计 |
| `ResearchCategoryPage.tsx` | `/research/<category>` 9 条 | `PARTIAL` / `INTERFACE_ONLY` | 按分类聚合旧页面入口；无真实业务的分类明确 `INTERFACE_ONLY` |
| `SystemCenterPage.tsx` | `/system` | `PARTIAL` | 系统管理中心总览（管理员聚合真实接口 + 非管理员不请求 `/admin/*`） |
| `SystemHealthPage.tsx` | `/system/health` | `PARTIAL` | 系统健康页（`/health` / 管理员系统状态） |
| `WorkflowNodeCatalogPage.tsx` | `/workflows/node-config` | `PARTIAL` | 调用真实 `GET /workflows/node-types` 展示当前支持 `start/tool/approval/end`；其余未来节点明确标 `PLANNED · 尚未支持执行` |

### 3.2 新增/重构共享组件、上下文与配置

| 文件 | 作用 |
|---|---|
| `components/PlannedModulePage.tsx` | 57 个 `PLANNED` 页面与 6 个模块/资源总览 `INTERFACE_ONLY` 的统一入口骨架；读能力注册表展示真实状态、缺口 API、依赖阶段，按钮禁用不可操作 |
| `components/UnifiedStatusTag.tsx` | 6 态功能标签 + 9 态统一状态标签（`READY` / `RUNNING` / `STOPPED` / `FAILED` / `DEGRADED` / `NOT_CONFIGURED` / `NOT_IMPLEMENTED` / `PLANNED` / `PERMISSION_DENIED`） |
| `components/PageStates.tsx` | 统一加载、空状态、错误、状态提示 |
| `contexts/ThemeContext.tsx` | 默认深色主题 + `html[data-theme='light']` 切换，兼容原主题配置 |
| `contexts/ProjectContext.tsx` | 当前项目上下文（`art_current_project`），供顶部项目选择器与项目作用域请求使用 |
| `config/status.ts` | 6 态/9 态枚举与 `mapBackendStatus`（不改写后端原始值）；`unifiedStatusOfFeature` |
| `config/navigationData.ts` / `navigation.tsx` | 12 一级 + 121 二级唯一配置及派生（`PRIMARY_NAV`、`ALL_NAV_ITEMS`、`findNavByPath`、`buildBreadcrumbs`、`filterNavForUser`、`searchNavigation`） |
| `config/pageCapabilities.ts` | 170 页面能力 + `findPageCapability`、`matchRoutePattern`、`PROTECTED_PAGE_CAPABILITIES` |
| `config/legacyRoutes.ts` | 64 条旧路由重定向 + 1 条原位保留 + `buildLegacyTarget`、`withPreservedSearch` |
| `config/researchCategories.ts` | 9 个专业研究分类 |
| `services/credentials.ts` | 凭据只读脱敏类型/接口封装（不写不暴露完整引用） |

### 3.3 旧页面保留与复用

- 旧 `frontend/src/pages/*.tsx` **未删除任何文件**；P0 61 个页面文件全部保留，并新增 13 个页面文件，共 74 个。
- `TestApplicationFactoryPage.tsx` 在旧路由未登记，P2 登记到 `/research/automation-testing/app-factory`，状态 `INTERFACE_ONLY`（使用统一规划边界，不接假后端；旧文件保留不删）。
- `SettingsPage.tsx` 归入 `/system/settings`（`PARTIAL`，`allowOperations=false`，仅保留其真实 `GET /health` 调用；无后端设置接口不伪造）。
- 共享组件页（多路由视图）：`RangeWorkflowsPage`（7 路由）、`BlueTeamAreaPage`（7 路由，蓝方 8 区域中 7 个；`logs` 由 `BlueTeamLogsPage`）、`TaskQueuePage`（3）、`AccessControlPage`（3）、`ToolRegistryPage`（2）、`ToolLifecyclePage`（2）、`PolicyPage`（2）、`DeveloperCenterPage`（2）、`ExecutionControlPage`（2）、`ResearchCategoryPage`（9）、`AiOverviewPage`（5）、`PlannedModulePage`（63：57 PLANNED + 6 INTERFACE_ONLY）。

---

## 4. 页面状态边界（审计已核实）

1. **PLANNED（57）**：全部 `component=PlannedModulePage`、`allowOperations=false`、`backendApis=[]`；`planned_with_ops=[]`、`planned_with_backend=[]`、`planned_non_stub=[]`。
2. **INTERFACE_ONLY（25）**：全部 `allowOperations=false`；无可用写操作或假执行按钮。其中 7 个既有只读 `BlueTeamAreaPage` 仅声明 GET API（`GET /api/v1/platform/approval-policy`、`GET /api/v1/redteam/activity-ledger`），属于既有真实只读行为例外，不构成写操作。
3. **项目作用域**：`projectScoped` 页面与现有 `ProjectContext` / 顶部项目选择器配合；旧 `/projects/:id` 重定向保留 id 与 `art_current_project`（`p2Routing.test.tsx` 验证）。
4. **管理员页面（10）**：`/system`、`/system/users`、`/system/roles`、`/system/permissions`、`/system/project-members`、`/system/credentials`、`/system/audit`、`/system/health`、`/system/developer-center`、`/system/maintenance` 均为 `permission='admin'`、`adminOnly=true`；与 10 个管理员导航项一一对应。
5. **公开页面（1）**：仅 `/login`（`auth-login`，`permission='public'`），不计入 12 模块。

---

## 5. 全量页面能力清单（170 条，由审计 JSON 原样生成）

> 下表为 `local_ai_p2_frontend_audit.json` → `page_capabilities.pages` 的完整清单（`ID`、路由、模块、标题、状态、组件、权限、允许操作、项目作用域、导航可见、后端 API 数、规划 API 数、旧路由）。该表与源码 `pageCapabilities.ts` 一一对应，后续 P3–P12 新增页面必须先登记再接入路由与导航。
| # | ID | 路由 | 模块 | 标题 | 状态 | 组件 | 权限 | 可操作 | 项目作用域 | 导航可见 | 后端API数 | 规划API数 | 旧路由 |
|---:|---|---|---|---|---|---|---|---|---|---|---:|---:|---|
| 1 | `ai-overview-platform` | `/ai-overview` | `ai-overview` | 平台总览 | `PARTIAL` | `AiOverviewPage` | authenticated | 否 | 是 | 是 | 9 | 0 | — |
| 2 | `ai-overview-runtime` | `/ai-overview/runtime` | `ai-overview` | 运行状态 | `PARTIAL` | `AiOverviewPage` | authenticated | 否 | 否 | 是 | 3 | 0 | — |
| 3 | `ai-overview-workers` | `/ai-overview/workers` | `ai-overview` | Worker 状态 | `PARTIAL` | `AiOverviewPage` | authenticated | 否 | 否 | 是 | 2 | 0 | — |
| 4 | `ai-overview-executions` | `/ai-overview/executions` | `ai-overview` | 最近执行 | `PARTIAL` | `AiOverviewPage` | authenticated | 否 | 是 | 是 | 3 | 0 | — |
| 5 | `ai-overview-resources` | `/ai-overview/resources` | `ai-overview` | 资源状态 | `INTERFACE_ONLY` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 6 | `ai-overview-issues` | `/ai-overview/issues` | `ai-overview` | 异常与待办 | `PARTIAL` | `AiOverviewPage` | authenticated | 否 | 是 | 是 | 3 | 0 | — |
| 7 | `models-overview` | `/models` | `models` | 模型总览 | `INTERFACE_ONLY` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 8 | `models-library` | `/models/library` | `models` | 模型库 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 9 | `models-files` | `/models/files` | `models` | 模型文件管理 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 10 | `models-versions` | `/models/versions` | `models` | 模型版本管理 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 11 | `models-instances` | `/models/instances` | `models` | 模型实例 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 12 | `models-runtime` | `/models/runtime` | `models` | 模型运行状态 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 13 | `models-capabilities` | `/models/capabilities` | `models` | 模型能力信息 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 14 | `models-test-runs` | `/models/test-runs` | `models` | 模型测试记录 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 15 | `models-resources` | `/models/resources` | `models` | 模型资源占用 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 16 | `providers-overview` | `/providers` | `providers` | Provider 总览 | `INTERFACE_ONLY` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 17 | `providers-local` | `/providers/local` | `providers` | 本地 Provider | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 18 | `providers-remote` | `/providers/remote` | `providers` | 远程 Provider | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 19 | `providers-configuration` | `/providers/configuration` | `providers` | Provider 配置 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 20 | `providers-model-bindings` | `/providers/model-bindings` | `providers` | 模型绑定 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 21 | `providers-health` | `/providers/health` | `providers` | 服务健康检查 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 22 | `providers-calls` | `/providers/calls` | `providers` | 调用记录 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 23 | `providers-connection-test` | `/providers/connection-test` | `providers` | 连接测试 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 24 | `agents-overview` | `/agents` | `agents` | Agent 总览 | `INTERFACE_ONLY` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 25 | `agents-list` | `/agents/list` | `agents` | Agent 列表 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 26 | `agents-create` | `/agents/create` | `agents` | Agent 创建 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 27 | `agents-configuration` | `/agents/configuration` | `agents` | Agent 配置 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 28 | `agents-model-bindings` | `/agents/model-bindings` | `agents` | 模型绑定 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 29 | `agents-tool-bindings` | `/agents/tool-bindings` | `agents` | 工具绑定 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 30 | `agents-knowledge-bindings` | `/agents/knowledge-bindings` | `agents` | 知识库绑定 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 31 | `agents-capabilities` | `/agents/capabilities` | `agents` | 能力配置 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 32 | `agents-executions` | `/agents/executions` | `agents` | 执行记录 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 33 | `agents-versions` | `/agents/versions` | `agents` | Agent 版本 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 6 | — |
| 34 | `workflows-overview` | `/workflows` | `workflows` | 工作流总览 | `PARTIAL` | `RangeWorkflowsPage` | authenticated | 是 | 是 | 是 | 5 | 0 | /range/workflows |
| 35 | `workflows-list` | `/workflows/list` | `workflows` | 工作流列表 | `PARTIAL` | `RangeWorkflowsPage` | authenticated | 是 | 是 | 是 | 2 | 0 | — |
| 36 | `workflows-designer` | `/workflows/designer` | `workflows` | 工作流设计器 | `PARTIAL` | `RangeWorkflowsPage` | authenticated | 是 | 是 | 是 | 4 | 0 | — |
| 37 | `workflows-node-config` | `/workflows/node-config` | `workflows` | 节点配置 | `PARTIAL` | `WorkflowNodeCatalogPage` | authenticated | 否 | 否 | 是 | 1 | 0 | — |
| 38 | `workflows-runs` | `/workflows/runs` | `workflows` | 执行历史 | `PARTIAL` | `RangeWorkflowsPage` | authenticated | 是 | 是 | 是 | 2 | 0 | — |
| 39 | `workflows-runtime` | `/workflows/runtime` | `workflows` | 运行状态 | `PARTIAL` | `RangeWorkflowsPage` | authenticated | 是 | 是 | 是 | 2 | 0 | — |
| 40 | `workflows-failures` | `/workflows/failures` | `workflows` | 失败记录 | `PARTIAL` | `RangeWorkflowsPage` | authenticated | 是 | 是 | 是 | 2 | 0 | — |
| 41 | `workflows-versions` | `/workflows/versions` | `workflows` | 工作流版本 | `PARTIAL` | `RangeWorkflowsPage` | authenticated | 是 | 是 | 是 | 3 | 0 | — |
| 42 | `capabilities-overview` | `/capabilities` | `capabilities` | 工具总览 | `PARTIAL` | `CapabilitiesOverviewPage` | authenticated | 否 | 是 | 是 | 5 | 0 | /capabilities |
| 43 | `capabilities-registry` | `/capabilities/registry` | `capabilities` | 工具注册表 | `REAL_IMPLEMENTED` | `ToolRegistryPage` | authenticated | 是 | 是 | 是 | 4 | 0 | /tools |
| 44 | `capabilities-categories` | `/capabilities/categories` | `capabilities` | 工具分类 | `REAL_IMPLEMENTED` | `ToolRegistryPage` | authenticated | 否 | 是 | 是 | 2 | 0 | — |
| 45 | `capabilities-versions` | `/capabilities/versions` | `capabilities` | 工具版本 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 2 | — |
| 46 | `capabilities-dependencies` | `/capabilities/dependencies` | `capabilities` | 工具依赖 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 47 | `capabilities-lifecycle` | `/capabilities/lifecycle` | `capabilities` | 工具生命周期 | `REAL_IMPLEMENTED` | `ToolLifecyclePage` | authenticated | 是 | 是 | 是 | 5 | 0 | /tools/lifecycle |
| 48 | `capabilities-runs` | `/capabilities/runs` | `capabilities` | 工具执行记录 | `REAL_IMPLEMENTED` | `ToolLifecyclePage` | authenticated | 否 | 是 | 是 | 3 | 0 | — |
| 49 | `capabilities-catalog` | `/capabilities/catalog` | `capabilities` | 能力目录 | `REAL_IMPLEMENTED` | `CapabilityCenterPage` | authenticated | 是 | 是 | 是 | 6 | 0 | — |
| 50 | `capabilities-compositions` | `/capabilities/compositions` | `capabilities` | 能力组合 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 2 | — |
| 51 | `capabilities-binding-dependencies` | `/capabilities/binding-dependencies` | `capabilities` | 能力依赖 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 52 | `capabilities-validation` | `/capabilities/validation` | `capabilities` | 能力验证 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 53 | `knowledge-overview` | `/knowledge` | `knowledge` | 知识库总览 | `INTERFACE_ONLY` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 54 | `knowledge-bases` | `/knowledge/bases` | `knowledge` | 知识库列表 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 55 | `knowledge-documents` | `/knowledge/documents` | `knowledge` | 文档管理 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 56 | `knowledge-versions` | `/knowledge/versions` | `knowledge` | 文档版本 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 57 | `knowledge-import` | `/knowledge/import` | `knowledge` | 文件导入 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 58 | `knowledge-parsing` | `/knowledge/parsing` | `knowledge` | 内容解析 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 59 | `knowledge-chunks` | `/knowledge/chunks` | `knowledge` | 分块管理 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 60 | `knowledge-indexes` | `/knowledge/indexes` | `knowledge` | 索引状态 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 61 | `knowledge-retrieval` | `/knowledge/retrieval` | `knowledge` | 检索测试 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 62 | `knowledge-citations` | `/knowledge/citations` | `knowledge` | 引用与溯源 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 63 | `ai-workbench-home` | `/ai-workbench` | `ai-workbench` | 工作台首页 | `PARTIAL` | `AiWorkbenchHomePage` | authenticated | 否 | 是 | 是 | 1 | 0 | — |
| 64 | `ai-workbench-conversations` | `/ai-workbench/conversations` | `ai-workbench` | 对话与任务 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 2 | — |
| 65 | `ai-workbench-code-analysis` | `/ai-workbench/code-analysis` | `ai-workbench` | 代码分析 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 66 | `ai-workbench-code-generation` | `/ai-workbench/code-generation` | `ai-workbench` | 代码生成 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 67 | `ai-workbench-code-editing` | `/ai-workbench/code-editing` | `ai-workbench` | 代码修改 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 68 | `ai-workbench-repository-analysis` | `/ai-workbench/repository-analysis` | `ai-workbench` | 仓库分析 | `PARTIAL` | `RepositoryAnalysisPage` | authenticated | 否 | 是 | 是 | 2 | 0 | — |
| 69 | `ai-workbench-files` | `/ai-workbench/files` | `ai-workbench` | 文件管理 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 70 | `ai-workbench-task-plan` | `/ai-workbench/task-plan` | `ai-workbench` | 任务计划 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 71 | `ai-workbench-agent-collaboration` | `/ai-workbench/agent-collaboration` | `ai-workbench` | Agent 协作 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 72 | `ai-workbench-comparison` | `/ai-workbench/comparison` | `ai-workbench` | 结果对比 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 73 | `ai-workbench-history` | `/ai-workbench/history` | `ai-workbench` | 任务历史 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 1 | — |
| 74 | `research-overview` | `/research` | `research` | 专业研究总览 | `PARTIAL` | `ResearchCenterPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 75 | `research-red-blue` | `/research/red-blue` | `research` | 红蓝对抗研究 | `PARTIAL` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 76 | `research-network-security` | `/research/network-security` | `research` | 网络安全研究 | `PARTIAL` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 77 | `research-vulnerability` | `/research/vulnerability` | `research` | 漏洞分析与修复验证 | `PARTIAL` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 78 | `research-reverse-engineering` | `/research/reverse-engineering` | `research` | 逆向工程研究 | `INTERFACE_ONLY` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 79 | `research-automation-testing` | `/research/automation-testing` | `research` | 自动化测试 | `PARTIAL` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 80 | `research-data-analysis` | `/research/data-analysis` | `research` | 数据分析 | `INTERFACE_ONLY` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 81 | `research-financial-risk` | `/research/financial-risk` | `research` | 金融风控研究 | `PARTIAL` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 82 | `research-network-system` | `/research/network-system` | `research` | 网络与系统分析 | `PARTIAL` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 83 | `research-custom-projects` | `/research/custom-projects` | `research` | 自定义研究项目 | `INTERFACE_ONLY` | `ResearchCategoryPage` | authenticated | 否 | 否 | 是 | 0 | 0 | — |
| 84 | `execution-overview` | `/execution` | `execution` | 执行总览 | `PARTIAL` | `ExecutionOverviewPage` | authenticated | 否 | 是 | 是 | 6 | 0 | — |
| 85 | `execution-tasks` | `/execution/tasks` | `execution` | 任务管理 | `REAL_IMPLEMENTED` | `TasksPage` | authenticated | 是 | 是 | 是 | 5 | 0 | /tasks |
| 86 | `execution-queue` | `/execution/queue` | `execution` | 任务队列 | `REAL_IMPLEMENTED` | `TaskQueuePage` | authenticated | 是 | 是 | 是 | 4 | 0 | /range/queue |
| 87 | `execution-workers` | `/execution/workers` | `execution` | Worker 管理 | `REAL_IMPLEMENTED` | `TaskQueuePage` | authenticated | 是 | 是 | 是 | 4 | 0 | — |
| 88 | `execution-nodes` | `/execution/nodes` | `execution` | 执行节点 | `REAL_IMPLEMENTED` | `RangeNodesPage` | authenticated | 是 | 否 | 是 | 3 | 0 | /range/nodes |
| 89 | `execution-environments` | `/execution/environments` | `execution` | 执行环境 | `REAL_IMPLEMENTED` | `EnvironmentsPage` | authenticated | 是 | 是 | 是 | 3 | 0 | /environments |
| 90 | `execution-sandbox` | `/execution/sandbox` | `execution` | 沙箱管理 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 2 | — |
| 91 | `execution-budgets` | `/execution/budgets` | `execution` | 资源预算 | `REAL_IMPLEMENTED` | `ExecutionControlPage` | authenticated | 否 | 是 | 是 | 2 | 0 | — |
| 92 | `execution-logs` | `/execution/logs` | `execution` | 执行日志 | `REAL_IMPLEMENTED` | `ExecutionControlPage` | authenticated | 否 | 是 | 是 | 2 | 0 | — |
| 93 | `execution-results` | `/execution/results` | `execution` | 结果管理 | `PARTIAL` | `ExecutionResultsPage` | authenticated | 否 | 是 | 是 | 2 | 0 | — |
| 94 | `execution-evidence` | `/execution/evidence` | `execution` | 证据中心 | `REAL_IMPLEMENTED` | `EvidenceCenterPage` | authenticated | 是 | 是 | 是 | 3 | 0 | /evidence |
| 95 | `execution-reports` | `/execution/reports` | `execution` | 报告中心 | `REAL_IMPLEMENTED` | `ReportsPage` | authenticated | 是 | 是 | 是 | 3 | 0 | /reports |
| 96 | `execution-retry` | `/execution/retry` | `execution` | 失败重试 | `REAL_IMPLEMENTED` | `TaskQueuePage` | authenticated | 是 | 是 | 是 | 2 | 0 | — |
| 97 | `execution-approvals` | `/execution/approvals` | `execution` | 执行审批 | `REAL_IMPLEMENTED` | `PolicyPage` | authenticated | 是 | 是 | 是 | 4 | 0 | — |
| 98 | `evaluations-overview` | `/evaluations` | `evaluations` | 评估总览 | `INTERFACE_ONLY` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 99 | `evaluations-models` | `/evaluations/models` | `evaluations` | 模型评估 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 100 | `evaluations-agents` | `/evaluations/agents` | `evaluations` | Agent 评估 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 101 | `evaluations-tools` | `/evaluations/tools` | `evaluations` | 工具评估 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 102 | `evaluations-workflows` | `/evaluations/workflows` | `evaluations` | 工作流评估 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 103 | `evaluations-benchmarks` | `/evaluations/benchmarks` | `evaluations` | 基准测试 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 104 | `evaluations-datasets` | `/evaluations/datasets` | `evaluations` | 测试集 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 105 | `evaluations-results` | `/evaluations/results` | `evaluations` | 评估结果 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 106 | `evaluations-trends` | `/evaluations/trends` | `evaluations` | 质量趋势 | `PLANNED` | `PlannedModulePage` | authenticated | 否 | 否 | 是 | 0 | 5 | — |
| 107 | `system-overview` | `/system` | `system` | 系统总览 | `PARTIAL` | `SystemCenterPage` | admin | 否 | 否 | 是 | 5 | 0 | — |
| 108 | `system-users` | `/system/users` | `system` | 用户管理 | `REAL_IMPLEMENTED` | `AccessControlPage` | admin | 是 | 否 | 是 | 6 | 0 | /access-control |
| 109 | `system-roles` | `/system/roles` | `system` | 角色管理 | `REAL_IMPLEMENTED` | `AccessControlPage` | admin | 是 | 否 | 是 | 2 | 0 | — |
| 110 | `system-permissions` | `/system/permissions` | `system` | 权限管理 | `REAL_IMPLEMENTED` | `AccessControlPage` | admin | 是 | 否 | 是 | 4 | 0 | — |
| 111 | `system-project-members` | `/system/project-members` | `system` | 项目成员与角色 | `REAL_IMPLEMENTED` | `ProjectMembersPage` | admin | 是 | 是 | 是 | 5 | 0 | /access-control/members |
| 112 | `system-projects` | `/system/projects` | `system` | 项目管理 | `REAL_IMPLEMENTED` | `ProjectsPage` | authenticated | 是 | 是 | 是 | 5 | 0 | /projects |
| 113 | `system-credentials` | `/system/credentials` | `system` | Provider 凭据管理 | `PARTIAL` | `CredentialsPage` | admin | 否 | 是 | 是 | 2 | 0 | — |
| 114 | `system-settings` | `/system/settings` | `system` | 系统设置 | `PARTIAL` | `SettingsPage` | authenticated | 否 | 否 | 是 | 1 | 0 | /settings |
| 115 | `system-audit` | `/system/audit` | `system` | 审计日志 | `REAL_IMPLEMENTED` | `DeveloperCenterPage` | admin | 是 | 否 | 是 | 4 | 0 | — |
| 116 | `system-security-policy` | `/system/security-policy` | `system` | 安全策略 | `REAL_IMPLEMENTED` | `PolicyPage` | authenticated | 是 | 是 | 是 | 4 | 0 | /policy |
| 117 | `system-health` | `/system/health` | `system` | 系统健康 | `REAL_IMPLEMENTED` | `SystemHealthPage` | admin | 否 | 否 | 是 | 2 | 0 | — |
| 118 | `system-developer-center` | `/system/developer-center` | `system` | Developer Center | `REAL_IMPLEMENTED` | `DeveloperCenterPage` | admin | 是 | 否 | 是 | 6 | 0 | /developer-center |
| 119 | `system-platform` | `/system/platform` | `system` | 平台结构 | `REAL_IMPLEMENTED` | `PlatformHubPage` | authenticated | 否 | 否 | 是 | 2 | 0 | /platform |
| 120 | `system-api-matrix` | `/system/api-matrix` | `system` | API 矩阵 | `REAL_IMPLEMENTED` | `PlatformApiMatrixPage` | authenticated | 否 | 否 | 是 | 2 | 0 | /platform/api-matrix |
| 121 | `system-maintenance` | `/system/maintenance` | `system` | 平台维护 | `PLANNED` | `PlannedModulePage` | admin | 否 | 否 | 是 | 0 | 2 | — |
| 122 | `auth-login` | `/login` | `auth` | 登录认证 | `REAL_IMPLEMENTED` | `LoginPage` | public | 是 | 否 | 否 | 2 | 0 | — |
| 123 | `ai-overview-project-dashboard` | `/ai-overview/project-dashboard` | `ai-overview` | 项目运营仪表盘（兼容保留） | `PARTIAL` | `DashboardPage` | authenticated | 是 | 是 | 否 | 5 | 0 | /dashboard |
| 124 | `ai-overview-workspace-overview` | `/ai-overview/workspace-overview` | `ai-overview` | 旧工作区总览（兼容保留） | `PARTIAL` | `ControlOverviewPage` | authenticated | 是 | 是 | 否 | 6 | 0 | — |
| 125 | `ai-workbench-repository-detail` | `/ai-workbench/repositories/:id` | `ai-workbench` | 项目仓库画像 | `PARTIAL` | `ProjectProfilePage` | authenticated | 是 | 是 | 否 | 5 | 0 | /projects/:id |
| 126 | `research-migrated-redteam-devices` | `/research/red-blue/devices` | `research` | 红方设备与执行入口 | `REAL_IMPLEMENTED` | `RedteamDevicesPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /redteam |
| 127 | `research-migrated-redteam-overview` | `/research/red-blue/overview` | `research` | 红方运营总览 | `PARTIAL` | `RedteamOverviewPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /redteam/overview |
| 128 | `research-migrated-redteam-ledger` | `/research/red-blue/activity-ledger` | `research` | 红方活动台账 | `REAL_IMPLEMENTED` | `RedteamActivityLedgerPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /redteam/activity-ledger |
| 129 | `research-migrated-redteam-info` | `/research/red-blue/info-capabilities` | `research` | 情报能力中心 | `REAL_IMPLEMENTED` | `RedteamInfoCapabilityPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /redteam/info-capabilities |
| 130 | `research-migrated-redteam-info-detail` | `/research/red-blue/info-capabilities/:key` | `research` | 情报能力详情 | `REAL_IMPLEMENTED` | `RedteamInfoCategoryPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /redteam/info-capabilities/:key |
| 131 | `research-migrated-redteam-software` | `/research/red-blue/software-library` | `research` | 软件与工具库 | `REAL_IMPLEMENTED` | `RedteamSoftwareLibraryPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /redteam/software-library |
| 132 | `research-migrated-blueteam` | `/research/red-blue/blueteam` | `research` | 蓝方工作台 | `PARTIAL` | `BlueTeamPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /blueteam |
| 133 | `research-migrated-blueteam-logs` | `/research/red-blue/blueteam/logs` | `research` | 蓝方日志 | `PARTIAL` | `BlueTeamLogsPage` | authenticated | 是 | 是 | 否 | 3 | 0 | /blueteam/logs |
| 134 | `research-migrated-blueteam-correlation` | `/research/red-blue/blueteam/correlation` | `research` | 蓝方关联分析 | `PARTIAL` | `BlueTeamCorrelationPage` | authenticated | 是 | 是 | 否 | 3 | 0 | /blueteam/correlation |
| 135 | `research-migrated-blueteam-assets` | `/research/red-blue/blueteam/assets` | `research` | 蓝方业务区域 · assets | `INTERFACE_ONLY` | `BlueTeamAreaPage` | authenticated | 否 | 是 | 否 | 2 | 0 | /blueteam/assets |
| 136 | `research-migrated-blueteam-monitor` | `/research/red-blue/blueteam/monitor` | `research` | 蓝方业务区域 · monitor | `INTERFACE_ONLY` | `BlueTeamAreaPage` | authenticated | 否 | 是 | 否 | 2 | 0 | /blueteam/monitor |
| 137 | `research-migrated-blueteam-alerts` | `/research/red-blue/blueteam/alerts` | `research` | 蓝方业务区域 · alerts | `INTERFACE_ONLY` | `BlueTeamAreaPage` | authenticated | 否 | 是 | 否 | 2 | 0 | /blueteam/alerts |
| 138 | `research-migrated-blueteam-incidents` | `/research/red-blue/blueteam/incidents` | `research` | 蓝方业务区域 · incidents | `INTERFACE_ONLY` | `BlueTeamAreaPage` | authenticated | 否 | 是 | 否 | 2 | 0 | /blueteam/incidents |
| 139 | `research-migrated-blueteam-rules` | `/research/red-blue/blueteam/rules` | `research` | 蓝方业务区域 · rules | `INTERFACE_ONLY` | `BlueTeamAreaPage` | authenticated | 否 | 是 | 否 | 2 | 0 | /blueteam/rules |
| 140 | `research-migrated-blueteam-response` | `/research/red-blue/blueteam/response` | `research` | 蓝方业务区域 · response | `INTERFACE_ONLY` | `BlueTeamAreaPage` | authenticated | 否 | 是 | 否 | 2 | 0 | /blueteam/response |
| 141 | `research-migrated-blueteam-verification` | `/research/red-blue/blueteam/verification` | `research` | 蓝方业务区域 · verification | `INTERFACE_ONLY` | `BlueTeamAreaPage` | authenticated | 否 | 是 | 否 | 2 | 0 | /blueteam/verification |
| 142 | `research-migrated-observer` | `/research/red-blue/observer` | `research` | 观察方只读视图 | `PARTIAL` | `ObserverPage` | authenticated | 否 | 是 | 否 | 4 | 0 | /observer |
| 143 | `research-migrated-operation-modes` | `/research/red-blue/operation-modes` | `research` | 运营模式与实验环境 | `REAL_IMPLEMENTED` | `OperationModesPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /operation-modes |
| 144 | `research-migrated-carriers` | `/research/red-blue/carriers` | `research` | 载体中心（旧 App Factory） | `PARTIAL` | `CarrierCenterPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /app-factory |
| 145 | `research-migrated-carrier-html-preview` | `/research/red-blue/carriers/preview/html` | `research` | 载体 HTML 预览 | `INTERFACE_ONLY` | `CarrierHtmlPreviewPage` | authenticated | 否 | 否 | 否 | 0 | 0 | /app-factory/preview/html |
| 146 | `research-migrated-carrier-records` | `/research/red-blue/carriers/records` | `research` | 载体记录（界面预览） | `INTERFACE_ONLY` | `CarrierRecordsPage` | authenticated | 否 | 否 | 否 | 0 | 0 | /app-factory/records |
| 147 | `research-migrated-carrier-sessions` | `/research/red-blue/carriers/sessions` | `research` | 载体会话（界面预览） | `INTERFACE_ONLY` | `CarrierSessionsPage` | authenticated | 否 | 否 | 否 | 0 | 0 | /app-factory/sessions |
| 148 | `research-migrated-attack-simulation` | `/research/network-security/attack-simulation` | `research` | 攻击模拟场景 | `REAL_IMPLEMENTED` | `AttackSimulationPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /attack-simulation |
| 149 | `research-migrated-defense-intelligence` | `/research/network-security/defense-intelligence` | `research` | 防御情报中心 | `INTERFACE_ONLY` | `DefenseIntelligencePage` | authenticated | 否 | 否 | 否 | 0 | 0 | /defense-intelligence |
| 150 | `research-migrated-link-simulation` | `/research/network-security/link-simulation` | `research` | 链路模拟中心 | `INTERFACE_ONLY` | `LinkSimulationPage` | authenticated | 否 | 否 | 否 | 0 | 0 | /link-simulation |
| 151 | `research-migrated-egress` | `/research/network-security/egress` | `research` | 出口配置中心 | `REAL_IMPLEMENTED` | `EgressPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /egress |
| 152 | `research-migrated-content-match` | `/research/network-security/content-match` | `research` | 内容匹配中心 | `REAL_IMPLEMENTED` | `ContentMatchPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /content-match |
| 153 | `research-migrated-vulnerability-analysis` | `/research/vulnerability/analysis` | `research` | 漏洞分析 | `INTERFACE_ONLY` | `VulnerabilityAnalysisPage` | authenticated | 否 | 否 | 否 | 0 | 0 | /vulnerability |
| 154 | `research-migrated-findings` | `/research/vulnerability/findings` | `research` | 漏洞发现与修复验证 | `REAL_IMPLEMENTED` | `FindingsPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /findings |
| 155 | `research-migrated-optimization` | `/research/automation-testing/optimization` | `research` | 测试优化中心 | `INTERFACE_ONLY` | `OptimizationCenterPage` | authenticated | 否 | 否 | 否 | 0 | 0 | /optimization |
| 156 | `research-migrated-test-app-factory` | `/research/automation-testing/app-factory` | `research` | 测试应用工场 | `INTERFACE_ONLY` | `TestApplicationFactoryPage` | authenticated | 否 | 否 | 否 | 0 | 0 | — |
| 157 | `research-migrated-blockchain` | `/research/financial-risk/blockchain` | `research` | 区块链与钱包安全 | `INTERFACE_ONLY` | `BlockchainWalletPage` | authenticated | 否 | 否 | 否 | 0 | 0 | /blockchain |
| 158 | `research-migrated-target-analysis` | `/research/network-system/target-analysis` | `research` | 目标分析中心 | `REAL_IMPLEMENTED` | `TargetAnalysisPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /target-analysis |
| 159 | `research-migrated-crawler` | `/research/network-system/crawler` | `research` | 资产采集中心 | `REAL_IMPLEMENTED` | `CrawlerPage` | authenticated | 是 | 是 | 否 | 4 | 0 | /crawler |
| 160 | `research-migrated-range` | `/research/network-system/range` | `research` | 远程靶场总览 | `REAL_IMPLEMENTED` | `RangeOverviewPage` | authenticated | 是 | 是 | 否 | 3 | 0 | /range |
| 161 | `research-migrated-range-targets` | `/research/network-system/range/targets` | `research` | 靶场目标管理 | `REAL_IMPLEMENTED` | `RangeTargetsPage` | authenticated | 是 | 是 | 否 | 3 | 0 | /range/targets |
| 162 | `research-migrated-range-target-new` | `/research/network-system/range/targets/new` | `research` | 新建靶场目标 | `REAL_IMPLEMENTED` | `RangeTargetNewPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /range/targets/new |
| 163 | `research-migrated-range-target-detail` | `/research/network-system/range/targets/:ref` | `research` | 靶场目标详情 | `REAL_IMPLEMENTED` | `RangeTargetDetailPage` | authenticated | 是 | 是 | 否 | 3 | 0 | /range/targets/:ref |
| 164 | `research-migrated-range-checks` | `/research/network-system/range/checks` | `research` | 靶场检查 | `REAL_IMPLEMENTED` | `RangeChecksPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /range/checks |
| 165 | `research-migrated-range-authorization` | `/research/network-system/range/authorization` | `research` | 授权与范围 | `REAL_IMPLEMENTED` | `RangeAuthorizationPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /range/authorization |
| 166 | `research-migrated-range-test-config` | `/research/network-system/range/test-config` | `research` | 测试配置 | `REAL_IMPLEMENTED` | `RangeTestConfigPage` | authenticated | 是 | 是 | 否 | 3 | 0 | /range/test-config |
| 167 | `research-migrated-range-tasks` | `/research/network-system/range/tasks` | `research` | 靶场任务 | `REAL_IMPLEMENTED` | `RangeTasksPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /range/tasks |
| 168 | `research-migrated-range-results` | `/research/network-system/range/results` | `research` | 靶场结果 | `REAL_IMPLEMENTED` | `RangeResultsPage` | authenticated | 是 | 是 | 否 | 3 | 0 | /range/results |
| 169 | `research-migrated-range-evidence` | `/research/network-system/range/evidence` | `research` | 靶场证据 | `REAL_IMPLEMENTED` | `RangeEvidencePage` | authenticated | 是 | 是 | 否 | 2 | 0 | /range/evidence |
| 170 | `research-migrated-range-reports` | `/research/network-system/range/reports` | `research` | 靶场报告 | `REAL_IMPLEMENTED` | `RangeReportsPage` | authenticated | 是 | 是 | 否 | 2 | 0 | /range/reports |

（完）
