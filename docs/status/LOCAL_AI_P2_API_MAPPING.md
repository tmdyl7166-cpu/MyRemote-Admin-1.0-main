# LOCAL_AI P2 API 映射与缺口报告（LOCAL_AI_P2_API_MAPPING）

- 任务：`TASK-LOCAL-AI-P2-001`
- 阶段：P2
- 状态：`VERIFIED`
- 日期：2026-12-26（UTC+8）
- 机器证据：`docs/status/evidence/local_ai_p2_frontend_audit.json` → `api_mapping`、`page_capabilities.pages[].backendApis/plannedApis`
- 源码位置：
  - 统一请求层：`frontend/src/services/http.ts`（`apiRequest`）
  - API 适配：`frontend/src/services/api.ts`、`frontend/src/services/credentials.ts`
  - 页面能力 API 声明：`frontend/src/config/pageCapabilities.ts`
  - 测试：`frontend/src/services/http.test.ts`、`frontend/src/test/p2TestUtils.tsx`、`p2Routing.test.tsx`、`p2Pages.test.tsx`

> P2 原则上不修改后端，实际 **0 修改**（`git diff -- backend` 为空）；未新增假接口、未新增/修改数据库迁移、未伪造后端响应。所有页面通过既有 `apiRequest` / 既有 service 调用真实 API。

---

## 1. API 映射统计（实测）

| 指标 | 数值 | 口径 |
|---|---:|---|
| 声明了真实后端 API 的页面能力 | **88** | `page_capabilities.pages` 中 `backendApis.length > 0`（含 `/login` 的 2 个认证接口） |
| 声明了规划 API（缺口）的页面能力 | **63** | `plannedApis.length > 0`；集中在新领域及部分扩展能力 |
| 全局唯一真实后端 API | **140** | 对 88 页 `backendApis` 全局去重（method + path） |
| 全局唯一规划 API | **50** | 对 63 页 `plannedApis` 全局去重；仅展示为“规划”，P2 不发起请求 |
| 无真实后端 API 声明的页面 | 82 | 170 - 88；包含全部 57 个 `PLANNED` 页面、6 个 `PlannedModulePage` 总览/资源页（`INTERFACE_ONLY`，仅声明 `plannedApis` 缺口）及 19 个无真实 API 绑定的 `INTERFACE_ONLY` 入口页；均不声明 `backendApis` |
| 真实 API 总量对照 | P0 唯一后端路径 206 / P0 前端 200 次调用 | P2 未新增后端路径；页面映射引用既有真实接口；审计未发现未登记后端路由 |

> 注：`PLANNED` 页面 `backendApis=[]`（审计 `planned_with_backend=[]`）；`PLANNED` 页面无任何可点击执行按钮，按钮为 `disabled` 且无 handler（`p2Pages.test.tsx` 验证点击不增加请求、无 mutation）。

---

## 2. 按模块 API 映射（`api_mapping.by_module`）

| 模块 | 页面级真实 API 声明数（含跨模块重复） | 页面级规划 API 声明数 | 说明 |
|---|---:|---:|---|
| 01 `ai-overview` | 31 | 1 | 真实聚合：`/health`、`/projects`、`/tools`、`/capabilities`、`/workflows`、`/tasks`、`/events`、`/task-queue/summary`、`/workers`、`/admin/dashboard`、`/admin/system`（admin）；资源监测 API 为规划缺口 |
| 02 `models` | 0 | 54 | 全部为规划 API（`/api/v1/models*` 不存在）；仅 `INTERFACE_ONLY`/`PLANNED` |
| 03 `providers` | 0 | 48 | 全部规划（`/api/v1/providers*` 不存在）；不含凭据 `/credentials*`（归 12 系统管理） |
| 04 `agents` | 0 | 60 | 全部规划（`/api/v1/agents*` 不存在） |
| 05 `workflows` | 21 | 0 | 真实 `/api/v1/workflows*`、工作流运行/设计/节点类型等既有接口；不重写 Workflow Engine |
| 06 `capabilities` | 25 | 7 | 真实工具注册/生命周期/执行记录/能力目录；能力组合/验证等 5 页规划 |
| 07 `knowledge` | 0 | 50 | 全部规划（知识库/文档/检索接口不存在） |
| 08 `ai-workbench` | 8 | 10 | 真实 `/projects`、项目源码画像、`/tasks` 等既有接口；模型对话/代码生成/Agent 协作等为规划 |
| 09 `research` | 103 | 0 | 44 个旧专业研究页面原 API 绑定原样保留（未改未删） |
| 10 `execution` | 43 | 2 | 真实 `/tasks`、`/task-queue/*`、`/workers*`、`/execution-nodes*`、`/environments*`、`/executions/*`、`/events`、`/evidence`、`/reports`、审批等；沙箱/部分扩展为规划 |
| 11 `evaluations` | 0 | 45 | 全部规划（评估/基准/测试集接口不存在） |
| 12 `system` | 50 | 2 | 真实 `/admin/*`、`/auth/me`、`/projects*`、`/credentials*`（仅 GET）、`/health`、developer-center、平台结构/API 矩阵；审计/设置等仅真实只读 |
| 公开 `auth` | 2 | 0 | `/auth/login`、`/auth/me` |

> 说明：`by_module` 统计的是“页面能力里声明的 API 条目数”，同一 API 可在多个页面重复出现；全平台去重后为 **140 个唯一真实 API / 50 个唯一规划 API**，与页面级计数含义不同，不能相加当唯一接口数。

---

## 3. 统一 API 客户端行为

`frontend/src/services/http.ts` 的 `apiRequest<T>(path, options)` 为全站统一请求入口；新页面（`AiOverviewPage`、`CredentialsPage`、`SystemCenterPage`、`CredentialsPage`、`ExecutionControlPage` 等）均使用既有 `api.ts` / `credentials.ts` 封装，不直接 `fetch`，不拼接第二种请求格式，不使用静态 JSON 冒充生产数据。

| 检查项 | 实现（源码实测） | 自动化证据 |
|---|---|---|
| 请求认证 | `readStoredAuth()` 从 `art_auth_session` 读取 token，附加 `Authorization: Bearer <token>`；`auth:false` 仅用于登录等公开接口 | `http.test.ts`：自动附加真实 JWT Bearer 头 PASS |
| 401 统一处理 | 提取 `detail` 或回退 `未认证或凭据无效`；触发已注册 `unauthorizedHandler`（登出/清会话/跳登录），抛出 `ApiError(401)`；未注册 handler 时仍抛明确错误 | `http.test.ts` 2 项 401 用例 PASS |
| 403 / 422 / 500 统一处理 | 非 2xx 且非 401 → `ApiError(status, extractDetail(payload, '请求失败（HTTP <status>）'))`；保留后端 `detail`（字符串/数组/策略对象） | `http.test.ts`：403 / 422 / 500 明确错误 PASS；策略拒绝 `detail` 对象可读消息 PASS |
| 404 统一处理 | 同上；`detail` 缺失时回退 `请求失败（HTTP 404）`，页面以 `PageError`/`Alert` 统一呈现并保留真实错误，不伪造成功数据 | `http.test.ts` 404 用例 PASS；`p2Routing.test.tsx`：旧 `/range/workflows` 目标 API 404 时统一错误展示 PASS |
| 项目作用域 | 项目上下文由 `ProjectContext` + `art_current_project` 管理；相关请求走既有 API 参数/后端项目上下文解析；旧 `/projects/:id` 重定向保留 id 与项目上下文 | `p2Routing.test.tsx`：项目上下文不丢失 + 项目选择器显示项目名 PASS |
| 超时处理 | 默认 `REQUEST_TIMEOUT_MS = 10000`；支持 `timeoutMs` 覆盖；超时 → `ApiError(0, '后端 API 请求超时，请检查后端服务状态')` | 源码；`http.test.ts` 网络异常/错误路径 PASS |
| 请求取消 | 支持外部 `AbortSignal`，预中止与请求中取消均返回 `ApiError(0, '请求已取消', canceled=true)`，不误报成后端故障；卸载时 `clearTimeout` 与移除监听 | `http.test.ts`：AbortSignal 取消（预中止 + 请求中取消）PASS |
| 错误呈现 | 页面统一使用 `PageStates`（`PageLoading` / `PageEmpty` / `PageError` / `PageStateHint`）或既有 `Alert`，错误信息来自真实 `errorMessage(err)` | `p2Pages.test.tsx`：AI 总览缺口/错误；旧页 404 统一错误 |
| 权限错误 | 页面级 `PageRouteGate` 阻止非管理员进入管理员页；若后端返回 401/403，`apiRequest` 统一抛出 `ApiError`，页面不假装成功 | `p2Routing.test.tsx`：非管理员页面拒绝 + 不请求 admin 接口 PASS |
| 分页 / 数据格式 | 沿用既有 API 返回结构（列表/分页由现有页面逻辑处理）；P2 没有新增后端分页协议；新总览页对数组/对象结果做真实字段读取（缺失显示“—”/“尚未接入”） | `p2Pages.test.tsx` 真实统计/空状态用例 PASS |
| 加载状态 | 统一 `PageLoading`；异步竞态通过 `AbortController`/取消（`apiRequest` 支持）与组件卸载保护 | 源码 + `http.test.ts` 取消用例 |

---

## 4. 未接入 API 缺口记录（真实，P2 不伪造）

以下能力在 P0 后端证据中无对应路径，P2 仅登记入口和 `plannedApis`，不请求、不显示假数据：

| 领域 | 缺口 API（代表前缀） | P2 页面状态 | 计划阶段 |
|---|---|---|---|
| 本地模型中心 | `GET/POST /api/v1/models*`（扫描/文件/加载/卸载/实例/测试/资源） | 总览 `INTERFACE_ONLY`（`PlannedModulePage`）；8 子页 `PLANNED`；AI 总览“本地模型数量”显示“尚未接入” | P3 |
| Provider 服务中心 | `GET/POST /api/v1/providers*`（本地/远程/绑定/健康/调用/连接测试） | 总览 `INTERFACE_ONLY`；7 子页 `PLANNED`；AI 总览 Provider 数量显示“尚未接入” | P4 |
| Agent 智能体中心 | `GET/POST /api/v1/agents*`（定义/绑定/能力/执行/版本） | 总览 `INTERFACE_ONLY`；9 子页 `PLANNED`；AI 总览 Agent 数量显示“尚未接入” | P5 |
| 知识库中心 | `GET/POST /api/v1/knowledge-bases*`（文档/解析/分块/索引/检索/引用） | 总览 `INTERFACE_ONLY`；9 子页 `PLANNED` | P8 |
| 能力评估中心 | `GET/POST /api/v1/evaluations*`（模型/Agent/工具/工作流/基准/测试集/结果/趋势） | 总览 `INTERFACE_ONLY`；8 子页 `PLANNED` | P10 |
| 系统资源监测 | `GET /api/v1/observability/resources`（CPU/内存/显存/磁盘） | `/ai-overview/resources` 为 `INTERFACE_ONLY`（`PlannedModulePage`），AI 总览资源卡“尚未接入” | P10 |
| 能力组合/绑定依赖/验证 | 能力中心计划 API（`plannedApis` 7 条页面声明） | 5 个子页 `PLANNED` | P7 |
| DAG 未来节点执行 | 非 API 缺口，工作流节点类型当前仅后端 `start/tool/approval/end` | `/workflows/node-config` 展示真实 4 类 vs `PLANNED · 尚未支持执行` 未来节点 | P6 |
| 沙箱管理、其他工作台/评估扩展 | 对应 `plannedApis` | 对应页面 `PLANNED` 或 `PARTIAL` | P6/P7/P10 |

### 4.1 缺口处置结论

- **优先使用已有 API**：例如 `/capabilities`、`/tools*`、`/workflows*`、`/workflows/node-types`、`/execution/*`、`/task-queue/*`、`/workers*`、`/credentials*`、`/admin/*`、`/projects*` 等全部复用既有真实路径；
- **无简单兼容适配需要新增后端 API**：P2 仅新增前端只读 `services/credentials.ts` 封装（针对已有 `/api/v1/credentials`、`/api/v1/credentials/{id}/availability` GET），未新增后端路由、未改后端实现；
- **缺口留档**：上述缺口已写入 `pageCapabilities.ts` 的 `plannedApis`/`dependencies` 与 `local_ai_p2_frontend_audit.json`，供 P3–P10 接入；P2 不实现 Provider 调用引擎、模型推理引擎、Agent Orchestrator、向量/RAG 引擎。

---

## 5. 审计与测试对应

- 审计检查 8：`PLANNED` 页面不声明可用操作和真实后端 API → PASS（`planned_with_ops=[]`、`planned_with_backend=[]`）。
- 审计检查 9：`INTERFACE_ONLY` 页面不声明可用操作 → PASS（`interface_with_ops=[]`；7 个既有只读 `BlueTeamAreaPage` 仅 GET 例外记录在 `interface_backend_exceptions`）。
- `p2Pages.test.tsx`：AI 总览缺口/错误/不请求不存在接口/不写；真实统计数字来自 API；资源状态页不显示虚构 CPU/内存/显存数字且不请求 `resources`；规划页禁用按钮点击无请求无 mutation；凭据页脱敏只读 GET；`/ai-workbench` 不请求 `/models`、`/providers`、`/agents`；旧 `/research/network-system/range` 目标 API 404 时统一错误呈现。
- `http.test.ts`：认证头、401（含无 handler）、403/422/500、404 回退、网络异常、策略拒绝 detail、AbortSignal 取消（预中止 + 请求中）。
- 边界：`backend/` diff 为空、`migrations/` 无变更、主库 SHA-256 不变（审计检查 13–16）。

（完）