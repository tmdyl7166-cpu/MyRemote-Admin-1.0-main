# AI Red Team · Phase 1 可视化后台管理界面实施报告

日期：2026-12-20
范围：AI Red Team 独立安全测试平台 Phase 1（Login + 16 个功能模块，共 17 个页面）前端可视化实现
位置：`/workspaces/MyRemote-Admin-1.0/frontend`（全新独立应用，未修改 `UDA-Manager` 任何文件）

---

## 1. 交付概述

- 在仓库根目录新建独立的 Vite + React 18 + TypeScript + Ant Design 5 管理端应用 `frontend/`，与既有 `UDA-Manager/admin-web` 技术栈版本保持一致（react ^18.2、antd ^5.12、react-router-dom ^6.20、vite ^5、typescript ^5.3），但代码完全独立，不引用 UDA-Manager 的任何模块。
- 完成 **1 个登录页 + 16 个业务页面**，通过统一侧边栏分组导航（总览 / 测试管理 / 九大核心子系统 / 治理与系统）组织。
- 所有业务数据均为**明确标记的演示数据**（每条 mock 记录带 `demo: true`，页面顶部统一显示演示横幅与「演示数据」徽标）；所有写操作统一走 `useDemoAction().notifyDemo()`，明确提示“演示模式：已在前端模拟…未提交到后端 API，刷新页面后不会保留”，不伪造成功状态。
- 后端连接状态来自**真实健康探测** `GET /api/v1/health`（Vite 代理 `/api` → `http://localhost:8000`），未连接时展示“演示模式 · 后端未连接”。
- 本阶段**未接入任何后端业务 API、未接入真实 AI 引擎**，前端也不依赖 AI 引擎即可完整运行。

## 2. 技术栈与运行方式

| 项目 | 内容 |
| --- | --- |
| 框架 | React 18 + TypeScript 5 + Vite 5 |
| UI 库 | Ant Design 5（`zh_CN` locale、自定义主题 token、`App.useApp()` 消息反馈） |
| 路由 | react-router-dom 6（`BrowserRouter` + 嵌套路由 + 登录守卫） |
| 端口 | 开发端口 `5173`；代理 `/api` → `http://localhost:8000` |
| 启动命令 | `cd frontend && npm install && npm run dev` |
| 访问地址 | http://localhost:5173/（未登录自动跳转 `/login`） |
| 构建命令 | `cd frontend && npm run build`（`tsc --noEmit && vite build`） |
| 登录方式 | 演示登录：任意用户名/密码（默认预填 `admin`），仅建立前端演示会话并写入 localStorage `art_demo_session`，不进行真实身份校验 |

## 3. 目录结构（新建文件）

```
frontend/
├── package.json / tsconfig.json / tsconfig.node.json / vite.config.ts
├── index.html / .gitignore
└── src/
    ├── main.tsx / App.tsx / index.css / vite-env.d.ts
    ├── types/index.ts                 # 统一状态枚举、统一事件结构、各业务实体类型
    ├── services/api.ts                # 真实健康探测 checkBackend() + 演示写操作文案
    ├── contexts/AuthContext.tsx       # 演示登录会话（localStorage）
    ├── contexts/BackendContext.tsx    # 后端连接状态（真实探测）
    ├── hooks/useDemoAction.ts         # 演示操作提示（不伪造成功）
    ├── config/navigation.tsx          # 4 个导航分组、16 个导航项（中英标签）
    ├── layouts/AdminLayout.tsx        # 侧边栏 + 顶栏（面包屑/后端状态/语言切换/通知/用户菜单）
    ├── components/                    # PageHeader / StatCard / DemoBanner+DemoBadge / StatusTag / PanelCard / KvGrid
    ├── mock/                          # 13 个演示数据模块（全部 demo: true）
    ├── router/index.tsx               # 路由表 + RequireAuth 守卫
    └── pages/                         # 17 个页面组件
```

## 4. 页面清单（17/17 完成）

| # | 路由 | 页面组件 | 模块 |
| --- | --- | --- | --- |
| 1 | `/login` | `LoginPage.tsx` | 登录页 |
| 2 | `/dashboard` | `DashboardPage.tsx` | Dashboard 项目总览 |
| 3 | `/projects` | `ProjectsPage.tsx` | Project Management 测试项目管理 |
| 4 | `/tasks` | `TasksPage.tsx` | Task Management 测试任务管理 |
| 5 | `/environments` | `EnvironmentsPage.tsx` | Test Environments 测试环境管理 |
| 6 | `/attack-simulation` | `AttackSimulationPage.tsx` | Attack Simulation 攻击模拟中心 |
| 7 | `/defense-intelligence` | `DefenseIntelligencePage.tsx` | Defense Intelligence 防御情报中心 |
| 8 | `/link-simulation` | `LinkSimulationPage.tsx` | Link Simulation 链接安全模拟 |
| 9 | `/app-factory` | `TestApplicationFactoryPage.tsx` | Test Application Factory 测试应用工厂 |
| 10 | `/vulnerability` | `VulnerabilityAnalysisPage.tsx` | Vulnerability Analysis 漏洞分析中心 |
| 11 | `/tools` | `ToolRegistryPage.tsx` | Tool Registry 安全测试工具中心 |
| 12 | `/evidence` | `EvidenceCenterPage.tsx` | Evidence Center 测试证据中心 |
| 13 | `/optimization` | `OptimizationCenterPage.tsx` | Optimization Center 测试优化中心 |
| 14 | `/blockchain` | `BlockchainWalletPage.tsx` | Blockchain & Wallet Security 区块链与钱包安全 |
| 15 | `/policy` | `PolicyPage.tsx` | Policy & Permissions 策略与权限 |
| 16 | `/reports` | `ReportsPage.tsx` | Reports 测试报告 |
| 17 | `/settings` | `SettingsPage.tsx` | System Settings 系统设置 |

路由守卫：未登录访问受保护路由时由 `RequireAuth` 重定向至 `/login`；已登录访问 `/login` 自动跳转 `/dashboard`；`/` → `/dashboard`；未知路径 → `/dashboard`。

---

## 5. 各页面实现明细

| 页面 | 主要布局与功能 | 交互与校验 |
| --- | --- | --- |
| Login 登录页 | 左侧品牌介绍（平台定位、6 项核心能力、Phase 1 标识）+ 右侧登录表单 + 后端状态提示 | 用户名/密码/记住登录校验；演示登录提示“未进行真实身份校验”；已登录自动跳转 |
| Dashboard 项目总览 | 4 张统计卡（进行中项目/测试任务/测试证据/待审批，可点击跳转）、当前测试项目、最近测试活动、测试任务概览、防御情况概览、系统运行状态（后端真实探测、AI 可选、UDA 独立） | 快捷跳转按钮；刷新总览为演示提示 |
| 测试项目管理 | 统计卡（总数/进行中/待审批授权/平均进度）、搜索与状态/授权筛选、项目表格、新建/编辑弹窗、详情抽屉、归档确认 | 名称长度/说明/范围必填；授权确认勾选；归档 Popconfirm；抽屉内编辑/创建任务演示 |
| 测试任务管理 | 统计卡（总数/DETECTED/BLOCKED/FAILED 可点击筛选）、Tab（测试任务 / 统一事件记录）、筛选、任务表格、统一状态图例 | 新建任务弹窗（仅可选已授权项目、已启用工具，状态初始 PLANNED）；批准/暂停/恢复本地模拟；事件 Tab 按类别/状态筛选；明确提示 DETECTED ≠ BLOCKED、FAILED ≠ 防御成功 |
| 测试环境管理 | 统计卡（总数/在线/严格隔离/维护中）、类型/状态/隔离级别筛选、环境表格、登记弹窗、详情抽屉 | 网段校验仅允许 RFC1918 私有网段；隔离确认勾选；维护/恢复在线本地切换；隔离巡检演示 |
| 攻击模拟中心 | 测试场景模板卡片（可使用模板）+ 类别/状态/授权筛选 + 场景表格 + 新建/编辑弹窗 + 详情抽屉 | 场景名称/类别/目标/环境/步骤（每行一步）/预期结果必填；删除 Popconfirm；启动模拟演示提示 |
| 防御情报中心 | 防御产品/版本概览、防御能力分析矩阵（supported/partial/unknown）、防御响应记录表格与详情抽屉、防御效果对比、只读 API 连接状态（未配置）与 UDA 独立性提示 | 同步防御情报/测试只读 API 均为演示提示，不伪造已连接 |
| 链接安全模拟 | 4 个 Tab：测试链接 / 测试域名 / 测试页面 / 访问记录；链接与页面表格、详情抽屉、新建测试链接弹窗 | 仅可选择已登记测试域名；用途必填；提交超级管理员审批/执行 HTTPS 与重定向检查为演示提示 |
| 测试应用工厂 | 4 个测试应用模板卡片、平台/状态筛选、应用表格、新建弹窗、构建日志抽屉 | 版本号格式校验（主.次.修订）、测试身份确认勾选；构建/卸载/日志为演示（抽屉展示演示构建日志） |
| 漏洞分析中心 | 5 档风险等级统计卡（可点击筛选）、类别/状态/项目筛选、漏洞表格、新建漏洞记录弹窗、详情抽屉（影响/建议/状态流转时间线） | 必须填写关联证据编号并勾选“有证据支撑”；复测/已修复/关闭为本地演示状态流转 |
| 安全测试工具中心 | 统计卡（总数/已启用/高风险/调用次数）、类别/风险/来源筛选、工具表格（含启用开关）、登记弹窗、详情抽屉（权限标签、允许资源、策略检查） | 工具权限按行填写、授权要求与风险等级必选；启用/停用为本地演示；提示模型不得获得无限制终端/文件/网络权限 |
| 测试证据中心 | 统计卡（总数/校验通过/待校验/哈希不一致，可点击筛选）、3 个 Tab（原始证据 / 网络证据 / 完整性校验记录）、详情抽屉（SHA-256、采集时原始哈希、存储位置） | 校验操作仅提示演示、不改变完整性状态（不伪造校验结果）；哈希不一致记录给出人工复核警示 |
| 测试优化中心 | 统计卡（平均覆盖率/建议数/已采纳/回归用例）、3 个 Tab（覆盖率分析进度条 / 优化建议表格 / 回归测试与防御版本对比） | 优先级与回归结果筛选；采纳/取消采纳本地切换并提示不会自动修改场景；回归执行与版本对比为演示 |
| 区块链与钱包安全 | 统计卡（测试钱包/测试链/用例/失败受阻）、3 个 Tab（钱包测试用例 / 测试钱包账户 / 隔离测试链）、类别与状态筛选、用例详情抽屉、新建用例弹窗 | 仅可选启用的专用测试钱包；确认仅使用专用测试钱包与虚构资产；执行用例/链连通性检查为演示提示 |
| 策略与权限 | 统计卡（规则/已启用/拒绝规则/待审批）、3 个 Tab（Policy Engine 规则 / 角色权限矩阵 / 高风险审批队列）、新建规则弹窗、规则详情抽屉 | 规则启用开关、新建规则必填条件与“不放宽授权”确认；审批队列批准/拒绝 Popconfirm 本地演示；矩阵展示允许/仅限授权范围/禁止 |
| 测试报告 | 统计卡（总数/已完成/草稿/生成中与已归档）、类型/状态/项目筛选、报告表格、新建报告草稿弹窗、报告预览弹窗（目录结构、导出/归档按钮） | 报告标题/项目/类型必填并勾选“基于证据、区分 DETECTED 与 BLOCKED”；导出 PDF 与归档为演示提示（预览内归档可更新本地状态） |
| 系统设置 | 5 个 Tab：后端 API 连接（真实探测结果 + 重新检测）、AI 引擎（可选，默认未启用）、基础设置、证据存储设置、系统独立性（UDA 独立、AI 非启动依赖、Policy Engine 未接入等） | AI 关闭时表单项禁用；基础/AI/证据保存均为演示提示；重新检测调用真实 `refresh()`，结果通过消息提示 |

## 6. 演示数据与真实连接的边界

1. **演示标识**：所有 mock 数据位于 `src/mock/*.ts`，每条记录均含 `demo: true`，文件头注释标明“演示数据（DEMO DATA）”；页面顶部渲染 `DemoBanner`，列表面板标注 `DemoBadge`。
2. **写操作**：新建/编辑/批准/归档/启用/校验等全部通过 `useDemoAction().notifyDemo()` 提示“未提交到后端 API，刷新页面后不会保留”；页面内部分状态（如任务批准、规则启用、建议采纳）仅在 React state 中演示性变化，不宣称持久化。
3. **不伪造结果**：证据完整性校验不改变校验状态；报告导出只提示演示；防御同步/只读 API 测试只提示演示；AI 引擎默认关闭。
4. **真实探测**：`src/services/api.ts` 的 `checkBackend()` 真实请求 `GET /api/v1/health`（2.5s 超时）。当前环境中 `localhost:8000` 存在 uvicorn 服务，但对该路径返回 `404 {"detail":"Not Found"}`，因此被正确判定为“未连接 · 演示模式”，顶栏与设置页均展示该真实结果。

## 7. 状态与术语一致性

- `src/types/index.ts` 定义统一状态枚举：`PLANNED / APPROVED / ATTEMPTED / EXECUTED / DETECTED / BLOCKED / RECEIVED / FAILED / UNKNOWN`（任务另含 `PAUSED`），与 `PROJECT_ARCHITECTURE` 第九章一致。
- `src/types/index.ts` 定义统一事件结构 `UnifiedEvent`（event_id、campaign_id、task_id、device_id、event_category、event_type、source、action、status、timestamp、evidence_ids），在任务管理“统一事件记录”Tab 展示。
- `StatusTag` 统一中文映射，DETECTED（已检测，金色）与 BLOCKED（已拦截，红色）严格区分；任务页、防御情报页、证据中心等多处文案强调“检测 ≠ 拦截”“失败 ≠ 防御成功”“结果未知不得推断”。
- 各页均强调治理约束：项目/任务授权、测试环境隔离与私有网段、专用测试钱包与隔离测试链、原始证据只读与独立性、工具登记与策略检查、AI 不得自动执行/自动修改/绕过策略、UDA-Manager 独立不接管。

---

## 8. 测试与验证记录

| 验证项 | 命令/方式 | 结果 |
| --- | --- | --- |
| 依赖安装 | `cd frontend && npm install` | 完成（160 packages） |
| 类型检查 + 生产构建 | `cd frontend && npm run build`（`tsc --noEmit && vite build`） | **通过**：0 个 TS 错误；3077 modules transformed；`dist/assets/index-*.js` 1,322.75 kB（gzip 412.17 kB）、`index-*.css` 9.73 kB；仅有 chunk > 500 kB 的非阻断警告 |
| 开发服务器 | `npm run dev -- --host 127.0.0.1 --port 5173` | VITE v5.4.21 启动成功；`/`、`/dashboard`、`/settings` 均返回 HTTP 200（SPA history fallback 正常） |
| 后端健康探测 | `curl http://127.0.0.1:5173/api/v1/health` | 经 Vite 代理转发至 `localhost:8000`（uvicorn），返回 `404 {"detail":"Not Found"}` → 前端 `checkBackend()` 正确判定为“未连接 · 演示模式” |
| 页面渲染冒烟测试 | 临时 esbuild 打包 + `react-dom/server` `renderToString`（测试脚本置于临时目录，验证后已删除） | 16 个业务页面 + `LoginPage` + `AdminLayout`（`/login`、`/dashboard`、`/policy`）全部渲染成功 → `ALL_RENDER_OK` |
| 路由冒烟测试 | 同上方式渲染 `AppRoutes`（MemoryRouter） | `/` 与 16 个模块路由全部命中对应页面且包含演示提示；未登录访问 `/dashboard` 被守卫拦截（不渲染页面内容）；`/login` 正常渲染 → `ROUTER_ALL_OK` |
| 交互测试（真实浏览器点击） | 未执行 | 当前环境未安装 chromium / playwright / puppeteer，无法做浏览器级 E2E；表单校验、弹窗、抽屉、Popconfirm、本地状态切换等已通过 TypeScript 严格模式检查与渲染验证，但未逐项点击验证（如实说明） |
| 单元测试 | 未执行 | 项目尚未配置测试框架（无 vitest/jest） |

## 9. 未接入后端的功能（当前均为演示）

- **认证与权限**：登录、会话、RBAC 角色权限（角色矩阵为演示定义）。
- **项目管理**：项目创建/编辑/归档、授权审批、关联资源。
- **任务管理**：任务创建、审批、暂停/恢复、调度执行、统一事件流（SSE/WebSocket）。
- **测试环境**：环境登记、隔离巡检、连通性检查、设备管理。
- **攻击模拟中心**：场景模板/场景 CRUD、场景启动与执行。
- **防御情报中心**：UDA-Manager 只读 API 对接、防御产品/能力/响应/版本对比同步。
- **链接安全模拟**：测试链接/域名/页面 CRUD、审批、HTTPS 与重定向检查、访问记录。
- **测试应用工厂**：模板、构建打包、签名、安装/卸载、运行日志。
- **漏洞分析**：漏洞记录持久化、证据关联校验、复测/修复/关闭流程。
- **安全测试工具中心**：工具登记、策略检查、启用/停用、调用记录。
- **测试证据中心**：证据上传/采集、SHA-256 真实校验、文件下载与预览、独立存储与审计。
- **测试优化中心**：覆盖率计算、建议生成与采纳持久化、回归执行、版本对比数据。
- **区块链与钱包安全**：测试钱包/测试链/用例持久化、链上只读查询与执行。
- **策略与权限**：Policy Engine 规则生效、审批队列持久化、审批动作。
- **测试报告**：报告生成、状态轮询、PDF 导出、归档。
- **系统设置**：基础设置保存、AI 引擎配置保存与连通测试、证据存储配置。

## 10. 已知限制

1. 页面内修改（新建/编辑/审批/采纳/启用等）仅保存在组件 state，**刷新页面即恢复初始演示数据**（符合 Phase 1 演示定位）。
2. 登录为演示会话，无真实身份校验与后端鉴权。
3. 中英文切换仅作用于侧边栏与顶部导航标签，页面正文为中文。
4. 列表分页为前端分页（演示数据量小，默认每页 6 条）。
5. 生产构建单包体积 > 500 kB（antd 全量引入），尚未按路由做 `React.lazy` 代码分割。
6. 报告预览仅展示结构与演示摘要，无正文内容；证据无文件下载/预览。
7. 无自动化测试框架与浏览器 E2E 脚本。
8. 所有时间为演示字符串，未做时区/格式化统一处理。

## 11. 下一阶段（Phase 2）API 接入建议

1. **统一 API 层**：在 `src/services/api.ts` 基础上按模块拆分 service（projects/tasks/evidence/policies…），使用已安装的 `axios` 封装 `baseURL=/api/v1`、请求/响应拦截器与统一错误提示。
2. **数据源切换**：保留 `BackendContext` 的 `demoMode` 判断；接口可用时用真实数据替换 `src/mock/*`，未连接或接口 404 时回退演示数据并继续显示演示横幅。
3. **健康检查契约**：后端 `GET /api/v1/health` 返回 `{ "status": "ok" }`（JSON）即可让前端自动切换为“已连接”；请勿返回 `demo: true` 或非 JSON（前端会判定为未连接）。
4. **认证**：`AuthContext` 接入 `/api/v1/auth/login`，token 持久化 + axios 鉴权头；`RequireAuth` 增加角色判断，PolicyPage 权限矩阵与后端 RBAC 对齐。
5. **字段契约**：优先沿用 `src/types/index.ts` 中的统一状态枚举与 `UnifiedEvent` 结构，减少前端二次映射；分页接口建议返回 `{ items, total }`。
6. **任务与事件**：任务审批/暂停/恢复改为真实接口；统一事件建议通过 SSE/WebSocket 推送，替换 TasksPage 的演示事件表。
7. **证据中心**：接入证据上传/校验/下载接口；校验结果以后端返回为准更新 `integrity`，禁止前端伪造校验通过；保留“原始证据只读、AI 不得修改删除”的后端强制约束。
8. **策略与审批**：`/api/v1/policies`、`/api/v1/approvals/:id/approve|reject` 等接口落地后，替换规则启用开关、新建规则与审批按钮的演示逻辑，并在操作后重新拉取列表。
9. **防御情报**：由后端代理 UDA-Manager 允许共享的只读 API，前端不直连 UDA-Manager，保持“只读、不修改 UDA-Manager”边界。
10. **AI 引擎（可选）**：配置与开关由后端保存，默认关闭；AI 仅输出建议，采纳动作仍需人工触发（保留当前交互语义）。
11. **报告**：`POST /api/v1/reports` 创建生成任务 + 状态轮询/SSE + PDF 下载；前端预览弹窗可替换为后端返回的报告正文。
12. **执行类操作**：钱包测试、链接检查、应用构建、场景启动等必须由后端 Policy Engine 校验并完成审批后执行；前端按钮继续调用真实接口并展示返回状态与证据编号。

## 12. 变更文件说明

- 新建应用目录：`frontend/`（根目录含 `package.json`、`package-lock.json`、`tsconfig.json`、`tsconfig.node.json`、`vite.config.ts`、`index.html`、`.gitignore`；`src/` 下共 48 个源码/样式文件，`.ts/.tsx/.css` 合计约 6,663 行）。
- 新增源码文件：`src/App.tsx`、`src/main.tsx`、`src/index.css`、`src/vite-env.d.ts`、`src/types/index.ts`、`src/services/api.ts`、`src/contexts/*`（2）、`src/hooks/useDemoAction.ts`、`src/config/navigation.tsx`、`src/layouts/AdminLayout.tsx`、`src/components/*`（6）、`src/mock/*`（13）、`src/router/index.tsx`、`src/pages/*`（17）。
- 未修改 `UDA-Manager/` 任何文件；未修改仓库既有后端/文档文件；未遗留临时 `.part*` 文件（已清理并验证为 0 个）。
- 验证过程中临时生成的测试脚本位于仓库外/临时目录，测试完成后已删除。
