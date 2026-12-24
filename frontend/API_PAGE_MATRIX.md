# 前端页面与后端 API 对应关系表（Phase 1.3）

说明：
- 所有真实请求经 `frontend/src/services/http.ts` 发出，统一附带 JWT Bearer 认证头；401 清除会话并回到登录页；403 显示权限不足；422 / 404 / 500 与网络异常均展示后端返回的 `detail` 或明确错误信息。
- 所有业务数据来自后端 `/api/v1`，前端不使用 `setState` 冒充持久化。

## 已接入真实 API 的页面

| 页面 | 文件 | 读取接口 | 写入 / 操作接口 | 主要返回字段 | 状态 |
|---|---|---|---|---|---|
| 登录 | `pages/LoginPage.tsx` + `contexts/AuthContext.tsx` | `GET /auth/me` | `POST /auth/login`；退出登录清除本地 JWT | `access_token`、`user{id,username,email,is_superuser,is_active,roles}` | 真实 JWT，已移除演示登录 |
| Dashboard | `pages/DashboardPage.tsx` | `GET /projects`、`GET /tasks`、`GET /evidence?limit=200`、`GET /events?limit=8`、`GET /health` | 无（仅导航与刷新） | 项目数、任务状态计数、证据数量与哈希状态、最近事件、待审批数（SUBMITTED） | 真实统计；防御/执行节点/AI 明确显示“尚未连接/未启用” |
| 测试项目管理 | `pages/ProjectsPage.tsx` | `GET /projects`、`GET /projects/{id}` | `POST /projects`、`PUT /projects/{id}`、`DELETE /projects/{id}` | `campaign_id`、`name`、`scope`、`status`、`created_by`、`created_at` | 真实 CRUD；有任务时删除后重新查询，显示后端归档结果 |
| 测试环境管理 | `pages/EnvironmentsPage.tsx` | `GET /environments`、`GET /environments/{id}` | `POST /environments`、`PUT /environments/{id}`（服务层）、`POST /environments/{id}/disable|enable`、`POST /environments/{id}/check`、`POST /environments/{id}/targets`、`PUT /environments/{id}/targets/{targetId}` | `status`、`isolation_level`、`authorization_status`、`isolation_verified`、`isolation_evidence`、`isolation_verified_at`、`latest_check`、目标 `verified_ips`/`verified_at` | 真实；明确区分“已创建 / 检查完成 / 检查通过 / 隔离证据验证通过” |
| 攻击模拟中心 | `pages/AttackSimulationPage.tsx` | `GET /scenarios`、`GET /scenarios/categories`、`GET /scenarios/{ref}`、`GET /tools` | `POST /scenarios`、`PUT /scenarios/{ref}`（仅超管） | `scenario_id`、`status`、`risk_level`、`authorization_requirement`、`allowed_tools` | 真实场景 API |
| 测试任务管理 | `pages/TasksPage.tsx` | `GET /tasks`、`GET /tasks/{ref}`、`GET /tasks/{ref}/events`、`GET /tasks/{ref}/executions`、`GET /tasks/{ref}/evidence`、`GET /tasks/{ref}/policy-evaluations`、`GET /tasks/{ref}/approvals`、`GET /events` | `POST /tasks`、`PUT /tasks/{ref}`、`POST /tasks/{ref}/submit|approve|reject|execute|pause|resume|cancel` | 任务状态、策略决策、执行记录、时间线、证据、策略评估、审批记录 | 真实；状态以后端返回为准 |
| 安全测试工具中心 | `pages/ToolRegistryPage.tsx` | `GET /tools`、`GET /tools/runners`、`GET /tools/{ref}`（服务层） | `PUT /tools/{ref}`（仅超管启停 / 参数） | `plugin_key`、`runnable`、`executor_available`、`environment_requirements`、`resource_limits` | 真实；不提供动态上传 / 任意脚本入口 |
| 测试证据中心 | `pages/EvidenceCenterPage.tsx` | `GET /evidence`、`GET /evidence/{ref}`（服务层）、`GET /evidence/{ref}/verify` | 下载 `GET /evidence/{ref}/download`（只读） | `evidence_id`、`task_id`、`data_type`、`file_hash`、`hash_verification_status`、`read_only` | 真实校验与下载；mismatch / 文件缺失清晰展示 |
| 策略与权限（Policy Center） | `pages/PolicyPage.tsx` | `GET /tasks`、`GET /tasks/{ref}/policy-evaluations` | `POST /tasks/{ref}/approve`、`POST /tasks/{ref}/reject`（仅超管） | `evaluation_id`、`stage`、`decision`、`checks`、`reasons`、待审批任务字段 | 真实评估与审批；策略规则 CRUD 标注“后续开发”，无规则开关 |
| 系统设置 | `pages/SettingsPage.tsx` | `GET /health` | 无 | 连接状态、数据库状态、API 基础地址 | 后端探测为真实；配置保存接口未提供并明确标注 |
| 通知中心（布局） | `layouts/AdminLayout.tsx` | `GET /events?limit=6` | 无 | 最近事件 `event_type`、`status`、`message`、`task_id` | 真实事件，已移除演示通知 |

## 尚未接入后端业务的页面（保留页面与导航）

统一使用 `components/ModuleStatusPage.tsx`，显示“尚未接入”和后端 API 缺口清单，不展示演示业务数据，不提供假写入入口。

| 页面 | 文件 | 状态 | 后端 API 缺口（供 Phase 1.4+） |
|---|---|---|---|
| 测试报告 Reports | `pages/ReportsPage.tsx` | 尚未接入 | 报告模型与 `GET/POST /reports`、`/reports/{id}/export` |
| 防御情报 Defense Intelligence | `pages/DefenseIntelligencePage.tsx` | 尚未接入 | UDA-Manager 只读客户端、防御产品/响应/攻防关联 API |
| 链接安全模拟 Link Simulation | `pages/LinkSimulationPage.tsx` | 尚未接入 | 链接/域名/测试页面/访问日志模型与 API、链接测试 Runner |
| 测试应用工厂 Test Application Factory | `pages/TestApplicationFactoryPage.tsx` | 尚未接入 | 应用模板、构建任务、产物存储与下载 API |
| 漏洞分析 Vulnerability Analysis | `pages/VulnerabilityAnalysisPage.tsx` | 尚未接入 | 漏洞模型、验证/复测 API、与任务证据关联 |
| 测试优化中心 Optimization Center | `pages/OptimizationCenterPage.tsx` | 尚未接入 | 覆盖率、优化建议、回归对比统计 API |
| 区块链与钱包安全 Blockchain & Wallet | `pages/BlockchainWalletPage.tsx` | 尚未接入 | 测试链、测试钱包、测试用例 API、钱包测试 Runner |

## 前端 Mock 清理情况

| 清理项 | 处理 |
|---|---|
| `frontend/src/mock/*.ts`（13 个文件） | 已全部删除，前端不再包含演示业务数据 |
| `frontend/src/hooks/useDemoAction.ts` | 已删除 |
| `frontend/src/types/index.ts`（旧 Mock 类型） | 已删除 |
| `AdminLayout` 演示通知 | 改为 `GET /events?limit=6` 真实最近事件 |
| Dashboard `demoDefenseResponses` | 已移除，改为“尚未连接 UDA-Manager” |
| PolicyPage `demoPolicies` / `demoApprovals` | 已移除，改为真实策略评估与任务审批 |
| 其余未接入页面 | 统一为 `ModuleStatusPage`“尚未接入”状态，无演示数据 |

## 审计时点核对（2026-12-24）

本节为全仓库审计时对上表的机械核对结果，**上表内容未改动**；如后续代码变化，以本节日期之后的实现为准并在此追加记录。

| 核对项 | 实测 | 判定 |
|---|---|---|
| 前端路由条数 | `frontend/src/router/index.tsx` 中共 19 条 `path`（含 `/login`、`/`、`*` 兜底） | 与本表页面清单一致 |
| 页面组件数 | `frontend/src/pages` 下 17 个 `*Page.tsx` | 一致 |
| 已接真实 API 的页面 | 10 个（Login / Dashboard / Projects / Environments / AttackSimulation / Tasks / ToolRegistry / EvidenceCenter / Policy / Settings） | 与上表"已接入"清单一致 |
| 占位页 | 7 个，全部复用 `components/ModuleStatusPage.tsx` | 与上表"尚未接入"清单一致 |
| 后端路由装饰器 | 52 个（tasks 18 / environments 10 / projects 5 / scenarios 5 / auth 4 / evidence 4 / tools 4 / events 2），运行态 `/openapi.json` 聚合 45 条 path | 与本表引用的接口前缀一致 |
| Mock 清理 | `frontend/src/mock` 不存在，页面无演示业务数据 | 与"Mock 清理情况"一致 |

**未覆盖**：本表尚未做"后端已开放但无任何页面调用的接口"差集分析，也未做"前端调用但后端未实现"的反向校验。该差集将随 `development-tools/` 的仓库/接口检查脚本自动产出（见 `DEV_INFRA_AUDIT.md` §8），在此之前不给出结论。

> 文档位置说明：本矩阵唯一副本保留在 `frontend/API_PAGE_MATRIX.md`（按前端交付约定原位维护），仓库根不再新建同名文档，`CURRENT_PROJECT_STATE.md` 与 `FULL_REPOSITORY_AUDIT.md` 均引用本文件。

## 第二批次核对（2026-12-24，凭据引用中心 + 环境连接测试）

| 核对项 | 实测 |
|---|---|
| 新增后端接口 | `credentials` 7 条（列表/创建/详情/轮换/停用/启用/可用性）；`environments` 新增 3 条（绑定凭据 / 解绑凭据 / `connect-test`） |
| 路由装饰器总数 | **62 个**（tasks 18 / environments 13 / credentials 7 / projects 5 / scenarios 5 / auth 4 / evidence 4 / tools 4 / events 2） |
| `/openapi.json` path 总数 | 比上一核对（45）增加 10，运行时应为 **55** |
| 前端页面 | **无新增页面**：凭据中心与环境连接中心目前只有后端能力，前端仍为 17 页 / 7 个占位页，S9–S10 才会接入界面 |
| 由此产生的差距 | 后端已开放但无页面调用的接口新增 10 条（credentials 7 + environments 3），已登记到 `DEVELOPMENT_GAP_ANALYSIS.md` 的接口-页面差集，不得计入"已完成功能" |

## 第三批次核对（2026-12-24，角色模型 + 控制台聚合）

| 核对项 | 实测 |
|---|---|
| 新增后端接口 | `admin` 2 条（`GET /admin/dashboard`、`GET /admin/system`）；`/auth/me`、`/auth/login` 返回体新增 `role` 字段 |
| 路由装饰器总数 | **64 个**（tasks 18 / environments 13 / credentials 7 / projects 5 / scenarios 5 / auth 4 / evidence 4 / tools 4 / admin 2 / events 2） |
| `/openapi.json` path 总数 | **57** |
| 权限落点 | 观察用户写操作由 `main.py` 中间件统一 403，不再依赖各页面自觉隐藏按钮；前端隐藏管理入口仍未实现（S9 界面部分） |
| 前端页面 | 仍为 17 页 / 7 个占位页；控制台首页尚未消费 `/admin/dashboard`，当前 Dashboard 仍走原有分散接口 |

## 第三批次界面核对（2026-12-24，控制台首页消费聚合 + 角色入口）

| 核对项 | 实测 |
|---|---|
| 新增前端模块 | `services/admin.ts`（`getAdminDashboard` / `getAdminSystem` / `parseAdminDashboard` 结构校验）；`pages/DashboardPage.tsx` 顶部新增"管理员控制台 · 真实聚合"面板；`contexts/AuthContext.tsx` 新增 `isAdminUser`、`describeUserRole` 识别 `role` |
| 已消费接口 | `GET /admin/dashboard`（Dashboard 首页）；`GET /admin/system` 已有服务函数，页面顶部条尚未接入 |
| 无页面接口差集 | **12 → 11**（admin 的 dashboard 已被调用；system 仍无页面） |
| 角色体验层 | 顶栏 `管理员` / `观察者只读` 标签；观察者首页隐藏"新建测试项目"、显示"观察者只读：无创建/执行权限"；`AdminLayout` 对观察者显示只读说明横幅 |
| 页面数 | 仍 17 页 / 7 个占位页（未新增页面，只增强已有首页） |
| 测试 | `pages.test.tsx` 新增 2 条：真实聚合数字渲染（5 / 7、6（1）、数据来源表）、观察者无新建入口；前端 15 → **17 passed** |
| 真实验收 | 浏览器登录 dev-admin / dev-observer：管理员面板显示项目 1 / 环境 1 / 工具 3 / pending_check × 1 / 9 张来源表；观察者无新建按钮且文案正确 |

## 第四批次核对（2026-12-24，攻方能力统一接口 + 工具接入中心）

| 核对项 | 实测 |
|---|---|
| 新增后端接口 | `capabilities` 4 条（`GET /capabilities`、`GET /capabilities/inventory`、`GET /capabilities/{key}`、`POST /capabilities/{key}/invoke`）；`tool_intake` 5 条（`POST /tools/imports`、`GET /tools/imports`、`GET /tools/imports/{import_ref}`、`POST /tools/imports/{import_ref}/health-check`、`POST /tools/imports/{import_ref}/review`） |
| 路由装饰器总数 | **75 个**（tasks 20 / environments 13 / credentials 7 / tool_intake 5 / projects 5 / scenarios 5 / capabilities 4 / auth 4 / evidence 4 / tools 4 / admin 2 / events 2；实测 `@router.*` 计数） |
| `/openapi.json` path 总数 | **65**（+8；`/tools/imports` 必须在 `/tools/{tool_ref}` 前注册，否则被路径参数抢先匹配） |
| 无页面接口差集 | **11 → 20 → 12**：新增 9 条中 8 条已被新页面调用（capabilities 4 + imports 创建/列表/健康检查/审批 4），仅 `GET /tools/imports/{import_ref}` 仍无页面 |
| 前端页面 | **18 页 / 20 条路由 / 7 个占位页**：新增 `pages/CapabilityCenterPage.tsx`（`/capabilities`，能力目录 + 工具接入两个页签），导航挂在"九大核心子系统" |
| 权限落点 | 能力调用与工具导入均要求管理员：观察者 `GET /capabilities` 200、`POST .../invoke` 403、`POST /tools/imports` 403（真实 API 实测） |
| 引用口径 | `/tools/imports` 列表与详情返回主键字段名为 `import_id`，路由参数写作 `{import_ref}`（同一值），前端按 `import_id` 取值 |
