# LOCAL_AI P2 路由清单（LOCAL_AI_P2_ROUTE_INVENTORY）

- 任务：`TASK-LOCAL-AI-P2-001`
- 阶段：P2
- 状态：`VERIFIED`
- 口径日期：2026-12-26（UTC+8）
- 唯一来源（机器证据）：`docs/status/evidence/local_ai_p2_frontend_audit.json` → `navigation`、`page_capabilities.pages`、`legacy_routes`
- 源码：
  - `frontend/src/config/navigationData.ts`（12 个一级 + 121 个二级）
  - `frontend/src/config/pageCapabilities.ts`（170 条页面能力 → 路由表）
  - `frontend/src/config/legacyRoutes.ts`（64 条重定向 + 1 条保留）
  - `frontend/src/router/index.tsx`（由能力注册表自动生成受保护路由 + 旧路由重定向）

> 路由统计口径：`PAGE_CAPABILITIES.length = 170`（169 条受保护 + 1 条公开 `/login`）；不含旧路由重定向的独立页面。所有受保护路由均通过 `RequireAuth` + `PageRouteGate`；未登录访问跳 `/login` 并保留 `state.from`，登录后回到原路径（含 query/hash）。

---

## 1. 一级导航与路由（12 个）

| 编号 | 模块（id） | 一级路由 | 一级状态 | 权限 | 二级导航数 | 界面组件/入口 |
|---|---|---|---|---:|---:|---|
| 01 | AI 系统总览（`ai-overview`） | `/ai-overview` | `PARTIAL` | authenticated | 6 | `AiOverviewPage` + 兼容页 `DashboardPage`/`ControlOverviewPage` + 资源规划页 `PlannedModulePage` |
| 02 | 本地模型中心（`models`） | `/models` | `INTERFACE_ONLY` | authenticated | 9 | 总览 `PlannedModulePage`（`INTERFACE_ONLY`）+ 8 个 `PLANNED` 子页 |
| 03 | Provider 服务中心（`providers`） | `/providers` | `INTERFACE_ONLY` | authenticated | 8 | 总览 `PlannedModulePage` + 7 个 `PLANNED` 子页 |
| 04 | Agent 智能体中心（`agents`） | `/agents` | `INTERFACE_ONLY` | authenticated | 10 | 总览 `PlannedModulePage` + 9 个 `PLANNED` 子页 |
| 05 | DAG 工作流中心（`workflows`） | `/workflows` | `PARTIAL` | authenticated | 8 | 复用 `RangeWorkflowsPage`（列表/设计器/版本/执行等）+ 节点目录 `WorkflowNodeCatalogPage` |
| 06 | 工具与能力中心（`capabilities`） | `/capabilities` | `PARTIAL` | authenticated | 11 | `CapabilitiesOverviewPage` + `CapabilityCenterPage`（`/catalog`）+ `ToolRegistryPage` + `ToolLifecyclePage` + 5 个 `PLANNED` |
| 07 | 知识库中心（`knowledge`） | `/knowledge` | `INTERFACE_ONLY` | authenticated | 10 | 总览 `PlannedModulePage` + 9 个 `PLANNED` 子页 |
| 08 | AI 开发工作台（`ai-workbench`） | `/ai-workbench` | `PARTIAL` | authenticated | 11 | `AiWorkbenchHomePage` + `RepositoryAnalysisPage` + `ProjectProfilePage` + 任务/文件等 9 个 `PLANNED` |
| 09 | 专业研究能力（`research`） | `/research` | `PARTIAL` | authenticated | 10 | `ResearchCenterPage` + 9 个分类 `ResearchCategoryPage`，分类下复用 44 个旧页面（原路由重定向） |
| 10 | 执行与实验环境（`execution`） | `/execution` | `PARTIAL` | authenticated | 14 | `ExecutionOverviewPage` + `ExecutionControlPage` + `ExecutionResultsPage` + 11 个真实旧页（队列/Worker/节点/环境/审批/证据/报告等） |
| 11 | 能力评估中心（`evaluations`） | `/evaluations` | `INTERFACE_ONLY` | authenticated | 9 | 总览 `PlannedModulePage` + 8 个 `PLANNED` 子页 |
| 12 | 系统管理中心（`system`） | `/system` | `PARTIAL` | 总览/设置 authenticated；其余 10 项 `admin` | 14 | `SystemCenterPage`、`SystemHealthPage`、`CredentialsPage`、`SystemSettings` 等；管理员页含 `DeveloperCenterPage`、用户/角色/权限/项目成员/审计/维护等 |
| — | 公开登录（`auth`） | `/login` | `REAL_IMPLEMENTED` | public | 未进 12 模块导航 | `LoginPage`（`auth-login`，审计排除模块归属） |

> 二级导航 `121` 项为 `PRIMARY_NAV_DATA.flatMap(module => module.children)` 的真实总数；其中每个模块的 `children[0]` 路由与该模块一级路由相同（概览项）。`flattenNavItems()` 返回 12 + 121 = 133 项（模块自身首项与概览二级项分别计数，路由去重后不存在重复受保护路由模式）。

---

## 2. 路由生成与匹配规则

1. **受保护路由表**：`router/index.tsx` 导入 `PROTECTED_PAGE_CAPABILITIES`（169 条），逐条生成 `<Route path={page.route} element={<PageRouteGate page={page} />} />`；未在页面能力注册表登记的路由不存在，杜绝“未登记页面”。
2. **动态参数路由**：共 3 条 — `/ai-workbench/repositories/:id`（`ProjectProfilePage`）、`/research/red-blue/info-capabilities/:key`（`RedteamInfoCapabilityPage`）、`/research/network-system/range/targets/:ref`（`RangeTargetDetailPage`）。`matchRoutePattern()` 将 `:param` 转成单段正则，页面能力查找按精确→动态顺序匹配。
3. **权限门禁**：`RequireAuth` 拦截未登录；`PageRouteGate` 对 `adminOnly=true` 且当前用户非管理员时渲染 `PermissionDeniedPage`（`data-testid="permission-denied"`），不渲染原页面且不发 `/admin/*` 请求；后端 RBAC/AuthzContext 仍是最终授权方。
4. **未知路径**：已登录用户未匹配路由重定向到 `/ai-overview`；不显示空白页。
5. **旧路由重定向**：`LegacyRedirect` 根据 `LEGACY_ROUTES` 匹配（支持 `:id` 动态段替换），通过 `withPreservedSearch()` 保留原 `search` 与 `hash`，用 `<Navigate replace>` 避免历史栈循环；项目上下文（`art_current_project`）不因重定向丢失。
6. **公开路径**：`/login` 不经过 `RequireAuth`；已登录访问 `/login` 由登录页按身份 home 重定向到 `/ai-overview`。

---

## 3. 旧路由兼容统计（P0 65 条唯一受保护路由全部覆盖）

| 指标 | 实测值 | 证据 |
|---|---:|---|
| P0 唯一受保护旧路由 | 65 | `local_ai_p0_frontend_inventory.json` → `protected_unique_routes` |
| `LEGACY_ROUTES` 重定向条数 | 64 | `legacyRoutes.ts` / 审计 `legacy_mappings_count=64` |
| 原位保留旧路径 | 1 | `/capabilities` 保留为 `CapabilitiesOverviewPage`；旧 `/capabilities` 页面内容移到 `/capabilities/catalog`（`CapabilityCenterPage`） |
| 覆盖旧路由总数 | 65 | 审计 `covered_count=65` |
| 缺失 / 多余 / 重复 `from` | 0 / 0 / 0 | 审计 `missing_from_legacy=[]`、`extra_legacy_not_in_p0=[]`、`duplicate_from=[]` |
| 未登记目标 / 链式重定向 | 0 / 0 | 审计 `unregistered_targets=[]`、`redirect_chains=[]` |

补：旧 `/[control/overview]` 目标 `AiOverviewPage`（`ControlOverviewPage` 仍保留兼容导航 `/ai-overview/workspace-overview`）；旧 `/dashboard` 指向 `/ai-overview/project-dashboard`（`DashboardPage`）；旧 `/projects` 指向 `/system/projects`（`ProjectsPage`）；旧 `/projects/:id` 指向 `/ai-workbench/repositories/:id`（`ProjectProfilePage`，保留动态 id）。

---

## 4. 新路由 / 页面模式清单（按模块，数据来自 `pageCapabilities.ts`）

| 模块 ID | 页面能力数 | 状态分布（REAL / PARTIAL / INTERFACE_ONLY / PLANNED） | 代表路由（全量见 JSON `page_capabilities.pages`） |
|---|---:|---|---|
| `ai-overview` | 8 | 0 / 7 / 1 / 0 | `/ai-overview`、`/runtime`、`/workers`、`/executions`、`/resources`（INTERFACE_ONLY）、`/issues`、`/project-dashboard`、`/workspace-overview` |
| `models` | 9 | 0 / 0 / 1 / 8 | `/models`（INTERFACE_ONLY）、`/models/library`、`/models/files`、`/models/versions`、`/models/instances`、`/models/runtime`、`/models/capabilities`、`/models/test-runs`、`/models/resources` |
| `providers` | 8 | 0 / 0 / 1 / 7 | `/providers`（INTERFACE_ONLY）、`/providers/local`、`/providers/remote`、`/providers/configuration`、`/providers/model-bindings`、`/providers/health`、`/providers/calls`、`/providers/connection-test` |
| `agents` | 10 | 0 / 0 / 1 / 9 | `/agents`、`/agents/list`、`/agents/create`、`/agents/configuration`、`/agents/model-bindings`、`/agents/tool-bindings`、`/agents/knowledge-bindings`、`/agents/capabilities`、`/agents/executions`、`/agents/versions` |
| `workflows` | 8 | 0 / 8 / 0 / 0 | `/workflows`、`/workflows/list`、`/workflows/designer`、`/workflows/node-config`、`/workflows/runs`、`/workflows/runtime`、`/workflows/failures`、`/workflows/versions` |
| `capabilities` | 11 | 5 / 1 / 0 / 5 | `/capabilities`、`/capabilities/catalog`、`/capabilities/registry`、`/capabilities/categories`、`/capabilities/versions`、`/capabilities/dependencies`、`/capabilities/lifecycle`、`/capabilities/runs`、`/capabilities/compositions`、`/capabilities/binding-dependencies`、`/capabilities/validation` |
| `knowledge` | 10 | 0 / 0 / 1 / 9 | `/knowledge`、`/knowledge/bases`、`/knowledge/documents`、`/knowledge/versions`、`/knowledge/import`、`/knowledge/parsing`、`/knowledge/chunks`、`/knowledge/indexes`、`/knowledge/retrieval`、`/knowledge/citations` |
| `ai-workbench` | 12 | 0 / 3 / 0 / 9 | `/ai-workbench`（AiWorkbenchHomePage）、`/ai-workbench/repository-analysis`（RepositoryAnalysisPage）、`/ai-workbench/repositories/:id`（ProjectProfilePage）、`/ai-workbench/conversations`、`/ai-workbench/code-analysis`、`/ai-workbench/code-generation`、`/ai-workbench/code-editing`、`/ai-workbench/files`、`/ai-workbench/task-plan`、`/ai-workbench/agent-collaboration`、`/ai-workbench/comparison`、`/ai-workbench/history` |
| `research` | 55 | 23 / 13 / 19 / 0 | `/research`（ResearchCenterPage）、9 个分类根路由 `ResearchCategoryPage`、44 个旧业务页面（原组件复用） |
| `execution` | 14 | 11 / 2 / 0 / 1 | `/execution`、`/execution/tasks`、`/execution/queue`、`/execution/workers`、`/execution/nodes`、`/execution/environments`、`/execution/sandbox`、`/execution/budgets`、`/execution/logs`、`/execution/results`、`/execution/evidence`、`/execution/reports`、`/execution/retry`、`/execution/approvals` |
| `evaluations` | 9 | 0 / 0 / 1 / 8 | `/evaluations`、`/evaluations/models`、`/evaluations/agents`、`/evaluations/tools`、`/evaluations/workflows`、`/evaluations/benchmarks`、`/evaluations/datasets`、`/evaluations/results`、`/evaluations/trends` |
| `system` | 15 | 11 / 3 / 0 / 1 | `/system`、`/system/users`、`/system/roles`、`/system/permissions`、`/system/projects`、`/system/project-members`、`/system/credentials`、`/system/settings`、`/system/audit`、`/system/security-policy`、`/system/health`、`/system/developer-center`、`/system/platform`、`/system/api-matrix`、`/system/maintenance` |
| `auth` | 1 | 1 / 0 / 0 / 0 | `/login` |
| **合计** | **170** | **51 / 37 / 25 / 57** | 169 受保护 + 1 公开 |

> 注：表中各模块状态分布与 `local_ai_p2_frontend_audit.json` 的 `page_capabilities.by_module` 一致；部分模块路由示例省略号以 JSON 全量清单为准。`workflows`、`capabilities`、`ai-workbench`、`research`、`execution`、`system` 的真实旧页路由/组件完全保留（见 `LOCAL_AI_P2_MIGRATION_REPORT.md`）。

---

## 5. 旧路由完整映射表（64 条重定向，来自 `legacyRoutes.ts` / 审计 JSON）

> 下列表格由 `local_ai_p2_frontend_audit.json` 的 `legacy_routes.mappings` 原样生成（`from → to`，旧组件 → 目标组件）；`/capabilities` 原位保留见 §3，不在此表。所有目标均能在 `pageCapabilities.ts` 中找到，无未登记目标。
| # | 旧路由（from） | 新路由（to） | 旧组件 → 目标组件 |
|---:|---|---|---|
| 1 | `/control/overview` | `/ai-overview` | `ControlOverviewPage` → `AiOverviewPage` |
| 2 | `/dashboard` | `/ai-overview/project-dashboard` | `DashboardPage` → `DashboardPage` |
| 3 | `/projects` | `/system/projects` | `ProjectsPage` → `ProjectsPage` |
| 4 | `/projects/:id` | `/ai-workbench/repositories/:id` | `ProjectProfilePage` → `ProjectProfilePage` |
| 5 | `/tasks` | `/execution/tasks` | `TasksPage` → `TasksPage` |
| 6 | `/environments` | `/execution/environments` | `EnvironmentsPage` → `EnvironmentsPage` |
| 7 | `/range/nodes` | `/execution/nodes` | `RangeNodesPage` → `RangeNodesPage` |
| 8 | `/range/queue` | `/execution/queue` | `TaskQueuePage` → `TaskQueuePage` |
| 9 | `/range/workflows` | `/workflows` | `RangeWorkflowsPage` → `RangeWorkflowsPage` |
| 10 | `/evidence` | `/execution/evidence` | `EvidenceCenterPage` → `EvidenceCenterPage` |
| 11 | `/reports` | `/execution/reports` | `ReportsPage` → `ReportsPage` |
| 12 | `/tools` | `/capabilities/registry` | `ToolRegistryPage` → `ToolRegistryPage` |
| 13 | `/tools/lifecycle` | `/capabilities/lifecycle` | `ToolLifecyclePage` → `ToolLifecyclePage` |
| 14 | `/redteam` | `/research/red-blue/devices` | `RedteamDevicesPage` → `RedteamDevicesPage` |
| 15 | `/redteam/overview` | `/research/red-blue/overview` | `RedteamOverviewPage` → `RedteamOverviewPage` |
| 16 | `/redteam/activity-ledger` | `/research/red-blue/activity-ledger` | `RedteamActivityLedgerPage` → `RedteamActivityLedgerPage` |
| 17 | `/redteam/info-capabilities` | `/research/red-blue/info-capabilities` | `RedteamInfoCapabilityPage` → `RedteamInfoCapabilityPage` |
| 18 | `/redteam/info-capabilities/:key` | `/research/red-blue/info-capabilities/:key` | `RedteamInfoCategoryPage` → `RedteamInfoCategoryPage` |
| 19 | `/redteam/software-library` | `/research/red-blue/software-library` | `RedteamSoftwareLibraryPage` → `RedteamSoftwareLibraryPage` |
| 20 | `/blueteam` | `/research/red-blue/blueteam` | `BlueTeamPage` → `BlueTeamPage` |
| 21 | `/blueteam/logs` | `/research/red-blue/blueteam/logs` | `BlueTeamLogsPage` → `BlueTeamLogsPage` |
| 22 | `/blueteam/correlation` | `/research/red-blue/blueteam/correlation` | `BlueTeamCorrelationPage` → `BlueTeamCorrelationPage` |
| 23 | `/blueteam/assets` | `/research/red-blue/blueteam/assets` | `BlueTeamAreaPage` → `BlueTeamAreaPage` |
| 24 | `/blueteam/monitor` | `/research/red-blue/blueteam/monitor` | `BlueTeamAreaPage` → `BlueTeamAreaPage` |
| 25 | `/blueteam/alerts` | `/research/red-blue/blueteam/alerts` | `BlueTeamAreaPage` → `BlueTeamAreaPage` |
| 26 | `/blueteam/incidents` | `/research/red-blue/blueteam/incidents` | `BlueTeamAreaPage` → `BlueTeamAreaPage` |
| 27 | `/blueteam/rules` | `/research/red-blue/blueteam/rules` | `BlueTeamAreaPage` → `BlueTeamAreaPage` |
| 28 | `/blueteam/response` | `/research/red-blue/blueteam/response` | `BlueTeamAreaPage` → `BlueTeamAreaPage` |
| 29 | `/blueteam/verification` | `/research/red-blue/blueteam/verification` | `BlueTeamAreaPage` → `BlueTeamAreaPage` |
| 30 | `/observer` | `/research/red-blue/observer` | `ObserverPage` → `ObserverPage` |
| 31 | `/operation-modes` | `/research/red-blue/operation-modes` | `OperationModesPage` → `OperationModesPage` |
| 32 | `/app-factory` | `/research/red-blue/carriers` | `CarrierCenterPage` → `CarrierCenterPage` |
| 33 | `/app-factory/preview/html` | `/research/red-blue/carriers/preview/html` | `CarrierHtmlPreviewPage` → `CarrierHtmlPreviewPage` |
| 34 | `/app-factory/records` | `/research/red-blue/carriers/records` | `CarrierRecordsPage` → `CarrierRecordsPage` |
| 35 | `/app-factory/sessions` | `/research/red-blue/carriers/sessions` | `CarrierSessionsPage` → `CarrierSessionsPage` |
| 36 | `/attack-simulation` | `/research/network-security/attack-simulation` | `AttackSimulationPage` → `AttackSimulationPage` |
| 37 | `/defense-intelligence` | `/research/network-security/defense-intelligence` | `DefenseIntelligencePage` → `DefenseIntelligencePage` |
| 38 | `/link-simulation` | `/research/network-security/link-simulation` | `LinkSimulationPage` → `LinkSimulationPage` |
| 39 | `/egress` | `/research/network-security/egress` | `EgressPage` → `EgressPage` |
| 40 | `/content-match` | `/research/network-security/content-match` | `ContentMatchPage` → `ContentMatchPage` |
| 41 | `/vulnerability` | `/research/vulnerability/analysis` | `VulnerabilityAnalysisPage` → `VulnerabilityAnalysisPage` |
| 42 | `/findings` | `/research/vulnerability/findings` | `FindingsPage` → `FindingsPage` |
| 43 | `/optimization` | `/research/automation-testing/optimization` | `OptimizationCenterPage` → `OptimizationCenterPage` |
| 44 | `/blockchain` | `/research/financial-risk/blockchain` | `BlockchainWalletPage` → `BlockchainWalletPage` |
| 45 | `/target-analysis` | `/research/network-system/target-analysis` | `TargetAnalysisPage` → `TargetAnalysisPage` |
| 46 | `/crawler` | `/research/network-system/crawler` | `CrawlerPage` → `CrawlerPage` |
| 47 | `/range` | `/research/network-system/range` | `RangeOverviewPage` → `RangeOverviewPage` |
| 48 | `/range/targets` | `/research/network-system/range/targets` | `RangeTargetsPage` → `RangeTargetsPage` |
| 49 | `/range/targets/new` | `/research/network-system/range/targets/new` | `RangeTargetNewPage` → `RangeTargetNewPage` |
| 50 | `/range/targets/:ref` | `/research/network-system/range/targets/:ref` | `RangeTargetDetailPage` → `RangeTargetDetailPage` |
| 51 | `/range/checks` | `/research/network-system/range/checks` | `RangeChecksPage` → `RangeChecksPage` |
| 52 | `/range/authorization` | `/research/network-system/range/authorization` | `RangeAuthorizationPage` → `RangeAuthorizationPage` |
| 53 | `/range/test-config` | `/research/network-system/range/test-config` | `RangeTestConfigPage` → `RangeTestConfigPage` |
| 54 | `/range/tasks` | `/research/network-system/range/tasks` | `RangeTasksPage` → `RangeTasksPage` |
| 55 | `/range/results` | `/research/network-system/range/results` | `RangeResultsPage` → `RangeResultsPage` |
| 56 | `/range/evidence` | `/research/network-system/range/evidence` | `RangeEvidencePage` → `RangeEvidencePage` |
| 57 | `/range/reports` | `/research/network-system/range/reports` | `RangeReportsPage` → `RangeReportsPage` |
| 58 | `/access-control` | `/system/users` | `AccessControlPage` → `AccessControlPage` |
| 59 | `/access-control/members` | `/system/project-members` | `ProjectMembersPage` → `ProjectMembersPage` |
| 60 | `/settings` | `/system/settings` | `SettingsPage` → `SettingsPage` |
| 61 | `/policy` | `/system/security-policy` | `PolicyPage` → `PolicyPage` |
| 62 | `/developer-center` | `/system/developer-center` | `DeveloperCenterPage` → `DeveloperCenterPage` |
| 63 | `/platform` | `/system/platform` | `PlatformHubPage` → `PlatformHubPage` |
| 64 | `/platform/api-matrix` | `/system/api-matrix` | `PlatformApiMatrixPage` → `PlatformApiMatrixPage` |

> 说明：64 条中 63 条保留同一 React 组件（仅路由归位，组件代码/API/业务行为不变）；`/control/overview` 由旧 `ControlOverviewPage` 指向新 `AiOverviewPage` 聚合页，同时 `/ai-overview/workspace-overview` 仍保留 `ControlOverviewPage` 作为兼容入口。

---

## 6. 自动化验证对应项

- `p2Architecture.test.tsx`：12 一级导航、121 二级唯一、所有二级指向有效能力、能力 ID/路由唯一、64+1 旧路由覆盖 P0 65 旧路由、无链式重定向、状态枚举与映射。
- `p2Routing.test.tsx`：未登录拦截与登录后回原路径（含 query/hash）、根路径到 `/ai-overview`、12 个一级模块路由逐一加载、侧栏 12 模块 + 搜索 + 右侧面板显隐、非管理员拒绝管理员页、未知路由回退、旧路由重定向保留 query/hash 及动态项目参数、旧 `/access-control` 权限继续生效。
- 审计脚本 `scripts/audit/local_ai_p2_frontend_audit.py`：18/18 PASS（含旧路由覆盖、无链、目标全部已登记）。

（完）
