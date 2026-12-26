# LOCAL_AI_P2_TEST_REPORT — P2 自动化验证与回归测试报告

> 任务：`TASK-LOCAL-AI-P2-001`（产品入口与前端信息架构重构）
> 报告日期：2026-12-26（UTC+8）
> 基线 HEAD：`1f9e575f9fc5af31df18b476c6d9d5e59959d857`（`main`，“P1更新”），P2 改动未提交
> 机器证据：`docs/status/evidence/local_ai_p2_verification.json`、`docs/status/evidence/local_ai_p2_frontend_audit.json`（18/18 PASS）
> 说明：本报告只记录实际执行过的命令与真实输出；未执行的项明确标“未执行”，不把单测/DOM 测试冒充真实浏览器实测。

---

## 1. 结果总览

| 检查项 | 命令 / 工具 | 结果 | 证据 |
|---|---|---|---|
| P2 只读前端审计 | `.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p2_frontend_audit.py` | **18/18 PASS，0 FAIL**（exit 0） | `local_ai_p2_frontend_audit.json`（最终刷新生成时间见验证 JSON 与审计 JSON）；`local_ai_p2_verification.json` |
| TypeScript 类型检查 | `npx tsc --noEmit`（`frontend/`） | **exit 0，无错误输出** | 本轮在最终前端代码（含 `index.html`、`SettingsPage.tsx`、`package.json` 最终改动）之后重跑；`local_ai_p2_verification.json` |
| 前端生产构建 | `npm run build`（`frontend/`） | **exit 0，built in 33.47s**（vite） | `local_ai_p2_verification.json`；运行日志 `%TEMP%\p2_build_final.log`（临时文件，不提交） |
| 前端全量测试 | `npm run test:ci`（`vitest run --maxWorkers=2`） | **24/24 测试文件通过；209/209 用例通过；0 失败；Duration 749.73s** | 完整日志 `%TEMP%\p2_test_ci.log`（临时文件）；汇总行与逐文件结果见 §4 与验证 JSON |
| P2 新增自动化测试 | `p2Architecture.test.tsx` + `p2Routing.test.tsx` + `p2Pages.test.tsx` + `http.test.ts` | **3 个新增测试文件 75 用例 + `http.test.ts` 9 用例全部通过** | 同上全量日志 |
| 旧功能回归 | 全量 21 个既有测试文件（旧 20 个 + `http.test.ts` 扩展）+ 15 条旧真实页面迁移回归 | **21/21 既有测试文件通过；15/15 旧真实页面路由可加载且组件/数据回归通过** | 全量日志；`p2Pages.test.tsx` |
| 数据库 / 后端边界 | 审计 C13–C16 + `git diff --name-only -- backend worker-agent clients migrations` | **主库 SHA-256 不变；后端/Worker/客户端/迁移目录 diff 为空；P0/P1 证据未改** | `local_ai_p2_frontend_audit.json` `boundaries`、`baseline` |
| 真实浏览器实测 | 真实后端 + 浏览器登录 | **未执行**（原因与授权后复现步骤见 §5） | 本报告 §5；验证 JSON `browser_real_e2e` |

**结论**：P2 前端架构与自动化验证范围内，审计、TypeScript、生产构建、全量前端测试、旧功能回归、数据库/后端边界均实测通过；真实浏览器登录/菜单切换/项目切换/权限拒绝实测未执行（无授权隔离临时后端/数据库副本），因此本报告不为该项背书；详细未验证项见 §9。

---

## 2. 测试环境与基线

| 项 | 值 |
|---|---|
| 仓库 | `D:\D\MyRemote-Admin-1.0-main`（Windows，PowerShell 7.6.4） |
| Node / npm | Node v22.23.2；前端依赖按 `frontend/package-lock.json` 既有安装（本轮未新增/升级依赖） |
| 前端栈 | React 18.2 + React Router DOM 7.18.8 + TypeScript 5.3 + Vite 7.3.8 + Vitest 5.1.2 + Testing Library 16.3.3 + Ant Design 5.12 |
| 测试脚本 | `frontend/package.json`：`"test:ci": "vitest run --maxWorkers=2"`（仅并发参数调整，见 §6） |
| Python（审计脚本） | `.\backend\venv\Scripts\python.exe`；脚本只读，通过 `node --experimental-strip-types --input-type=module` 导入纯 TS 配置 |
| Git 基线 | `main` @ `1f9e575f9fc5af31df18b476c6d9d5e59959d857`；P2 工作区改动未提交 |
| P0/P1 权威证据 | `local_ai_p0_frontend_inventory.json`（68 路由 / 61 页面 / 62 导航 / 200 API 调用 / 65 唯一受保护旧路由）、`local_ai_p0_migration_matrix.json`、`local_ai_p1_architecture_check.json`（24/24 PASS）均只读保留，审计 C15 确认未改写 |
| 主库 | `test_database.db`，SHA-256 `6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3`（与 P1 一致） |

> 注：P1 架构检查脚本对应 P1 阶段门禁（要求 P2 为 `NOT_STARTED`），P2 完成后该历史门禁自然不再成立，本轮未重跑覆盖 P1 证据 JSON；P2 门禁以 `local_ai_p2_frontend_audit.py` 与 `local_ai_p2_verification.json` 为准。

---

## 3. 只读前端审计结果（18/18 PASS）

脚本：`scripts/audit/local_ai_p2_frontend_audit.py`；输出：`docs/status/evidence/local_ai_p2_frontend_audit.json`。

| 检查 | 结果 | 实测关键值 |
|---|---|---|
| P2-C01 12 个一级导航全部存在 | PASS | `primary=12` |
| P2-C02 二级导航唯一且全部指向已登记页面能力 | PASS | `secondary=121, duplicates=0, failures=0` |
| P2-C03 页面能力 ID 与路由模板无重复 | PASS | `capabilities=170, duplicate_ids=0, duplicate_routes=0` |
| P2-C04 所有页面能力引用的组件真实存在 | PASS | `missing_components=[]` |
| P2-C05 不存在未登记的页面文件 | PASS | `page_files=74, orphan=[]` |
| P2-C06 P0 全部 65 个唯一受保护旧路由被兼容映射覆盖 | PASS | `p0_protected=65, legacy=64, retained=1, missing=[], extra=[]` |
| P2-C07 旧路由目标全部已登记、无自指/链式重定向循环 | PASS | `unregistered=0, chains=0, duplicate_from=0` |
| P2-C08 PLANNED 页面不声明可用操作和真实后端 API，且全部使用统一规划页 | PASS | `planned=57, allowOperations=[], backendApis=[], nonStub=[]` |
| P2-C09 INTERFACE_ONLY 页面不声明可用操作；既有只读接口声明均为 GET | PASS | `interface_only=25, allowOperations=[], exceptions=7, nonGet=[]` |
| P2-C10 页面能力状态枚举合法、字段完整、模块归属有效 | PASS | `invalid_statuses=[], missing_fields=[], unknown_modules=[], invalid_permissions=[]` |
| P2-C11 管理员专属页面均有明确权限声明，公开页面仅 `/login` | PASS | `admin_pages=10, admin_nav_items=10, public_pages=['/login']` |
| P2-C12 专业研究 9 个分类入口全部注册到 research 模块 | PASS | `categories=9` |
| P2-C13 后端/Worker/客户端/迁移目录相对 HEAD 无非授权修改 | PASS | `diff=[]` |
| P2-C14 Alembic/迁移目录无新增或修改 | PASS | `status_entries=[]` |
| P2-C15 P0/P1 权威证据 JSON 未被改写 | PASS | `diff=[]` |
| P2-C16 主数据库文件 SHA-256 与 P1 基线一致 | PASS | `unchanged=True`（`6F9F1612…E1B3`） |
| P2-C17 统一状态映射样例符合约定（不改写后端原始值） | PASS | `queued→RUNNING, succeeded→READY, dead_letter→FAILED, heartbeat_timeout→DEGRADED, unknown→None` |
| P2-C18 P0 基线数字只读对照保留 | PASS | `p0_routes=68, p0_pages=61, p0_protected=65, p1_check=24/24` |

审计的执行顺序说明：首次运行生成 18/18 PASS（`2026-12-26T16:30:54+08:00`）；在前端/测试/文档最终改动完成后又重跑刷新（`baseline.git_status_short` 与 `boundaries` 反映最终工作区；最终 `generated_at` 以审计 JSON 和验证 JSON 的 `commands.readonly_audit.evidence_generated_at_final` 为准，均 18/18 PASS）。

---

## 4. 前端全量自动化测试明细

### 4.1 最终汇总（单次完整运行）

```
Test Files  24 passed (24)
     Tests  209 passed (209)
  Start at  16:38:07
  Duration  749.73s (import 75%, environment 15%, tests 8%, setup 3%)
```

- 执行方式：后台任务 `4260522e-953b-4693-aa36-0a6f28744275` 在 `frontend/` 运行 `npm run test:ci`，stdout/stderr 重定向到 `%TEMP%\p2_test_ci.log`；退出码 0；以上为日志末尾真实汇总行（无失败/无跳过测试文件）。
- 注意：本轮**修改的 **`SettingsPage.tsx`、`index.html`**、`package.json` 已包含在最终测试所针对的代码树中；`index.html` 标题与 `SettingsPage.tsx` 品牌文案改动没有影响既有 24 个测试文件的断言；`tsc`/`build` 也在最终改动之后重跑。

### 4.2 逐文件结果（24/24）

| # | 测试文件 | 通过用例 | 类别 |
|---:|---|---:|---|
| 1 | `src/test/pages.test.tsx` | 22 | 既有页面回归 |
| 2 | `src/test/p2Routing.test.tsx` | 32 | **P2 新增：路由/兼容/权限/布局/项目/主题** |
| 3 | `src/test/p2Pages.test.tsx` | 28 | **P2 新增：未来入口/真实统计/旧真实页面迁移/PLANNED 边界** |
| 4 | `src/test/toolState.test.tsx` | 7 | 既有工具状态回归 |
| 5 | `src/test/frontendIa.test.tsx` | 13 | 既有信息架构测试（已按 12 导航更新） |
| 6 | `src/test/executionNodes.test.tsx` | 5 | 既有执行节点回归 |
| 7 | `src/test/toolLifecycle.test.tsx` | 6 | 既有工具生命周期回归 |
| 8 | `src/test/executionControl.test.tsx` | 7 | 既有 Execution Control 回归 |
| 9 | `src/test/findings.test.tsx` | 5 | 既有发现项回归 |
| 10 | `src/test/taskQueue.test.tsx` | 6 | 既有 Task Queue 回归 |
| 11 | `src/test/workflowEngine.test.tsx` | 7 | 既有 Workflow Engine 回归 |
| 12 | `src/test/developerCenter.test.tsx` | 5 | 既有 Developer Center 回归 |
| 13 | `src/test/redteam.test.tsx` | 5 | 既有红方设备中心回归 |
| 14 | `src/test/range.test.tsx` | 8 | 既有靶场回归（旧 ToolRegistryPage 断言已更新为 `/capabilities/registry`+`/capabilities/categories` 复用并核对 `/tools` 重定向） |
| 15 | `src/test/infoCapability.test.tsx` | 5 | 既有信息能力回归 |
| 16 | `src/test/redteamLedger.test.tsx` | 4 | 既有红方活动台账回归 |
| 17 | `src/test/projectProfile.test.tsx` | 4 | 既有项目档案回归 |
| 18 | `src/test/platform.test.tsx` | 5 | 既有平台结构总览回归 |
| 19 | `src/test/projectMembers.test.tsx` | 3 | 既有项目成员回归 |
| 20 | `src/test/brand.test.tsx` | 3 | 既有品牌回归 |
| 21 | `src/test/auth.test.tsx` | 1 | 既有真实认证流程回归（登录写入真实 JWT、401 清除会话） |
| 22 | `src/test/p2Architecture.test.tsx` | 15 | **P2 新增：导航/能力注册表/状态/权限/研究分类静态约束** |
| 23 | `src/services/http.test.ts` | 9 | **P2 扩展：统一 HTTP 客户端契约** |
| 24 | `src/services/services.test.ts` | 4 | 既有 services 回归 |
| | **合计** | **209** | 24 文件全部通过 |

### 4.3 P2 新增/扩展测试覆盖任务书“自动化验证要求”映射

| 任务书要求 | 覆盖位置（P2 新增/扩展 + 既有） | 实测状态 |
|---|---|---|
| 12 个一级导航全部存在 | `p2Architecture.test.tsx`、`frontendIa.test.tsx`（12 编号/key/路由固定）、审计 C01 | 通过 |
| 所有一级导航路由可以正常加载 | `p2Routing.test.tsx`（逐模块渲染）+ `p2Pages.test.tsx` | 通过 |
| 所有二级菜单均指向有效路由 | `p2Architecture.test.tsx`（121 项能力映射）、审计 C02 | 通过 |
| 所有页面均存在能力注册信息 | `p2Architecture.test.tsx`、审计 C03/C04/C05 | 通过 |
| 不存在重复路由 | `p2Architecture.test.tsx`、审计 C03 | 通过 |
| 不存在失效导航/未登记页面 | `p2Architecture.test.tsx`、审计 C02/C05 | 通过 |
| 旧路由兼容正常 | `p2Routing.test.tsx`（14 条旧路由重定向兼容用例，含 query/hash 保留、无循环）、`range.test.tsx`、审计 C06/C07 | 通过 |
| 登录状态正常 | `auth.test.tsx`（真实 AuthContext）、`p2Routing.test.tsx`（登录后回原路径保留 query/hash） | 通过 |
| 未登录访问受保护页面被拦截 | `p2Routing.test.tsx` | 通过 |
| 非管理员不能访问管理员页面 | `p2Routing.test.tsx` + `p2Pages.test.tsx`（`PermissionDeniedPage`）+ `AdminLayout` 菜单过滤（`filterNavForUser`） | 通过 |
| 项目作用域没有丢失 | `p2Routing.test.tsx`（旧路由重定向保留 query/hash 与项目上下文参数）；`ProjectContext` 从真实 `/projects` 加载 | 通过（自动化范围；真实浏览器见 §5 未执行） |
| API 401/403/404/500 有统一处理 | `services/http.test.ts`（认证头、401 含无 handler、403/422/500、404、网络异常、AbortSignal 取消、策略拒绝 detail、存储键名） | 通过 |
| 不存在虚假统计数据 | `p2Pages.test.tsx`（`/ai-overview` 真实接口数据、无数据时“尚未接入”；`/ai-overview/executions` 显示真实任务；资源页仅规划范围）+ 审计 C08/C09 | 通过 |
| PLANNED 页面不会错误触发真实操作 | `p2Pages.test.tsx`（渲染 PLANNED 页面断言无真实操作按钮/无 API 写入调用）+ 审计 C08 | 通过 |
| Developer Center 现有功能可用 | `developerCenter.test.tsx` 5 通过；`p2Pages.test.tsx` 含 `/system/developer-center` 回归 | 通过 |
| AI Workbench 现有功能可用 | `p2Pages.test.tsx` 含 `/ai-workbench` 相关真实组件与 `/ai-workbench/repository-analysis`；`projectProfile.test.tsx` 4 通过 | 通过（既有 AI Workbench 真实功能整合保留，P7 闭环不做） |
| Workflow 现有功能可用 | `workflowEngine.test.tsx` 7 通过；`p2Pages.test.tsx` 含 `/workflows`、`/workflows/designer`、`/workflows/node-config` 回归 | 通过 |
| Tool Registry 现有功能可用 | `toolState.test.tsx` 7、`toolLifecycle.test.tsx` 6、`p2Pages.test.tsx` 含 `/capabilities/registry`、`/capabilities/lifecycle` 回归、`range.test.tsx` | 通过 |
| Task Queue 和 Worker 现有页面可用 | `taskQueue.test.tsx` 6 通过；`p2Pages.test.tsx` 含 `/execution/tasks`、`/execution/queue`、`/execution/workers` 回归 | 通过 |
| Execution Control 现有功能可用 | `executionControl.test.tsx` 7、`executionNodes.test.tsx` 5 通过；`p2Pages.test.tsx` 含 `/execution/nodes`、`/execution/budgets` 回归 | 通过 |
| Evidence 和 Reports 页面可用 | `findings.test.tsx` 5 通过；`p2Pages.test.tsx` 含 `/execution/evidence`、`/execution/reports` 回归 | 通过 |
| 专业研究旧模块迁移后可访问 | `p2Pages.test.tsx` 含 `/research/red-blue/overview`、`/research/red-blue/info-capabilities`、`/research/network-system/range` 回归；`p2Routing.test.tsx` 旧研究路由重定向 | 通过（真实浏览器未执行） |
| TypeScript 检查通过 | `npx tsc --noEmit` | exit 0 |
| 前端生产构建通过 | `npm run build` | exit 0（33.47s） |
| 现有前端测试全部通过 | `npm run test:ci` | 24/24 文件、209/209 用例通过 |

### 4.4 新增测试文件职责摘要

- **`frontend/src/test/p2TestUtils.tsx`**：共享测试工具（不是测试文件），提供 `installApiMock`、`loginAs`、`renderP2App`、`jsonResponse`、`P2_ADMIN`/`P2_OPERATOR`/`P2_PROJECT`/`NOW`；统一挂载真实 Provider、Router 与 `AdminLayout`。
- **`frontend/src/test/p2Architecture.test.tsx`（15 用例）**：12 一级模块编号/label/route 固定；121 二级导航唯一且均指向已登记页面能力；170 条页面能力 ID/routeTemplate 唯一且均无重复；所有页面组件真实存在且所有 `pages/*.tsx` 均已登记（无孤儿）；能力状态/权限字段完整；16 个模块展示正确（含 6+9 状态映射、未知返回 null）；PLANNED 57 页 `allowOperations=false`/`backendApis=[]`/组件 `PlannedModulePage`；INTERFACE_ONLY 25 页无操作且 7 个只声明 GET；10 个管理员页与导航过滤；9 个研究分类；旧 65 路由完整兼容、无缺/多/链式；`filterNavForUser`、`buildBreadcrumbs`、`searchNavigation`（只返回有权限项）；专业研究分组归属与旧组件复用。
- **`frontend/src/test/p2Routing.test.tsx`（32 用例）**：12 个一级模块路由渲染；未登录访问受保护路由跳转登录页并登录后回原路径（保留 query/hash）；旧路由重定向到新路由（含 `/tasks?tab=pending#top`、项目/研究/系统路由等共 14 条）；旧路由权限穿透继续生效；非管理员访问 `/system/users` 等 10 个管理员页显示无权限；`AdminLayout` 12 菜单/顶部标题与面包屑/全局搜索/项目选择器/任务状态入口/系统状态入口/主题切换/右侧面板默认关闭/移动端 Drawer；项目上下文从真实 `/projects` 加载；项目切换后页面保持项目作用域。
- **`frontend/src/test/p2Pages.test.tsx`（28 用例）**：`/ai-overview` 主平台总览真实 API 数据与缺数据“尚未接入”；`/ai-overview/resources` 规划标记；`/ai-overview/executions` 真实任务展示；`/models`、`/providers`、`/agents`、`/knowledge`、`/evaluations` 总览为 `PlannedModulePage`/`INTERFACE_ONLY` 且无可用假操作；Provider 凭据页只读脱敏（不出现完整密钥，不提供写操作）；`/workflows/node-config` 读取真实 `/workflows/node-types` 4 类并区分未来 PLANNED 节点；15 条旧真实页面迁移回归（`/system/developer-center`、`/workflows`、`/workflows/designer`、`/capabilities/registry`、`/capabilities/lifecycle`、`/execution/tasks`、`/execution/queue`、`/execution/workers`、`/execution/nodes`、`/execution/budgets`、`/execution/evidence`、`/execution/reports`、`/research/network-system/range`、`/research/red-blue/overview`、`/research/red-blue/info-capabilities`）；研究 9 分类页 + 自定义页；`/login` 公开页。
- **`frontend/src/services/http.test.ts`（9 用例）**：认证头写入、401（有/无 handler）、404、AbortSignal 取消、403/422/500、网络异常、策略拒绝 detail 提取、存储键名。

> 说明：以上用例数量与逐文件日志一致（15 + 32 + 28 + 9 = 84；其中 3 个新增文件 75 用例，`http.test.ts` 9 用例）。

---

## 5. 真实浏览器登录 / 交互实测

### 5.1 状态：未执行

- **未执行项**：真实后端启动 + 浏览器完成真实登录、菜单切换、页面加载、项目切换、权限拒绝实测。
- **原因**：P2 任务书与执行约束明确要求 P2 不修改业务后端、不新增迁移、不修改生产数据与主库；真实登录会写入会话/认证日志等运行时状态，必须在隔离临时数据库副本与临时后端配置上进行。本轮**未获得使用临时数据库副本启动后端的授权**，因此没有启动真实后端，也没有执行浏览器自动化；不以任何 mock、静态页面或 jsdom 测试结果冒充真实浏览器实测结果。
- **对验收的影响**：任务书第十节“视觉/交互/权限/项目作用域”验收主要依据代码、静态审计与 jsdom 自动化测试；真实浏览器实测作为**未验证项**保留在报告 §9、验收报告与验证 JSON 中，待管理员授权隔离临时环境后补验。

### 5.2 已有替代自动化证据（不构成真实浏览器背书）

- 真实路由/登录拦截/重定向/权限拒绝：`p2Routing.test.tsx`（jsdom + MemoryRouter，真实 `PageRouteGate`/`AdminLayout`/`AuthContext`）。
- 真实 API 数据与空状态：`p2Pages.test.tsx` 通过 `installApiMock` 模拟真实 HTTP 端点响应，断言 DOM 输出与请求路径；`http.ts` 真实封装由 `http.test.ts` 覆盖。
- 既有真实 AuthContext 测试：`auth.test.tsx`。
- 旧业务真实接口页面回归：既有 21 个测试文件全量通过。

### 5.3 授权后的可复现验收步骤（本轮未执行）

1. 管理员授权后，将 `test_database.db` 复制到临时目录（只读复制主库，不改主库）并准备隔离临时后端配置/测试账号；不得对主库执行写入或迁移。
2. 启动隔离临时后端后，在 `frontend/` 以既有脚本 `npm run dev`（或 `npm run preview` 验证已构建产物）启动前端；生产构建已在 `npm run build` 验证通过（exit 0，33.47s）。
3. 浏览器访问 `/login` 完成真实登录（含管理员与非管理员账号）；验证 12 个一级菜单、二级展开折叠、全局搜索、项目选择器（`project-selector`）、任务状态入口（`task-status-entry`）、系统状态入口（`system-status-entry`）、通知/用户菜单、主题切换、右侧面板默认关闭（`right-panel-toggle`）。
4. 用非管理员访问 `/system/users` 等管理员页 → 期望权限拒绝；用管理员访问 → 正常加载。访问旧链接如 `/tasks?tab=pending#top` → 期望重定向到 `/execution/tasks` 并保留 query/hash；访问 `/research/red-blue/overview` 等旧研究页 → 期望正常加载且项目上下文不丢失。
5. 保存浏览器实测截图/视频、控制台错误日志、网络请求结果到 `docs/status/evidence/`（脱敏后），再更新本报告 §5 与验证 JSON 的 `browser_real_e2e`。

> 可用的前端启动脚本已核实：`frontend/package.json` 中 `dev: vite`、`preview: vite preview`、`build: tsc --noEmit && vite build`。后端启动命令/环境变量因未实际启动验证，不在本报告固化；须由管理员授权环境后按仓库现有启动方式核实执行。

---

## 6. 执行过程与修复记录

| # | 问题 | 证据 | 处理 | 结果 |
|---:|---|---|---|---|
| 1 | 首次全量 `npm run test:ci`（任务 `e74423b7-e626-4fde-a67d-599e0d6bfeb9`）有 3 个用例失败 | 失败日志 | 3 个失败均为测试断言与实际组件不符：`/ai-overview` 主平台页不展示任务明细（改为清理渲染 `/ai-overview/executions` 断言 `真实运行任务/TASK-P2-1/TASK-P2-2`）；资源页文案统一为 `规划功能范围`；其余为 DOM 断言修复 | 定向重跑 `p2Pages.test.tsx + range.test.tsx --maxWorkers=1` 36 passed |
| 2 | 首次全量 7 个测试文件 `[vitest-pool] Failed to start forks worker`（auth、developerCenter、http、platform、projectMembers、redteamLedger、workflowEngine） | 失败日志 | 并发 fork 超出本机资源导致 worker 启动失败，非用例断言失败；将 `frontend/package.json` 的 `test:ci` 改为 `vitest run --maxWorkers=2` | 最终全量 24/24 文件 209/209 用例通过 |
| 3 | `p2TestUtils.tsx` 缺少 `vi` 类型导入导致 `tsc` 报错 | `tsc` 输出 | 补 `import { vi } from 'vitest'` | `npx tsc --noEmit` exit 0 |
| 4 | `p2Architecture.test.tsx` 引用了不存在的辅助函数名/返回结构 | `tsc` 输出 | 改用 `secondaryItemsOfModule` 与 `searchNavigation(q, true)`（返回项直接含 route） | `tsc` exit 0，15 用例通过 |
| 5 | `p2Routing.test.tsx` 类型访问 `module.children` 可能为空 | `tsc` 输出 | 改为 `module.children?.[0]?.label ?? module.label` | `tsc` exit 0，32 用例通过 |
| 6 | 旧 `range.test.tsx` 断言 `/tools` 仅一个 `ToolRegistryPage`，与新 IA `/capabilities/registry` + `/capabilities/categories` 复用同一组件冲突 | 旧断言失败 | 更新断言为核对两路由均指向 `ToolRegistryPage` 且 `/tools` 重定向到 `/capabilities/registry` | `range.test.tsx` 8 用例通过 |
| 7 | 旧 `range.test.tsx` / 既有测试中旧路由与 12 导航冲突（如旧 `/tools`、旧 IA 断言） | 首次单测失败 | 更新 `frontendIa.test.tsx`、`range.test.tsx` 及受影响的旧断言，未删除旧测试 | 既有 21 文件 125 用例 + P2 84 用例全通过 |
| 8 | `SettingsPage.tsx`/`index.html` 在本轮最后修改，早先 `tsc`/`build` 结果不再覆盖最终状态 | 修改记录 | 在最终改动后重跑 `npx tsc --noEmit`、`npm run build`、只读审计并刷新审计 JSON | tsc exit 0；build exit 0（33.47s）；审计 18/18 PASS |
| 9 | 历史 P1 检查脚本要求 P2 `NOT_STARTED`，P2 完成后不能重跑覆盖 P1 证据 | 任务约束 | 不重跑 P1 检查脚本，P1 证据只读保留；P2 使用独立只读审计脚本 | P0/P1 证据 diff 为空（审计 C15） |
| 10 | `p2Pages` 等测试对 `antd` message 有 React `act(...)` stderr 警告 | 全量日志 stderr | 警告非失败；用例均通过，记录为已知非阻断噪声，后续可清理测试断言包裹 | 不影响 209/209 通过 |

> 关键口径：没有为了让测试通过而删除旧真实功能/旧测试；唯一修改的既有测试断言仅针对 P2 导航重构导致的路由归属变化（`/tools` → `/capabilities/registry` 及新 IA 12 模块），并在 P2 测试中对旧路由兼容与旧真实页面回归做了显式断言。

---

## 7. 边界、数据库与阶段状态验证

| 项 | 实测 | 证据 |
|---|---|---|
| HEAD / 分支 | `main` @ `1f9e575f9fc5af31df18b476c6d9d5e59959d857` | `git rev-parse HEAD`；审计 `baseline.git_head` |
| 工作区 | 未提交；最终 `git status --short` 63 项（24 修改 + 39 新增 + 0 删除；含 8 份 P2 文档、2 份 P2 证据 JSON、1 个审计脚本、28 个前端新增文件、16 个前端修改文件、8 个既有文档修改） | `local_ai_p2_verification.json` `final_working_tree` |
| 数据库 | 主库 SHA-256 与 P1 基线一致（`6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3`）；P2 无任何 DB 写入/迁移 | 审计 C16；`git status` 不含迁移目录/DB 变更 |
| 后端/Worker/客户端/迁移 | `git diff --name-only -- backend worker-agent clients migrations` 为空；`git status` 对应目录 0 项 | 审计 C13/C14；PowerShell 实测 `BACKEND_DIFF_LINES=0`、`BACKEND_STATUS_LINES=0` |
| P0/P1 证据 | `local_ai_p0_frontend_inventory.json`、`local_ai_p0_migration_matrix.json`、`local_ai_p1_architecture_check.json` diff 为空 | 审计 C15 |
| 阶段边界 | P0/P1/P2 `VERIFIED`；P3–P12 全部 `NOT_STARTED`；未自动进入 P3 | `CURRENT_PROJECT_STATE.md`、`local_ai_p2_verification.json` |
| 禁止项 | 未新增迁移/未删旧业务表/未删旧 API/未删研究模块/未改 RBAC/未建第二套权限或队列/未重写 Workflow Engine/未实现 Agent Orchestrator/模型引擎/Provider 调用层/知识库向量引擎/未伪造运行数据/未轮换 SECRET_KEY/未 Git 历史重写/未批量删 node_modules/dist/未修改生产数据 | 审计 C13/C14/C16；代码审查（`git diff` 范围仅 `frontend/**`、`docs/**`、`scripts/audit/local_ai_p2_frontend_audit.py`） |

---

## 8. 复现命令（PowerShell）

```powershell
Set-Location D:\D\MyRemote-Admin-1.0-main

# 1) 基线 / 边界（只读）
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
git status --short
git diff --name-only HEAD -- backend worker-agent clients migrations

# 2) 只读审计（18/18 PASS；刷新 docs/status/evidence/local_ai_p2_frontend_audit.json）
.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p2_frontend_audit.py

# 3) 前端类型检查、生产构建、全量测试
Set-Location D:\D\MyRemote-Admin-1.0-main\frontend
npx tsc --noEmit
npm run build
npm run test:ci
```

> 复现注意：`npm run test:ci` 全量约 12.5 分钟（本轮 749.73s）；请以一次完整运行末尾的 `Test Files 24 passed (24)` / `Tests 209 passed (209)` 为准，不拼接多次输出。`scripts/audit/local_ai_p0_audit.py` 无 main 保护、会覆盖 P0 证据，**不得**在 P2 复跑；`scripts/audit/local_ai_p1_architecture_check.py` 为 P1 历史门禁，P2 完成后不应重跑覆盖 P1 JSON。

---

## 9. 未验证项与残余风险

1. **真实浏览器实测未执行**（见 §5）：无管理员授权的隔离临时数据库副本/后端环境，未做真实登录、菜单切换、页面加载、项目切换、权限拒绝的浏览器自动化；验收报告中该项为未验证，不声称已通过。
2. **后端全量 pytest 未在 P2 重跑**：P2 零后端代码/迁移变更（diff 为空、主库哈希不变），沿用 P1 归档的 `556 passed` 结果，不将其声称为 P2 新执行。
3. **审计脚本首次运行早于最后文档/前端小改动**：已重跑刷新；如后续修改前端配置/文档，应再次运行审计脚本刷新 JSON（最终结果见验证 JSON 与审计 JSON）。
4. **测试并发限制**：`vitest run --maxWorkers=2` 是针对本机 fork 资源不足的工程规避；不影响用例结果，但全量测试耗时约 12.5 分钟；如迁移到资源充足环境可按需调整并重新实测。
5. **`antd` message 的 `act(...)` stderr 警告**：非失败，但会增加日志噪声，属测试质量待优化项。
6. **`frontend/package.json` 的 name/description 仍为旧包元数据**：本轮未改（仅调整 `test:ci`），避免影响包身份/lockfile；非用户可见产品入口，列为低优先级待确认项。
7. **P3–P12 全部 `NOT_STARTED`**：模型/Provider/Agent/知识库/评估中心等仅有 `INTERFACE_ONLY`/`PLANNED` 前端入口，未实现任何后端或运行能力；不构成本阶段缺陷，也不得声称已实现。

（完）