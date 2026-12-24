# 项目分析与"最终落地声明"对照报告

生成时间：2026-12-24（本机实测）
对照基准：用户在 2026-12-24 给出的《MyRemote-Admin-1.0 项目最终定位补充》九条 + 攻方能力体系 A1–A11
证据原则：只写本次或本批次真实执行得到的结果；代码存在但未跑通的，标"已实现未验证"；跑不通的写明阻断点。
数据来源：`pytest` 真实执行、`app.openapi()` 枚举、SQLite 实际查询、`development-monitor` 矩阵解析、HTTP 真调。

---

## 0. 结论（先看这一段）

**一句话判定：平台骨架与"攻方能力目录 + 工具接入第一层"已真实跑通；但九条最终定位中只有 2 条达标，核心的"统一控制台完成全流程"仍被策略门禁挡在任务创建这一步。**

| 维度 | 现状 | 判定 |
|---|---|---|
| 九条最终定位 | 达标 3 条、部分 3 条、未达标 3 条 | 未达成"最终完成标准" |
| 攻方能力 A1–A11 | A1 完成、A3 完成第一层、A2/A4–A11 未实现 | 完成 1.5 / 11 |
| 功能验收矩阵 | 51 项：19 达成 / 9 部分 / 23 未开始 → **37.0%** | 阶段 B 中段 |
| 可执行能力 | 11 条能力中 3 条绑真实 runner，8 条如实标 `planned` | 真实执行 1 条已实测 |
| 任务级端到端 | **被策略前置条件阻断**（本轮实测 5 项检查不通过） | 未验收 |
| 代码与测试 | 65 个 API 路径、75 个路由装饰器、22 张表；后端 178 / 前端 19 / 监控 48 全绿 | 可运行、可回归 |
| Git / CI | 仓库无 `.git/`，无 workflow | BLOCKED |

**最重要的新发现（本轮实测）**：不是"没做任务功能"，而是**任务创建时的策略检查按设计拒绝了本次执行**——项目未登记授权信息（`project_authorization`）、环境未激活（`environment_active`）、目标未固定解析地址（`target_dns_pinned`，`verified_ips` 为空）、工具要求环境已通过隔离校验、场景要求的环境类型为 `container/isolated_network/vm` 而当前是 `local`。另外实测确认：任务的 `target` 字段必须传**已登记目标 ID**，传 URL 会被判"目标未登记"。

也就是说：策略门禁是真实生效的，但**管理员在界面上没有"把环境变成可执行状态"的路径**（A2 环境识别与激活、目标 DNS 固定），导致端到端流程走不通。

---

## 1. 判定口径

| 状态 | 含义 |
|---|---|
| 达标 | 有真实接口/页面/存储，且本轮或本批次有真实执行证据 |
| 部分 | 主体链路存在并跑通，但缺少声明中的关键子能力（缺页面、缺识别、缺联调） |
| 未达标 | 无实现，或仅有文字设计 |
| BLOCKED | 受外部条件限制（缺 Git、缺真实靶场、缺凭据）无法验证 |

完成度只取自 `docs/status/FEATURE_ACCEPTANCE_MATRIX.md`（51 项功能的状态加权），**不用文件数、页面数、代码行数推算**。

---

## 2. 九条最终定位逐条对照

### 2.1 产品形态：管理员自用的授权安全测试与防御验证平台（不做第三方交付、不做安装包、不做 SaaS 多租户）

- 现状：仓库内无打包/安装器工程（无 PyInstaller/Inno Setup/NSIS 脚本）、无租户表、无计费与开户流程；服务以 `uvicorn` + `vite` 本机运行。
- 证据：根目录仅 `backend/ frontend/ development-monitor/ migrations/ UDA-Manager/ docs/`；数据库 22 张表中无 `tenant`/`plan`/`subscription` 类表。
- 判定：**达标（范围已按此收敛）**。但"长期运行"侧的服务管理、备份恢复尚未建设（见 2.8）。

### 2.2 用户权限：管理员全权 + 观察用户只读

- 现状：`users.role ∈ {admin, observer}`（迁移 `0009_user_role`，历史 `is_superuser=1` 回填 admin）；观察者写操作统一 403 中间件，放行 `/auth/login`、`/auth/change-password`；`/auth/me` 与登录响应返回 `role`；前端按角色隐藏新建入口并显示"观察者只读"横幅。
- 证据：自动化用例覆盖（观察者调用能力 403、导入工具 403）；本轮开发库实测 `users` 2 行 = 1 admin + 1 observer；`GET /capabilities` 观察者 200、`invoke` 403、`import` 403。
- 判定：**达标（TESTED）**。人工验收签字仍需人写。

### 2.3 管理员控制台：统一入口，界面可完成环境配置、工具接入、任务创建、审批、执行与结果管理

- 现状：`/admin/dashboard` 返回全真实计数（项目/环境/目标/任务/工具/凭据/能力），未实现模块显式 `implemented=false`；前端 Dashboard 顶部聚合面板接此接口；新增 `/capabilities` 攻方能力中心（能力目录 + 真实调用 + 工具导入/审批）。
- 缺口：18 个页面中 **7 个仍是占位页**（BlockchainWallet、DefenseIntelligence、LinkSimulation、OptimizationCenter、Reports、TestApplicationFactory、VulnerabilityAnalysis）；任务页未接 `/steps` 与 `/execute-async`；凭据中心无前端页面；环境页无"识别/激活"动作。
- 证据：`app.openapi()` 65 条路径；前端 20 条路由 / 18 个页面 / 7 个占位（`ModuleStatusPage`）。
- 判定：**部分**。

### 2.4 环境连接中心：动态添加本地/远程 Windows、Linux、Web、API、Docker、VM、移动设备，登记后自动做连接检查、系统识别、依赖检查、能力识别、给出可用 Runner 与工具

- 现状：环境 CRUD + 环境-目标登记 + `POST /environments/{id}/connect-test`（真实 `socket.create_connection`，仅允许已登记主机，固定 `mode=tcp_reachability`，`credential_used=false`）。
- 缺口：**没有系统指纹、依赖检查、能力识别、Runner 匹配**；没有"激活/隔离校验"动作 —— 这正是任务创建被拒的直接原因之一（`environment_active=false`）。
- 证据：`environment_checks` 表 0 行；本轮任务创建策略返回 `environment_active: False（测试环境未激活或未通过隔离/连通性检查）`。
- 判定：**未达标**（仅到"TCP 可达性"）。

### 2.5 攻方能力接入中心：上传脚本/程序、登记外部服务、适配器扩展；识别、依赖检查、IO 定义、健康检查、版本、隔离验证、审核；统一接口供调度

- 现状：`tool_imports`（导入 → 语言/入口/依赖/风险/哈希静态分析 → 落盘不执行 → 适配健康检查 → 管理员审批 → 写入 `test_tools` 注册）；开发者实测导入 91 B Python → `IMP-3E2B490D36` → `adapter_ok` → 注册 `TOOL-WEB-001`。
- 缺口：**无隔离试跑**（不执行上传脚本）；无"外部工具服务（API 地址 + 认证）"登记类型；无版本管理/回滚；导入详情无前端页面；`import_id` 与路由参数 `{import_ref}` 命名不一致。
- 证据：`tool_imports` 1 行、`test_tools` 3 行；21 条专项用例全绿。
- 判定：**部分**（第一层完成）。

### 2.6 实时监控：环境连接、节点、工具、队列、步骤、日志、错误、证据生成、API 调用、外部模块健康

- 现状：任务事件流（`/tasks/{ref}/events`、`/executions`、`/status`）、执行步骤表 `task_steps`、4 worker 线程池与 `reconcile_stale_executions`；独立监控子项目 `development-monitor`（只监听 127.0.0.1:8787，SSE/WS + 矩阵计分，48 项测试通过，实测 `overall=37.0`）。
- 缺口：工具调用级实时流未接；前端无实时日志页（任务页未接 steps/events）；监控子项目是开发期工具，不是产品内监控页。
- 判定：**部分**。

### 2.7 业务能力独立性：所有业务功能不依赖产品内部 AI；内部 AI 属后续可选扩展

- 现状：后端 12 个服务（auth/projects/environments/scenarios/tools/tasks/evidence/events/credentials/admin/capabilities/tool_intake）无任何模型调用；依赖清单无 LLM SDK；`development-monitor` 的 AI 任务模块为开发期辅助，不参与业务流程。
- 判定：**达标**。

### 2.8 运行和维护：只需满足管理员长期运行；重点持续运行、数据保护、备份恢复、服务管理、版本升级、故障恢复

- 现状：仅开发态启动方式（`uvicorn` + `vite dev`）；数据库为 SQLite 单文件 `test_database.db`（未启用 WAL 说明、无定时备份）；迁移前会自动备份一份 `.bak`。
- 缺口：无 Windows 服务/计划任务托管、无备份策略与恢复演练、无升级与回滚流程、无健康告警。
- 判定：**未达标**。

### 2.9 最终完成标准：管理员从统一控制台动态添加授权环境、连服务器、登记目标、接工具、配接口、建计划、排节点、启任务、看过程、收证据、管发现、关联防御事件、出报告；观察者全程只读；全部经真实环境/API/任务/完整流程验收

- 现状（本轮实测十步，见第 4 节）：前 4 步可完成，第 5 步"建任务"被策略拒绝，后续步骤无法进入。
- 判定：**未达标**。

**九条汇总：达标 3 条（2.1 范围、2.2 权限、2.7 独立性）、部分 3 条（2.3 控制台、2.5 接入、2.6 监控）、未达标 3 条（2.4 环境识别、2.8 运维、2.9 最终完成标准）。**

---

## 3. 攻方能力体系 A1–A11 对照

| 编号 | 能力 | 目录状态 | 真实可执行 | 已落地内容 | 缺口 |
|---|---|---|---|---|---|
| A1 | 攻方能力统一接口 | 完成 | 是 | `capability_catalog` 11 条、统一结果契约（`executed/blocked/not_implemented/error/dry_run`）、`/capabilities` 4 接口、前端页 | 结果字段外的产物（证据文件）落库链路未打通 |
| A2 | 环境连接与识别 | 未实现 | 否 | 仅环境 CRUD + TCP 可达性检查 | 系统指纹、依赖检查、能力识别、Runner 匹配、激活动作 |
| A3 | 工具接入中心 | 第一层完成 | 部分 | 导入/静态识别/健康检查/审批注册 + 前端页签 | 隔离试跑、外部服务登记、版本管理、导入详情页 |
| A4 | 网络与域名测试 | 未实现 | 否 | 目录占位：`network.port_surface`、`web.asset_enum` | 端口/服务识别、DNS/子域名/资产发现 runner |
| A5 | 数据采集中心 | 未实现 | 否 | 目录占位：`data.authorized_crawler` | 采集队列、解析、去重、脱敏、限速 |
| A6 | 恶意软件行为模拟 | 未实现 | 否 | 目录占位：`malware.behavior_sim` | 文件/进程/持久化/外传行为模拟与告警检测 |
| A7 | 移动设备测试 | 未实现 | 否 | 目录占位：`mobile.android_app_static`、`mobile.ios_device_check` | ADB/iOS 设备识别、APK 静态分析、权限与网络配置检查 |
| A8 | 公开威胁模拟库 | 未实现 | 否 | 目录占位：`vuln.public_threat_template` | 威胁条目字段、公开来源核实、模板化调度 |
| A9 | 攻击链编排 | 未实现 | 否 | 目录占位：`chain.orchestration`；任务已有 `task_steps` 骨架 | 多步骤 DAG、条件、单步重跑、多次结果对比 |
| A10 | 防御联动与证据 | 部分 | 部分 | `evidence_records` 表、`/tasks/{ref}/evidence`、任务事件流 | 证据产物落盘、告警/拦截关联、报告生成（`reports` 表不存在） |
| A11 | 全系统集成验收 | 未达成 | 否 | 本报告第 4 节即该项的当前结论 | 需先解决 A2 与环境激活，才能重跑端到端 |

**可直接执行的能力（3 条，全部为隔离验证类）**：`web.http_baseline`（真实 HTTP 探测，最多 2 请求 / 5 s 超时）、`identity.authz_matrix`、`data.integrity_probe`（后两条经任务执行器调用）。

---

## 4. "管理员从控制台走完一遍"十步实测（2026-12-24）

环境：本机 `127.0.0.1`，后端 8000、前端 5173、静态目标 8020（合成页面），管理员 `dev-admin`。

| 步 | 动作 | 结果 | 证据 |
|---|---|---|---|
| 1 | 登录 | 通过 | `POST /auth/login` → 200，`role=admin` |
| 2 | 创建/选择项目 | 通过（已有验收项目） | `test_campaigns` 1 行（`ACC-CONSOLE-001`） |
| 3 | 登记环境 | 通过（已有本地隔离环境） | `test_environments` 1 行（local / isolated / authorized） |
| 4 | 登记目标 | 通过（已有 2 个回环目标） | `environment_targets` 2 行（8010、8020） |
| 5 | 创建任务 | **被拒绝（403）** | 策略 `POL-4568803EA388`，`decision=deny`，见下表 |
| 6 | 提交/审批 | 未进入 | 依赖第 5 步 |
| 7 | 执行（async） | 未进入 | — |
| 8 | 查看步骤/日志 | 未进入 | `task_steps` 0 行 |
| 9 | 收集证据 | 未进入 | `evidence_records` 0 行 |
| 10 | 生成报告 | 未实现 | 无 `reports` 表、`/reports` 为占位页 |

第 5 步策略逐项结果（`target` 传**已登记目标 ID** `TGT-AF9BB41C` 时的原文；传 URL 时额外多失败 `target_registered`、`target_in_scope`、`target_dns_pinned` 三项，说明任务里的 `target` 必须是目标 ID，不能是 URL）：

| 检查 | 通过 | 说明 |
|---|---|---|
| `user_permission` | ✅ | 用户有权操作该项目任务 |
| `project_exists` | ✅ | 项目有效 |
| `project_authorization` | ❌ | 项目未登记授权信息（`scope.authorization`） |
| `environment_exists` | ✅ | 环境存在且属该项目 |
| `environment_active` | ❌ | 环境未激活或未通过隔离/连通性检查 |
| `environment_authorization` | ✅ | 环境授权有效（至 2027-01-01） |
| `target_registered` | ✅ | 传目标 ID 时通过；传 URL 时失败 |
| `target_in_scope` | ✅ | 同上 |
| `target_dns_pinned` | ❌ | 目标尚未完成环境检查并固定解析地址（`verified_ips` 为空） |
| `scenario_available` / `tool_registered` / `tool_allowed_by_scenario` | ✅ | 场景、工具、允许列表均通过 |
| `tool_environment_requirements` | ❌ | 工具要求"环境已通过隔离校验" |
| `scenario_conditions` | ❌ | 场景要求环境类型 `container/isolated_network/vm`，当前为 `local`；且环境未通过隔离校验 |

**这不是功能缺失的托词，而是真实的门禁设计**：策略拒绝本身说明权限/授权/隔离校验在工作。但它同时暴露了产品级缺口——**管理员在界面上没有"把环境变成可执行状态"的路径**（A2 的激活与识别），以及项目授权信息没有录入入口。

---

## 5. 功能完成度（唯一数据源）

`docs/status/FEATURE_ACCEPTANCE_MATRIX.md` → 51 项，加权 **37.0%**（19 达成 / 9 部分 / 23 未开始）。

| 子系统 | 项数 | 达成 | 部分 | 未开始 | 完成度 |
|---|---|---|---|---|---|
| Attack Simulation（攻方能力） | 13 | 10 | 1 | 2 | 66.2% |
| Tool Registry（工具注册/接入） | 7 | 6 | 0 | 1 | 68.6% |
| Evidence Center（证据） | 5 | 3 | 2 | 0 | 67.0% |
| Optimization Center | 3 | 0 | 1 | 2 | 11.7% |
| Link Simulation | 4 | 0 | 1 | 3 | 8.8% |
| Test Application Factory | 4 | 0 | 1 | 3 | 8.8% |
| Defense Intelligence | 5 | 0 | 1 | 4 | 7.0% |
| Vulnerability Analysis | 5 | 0 | 1 | 4 | 7.0% |
| Blockchain & Wallet | 5 | 0 | 1 | 4 | 7.0% |

说明：Wallet 子系统属早期遗留范围，在新定位（A1–A11）中不再扩展，等管理员决定是否移出矩阵。

---

## 6. 可运行性与工程事实（本轮采集）

| 项 | 实测值 |
|---|---|
| API | `app.openapi()['paths']` **65** 条；`@router.*` 装饰器 **75** 个；服务分组 12 个 |
| 数据 | 迁移 head `0010_capability_registry`；**22 张表**（20 ORM + `alembic_version` + 无模型死表 `network_evidence`） |
| 数据量 | 项目 1、环境 1、目标 2、任务 0、步骤 0、执行 0、证据 0、工具 3、能力 11、场景 8、导入 1、用户 2 |
| 测试 | 后端 **178 passed / 131.24 s**；前端 **19 passed / 4 files**；监控 **48 passed**；`npm run build` 通过 |
| 前端 | 20 条路由 / 18 页 / 7 个占位页 / 11 页已接真实 API |
| 能力 | 11 条（3 `available` + 8 `planned`），`runner_available` 与 `executable` 双字段防"看起来能跑" |
| 安全边界 | 能力调用要求 `authorization_status=authorized` + 隔离等级 `isolated/strict`；目标必须先在环境登记；凭据接口 `extra="forbid"` 拒收明文密码/私钥/Token |

---

## 7. 缺陷与风险（按严重度）

| 编号 | 级别 | 问题 | 影响 | 状态 |
|---|---|---|---|---|
| R-1 | P0 | 任务级端到端被策略门禁阻断，缺"环境激活/隔离校验"动作 | 最终完成标准无法验收 | 待修（A2） |
| R-2 | P0 | 仓库无 `.git/`、无 CI | 变更不可回溯，所有"CI 通过"类历史声明不可复现 | BLOCKED（等授权 `git init`） |
| R-3 | P0 | 项目授权信息无录入界面/接口字段（`project_authorization` 恒失败） | 任何项目都无法通过创建前策略 | 待修 |
| R-4 | P1 | 场景要求环境类型不含 `local`，而当前唯一验收环境就是 `local` | 本地验收无法走场景 | 需产品决策（是否支持 local 场景） |
| R-5 | P1 | `authz_runner` 明文凭据写入 `task_executions.output` | 违反"不展示凭据"约束 | 待修 |
| R-6 | P1 | 13 个钱包裸 SQL 未纳管、`reports` 表不存在 | 报告与钱包能力无实现 | 待办 |
| R-7 | P1 | 工具导入无隔离试跑、导入详情无页面 | A3 只到"适配关系注册" | 待办 |
| R-8 | P2 | 7 个占位页、任务页未接 steps/events、凭据中心无页面 | 控制台不完整 | 待办 |
| R-9 | P2 | `import_id` 与 `{import_ref}` 命名不一致；`GET /tools/imports/{ref}` 无前端 | 接口口径不统一 | 待办 |
| R-10 | P1 | 任务 `target` 传 URL 会被判"目标未登记"，界面与文档均未明确必须传目标 ID | 管理员按直觉填 URL 必被拒 | 待修 |

---

## 8. 到"最终完成标准"还差什么（按依赖顺序）

1. **R-3 项目授权录入**：给 `test_campaigns` 增授权字段与界面/接口（`scope.authorization`），让 `project_authorization` 可真实通过。
2. **A2 环境识别与激活**（R-1）：`connect-test` 扩展为"TCP + 系统指纹 + 依赖 + 可用 Runner/工具清单"，并把结果写入 `environment_checks`；通过后置 `active` 且 `isolation_verified`，让 `environment_active` 可真实通过。
3. **R-4 场景与环境类型**：明确 `local` 是否允许进入场景条件；若允许，改场景约束并补用例；若不允许，界面必须给出明确提示，而不是让管理员撞 403。
4. **目标登记口径与 DNS 固定**（R-1）：任务 `target` 统一传目标 ID（界面只允许选择已登记目标）；环境检查时写入 `verified_ips`，让 `target_dns_pinned` 可真实通过。
5. **A4 网络与域名测试**：第一条真实 runner（端口与服务识别，限定授权 CIDR、限速、留证据）。
6. **A9 编排**：在 `task_steps` 基础上做多能力 DAG、单步重跑、结果对比。
7. **A10 证据与报告**：证据产物落盘 + `reports` 表 + 报告页替换占位。
8. **2.8 运行维护**：Windows 服务托管、SQLite 定时备份与恢复演练、升级回滚流程。
9. **R-2 Git 基线**：`git init -b main` + 首次基线提交（需管理员授权）。

---

## 9. 可复现命令

```powershell
# 后端测试（178 项）
cd D:\D\MyRemote-Admin-1.0-main
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q

# 迁移与表结构
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify

# 前端
cd frontend; npm run test:ci; npm run build

# 监控（矩阵解析，应为 51 项 / 37.0%）
cd ..\development-monitor; .\.venv\Scripts\python.exe -m pytest -q

# 路由与能力事实
$env:PYTHONPATH="D:\D\MyRemote-Admin-1.0-main"
.\backend\venv\Scripts\python.exe -c "from backend.main import app; print(len(app.openapi()['paths']))"
```

---

## 10. 附：本报告的自我限制

- 第 4 节十步只跑到第 5 步被拒，**没有**伪造后续步骤的证据；任务表、步骤表、证据表当前都是 0 行，这是事实而非失败遮掩。
- 能力层"可执行"的证据来自真实 HTTP 调用（`web.http_baseline` 对 8020 返回 `executed`、HTTP 200、1 次请求），不等于任务层可执行。
- 51 项矩阵与 37.0% 来自矩阵结构化状态，未按页面数或文件数估算。
- 观察者只读的"人工验收签字"未做，只能给自动化与实测证据。
