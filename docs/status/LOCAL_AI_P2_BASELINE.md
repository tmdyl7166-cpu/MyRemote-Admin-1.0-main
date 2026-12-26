# LOCAL_AI P2 基线（LOCAL_AI_P2_BASELINE）

- 任务：`TASK-LOCAL-AI-P2-001` — 产品入口与前端信息架构重构
- 阶段：P2
- 状态：`VERIFIED`（2026-12-26，全部验收项有真实代码/测试/审计/机器证据；详见 `LOCAL_AI_P2_ACCEPTANCE_REPORT.md`）
- 基线日期：2026-12-26（UTC+8）
- 基线 HEAD：`1f9e575f9fc5af31df18b476c6d9d5e59959d857`（`main`，提交信息“P1更新”）
- 产品定位：**Local AI Development & Research Platform / 本地 AI 开发与专业研究平台**
- 机器证据：`docs/status/evidence/local_ai_p2_frontend_audit.json`、`docs/status/evidence/local_ai_p2_verification.json`
- 只读保留的基线证据：`docs/status/evidence/local_ai_p0_frontend_inventory.json`（68 路由 / 61 页面 / 62 导航 / 200 API 调用 / 65 个唯一受保护旧路由）、`local_ai_p0_migration_matrix.json`（36 行）、`local_ai_p1_architecture_check.json`（24/24 PASS）

> 本文件及 P2 全部实现遵循“真实可执行、证据驱动”约束：不修改业务后端、不新增 DB 迁移、不删除旧功能、不伪造模型/Provider/Agent/知识库/评估运行数据；P3–P12 保持 `NOT_STARTED`，P2 完成即停止，不自动进入 P3。

---

## 1. 执行前基线（事实）

| 项目 | 基线值 | 证据/核对方式 |
|---|---|---|
| Git 分支 / HEAD | `main` @ `1f9e575f9fc5af31df18b476c6d9d5e59959d857` | `git rev-parse HEAD` |
| 主数据库 SHA-256 | `6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3` | 与 P1 基线一致；P2 未写入/迁移/替换 DB |
| P0 前端基线 | 68 路由（65 受保护 + `/login` + 2 catch-all）/ 61 页面文件 / 62 导航项（12 preview）/ 200 次 `apiRequest` 调用 | `local_ai_p0_frontend_inventory.json`（只读，不改写） |
| P0 模块映射 | 36 行（KEEP 4 / EXTEND 16 / MIGRATE 3 / ISOLATE 12 / RETIRE 1 / MERGE 0；NEW 5） | `local_ai_p0_migration_matrix.json`（只读，不重算覆盖） |
| P1 架构一致性检查 | 24 / 24 PASS | `local_ai_p1_architecture_check.json`（只读保留） |
| 操作系统 / Shell | Windows / PowerShell 7.6.4（执行机）；Node.js v22.23.2（P2 审计脚本用 `--experimental-strip-types` 导入纯 TS 配置） | 命令实测 |

---

## 2. P2-01 前端代码现状审计（执行前真实代码）

### 2.1 技术栈与工程结构

| 类别 | 执行前现状（实测自 `frontend/package.json` 与源码） |
|---|---|
| 前端框架 | React `^18.2.0` + TypeScript `^5.3.0` |
| 构建工具 | Vite `^7.3.8`、`@vitejs/plugin-react ^5.2.0` |
| 路由 | `react-router-dom ^7.18.8`；`frontend/src/router/index.tsx` 手写路由列表 |
| UI 组件库 | Ant Design `^5.12.0`、`@ant-design/icons ^5.2.0` |
| API 客户端 | `frontend/src/services/http.ts` 的 `apiRequest`（Axios 实例 + 认证头 + 401 处理）与 `services/api.ts` |
| 状态管理 | React Context（`AuthContext`、`BackendContext`）；无 Redux/Zustand |
| 布局 | `frontend/src/layouts/AdminLayout.tsx`（旧五工作区侧栏 + 顶部栏） |
| 导航配置 | `frontend/src/config/navigation.tsx` 单文件，五个工作区 + 观察方共 62 项（12 preview） |
| 测试体系 | Vitest `^5.1.2` + jsdom + `@testing-library/react`；`src/test/setup.ts` 自动 `cleanup`；20 个测试文件 / 121 个静态用例（P0 快照） |

### 2.2 旧路由 / 页面 / 导航 / 权限 / API 现状

- **旧路由**：68 条路由定义，其中受保护唯一路径 65 条（含 `/projects/:id`、`/redteam/info-capabilities/:key`、`/range/targets/:ref` 三个动态参数路由），公开路由 1 条 `/login`，另 2 条 catch-all 重定向。
- **旧页面**：`frontend/src/pages/` 61 个页面文件；`TestApplicationFactoryPage.tsx` 在旧路由中无登记（P0 已记录）；`BlueTeamAreaPage`、`RangeWorkflowsPage`、`ToolRegistryPage`、`TaskQueuePage` 等组件被多条路由复用（同一组件承担多个子路由视图）。
- **旧导航**：五工作区（开发与运维控制中心、项目运营、AI 对抗作战、工具调用中心、系统与平台管理）+ 观察方；`feature_status` 标记 12 项 `PREVIEW`；导航定义只用于侧栏/页头，未统一承载面包屑、页面能力、权限与旧路由映射。
- **权限守卫**：`RequireAuth` / 管理员判断分散在 App 与布局；页面级管理员权限检查主要为前端条件渲染，缺少统一“页面能力 → 权限”声明。
- **统一状态**：旧页面混用中文标签、`Tag` 自定义颜色与布尔值，无统一状态枚举；无 `UnifiedStatus` 映射层。
- **API 客户端**：`apiRequest` 已有 Bearer 认证、401 回调，但各页面自行拼装请求、loading/error/empty 处理各写一套；`/admin/*`、`/task-queue/*`、`/execution/*`、`/capabilities*`、`/tools*`、`/workflows*` 等真实 API 已存在。
- **现有真实能力承载页（未删除、P2 必须复用）**：
  - **Developer Center**：`DeveloperCenterPage`（旧 `/developer-center`），真实调用 developer-center 接口；
  - **AI 开发工作台基础件**：`ProjectProfilePage`（旧 `/projects/:id`）、`TasksPage`（旧 `/tasks`）以及 `project_profile` 后端能力；旧前端没有独立 AI Workbench 模块；
  - **Workflow**：`RangeWorkflowsPage`（旧 `/range/workflows`）、`WorkflowDesigner`（旧 `/range/workflows/designer` 等 7 条路由映射同一组件）；
  - **Tool Registry / 生命周期**：`ToolRegistryPage`、`ToolLifecyclePage`（旧 `/tools`、`/tools/lifecycle`）；
  - **Task Queue / Worker / Execution Control**：`TaskQueuePage`、`TasksPage`、`RangeNodesPage`（Worker/执行节点）、`EnvironmentsPage`、`ExecutionControlPage`（旧 `/tasks`、`/range/queue`、`/range/nodes`、`/environments` 等）；
  - **Evidence / Reports / 审批**：`EvidenceCenterPage`、`RangeEvidencePage`、`ReportsPage`、`RangeReportsPage`、`PolicyPage`、`AccessControlPage` 等；
  - **项目管理**：`ProjectsPage`、`ProjectProfilePage`、`ProjectMembersPage`；
  - **专业研究旧模块**：红蓝对抗、远程靶场、蓝方 8 个只读 `BlueTeamAreaPage` 区域、漏洞分析、爬虫/内容匹配/出口/载体/风控/钱包等共 55 个 `research` 页面（P2 归位，不删除）。

### 2.3 P2-01 识别的缺口 / 重复 / 风险

| 编号 | 现状问题 | P2 处理方式 |
|---|---|---|
| A-01 | 旧导航 62 项与产品 12 模块定位不一致；无统一配置派生菜单/面包屑/搜索/权限 | 新建 `navigationData.ts`（唯一配置）与 `navigation.tsx` 派生层；AdminLayout 只消费统一配置 |
| A-02 | 无页面能力注册表；未实现页面与真实页面混排，无 `INTERFACE_ONLY`/`PLANNED` 边界 | 新建 `pageCapabilities.ts`（170 条）与 `PlannedModulePage`；所有路由由注册表生成 |
| A-03 | 旧状态标签散落；无统一 6 态/9 态及后端状态映射 | 新建 `status.ts`、`UnifiedStatusTag.tsx` |
| A-04 | 旧页面各自拼 API、错误呈现不统一；新增需求需要直接改手写路由 | 保持 `apiRequest` 统一入口；不新增后端 API、不伪造响应；`http.test.ts` 补 401/404/abort |
| A-05 | 旧 65 个受保护路由如直接删除会使收藏链接失效 | 新建 `legacyRoutes.ts`：64 条重定向 + 1 条保留（`/capabilities`），目标均为已登记路由，无链式循环 |
| A-06 | 旧路由缺少统一管理员页面前端拦截；隐藏菜单不等于授权 | 路由层 `PageRouteGate` 对 `adminOnly` 页面渲染 `PermissionDeniedPage` 且不请求 `/admin/*`；后端 RBAC/AuthzContext 仍为权威 |
| A-07 | 旧布局无项目选择器、全局搜索、任务状态入口、主题切换、按需右侧面板 | 重构 `AdminLayout.tsx`、新增 `ThemeContext` / `ProjectContext`、默认深色 + 浅色兼容、移动端 Drawer |
| A-08 | `SettingsPage` 仅调用健康检查（无独立设置后端）；`TestApplicationFactoryPage` 无旧路由 | 分别登记为 `/system/settings`（`PARTIAL`、`allowOperations=false`、仅 GET `/health`）与 `/research/automation-testing/app-factory`（`INTERFACE_ONLY`、`PlannedModulePage` 不接假 API；保留原页面文件不删除） |
| A-09 | 模型/Provider/Agent/知识库/评估 5 个新领域后端 API 不存在（P0 证据只含旧 206 路径） | 仅建 `INTERFACE_ONLY` 总览或 `PLANNED` 子页；所有 `plannedApis` 仅作缺口声明，不发起请求、不放可用操作按钮 |

### 2.4 旧页面 → P2 目标归属概览（P2-01 审计口径）

按 `docs/status/evidence/local_ai_p2_frontend_audit.json` 的只读对照（目标页面所属模块）：

| P2 目标模块 | 旧唯一受保护路径数 | 说明 |
|---|---:|---|
| 01 AI 系统总览 | 2 | `/control/overview`、`/dashboard` |
| 03–04、07、11 模型/Provider/Agent/知识库/评估 | 0 | P0 无对应旧路由 |
| 05 DAG 工作流中心 | 1 | `/range/workflows` → `/workflows`（旧组件 `RangeWorkflowsPage` 保留） |
| 06 工具与能力中心 | 3 | `/tools`、`/tools/lifecycle` 重定向 + `/capabilities` 原位保留 |
| 08 AI 开发工作台 | 1 | `/projects/:id` → `/ai-workbench/repositories/:id`（`ProjectProfilePage`） |
| 09 专业研究能力 | 44 | 红蓝/靶场/蓝方/漏洞/爬虫/内容/风控/载体等旧页按 9 分类归位 |
| 10 执行与实验环境 | 6 | `/tasks`、`/range/queue`、`/range/nodes`、`/environments`、`/evidence`、`/reports` |
| 12 系统管理中心 | 8 | `/projects`、`/access-control*`、`/developer-center`、`/platform*`、`/policy`、`/settings` 等管理/配置入口 |
| **合计** | **65** | 64 条重定向 + 1 条原位保留；缺失 0、重复 0、链式循环 0 |

> 注：P0 的 36 项模块映射（KEEP/EXTEND/MIGRATE/ISOLATE/RETIRE/MERGE + NEW）保持原样，未在 P2 重新计算或覆盖；P2-01 的 65 路由审计是同一份 P0 证据的只读对照。

---

## 3. 与 P1 目标 IA 的关系（11 → 12 导航）

P1 架构阶段定义的目标导航为 11 个一级模块；本次 P2 任务书（`TASK-LOCAL-AI-P2-001` §三）要求将 **Provider 服务中心** 从原归属中独立为一级模块，并将原“工具与能力中心”重新编号，因此最终 P2 落地为 **12 个一级模块**：

| P2 编号 | P2 一级导航 | P1 11 导航对应 |
|---|---|---|
| 01 | AI 系统总览 | 01 |
| 02 | 本地模型中心 | 02 |
| 03 | Provider 服务中心 | P1 无独立一级（P1 归在 02/11 资源与配置） |
| 04 | Agent 智能体中心 | 03 |
| 05 | DAG 工作流中心 | 04 |
| 06 | 工具与能力中心 | 05 |
| 07 | 知识库中心 | 06 |
| 08 | AI 开发工作台 | 07 |
| 09 | 专业研究能力 | 08 |
| 10 | 执行与实验环境 | 09 |
| 11 | 能力评估中心 | 10 |
| 12 | 系统管理中心 | 11 |

P1 的架构合同与检查证据保留原样；本 P2 任务书为实施口径，`docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` 已追加 P2 实施说明，不删除 P1 历史内容。该差异不改变 P1 结论，也不构成 P2 失败项。

---

## 4. P2 实施边界与不变量（实测）

1. **后端无修改**：`git diff -- backend worker-agent clients migrations` 为空；`backend/`、`worker-agent/`、`clients/`、`migrations/` 无新增/修改/删除。
2. **数据库无变化**：主库 SHA-256 仍为 `6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3`；无新迁移文件；未执行任何 SQL 写入。
3. **旧功能未删除**：旧页面文件、旧 API 绑定、旧专业研究模块均保留；旧 65 受保护路由全部可达（64 重定向 + 1 原位兼容）。
4. **P0/P1 证据未改写**：`git diff -- docs/status/evidence/local_ai_p0_*.json docs/status/evidence/local_ai_p1_architecture_check.json` 为空。
5. **不提前进入 P3**：P3–P12 在执行台账与状态文档中均保持 `NOT_STARTED`；模型、Provider、Agent、知识库、评估仅登记入口与 `PLANNED`/`INTERFACE_ONLY` 状态。
6. **安全边界**：不轮换 `SECRET_KEY`、不重写 Git 历史、不执行 P1 安全卫生手册 H-01～H-07 的任何清理/轮换；Provider 凭据页面只显示脱敏状态与只读可用性检查。

---

## 5. 复核命令（只读）

```powershell
Set-Location 'D:\D\MyRemote-Admin-1.0-main'
git rev-parse HEAD
git status --short
git diff --stat -- backend worker-agent clients migrations
git diff -- docs/status/evidence/local_ai_p0_frontend_inventory.json docs/status/evidence/local_ai_p1_architecture_check.json
.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p2_frontend_audit.py
Get-FileHash -Algorithm SHA256 test_database.db
```

（完）