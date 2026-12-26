# LOCAL_AI P2 旧模块迁移报告（LOCAL_AI_P2_MIGRATION_REPORT）

- 任务：`TASK-LOCAL-AI-P2-001`
- 阶段：P2（步骤 P2-05 整合已有真实功能 + P2-06 未来入口 + P2-07 迁移专业研究模块）
- 状态：`VERIFIED`
- 日期：2026-12-26（UTC+8）
- 依据（只读，不重算覆盖）：
  - `docs/status/evidence/local_ai_p0_migration_matrix.json`（36 行：KEEP 4 / EXTEND 16 / MIGRATE 3 / ISOLATE 12 / RETIRE 1 / MERGE 0；NEW 5）
  - `docs/status/evidence/local_ai_p0_frontend_inventory.json`（65 个唯一受保护旧路由 / 61 页面文件 / 62 导航）
  - `docs/status/evidence/local_ai_p2_frontend_audit.json`（P2 迁移后 170 页面能力 / 64 重定向 + 1 保留 / 9 研究分类）

---

## 1. 迁移原则与结论

1. **不删除旧业务**：旧 61 个页面文件全部保留（P2 后 `frontend/src/pages/` 74 个 = 旧 61 + 新 13）；旧 65 个唯一受保护路由全部兼容（64 重定向 + 1 原位保留）。
2. **原组件优先复用**：64 条重定向中 63 条指向同一 React 组件（`RangeWorkflowsPage`、`ToolRegistryPage`、`ToolLifecyclePage`、`TaskQueuePage`、`RangeTargetsPage`、`Redteam*`、`BlueTeamAreaPage` 等原组件不变，仅路径归位）；1 条 `/control/overview` 指向聚合页 `AiOverviewPage`，旧 `ControlOverviewPage` 仍保留在 `/ai-overview/workspace-overview`。
3. **旧专业研究按 P0 映射归位**：44 个旧专业研究页面全部归入 09 专业研究能力（9 个分类），不删除旧页面、不改旧后端 API、不改旧业务逻辑；无真实业务的分类仅提供 `INTERFACE_ONLY` 入口。
4. **安全研究受权限与隔离约束**：旧专业研究页面沿用现有后端 RBAC/AuthzContext、项目授权、工具策略、审批与执行控制；P2 未放宽任何权限、未新建第二套用户/项目体系、未修改 RBAC。
5. **未执行 P0 RETIRE**：P0 的 1 项 RETIRE 候选与 13 项 RETIRE 待确认项均未在 P2 退役/删除任何模块或文件；需要管理员决策的事项仍保留在 P0 缺口与 P1 卫生手册。
6. **未实现能力不伪装**：09 研究分类中 `research/red-blue` 等旧功能保持“真实 API 原样接入”；逆向工程、数据分析、自定义研究项目分类为 `INTERFACE_ONLY`；蓝方 8 区域仍为既有只读预览（7 个 `BlueTeamAreaPage` 归入 `INTERFACE_ONLY`，仅声明既有 GET API；日志页 `BlueTeamLogsPage`）。

---

## 2. 迁移汇总（按目标模块 / 旧路由数量）

| 目标归属 | 旧唯一受保护路由 | 迁移方式 | 权限要求 | API 依赖 | 迁移状态 | 回归证据 |
|---|---:|---|---|---|---|---|
| 01 AI 系统总览 | 2（`/control/overview`、`/dashboard`） | `/control/overview` → `/ai-overview`（新聚合页）；`/dashboard` → `/ai-overview/project-dashboard`（原 `DashboardPage`）；旧 `ControlOverviewPage` 保留 `/ai-overview/workspace-overview` | authenticated；admin 聚合接口仅管理员请求 | 真实 `GET /health`、`/projects`、`/tools`、`/capabilities`、`/workflows`、`/tasks`、`/events`、`/task-queue/summary`、`/workers`、`/admin/dashboard`、`/admin/system`（仅 admin） | `PARTIAL`（AI 模型/Provider/Agent/资源无真实 API，显示“尚未接入”） | `p2Routing` 旧路由参数保留；`p2Pages` 真实统计/缺口/非管理员不请求 admin；`range.test` 兼容导航 |
| 05 DAG 工作流中心 | 1（`/range/workflows`） | `/range/workflows` → `/workflows`（原 `RangeWorkflowsPage`）；新增 `/workflows/node-config` 节点目录 | authenticated；写操作随后端既有策略 | 真实 `/api/v1/workflows*`、`/api/v1/workflow-runs*`、`GET /api/v1/workflows/node-types` | `PARTIAL`（当前后端仅支持 start/tool/approval/end；未来节点 `PLANNED · 尚未支持执行`） | `p2Pages` 15 条旧真实页面迁移回归（`/workflows`、`/workflows/designer`）；`workflowEngine.test.tsx` 既有测试 |
| 06 工具与能力中心 | 3（`/tools`、`/tools/lifecycle`、`/capabilities`） | `/tools` → `/capabilities/registry`（`ToolRegistryPage`）；`/tools/lifecycle` → `/capabilities/lifecycle`（`ToolLifecyclePage`）；`/capabilities` 原位保留为 `CapabilitiesOverviewPage`，旧能力中心内容移到 `/capabilities/catalog`（`CapabilityCenterPage`） | authenticated（沿用工具权限/项目范围） | 真实 `/api/v1/tools*`、`/api/v1/capabilities`、工具生命周期/执行记录接口；能力组合等 5 个规划页无后端 API | 真实工具/能力页 `REAL_IMPLEMENTED`/`PARTIAL`；能力组合/验证 5 页 `PLANNED` | `p2Pages` 回归 `/capabilities/registry`、`/capabilities/lifecycle`；`range.test` `/tools` 目标；`p2Routing` `/capabilities` 不重定向 |
| 08 AI 开发工作台 | 1（`/projects/:id`） | `/projects/:id` → `/ai-workbench/repositories/:id`（`ProjectProfilePage`）；新增 `/ai-workbench` 首页、`/ai-workbench/repository-analysis` | authenticated；项目作用域（项目成员可见范围由后端约束） | 真实 `GET /api/v1/projects`、项目源码画像（`project_profile` 既有接口）、`/tasks`；模型/Agent 执行未接入（`PLANNED`，不请求） | `PARTIAL`（真实项目画像/任务入口整合；代码生成/修改/对话/Agent 协作等 9 页 `PLANNED`） | `p2Routing` 动态 `/projects/:id` 重定向 + 项目上下文不丢失；`p2Pages` `/ai-workbench` 显示当前项目源码画像且不请求模型/Agent |
| 09 专业研究能力 | 44 | 按 9 个研究分类归位：旧路径重定向到 `/research/<category>/...` 并复用原组件（详见 §3） | authenticated + 既有项目授权/工具策略/审批/执行控制 | 各原模块既有真实 API（按分类见 §3；未改后端） | 真实/部分页面保留原状态；`INTERFACE_ONLY` 19 个不伪造后端 | `range.test` 分类与旧页映射；`p2Pages` `/research` 9 分类、`/research/network-system`/`reverse-engineering`、15 条旧真实页面回归（靶场、红方总览、情报能力） |
| 10 执行与实验环境 | 6（`/tasks`、`/range/queue`、`/range/nodes`、`/environments`、`/evidence`、`/reports`） | 分别重定向到 `/execution/tasks`（`TasksPage`）、`/execution/queue`（`TaskQueuePage`）、`/execution/nodes`（`RangeNodesPage`）、`/execution/environments`（`EnvironmentsPage`）、`/execution/evidence`（`EvidenceCenterPage`）、`/execution/reports`（`ReportsPage`）；新增 `/execution`、`/execution/budgets`、`/execution/logs`、`/execution/results`、`/execution/workers` 等 | authenticated；执行审批/取消/预算沿用既有后端授权与项目范围 | 真实 `/api/v1/tasks`、`/task-queue/*`、`/workers*`、`/execution-nodes*`、`/environments*`、`/executions/*`（预算/控制）、`/events`、`/evidence`、`/reports`、审批接口 | `REAL_IMPLEMENTED` 11 / `PARTIAL` 2 / `PLANNED` 1（沙箱管理 `PLANNED`） | `p2Pages` 回归任务/队列/执行节点/预算/证据/报告；既有 `taskQueue`/`executionControl`/`executionNodes` 测试 |
| 12 系统管理中心 | 8（`/projects`、`/access-control`、`/access-control/members`、`/settings`、`/policy`、`/developer-center`、`/platform`、`/platform/api-matrix`） | `/projects` → `/system/projects`（`ProjectsPage`）；`/access-control` → `/system/users`（`AccessControlPage`）；`/access-control/members` → `/system/project-members`（`ProjectMembersPage`）；`/settings` → `/system/settings`（原 `SettingsPage`，`PARTIAL` 只读健康检查）；`/policy` → `/system/security-policy`（`PolicyPage`）；`/developer-center` → `/system/developer-center`（`DeveloperCenterPage`）；`/platform` → `/system/platform`；`/platform/api-matrix` → `/system/api-matrix` | 其中 10 个管理员页 `adminOnly=true`（含 `/system/users` 等），前端 `PageRouteGate` 拦截 + 后端 RBAC 权威；`/settings` authenticated；`/system/credentials` 仅管理员 | 真实 `/api/v1/admin/*`、`/auth/me`、`/projects*`、`/credentials*`（只读 GET）、`/health`、developer-center 接口、平台结构/API 矩阵接口 | `REAL_IMPLEMENTED` 11 / `PARTIAL` 3 / `PLANNED` 1 | `p2Routing` 非管理员访问 `/access-control` 仍被拒绝、非管理员不请求 `/admin/*`；`p2Pages` 回归 `/system/developer-center`；`projectMembers`/`platform`/`developerCenter` 既有测试 |
| **合计** | **65** | 64 重定向 + 1 原位保留 | 未改变 RBAC/AuthzContext；未新建第二套权限 | 真实 API 原样保留；缺 API 的仅标 PLANNED（0 假接口） | 无旧功能被删除/替换为静态页 | 见 §5 自动化与回归结果 |

---

## 3. 专业研究 9 分类迁移明细（P2-07）

> 旧路径完整 44 条映射见 `LOCAL_AI_P2_ROUTE_INVENTORY.md` §5 与审计 JSON `legacy_routes.mappings`（目标在 `/research/...` 的 44 条）。`旧路由（代表）` 列列代表样例，完整逐条见上表；所有分类均为 `authenticated`，无管理员专属页面，安全研究执行继续受既有项目授权/工具策略/审批/隔离约束。

| 研究分类 | 新入口 | 页面数 / 状态（REAL/PARTIAL/INTERFACE_ONLY） | 旧路由数（代表旧路由） | 迁移方式 | API 依赖（真实/规划） | 迁移状态 | 回归结果 |
|---|---|---|---|---|---|---|---|
| 红蓝对抗研究 | `/research/red-blue` | 23 / 6 / 7 / 10 | 22（`/redteam`、`/redteam/overview`、`/redteam/activity-ledger`、`/redteam/info-capabilities`、`/blueteam*`、`/operation-modes`、`/attack-simulation` 等） | 原组件 `Redteam*`/`BlueTeam*`/`OperationModesPage` 复用；旧路径重定向到 `/research/red-blue/...`；蓝方 8 区域保留（7 个只读 `BlueTeamAreaPage` `INTERFACE_ONLY` + `BlueTeamLogsPage`） | 22 个既有真实 GET/POST API（`/attack-tools*`、`/capabilities`、`/environments`、`/evidence`、`/operation-modes*`、`/platform/approval-policy`、`/redteam/activity-ledger` 等）；无新增 | 迁移完成；真实页 `REAL_IMPLEMENTED`/`PARTIAL`，只读预览页面保留 `INTERFACE_ONLY`，不伪造 | `range.test` 分类存在 + 蓝方 8 区域路由 + `/blueteam/logs`；`p2Pages` `/redteam/overview`、`/redteam/info-capabilities`；`p2Routing` `/redteam/info-capabilities/website?lang=zh` 保留参数 + `/blueteam/logs` |
| 网络安全研究 | `/research/network-security` | 6 / 3 / 1 / 2 | 5（`/attack-simulation`、`/defense-intelligence`、`/link-simulation`、`/egress`、`/redteam/software-library` 等） | 原组件复用，重定向到 `/research/network-security/...`；出口/内容匹配/载体等页面原样保留 | 12 个真实 API（`/content/jobs*`、`/content/modes`、`/egress/*`、`/scenarios`、`/tools`、`/carrier*` 等）；无新增 | 迁移完成；真实/部分保留，未登记后端页面 `INTERFACE_ONLY` | 旧路由覆盖审计；`p2Architecture` 研究分类；旧页面原组件存在 |
| 漏洞分析与修复验证 | `/research/vulnerability` | 3 / 1 / 1 / 1 | 2（`/vulnerability`、`/findings`） | `/vulnerability` → `/research/vulnerability/analysis`（`VulnerabilityAnalysisPage`）；`/findings` → `/research/vulnerability/findings`（`FindingsPage`） | 4 个真实 API（`GET/PATCH /findings*`）；无新增 | 迁移完成；分析/发现页保留真实状态，“修复验证”后续扩展为 `INTERFACE_ONLY` | `p2Routing` `/vulnerability?tab=...` 保留参数；审计旧路由覆盖 |
| 逆向工程研究 | `/research/reverse-engineering` | 1 / 0 / 0 / 1 | 0 | 无旧页面；新建分类入口 `ResearchCategoryPage` | 无（`plannedApis` 仅作未来声明；P2 不请求） | `INTERFACE_ONLY`（仅入口，不伪造） | `p2Pages` `/research/reverse-engineering` 显示 INTERFACE_ONLY 文案 |
| 自动化测试 | `/research/automation-testing` | 3 / 0 / 1 / 2 | 1（`/optimization` → `/research/automation-testing/optimization`） | 旧 `OptimizationCenterPage` 复用；`TestApplicationFactoryPage` 保留原文件并登记 `/research/automation-testing/app-factory`（`INTERFACE_ONLY`，不接假 API） | 既有页面 API 原样保留；`app-factory` 无后端 API 声明；无新增 | 迁移完成；`OPTIMIZATION` 页面保留真实/部分状态；`app-factory` 标 `INTERFACE_ONLY` | 审计无孤儿页面文件；旧路由覆盖 |
| 数据分析 | `/research/data-analysis` | 1 / 0 / 0 / 1 | 0 | 无旧页面；新建分类入口 | 无（仅规划声明） | `INTERFACE_ONLY` | `p2Architecture` 9 分类全部注册 |
| 金融风控研究 | `/research/financial-risk` | 2 / 0 / 1 / 1 | 1（`/blockchain` → `/research/financial-risk/blockchain`，`BlockchainWalletPage`） | 旧 `BlockchainWalletPage` 复用；新建分类入口 | 既有旧页面 API 原样保留（未改后端）；无新增 | 迁移完成；旧钱包/区块链页保留真实/部分状态；其余 `INTERFACE_ONLY` | 审计旧路由覆盖；`p2Architecture` 分类 |
| 网络与系统分析 | `/research/network-system` | 14 / 13 / 0 / 1 | 13（`/target-analysis`、`/crawler`、`/range*`、`/range/targets*`、`/range/checks`、`/range/evidence`、`/range/reports`、`/range/workflows` 归 05 不在此） | 13 条旧靶场/目标分析/爬虫路径重定向到 `/research/network-system/range/...`、`target-analysis`、`crawler`；原组件 `Range*`/`TargetAnalysisPage`/`CrawlerPage` 复用；分类根页 `ResearchCategoryPage` 为 `INTERFACE_ONLY`（入口页） | 23 个真实 API（`/analysis/*`、`/crawler/*`、`/range/*`、`/attack-tools`、`/capabilities`、`/evidence`、`/reports`、`/tasks`、`/projects` 等）；无新增 | 迁移完成；真实远程靶场/检查/目标/证据/报告页 `REAL_IMPLEMENTED`/`PARTIAL` 保留，分类根页为入口 | `range.test` 13 条旧靶场路径全部注册 + `/crawler` 目标；`p2Pages` 15 条旧真实页面回归（`/research/network-system/range` 远程靶场总览）；`p2Routing` `/range?tab=...` 保留参数；既有 `range.test.tsx` 原用例通过 |
| 自定义研究项目 | `/research/custom-projects` | 1 / 0 / 0 / 1 | 0 | 无旧页面；新建分类入口 `ResearchCategoryPage` | 无（仅规划声明） | `INTERFACE_ONLY` | `p2Architecture` 9 分类；`p2Pages` `/research` 展示 9 分类 |
| **合计** | 9 分类根入口 + `/research` 总览 | **55（23 REAL / 13 PARTIAL / 19 INTERFACE_ONLY）** | **44** | 44 条旧路径重定向复用原组件；无删除 | 真实 API 原样保留（无新增后端） | 9 分类全部注册并可访问 | 旧 44 条路由审计覆盖 + 上述自动化用例 |

---

## 4. 非研究旧模块逐项迁移清单（含 P2-05 真实功能整合）

| 旧模块/页面 | 旧路由 | 新归属 / 路由 | 迁移方式 | 权限 | API 依赖 | 迁移状态 | 回归结果 |
|---|---|---|---|---|---|---|---|
| 控制中心总览 | `/control/overview` | 01 `/ai-overview`（`AiOverviewPage`）；旧组件保留 `/ai-overview/workspace-overview` | 重定向 + 聚合替换（旧组件入口保留） | authenticated | `/health`、`/tools`、`/capabilities`、`/workflows`、`/tasks`、`/events`、`/task-queue/summary`、`/workers`、admin 聚合（仅 admin） | 整合完成（`PARTIAL`） | `p2Routing` `/control/overview?x=1#h` 保留参数；控制台页兼容入口 `range.test` |
| 项目运营仪表盘 | `/dashboard` | 01 `/ai-overview/project-dashboard`（原 `DashboardPage`） | 重定向 + 原组件复用 | authenticated（admin 接口仅 admin） | `/dashboard` 相关既有接口 | 保留真实（`PARTIAL`） | 审计路由覆盖；`p2Routing` 根路径/旧路由测试 |
| 项目管理 | `/projects` | 12 `/system/projects`（`ProjectsPage`） | 重定向 + 原组件复用 | authenticated（项目可见范围由后端约束） | 真实 `/api/v1/projects*` | 保留真实 | 审计路由覆盖；`p2Pages` `/ai-workbench` 项目列表真实接口 |
| 项目画像/详情 | `/projects/:id` | 08 `/ai-workbench/repositories/:id`（`ProjectProfilePage`） | 重定向（保留动态 id）+ 原组件复用 | authenticated + 项目成员范围 | `GET /api/v1/projects`、项目源码画像既有接口 | 整合完成（`PARTIAL`） | `p2Routing` 动态重定向、`art_current_project` 保持、项目选择器显示项目名；既有 `projectProfile` 测试 |
| Developer Center | `/developer-center` | 12 `/system/developer-center`（`DeveloperCenterPage`） | 重定向 + 原组件复用 | admin | 既有 developer-center 真实接口 | 保留真实（管理员） | `p2Pages` 15 条旧页面回归（`/system/developer-center`）；`p2Routing` `/developer-center?tab=x` 保留参数；既有 `developerCenter.test.tsx` |
| 工作流 | `/range/workflows` + `/range/workflows/designer` 等 7 路由 | 05 `/workflows*`（`RangeWorkflowsPage` + 新增节点目录） | `/range/workflows` 重定向 + 原组件复用；新 IA 子路由均复用/扩展 | authenticated | 真实 `/workflows*`、`/workflow-runs*`、`/workflows/node-types` | 整合完成（`PARTIAL`，不重写 Workflow Engine） | `p2Pages` `/workflows`、`/workflows/designer` 回归 + 节点目录 4 真实类型；既有 `workflowEngine.test.tsx` |
| 工具注册表 / 生命周期 | `/tools`、`/tools/lifecycle`、`/capabilities` | 06 `/capabilities/registry`、`/capabilities/lifecycle`、`/capabilities`（新总览）与 `/capabilities/catalog`（旧能力中心） | 重定向 + 原组件复用；`/capabilities` 原位保留 | authenticated | 真实 `/tools*`、`/capabilities`、生命周期/执行记录接口 | 整合完成（`REAL`/`PARTIAL`） | `p2Pages` 回归工具注册表/生命周期；`p2Routing` `/tools?x` 保留参数、`/capabilities` 不重定向；既有 `toolRegistry`/`toolLifecycle` 测试 |
| 任务管理 / 任务队列 / Worker & 节点 / 环境 | `/tasks`、`/range/queue`、`/range/nodes`、`/environments` | 10 `/execution/tasks`、`/execution/queue`、`/execution/nodes`、`/execution/environments`（原 `TasksPage`、`TaskQueuePage`、`RangeNodesPage`、`EnvironmentsPage`） | 重定向 + 原组件复用；不新建第二套队列 | authenticated；执行控制沿用后端授权 | 真实 `/tasks`、`/task-queue/*`、`/workers*`、`/execution-nodes*`、`/environments*` | 整合完成（`REAL_IMPLEMENTED`） | `p2Pages` 15 条回归（tasks/queue/nodes）；`p2Routing` `/tasks?tab=pending#top`、`/range/queue?status=queued` 保留；既有 `taskQueue.test.tsx`、`executionNodes.test`、`executionControl.test` |
| 执行控制 / 预算 / 日志 / 结果 | `/range` 等旧执行控制入口（由 01/10 聚合） | 10 `/execution`、`/execution/budgets`、`/execution/logs`、`/execution/results`、`/execution/approvals`、`/execution/retry`、`/execution/workers` | 新增聚合入口 + `ExecutionControlPage` 原真实接口复用；原执行控制后端不重写 | authenticated；取消/重试/预算写操作沿用既有后端授权与审批 | 真实 `/executions/*`、`/execution-*`、`/approval*` 等既有接口 | 整合完成（`PARTIAL`；`/execution/sandbox` 为 `PLANNED`） | `p2Pages` 回归 `/execution/budgets`；`p2Routing` `/range?tab=x` 保留参数；既有 `executionControl.test.tsx` |
| 证据 / 报告 | `/evidence`、`/reports` | 10 `/execution/evidence`、`/execution/reports`（原 `EvidenceCenterPage`、`ReportsPage`） | 重定向 + 原组件复用 | authenticated + 项目范围 | 真实 `/api/v1/evidence`、`/api/v1/reports` | 整合完成（`REAL_IMPLEMENTED`/`PARTIAL`） | `p2Pages` 回归 `/execution/evidence`、`/execution/reports`；旧路由覆盖 |
| 访问控制 / 成员 / 策略 / 平台 / 设置 | `/access-control`、`/access-control/members`、`/policy`、`/platform`、`/platform/api-matrix`、`/settings` | 12 `/system/users`、`/system/project-members`、`/system/security-policy`、`/system/platform`、`/system/api-matrix`、`/system/settings` | 重定向 + 原组件复用（`SettingsPage` 保留，`PARTIAL`、`allowOperations=false`、仅真实 `/health`） | 管理员页 `adminOnly=true`（`/system/settings` authenticated）；后端 RBAC 权威 | 真实 `/admin/*`、`/projects*`、`/auth/me`、`/health` 等既有接口；无新 API | 整合完成（真实页保留；设置页不伪造后端） | `p2Routing` 非管理员旧 `/access-control` 仍被拒绝且不请求 `/admin/*`；`range.test` 旧路由映射；既有 `projectMembers`/`platform` 测试 |

---

## 5. 回归测试与证据对应

- **15 条旧真实页面迁移回归**（`p2Pages.test.tsx` 最后一组，全部通过）：`/system/developer-center`（Developer Center）、`/workflows`（工作流总览）、`/workflows/designer`（工作流设计器）、`/capabilities/registry`（工具注册表）、`/capabilities/lifecycle`（工具生命周期）、`/execution/tasks`（任务管理）、`/execution/queue`（任务队列）、`/execution/workers`（Worker 管理）、`/execution/nodes`（执行节点）、`/execution/budgets`（资源预算）、`/execution/evidence`（证据中心）、`/execution/reports`（报告中心）、`/research/network-system/range`（远程靶场总览）、`/research/red-blue/overview`（红方运营总览）、`/research/red-blue/info-capabilities`（情报能力中心）。
- **14 条旧路由兼容重定向用例**（`p2Routing.test.tsx`，全部通过）：覆盖 10 条旧路由 query/hash 保留 + 动态 `/projects/:id` 项目上下文不丢失 + `/capabilities` 原位保留 + 旧 `/access-control` 非管理员拒绝 + 目标 API 404 统一错误呈现。
- **既有旧测试回归**：`frontendIa.test.tsx`、`range.test.tsx`、`infoCapability.test.tsx`、`developerCenter.test.tsx`、`workflowEngine.test.tsx`、`taskQueue.test.tsx`、`executionControl.test.tsx`、`executionNodes.test.tsx`、`projectMembers.test.tsx`、`platform.test.tsx`、`redteamLedger.test.tsx`、`auth.test.tsx` 等全部纳入全量 `npm run test:ci`；最终结果见 `LOCAL_AI_P2_TEST_REPORT.md` 与 `local_ai_p2_verification.json`。
- **边界不变量**：审计脚本检查 `git diff -- backend worker-agent clients migrations` 为空、`migrations` 无未跟踪文件、P0/P1 权威证据 diff 为空、主库 SHA-256 与 P1 一致。
- **未删除清单确认**：P2 无文件删除（`git status` 无 `D`）；P0 61 个页面文件全部保留；旧 API 无删除；专业研究模块无退役。

---

## 6. 剩余迁移事项（移交后续阶段，不在 P2 越权）

| 事项 | 当前状态 | 归属 |
|---|---|---|
| 红蓝蓝方只读预览页面补真实后端/保持预览/退役评估 | 保留只读，不删除 | P9（需管理员确认） |
| `SettingsPage` 无独立设置后端 | `PARTIAL` 只读，不伪造设置保存 | 后续配置阶段（P3/P4/P12 按需） |
| `TestApplicationFactoryPage` 无后端 API | 已登记为 `INTERFACE_ONLY`，不接假 API | P9 评估 |
| 模型/Provider/Agent/知识库/评估后端及运行引擎 | 仅 `INTERFACE_ONLY`/`PLANNED` 入口 | P3/P4/P5/P8/P10 |
| DAG 工作流扩展节点 / 节点执行引擎 | 当前仅 start/tool/approval/end；未来节点标 `PLANNED` | P6 |
| P0 的 13 个裸 SQL 归档、根目录遗留清理、凭据轮换、Git 历史/索引卫生 | 未执行，待管理员确认 | 管理员决策（P1 安全手册 H-01～H-07） |

（完）