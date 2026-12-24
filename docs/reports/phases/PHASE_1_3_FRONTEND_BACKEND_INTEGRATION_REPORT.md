# Phase 1.3 — 前端与后端真实业务集成报告

## 一、阶段信息

- 项目：MyRemote-Admin-1.0
- 开发分支：`main`
- 开发基线 Commit：`bda3c6bb269384fdc0061a9e3982863066b32b9c`
- Phase 1.3 功能实现提交：`dd80b63a423a0e9c6fdec38c95958ba6faafa24c`
- Phase 1.3 文档同步提交：`65fdc8f7369d7e5646b91f5d534008dabcb3e764`
- Phase 1.3 功能提交 CI：`51175187436`（https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51175187436，成功）
- Phase 1.3 文档同步 CI：`51176892616`（https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51176892616，成功）
- 上一阶段：Phase 1.2.3 功能提交 `42a243dbf47f7870b3720cc7f263943de2846388`，CI `51150449017`；文档基线提交 `bda3c6bb269384fdc0061a9e3982863066b32b9c`，CI `51151033187`。

## 二、阶段目标与实际完成情况

本阶段目标是完成现有真实 API 的前端集成，清理前端 Mock，不新增没有真实业务逻辑的假接口。

### Phase 1.3.1 公共 API 接入层与数据状态统一

- `frontend/src/types/api.ts` 补齐后端真实字段：`ApiEnvironment.isolation_evidence`、`isolation_verified_at`；`ApiEnvironmentTarget.verified_ips`、`verified_at`。
- 统一请求层继续使用 `frontend/src/services/http.ts`：JWT Bearer 注入、401 全局失效处理（清除会话回到登录页）、403 权限不足、422 / 404 / 500 与网络异常显式错误信息。
- 所有真实业务页面通过 `frontend/src/services/*.ts` 读写后端，不使用本地 `setState` 冒充持久化。
- API 地址通过 `VITE_API_BASE_URL` 或默认 `/api/v1` 配置，不写死公网 IP 或域名。
- 新增 `frontend/API_PAGE_MATRIX.md`：逐页记录接口、请求方式、返回字段、写操作及后端 API 缺口。
- 布局通知中心从演示通知改为 `GET /events?limit=6` 真实最近事件。

### Phase 1.3.2 核心业务页面真实集成

| 页面 | 结果 |
|---|---|
| Login | 真实 `POST /auth/login` + `GET /auth/me`；无演示账号绕过 |
| Projects | 真实列表、详情、创建、编辑、删除 / 归档；展示负责人、环境、授权范围 |
| Environments | 真实环境与目标 CRUD、启停、检查；新增展示 `isolation_evidence`、`isolation_verified_at`、目标 `verified_ips`、`verified_at`；明确区分“环境已创建 / 检查已发起并完成 / 检查通过 / 隔离证据验证通过” |
| Attack Simulation | 真实场景列表、分类、详情、创建、更新，展示允许工具、风险等级、授权要求 |
| Tasks | 真实任务列表、详情、创建、编辑、提交、批准、拒绝、执行、暂停、恢复、取消、事件时间线、执行记录、策略评估、证据、审批记录、结果接口；状态以后端为准 |
| Tool Registry | 真实工具列表、详情、Runner 列表、启停更新；展示三个内置 Runner 实际注册状态；不提供动态上传 / 任意脚本入口 |
| Evidence Center | 真实证据列表、详情、只读 SHA-256 校验、原始字节下载；校验失败显式展示 mismatch / 文件缺失 |

### Phase 1.3.3 Dashboard 与 Policy Center 真实化

- Dashboard：项目、任务、待审批数、证据数量与哈希状态、最近事件均来自真实 API；防御统计改为“尚未连接 UDA-Manager”，执行节点显示“尚未接入执行节点”，AI 显示“可选 AI 能力未启用”；移除 `demoDefenseResponses`。
- Policy Center：重写为真实数据页面：
  - 策略评估记录来自 `GET /tasks/{ref}/policy-evaluations`，展示阶段、决策、检查项通过 / 失败明细与未通过原因；
  - 待审批任务来自 `GET /tasks` 中 `SUBMITTED` 任务，批准 / 拒绝调用真实 `POST /tasks/{ref}/approve|reject`；
  - 移除虚构策略规则开关与新建规则入口；策略规则 CRUD、RBAC 配置明确标注“后续开发”；展示实际评估中出现过的检查项统计。

### Phase 1.3.4 尚未实现页面的真实性处理

- 保留页面与整体导航。
- Reports、Defense Intelligence、Link Simulation、Test Application Factory、Vulnerability Analysis、Optimization Center、Blockchain & Wallet 统一使用 `frontend/src/components/ModuleStatusPage.tsx`：
  - 明确显示“该业务中心尚未接入后端 API”；
  - 列出规划功能与后端 API 缺口清单；
  - 不展示演示记录，不提供假写入或假成功反馈。
- Settings 页：保留真实后端健康探测；基础设置、AI 引擎、证据存储配置标注“尚未接入 / 后续开发”，不提供假保存。

### Phase 1.3.5 测试、依赖安全与前端性能

**后端测试**

- 原有 135 项测试全部保持通过。
- 新增 `backend/tests/test_phase_1_3_api_integration.py`（5 项）：未认证 / 登录错误结构、404 / 422 错误结构、普通用户项目权限边界、环境 `isolation_evidence` 与目标 `verified_ips` / `verified_at` 及变更重置、非法任务状态转换与未执行 `executed=false`。
- 新增 `pytest.ini`，设置 `asyncio_default_fixture_loop_scope = function`，消除 pytest-asyncio 弃用警告。
- 实测结果：**140 passed, 0 failed**。

**前端测试**

- 引入 Vitest + React Testing Library + jsdom。
- 新增 4 个测试文件、15 项测试：
  - `src/services/http.test.ts`（6 项）：JWT 认证头、401 失效处理、403 / 422 / 500、网络异常、策略拒绝 detail 解析；
  - `src/services/services.test.ts`（4 项）：项目 CRUD、环境与目标登记及检查、任务提交 / 批准 / 拒绝 / 执行、证据只读校验；
  - `src/test/auth.test.tsx`（1 项）：真实登录写入 JWT，401 清除失效会话；
  - `src/test/pages.test.tsx`（4 项）：Policy Center 真实评估与审批交互、Evidence 真实校验展示、Dashboard 不显示伪造防御统计、Reports 不展示演示报告。
- 实测结果：**15 passed, 0 failed**（4 个测试文件）。

**npm 依赖安全**

- 执行 `npm audit --json`。
- 修复前：4 项漏洞（critical 1、high 1、moderate 2）
  - `vite` critical（`<=6.4.5`），直接依赖；
  - `react-router-dom` moderate（直接依赖，依赖链 `react-router`）；
  - `react-router` high（`react-router-dom` 传递依赖）；
  - `esbuild` moderate（`vite` 传递依赖）。
- 修复方式：升级兼容主版本，未使用 `npm audit fix --force`：
  - `vite` `^5` → `^7.3.8`；
  - `@vitejs/plugin-react` `^4` → `^5.2.0`；
  - `react-router-dom` `^6` → `^7.18.8`。
- 修复后 `npm audit`：**found 0 vulnerabilities**。

**前端构建性能**

- 全部路由页面改为 `React.lazy` 动态加载（`frontend/src/router/index.tsx`）。
- `frontend/vite.config.ts` 拆分 vendor 构建块。
- 原单一 JS 构建块约 1.35 MB；拆分后主要构建块：
  - `vendor-antd` 493.50 kB（gzip 136.58 kB）
  - `vendor-rc` 343.43 kB（gzip 116.65 kB）
  - `vendor-react` 177.68 kB（gzip 58.50 kB）
  - `index` 23.17 kB（gzip 8.97 kB）
  - 各页面独立小构建块（1–26 kB）
- 首屏不再同时加载全部页面代码。

**CI 工作流维护**

- `.github/workflows/ci.yml` 更新：`actions/checkout@v7`、`actions/setup-python@v7`、`actions/setup-node@v7`（Node 24 运行时，消除 Node 20 弃用警告）；前端 Node 版本更新为 22。
- 新增前端测试步骤 `npm run test:ci`。

## 三、修改文件清单

新增：
- `backend/tests/test_phase_1_3_api_integration.py`
- `pytest.ini`
- `frontend/src/components/ModuleStatusPage.tsx`
- `frontend/src/test/setup.ts`
- `frontend/src/test/auth.test.tsx`
- `frontend/src/test/pages.test.tsx`
- `frontend/src/services/http.test.ts`
- `frontend/src/services/services.test.ts`
- `frontend/vitest.config.ts`
- `frontend/API_PAGE_MATRIX.md`
- `PHASE_1_2_3_HTTP_BUDGET_AND_DOCS_REPORT.md`
- `PHASE_1_3_FRONTEND_BACKEND_INTEGRATION_REPORT.md`（本报告）

修改：
- `.github/workflows/ci.yml`
- `frontend/package.json`、`frontend/package-lock.json`
- `frontend/vite.config.ts`
- `frontend/src/router/index.tsx`
- `frontend/src/types/api.ts`
- `frontend/src/services/api.ts`
- `frontend/src/layouts/AdminLayout.tsx`
- `frontend/src/pages/DashboardPage.tsx`
- `frontend/src/pages/PolicyPage.tsx`
- `frontend/src/pages/EnvironmentsPage.tsx`
- `frontend/src/pages/SettingsPage.tsx`
- `frontend/src/pages/ReportsPage.tsx`
- `frontend/src/pages/DefenseIntelligencePage.tsx`
- `frontend/src/pages/LinkSimulationPage.tsx`
- `frontend/src/pages/TestApplicationFactoryPage.tsx`
- `frontend/src/pages/VulnerabilityAnalysisPage.tsx`
- `frontend/src/pages/OptimizationCenterPage.tsx`
- `frontend/src/pages/BlockchainWalletPage.tsx`
- `VERSION_HISTORY.md`、`MILESTONE_PROGRESS.md`、`PROGRESS_GAP_ASSESSMENT.md`、`项目部署核心.md`

删除：
- `frontend/src/mock/*.ts`（13 个演示数据文件）
- `frontend/src/hooks/useDemoAction.ts`
- `frontend/src/types/index.ts`

## 四、后端 API 变化

本阶段**没有新增或修改后端业务 API**。后端继续作为 Policy Engine、授权、环境隔离与 Runner 执行的唯一权威；前端只调用既有接口。新增内容仅为后端回归测试与测试配置。

## 五、Mock 清理情况表

| 位置 | 处理 |
|---|---|
| `frontend/src/mock/` 全部 13 个文件 | 已删除 |
| Dashboard `demoDefenseResponses` | 已移除，改为“尚未连接 UDA-Manager” |
| PolicyPage `demoPolicies` / `demoApprovals` | 已移除，改为真实策略评估与任务审批 |
| AdminLayout 演示通知 | 改为真实 `/events` 最近事件 |
| Settings 演示保存 | 改为“尚未接入 / 后续开发”，无假保存 |
| 7 个未实现业务中心页面 | 统一为“尚未接入”状态页，不展示演示数据 |

## 六、统一验收命令与实测结果

| 命令 | 结果 |
|---|---|
| `python -m compileall -q backend` | 通过 |
| `python -m pytest backend/tests -q` | **140 passed**（79.91s） |
| `cd frontend && npm ci` | 通过 |
| `npm run test:ci` | **15 passed**（4 个测试文件） |
| `npm run build` | 通过（类型检查 + Vite 生产构建，6.31s） |
| `npm audit` | **found 0 vulnerabilities** |
| `git diff --check` | 通过 |

CI 结果：Phase 1.3 功能提交 CI 运行 `51175187436` 已成功（[运行链接](https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51175187436)）：Job「Backend tests (pytest)」成功；Job「Frontend tests, type-check and build」成功。

## 七、未完成事项与说明（不得视为已完成）

1. **Playwright 浏览器 E2E 流程未实现、未执行**：本阶段未新增 Playwright 依赖与真实浏览器 E2E 用例，也未执行“登录 → 创建项目 → 创建环境 → 登记目标 → 环境检查 → 创建任务 → 提交审批 → 批准 → 执行 → 查看结果 → 验证证据 → 下载证据”的浏览器流程。该流程目前只有后端 pytest E2E 与前端 Vitest 覆盖。后续需在具备浏览器与完整服务编排的环境补充并实跑。
2. **真实浏览器 UI 目视验证未执行**：本环境没有 Chrome，未对页面渲染、布局、交互做浏览器级人工检查；前端的验证基于 Vitest 组件 / 服务测试、TypeScript 检查与生产构建。
3. **策略规则 CRUD / RBAC 配置 / 系统设置保存 API 未实现**：按任务书要求仅标注“后续开发”，未新增假接口。
4. **未实现业务中心后端 API**：Reports、Defense Intelligence、Link Simulation、Test Application Factory、Vulnerability Analysis、Optimization Center、Blockchain & Wallet 仍缺后端模型与接口；当前页面只显示缺口清单。
5. **真实环境验证有限**：后端测试与前端测试使用本地回环模拟目标与临时 SQLite，尚未在真实隔离测试网络 / 多执行节点环境验证。
6. **执行节点注册、UDA-Manager 只读对接、AI 可选能力**均未接入，Dashboard 已如实标注。

## 八、下一阶段建议

进入 Phase 1.4：完整安全测试执行闭环。

- 补齐完整流程：项目授权 → 环境检查 → 目标登记 → 场景选择 → 任务创建 → 审批 → Runner 调度 → 执行结果 → 证据归档 → 漏洞发现 → 测试报告。
- 补充真实浏览器 E2E 自动化与视觉验证。
- 按缺口清单逐步实现报告、漏洞、链接模拟等后端业务，保持后端为唯一授权权威。
