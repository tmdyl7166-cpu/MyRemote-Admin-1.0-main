# 项目分析与"最终落地声明"对照报告

生成时间：2026-12-24（本机实测）
对照基准：用户在 2026-12-24 给出的《MyRemote-Admin-1.0 项目最终定位补充》九条 + 攻方能力体系 A1–A11
证据原则：只写本次或本批次真实执行得到的结果；代码存在但未跑通的，标"已实现未验证"；跑不通的写明阻断点。
数据来源：`pytest` 真实执行、`app.openapi()` 枚举、SQLite 实际查询、`development-monitor` 矩阵解析、HTTP 真调。

---

## 0. 结论（先看这一段）

**一句话判定：平台骨架、攻方能力目录、工具接入第一层、A2 环境识别、第 10 步报告中心（生成 / 详情 / 历史 / Markdown+HTML 导出）已真实跑通；十步管理员流程已完整走通（`TASK-0D17D035` → `EXECUTED` → `RPT-19FA11904A`）；仍缺 2.8 运维、统一发现模型、防御事件关联，因此 2.9 完整验收仍未达标。**

| 维度 | 现状 | 判定 |
|---|---|---|
| 九条最终定位 | 达标 3 条、部分 4 条、未达标 2 条 | 未达成"最终完成标准"；2.4 环境识别、2.6 监控仍为部分 |
| 攻方能力 A1–A11 | A1 完成、A2 完成（被动识别层）、A3 完成第一层、A4–A11 未实现 | 完成 2.5 / 11 |
| 功能验收矩阵 | 58 项：30 达成 / 8 部分 / 20 未开始 → **47.1%** | 阶段 B 中段 |
| 可执行能力 | 11 条能力中 3 条绑真实 runner，8 条如实标 `planned`；识别结果给出「当前环境可执行 2 项」 | 能力调用与任务执行均已实测 |
| 任务级端到端 | **已跑通 10/10 步**（`TASK-0D17D035` → `EXECUTED` → `RPT-19FA11904A`，4 步、1 执行、2 证据、Markdown/HTML 导出） | 可复现；报告数据与执行记录逐项一致 |
| 代码与测试 | 101 个 API 路径、109 个路由装饰器、33 张表；后端 **262** / 前端 33 / 监控 48 全绿 | 可运行、可回归 |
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

完成度只取自 `docs/status/FEATURE_ACCEPTANCE_MATRIX.md`（58 项功能的状态加权），**不用文件数、页面数、代码行数推算**。

---

## 2. 九条最终定位逐条对照

### 2.1 产品形态：管理员自用的授权安全测试与防御验证平台（不做第三方交付、不做安装包、不做 SaaS 多租户）

- 现状：仓库内无打包/安装器工程（无 PyInstaller/Inno Setup/NSIS 脚本）、无租户表、无计费与开户流程；服务以 `uvicorn` + `vite` 本机运行。
- 证据：根目录仅 `backend/ frontend/ development-monitor/ migrations/ UDA-Manager/ docs/`；数据库 33 张表中无 `tenant`/`plan`/`subscription` 类表。
- 判定：**达标（范围已按此收敛）**。但"长期运行"侧的服务管理、备份恢复尚未建设（见 2.8）。

### 2.2 用户权限：管理员全权 + 观察用户只读

- 现状：`users.role ∈ {admin, observer}`（迁移 `0009_user_role`，历史 `is_superuser=1` 回填 admin）；观察者写操作统一 403 中间件，放行 `/auth/login`、`/auth/change-password`；`/auth/me` 与登录响应返回 `role`；前端按角色隐藏新建入口并显示"观察者只读"横幅。
- 证据：自动化用例覆盖（观察者调用能力 403、导入工具 403）；本轮开发库实测 `users` 2 行 = 1 admin + 1 observer；`GET /capabilities` 观察者 200、`invoke` 403、`import` 403。
- 判定：**达标（TESTED）**。人工验收签字仍需人写。

### 2.3 管理员控制台：统一入口，界面可完成环境配置、工具接入、任务创建、审批、执行与结果管理

- 现状：`/admin/dashboard` 返回全真实计数（项目/环境/目标/任务/工具/凭据/能力），未实现模块显式 `implemented=false`；前端 Dashboard 顶部聚合面板接此接口；新增 `/capabilities` 攻方能力中心（能力目录 + 真实调用 + 工具导入/审批）。
- 缺口：18 个页面中 **7 个仍是占位页**（BlockchainWallet、DefenseIntelligence、LinkSimulation、OptimizationCenter、Reports、TestApplicationFactory、VulnerabilityAnalysis）；任务页未接 `/steps` 与 `/execute-async`；凭据中心无前端页面；环境页无"识别/激活"动作。
- 证据：`app.openapi()` 77 条路径；前端 19 个页面路由 / 6 个占位（`ModuleStatusPage`；`/reports`、`/operation-modes` 均为真实页）。
- 判定：**部分**。

### 2.4 环境连接中心：动态添加本地/远程 Windows、Linux、Web、API、Docker、VM、移动设备，登记后自动做连接检查、系统识别、依赖检查、能力识别、给出可用 Runner 与工具

- 现状（A2 已落地）：环境 CRUD + 目标登记 + `connect-test`（TCP 可达）+ `POST /environments/{id}/check`（9 项检查，通过后置 `active`、`isolation_verified=true`、写 `verified_ips`）+ `POST /environments/{id}/recognize`（被动 HTTP/TCP 指纹、依赖状态、11 条能力逐条可执行性）。实现于 `backend/services/environment_recognition.py`、迁移 `0011_environment_recognition`。
- 实测：`ENV-D003D8BE` 识别 → `Server: SimpleHTTP/0.6 Python/3.12.10`、依赖 3/3 就绪、可执行能力 2 项（`web.http_baseline`、`identity.authz_matrix`），8 条 planned 明示「尚无执行器」；识别不改变 `status`/`isolation_verified`（激活仍只由 `/check` 决定）。
- 缺口：**只有被动识别**——无 SSH/Agent 主动连接器、无远程 Linux/Windows 主机纳管、无 Docker/VM 自动发现、无移动设备识别；结果展示在环境详情抽屉内，未做独立「连接中心」页。
- 判定：**部分**（由上一版「未达标」升级）。

### 2.5 攻方能力接入中心：上传脚本/程序、登记外部服务、适配器扩展；识别、依赖检查、IO 定义、健康检查、版本、隔离验证、审核；统一接口供调度

- 现状：`tool_imports`（导入 → 语言/入口/依赖/风险/哈希静态分析 → 落盘不执行 → 适配健康检查 → 管理员审批 → 写入 `test_tools` 注册）；开发者实测导入 91 B Python → `IMP-3E2B490D36` → `adapter_ok` → 注册 `TOOL-WEB-001`。
- 缺口：**无隔离试跑**（不执行上传脚本）；无"外部工具服务（API 地址 + 认证）"登记类型；无版本管理/回滚；导入详情无前端页面；`import_id` 与路由参数 `{import_ref}` 命名不一致。
- 证据：`tool_imports` 1 行、`test_tools` 3 行；21 条专项用例全绿。
- 判定：**部分**（第一层完成）。

### 2.6 实时监控：环境连接、节点、工具、队列、步骤、日志、错误、证据生成、API 调用、外部模块健康

- 现状：任务事件流（`/tasks/{ref}/events`、`/executions`、`/status`）、执行步骤表 `task_steps`、4 worker 线程池与 `reconcile_stale_executions`；独立监控子项目 `development-monitor`（只监听 127.0.0.1:8787，SSE/WS + 矩阵计分，48 项测试通过；矩阵更新后监控实测 `overall=42.5`、53 项、0 告警）。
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

- 现状（见第 4 节）：十步 **1–10 步全部真实跑通**（含任务审批、异步执行、4 步落库、证据归档与 SHA-256、报告生成与 Markdown/HTML 导出）；报告内 `integrity` 自检 6 项全通过，导出文件可由管理员下载。「管发现」（统一发现模型）与「关联防御事件」仍无模型。
- 判定：**未达标**（差发现模型与防御事件关联两块；报告已不再是缺口）。

**九条汇总：达标 3 条（2.1 范围、2.2 权限、2.7 独立性）、部分 4 条（2.3 控制台、2.4 环境识别、2.5 接入、2.6 监控）、未达标 2 条（2.8 运维、2.9 最终完成标准）。**

---

## 3. 攻方能力体系 A1–A11 对照

| 编号 | 能力 | 目录状态 | 真实可执行 | 已落地内容 | 缺口 |
|---|---|---|---|---|---|
| A1 | 攻方能力统一接口 | 完成 | 是 | `capability_catalog` 11 条、统一结果契约（`executed/blocked/not_implemented/error/dry_run`）、`/capabilities` 4 接口、前端页 | 结果字段外的产物（证据文件）落库链路未打通 |
| A2 | 环境连接与识别 | 完成（被动识别层） | 是 | `environment_recognition.py`：HTTP 响应头/标题 + TCP banner + 端口提示；依赖 5 类检查；11 条能力逐条判定 `executable` + 原因；`POST /environments/{id}/recognize` 落库 `recognition/recognized_at`（迁移 0011）；前端识别按钮 + 结果抽屉 | SSH/Agent 主动连接器、远程主机纳管、Docker/VM 自动发现、移动设备识别、独立连接中心页 |
| A3 | 工具接入中心 | 第一层完成 | 部分 | 导入/静态识别/健康检查/审批注册 + 前端页签 | 隔离试跑、外部服务登记、版本管理、导入详情页 |
| A4 | 网络与域名测试 | 未实现 | 否 | 目录占位：`network.port_surface`、`web.asset_enum` | 端口/服务识别、DNS/子域名/资产发现 runner |
| A5 | 数据采集中心 | 未实现 | 否 | 目录占位：`data.authorized_crawler` | 采集队列、解析、去重、脱敏、限速 |
| A6 | 恶意软件行为模拟 | 未实现 | 否 | 目录占位：`malware.behavior_sim` | 文件/进程/持久化/外传行为模拟与告警检测 |
| A7 | 移动设备测试 | 未实现 | 否 | 目录占位：`mobile.android_app_static`、`mobile.ios_device_check` | ADB/iOS 设备识别、APK 静态分析、权限与网络配置检查 |
| A8 | 公开威胁模拟库 | 未实现 | 否 | 目录占位：`vuln.public_threat_template` | 威胁条目字段、公开来源核实、模板化调度 |
| A9 | 攻击链编排 | 未实现 | 否 | 目录占位：`chain.orchestration`；任务已有 `task_steps` 骨架 | 多步骤 DAG、条件、单步重跑、多次结果对比 |
| A10 | 防御联动与证据 | 部分 | 部分 | `evidence_records` 表、`/tasks/{ref}/evidence`、任务事件流；`reports` 表 + 报告中心（生成/详情/历史/Markdown+HTML 导出，`integrity` 自检） | 告警/拦截关联（防御侧数据源未接入） |
| A11 | 全系统集成验收 | 部分 | 部分 | 十步 1–10 步全部真实跑通：`TASK-0D17D035` → `RPT-19FA11904A`（4 步 / 2 证据 / `integrity.passed=true`），报告页浏览器实测 | 统一发现模型、防御事件关联、2.8 运维能力 |

**可直接执行的能力（3 条，全部为隔离验证类）**：`web.http_baseline`（真实 HTTP 探测，最多 2 请求 / 5 s 超时）、`identity.authz_matrix`、`data.integrity_probe`（后两条经任务执行器调用）。

---

## 4. "管理员从控制台走完一遍"十步实测（2026-12-24）

### 4.1 首轮（P0 解锁前，被策略拒绝）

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

### 4.2 复测（P0 解锁 + A2 之后，2026-12-24 12:25–12:49，真实跑通到第 9 步）

| 步 | 动作 | 结果 | 证据 |
|---|---|---|---|
| 1 | 登录 | 通过 | `POST /auth/login` → 200，`role=admin` |
| 2 | 项目授权登记 | 通过 | `POST /projects/{id}/authorization` → 200（`authorized_by=dev-admin`、`AUTH-2026-1224-LOCAL-LOOPBACK`、至 `2027-06-30`） |
| 3 | 环境检查 / 激活 | 通过 | `POST /environments/ENV-D003D8BE/check` → 200，9/9 项通过，`isolation_verified=true`、`status=active`、`verified_ips` 固定 |
| 4 | 目标整理 | 通过 | 停用失效的 8010 `TGT-3F0A2E90`（`enabled=false` → 200），只保留 8020 `TGT-AF9BB41C` |
| 5 | 创建任务 | **通过（201）** | `TASK-0D17D035`，`status=PLANNED`；`target` 传**目标 ID** |
| 6 | 提交 / 审批 | 通过 | `/submit` 200、`/approve` 200 |
| 7 | 异步执行 | 通过 | `/execute-async` → **202**；状态 `ATTEMPTED → EXECUTED` |
| 8 | 步骤与日志 | 通过 | `/steps` 4 条（`STEP-7C21F43ECD54` 策略校验 53ms，`log_ref=policy_evaluation_id=POL-4BB9E323DA81`） |
| 9 | 执行与证据 | 通过 | `/executions` 1 条 `EXE-4D5A300E26CF`（`executed`，`output_summary="Web 基础安全配置检查完成：1 项通过，7 项未通过（共 8 项）"`，目标 `http://127.0.0.1:8020`）；`/evidence` 2 条：`EV-8A9DF6549077`（`raw_http_response`，`file_hash=856f5a4b…1860`）、`EV-EFFE4E8BB204`（`web_security_findings`），同属该执行；`/result` → `EXECUTED / executed=true` |
| 10 | 生成报告 | **通过（201）** | `POST /tasks/TASK-0D17D035/reports` → `RPT-19FA11904A`：4 步 / 2 证据 / `integrity.passed=true` / `content_hash=06d88005…`；`GET /reports/{ref}/download?format=markdown|html` → 200（3060 B / 5182 B） |

### 4.3 A2 环境识别实测（2026-12-24 12:49）

| 项 | 实测值 |
|---|---|
| 接口 | `POST /environments/ENV-D003D8BE/recognize` → 200（管理员；停用环境 409、观察者 403） |
| 指纹 | 目标 `TGT-AF9BB41C` 可达，`HTTP 200`、`Server: SimpleHTTP/0.6 Python/3.12.10`、标题 `Directory listing for /` |
| 依赖 | `target_reachability` 可达 1/1、`execution_node` local-restricted、`isolation_evidence` 已保存 —— 3/3 就绪 |
| 能力 | `web.http_baseline`、`identity.authz_matrix` 可执行；`data.integrity_probe` 因无 `receiver_endpoint/wallet_test_chain` 目标判否；8 条 planned 全部 `无法执行` |
| 副作用 | 只写 `recognition` / `recognized_at`；`status` 仍 `active`、`isolation_verified` 不变 |
| 界面 | 环境页「识别」按钮 → 抽屉展示依赖 / 目标 / 能力三张表（截图 `docs/acceptance/environment-recognition-20261224.png`） |

## 4.5 三级攻防模式控制器（本轮新增，状态 TESTED）

设计定稿与真机工具盘点见 `docs/planning/ATTACK_DEFENSE_MODES_AND_TOOLCHAIN.md`。

| 项 | 实测证据 |
|---|---|
| 模式差异 | `MODE_POLICIES` 三档：并发 1/2/4、步骤上限 12/40/80、证据 `summary`/`per_step`/`per_step_full`、防御关联 `optional`/`best_effort`/`required`；L2/L3 另需实验室 + 预算 + 理由，L3 还需可销毁后端 + 24h 内恢复验证 |
| 切换前置检查 | 11 项；真机 L3 被拒时逐项返回 `laboratory_max_mode`、`isolation_kind_allowed`、`snapshot_backend_present`、`restore_verified_recent`、`restore_evidence_present` 为 False |
| 策略版本冻结 | `L1→L2` 生成 `MPV-7782D8A8`（`policy_hash` 64 位），`L2→L1` 生成 `MPV-4522E97A`；历史 2 条含 actor/reason/checks |
| 任务冻结与闸门 | `TASK-EC61438D` 冻结 L2 + `MPV-7782D8A8` + 实验室；降级后提交 403，明细 `mode_policy_current=false`（任务 MPV-7782D8A8 / 当前 MPV-4522E97A）、`mode_config_matches=false` |
| 恢复验证不伪造 | `POST /laboratories/LAB-594B794B/restore-test` → 409「未登记可销毁后端（snapshot_backend=none），无法执行恢复验证；L3 不可用」 |
| 权限 | 切换与登记实验室仅超级管理员（`get_current_active_superuser`）；观察者 403 |
| 界面 | `/operation-modes`：实验室信息、三档卡片与 blockers、切换 Modal（理由 + 确认勾选）、切换历史逐条检查；截图 `docs/acceptance/operation-modes-20261224.png` |
| 未实现（明确） | 模式参数尚未驱动执行器并发/步骤/证据频率；L2/L3 无专用 Runner 与靶场场景；防御侧事件与关联未接入 |

## 4.6 攻方出口 / 图片匹配 / 自然语言解读（本轮新增，状态 TESTED）

| 项 | 实测证据 |
|---|---|
| 出口配置 | `egress_profiles` 四类（http proxy / socks / ip_lookup / client_cert）；真代理 `http://127.0.0.1:8899` 测试 `passed`（`EGR-D4DE3642BA`），`GET /egress/exit-ip` → `127.0.0.1`；`EGR-CCC9E4456A` 登记 IP 查询 API `http://127.0.0.1:8031/ip.json` |
| 校验豁免不伪装 | 代理类 profile 必须 `waiver_acknowledged=true`（否则 422）；经代理的每次结果写入 `pinning_waived=true` + `waiver_note`，说明「对端固定 IP 校验无法成立，已记录豁免」 |
| 密钥口径 | 库中只存 `auth_ref`（环境变量名）与证书文件路径；接口返回前 `sanitize_endpoint()` 剥除 userinfo；`auth_configured` 反映环境变量是否存在，不回传值 |
| 图片相似 | `CJ-93318F4CAB`（阈值 0.9）：抓 2 页、看到 3 图、比对 3 图、命中 2（`base.png` 100.00%、`near.png` 92.59%），`diff.png` 未过阈值；`results_hash=2773853bc80505f2…` |
| 名称匹配 | `CJ-7CE7F52CB4`、`CJ-1F4016518F`：2 页命中「ACME」4 处（含 2 处图片 alt 命中，附图片地址） |
| 地区维度 | 只填地区（无域名范围）→ `BLOCKED` + `region_provider_missing`；有范围时地区仅记录，文案明说"未参与检索" |
| 闸门 | 环境须 `authorized` + `isolated/strict` + `isolation_verified`；范围主机须已登记（未登记 422/`BLOCKED`）；观察者 POST 403；上限 3 页/24 图/单页 512 KiB/单图 2 MiB |
| 解读 | `GET /analysis/runs/{ref}/interpretation`、`GET /content/jobs/{ref}/interpretation` 输出四段话；图片任务解读含"最高相似度 100.00%，来源 …/img/base.png"；经代理时自动补"对端 IP 不可校验（已记录豁免）" |
| 界面 | `/egress`、`/content-match` 两页浏览器实测；截图 `egress-profiles-20261224.png`、`content-match-keyword-20261224.png`、`content-match-image-20261224.png` |
| 未实现（明确） | 地区级/全网检索需外部数据源（未接入，用谁的密钥需拍板）；代理池无自动轮换；证书只支持路径；内容任务同步执行（120s） |

## 4.7 爬虫采集（本批次新增，状态 TESTED）

| 项 | 实测证据 |
|---|---|
| 目录与分层 | `backend/services/crawler/`：`policy.py`（UA / 规范化入口 / 同源判定 / robots 判定 / 同主机限速）、`fetch.py`（走出口客户端，支持代理与证书，单页字节上限、不跟随重定向）、`extract.py`（标准库 `html.parser`，跳过 script/style，抽标题/描述/正文/链接/图片 alt）、`engine.py`（BFS、闸门、限额、落库、`results_hash`） |
| robots 不伪造 | 200 → 标准库 `urllib.robotparser` 真解析；403/429/5xx/**网络不可达（status 为空或 0）** → `disallow_all`；404 等 4xx → `allow_all`；真机 `CR-0901DE7221` 中 `/private/internal.html` 被 robots 拦下并写入 `skipped`（附原因） |
| 同源与上限 | 只爬入口主机；跨源链接只记 `skipped`；硬上限 10 页 / 深度 3 / 单页 512 KiB / 200 图 / 200 sitemap URL / 100 skipped，全部在 `CrawlLimits.normalized()` 里按服务端常量钳制，前端数字不可越过 |
| 真实执行 | `CR-0901DE7221` EXECUTED：3 页（`index/gallery/about` 全 200）、3 张图片（均带 alt）、4 条链接、「ACME」命中 7 处（正文片段 / 图片 alt / 链接文本）、sitemap 3 条 URL、`results_hash=ab57770a06d2dbdf…` |
| 失败不美化 | `CR-46C44CF38B` 在出口代理 8899 已停时全链路连接被拒 → `status=ERROR`、`summary` 写"抓取 0 个页面（失败 1）"、`pages[0].error` 保留真实 `ConnectError`；本轮据此把 robots 的 status=0 从 `allow_all` 改为 `disallow_all` 并补 1 条回归 |
| 闸门 | 环境须 `authorized` + `isolated/strict` + `isolation_verified`，主机须在该环境登记；真机先把 `ENV-D003D8BE` 重新 `/check` 到 `passed`（9 项全过）才放开；观察者 POST 403、可读列表 |
| 解读 | `interpret_crawl_run` 按真实计数生成四段话，并明确写"爬虫不执行 JS、不登录、不提交表单""地区不参与抓取" |
| 界面 | `/crawler`（导航「爬虫采集」）四步：入口与条件 → 方案清单 → 结果（页面 / 图片 / 命中 / 被跳过 / robots / 覆盖率）→ 解读；浏览器 dev-admin 实测截图 `docs/acceptance/crawler-run-20261224.png`（首版历史表列宽被挤压，修 `tableLayout="fixed"` + 显式列宽后重截） |
| 未实现（明确） | 地区维度无外部数据源、不参与抓取；同步执行无队列（大站需分批）；不支持登录态与 JS 渲染；不存正文与图片二进制 |

---

## 5. 功能完成度（唯一数据源）

`docs/status/FEATURE_ACCEPTANCE_MATRIX.md` → 59 项，加权 **47.6%**（31 达成 / 8 部分 / 20 未开始）。

| 子系统 | 项数 | 达成 | 部分 | 未开始 | 完成度 |
|---|---|---|---|---|---|
| Attack Simulation（攻方能力） | 21 | 20 | 1 | 0 | 79.0% |
| Tool Registry（工具注册/接入） | 7 | 6 | 0 | 1 | 68.6% |
| Evidence Center（证据） | 6 | 5 | 1 | 0 | 76.7% |
| Optimization Center | 3 | 0 | 1 | 2 | 11.7% |
| Link Simulation | 4 | 0 | 1 | 3 | 8.8% |
| Test Application Factory | 4 | 0 | 1 | 3 | 8.8% |
| Defense Intelligence | 4 | 0 | 1 | 3 | 8.8% |
| Vulnerability Analysis | 5 | 0 | 1 | 4 | 7.0% |
| Blockchain & Wallet | 5 | 0 | 1 | 4 | 7.0% |

说明：Wallet 子系统属早期遗留范围，在新定位（A1–A11）中不再扩展，等管理员决定是否移出矩阵。

---

### 4.8 多账号、展示名与开发者广告位（2026-12-24 真机）

| 项 | 现状 |
|---|---|
| 数据结构 | `0017_user_display_name` 给 `users` 加 `display_name`（可空，仅界面展示，登录仍用 `username`），表数仍 33 |
| 接口 | `GET /api/v1/admin/users`、`POST /api/v1/admin/users`、`PATCH /api/v1/admin/users/{username}`，仅超级管理员可用；`is_superuser=true` 但 `role≠admin` → 422，重名/重邮箱 → 400，改自己被降级或停用 → 409 |
| 真机账号 | `yeling`（展示名「夜灵」/ `admin` / `is_superuser=true`）、`yeling-view`（展示名「只读访客」/ `observer`），均为 `POST /admin/users` 真实创建 |
| 真机验证 | 夜灵：登录 200、`/auth/me` 回 `display_name=夜灵`、`/admin/users` 200；只读账号：`GET /projects` 200，`POST /projects`、`GET /admin/users`、`PATCH /admin/users/yeling-view` 均 403；错误密码 401 |
| 界面 | 登录页左侧底部与侧栏底部渲染「夜深孤人罪，灵归万重楼」+ 三类业务 + `t.me/lygg666`；顶栏与用户菜单显示展示名；侧栏菜单独立滚动、广告位固定底部（避免被菜单挤出可视区） |
| 边界 | 仍是单机本地账号体系（密码哈希存本机库）；账号管理只有接口，没有管理页面；只读账号可读全部业务数据（管理接口除外） |

---

### 4.9 设备测试中心、限制中心与普通用户（2026-12-24 真机）

| 项 | 现状 |
|---|---|
| 数据结构 | `0018_redteam_lab` 建 `lab_devices` / `lab_consents` / `lab_tasks` / `lab_events` / `platform_limits` 并给 `users` 加 `permissions`（38 张表）；`0019_recon_cookie_redirect` 只追加 2 条能力行 |
| 接口 | `/redteam` 15 条（guide、portal detect/download、devices 增查、heartbeat、consents 授予/全撤销、tasks 建查领完、events）；`/admin/limits` 3 条 + `/admin/permissions` 1 条，仅超级管理员 |
| 授权模型 | 范围 `photo/contact/file` 逐项授予、可单撤可全撤；任务四道闸门（类型 → 在线 → 已授权 → 排队上限）；完成前复查授权，被撤销即 `REJECTED` |
| 真机验证 | `LD-C0600CBA` 登记 → 授予 photo → Windows 代理真机 `--once` 心跳 ONLINE → `LT-EEB76811` DONE（`evidence.sha256` 前缀 `1aa7d08673457832`）；授予 contact → `LT-910CE133` DONE；离线下发 → `device_offline`；设备令牌调用户接口 → 403 |
| 角色对比 | `yeling-user`（operator，`permissions=["redteam"]`）可登记设备；`yeling-view`（observer）打开 `/access-control` 显示「当前账号没有权限」；限制接口对两者均 403 |
| 数据边界 | 只产出 `synthetic=true` 合成条目（水印 + 免责声明），完成接口强制校验否则 422；**无**远程命令执行、文件投递、屏幕采集、真实照片/联系人采集 |
| 未落地 | iOS / Android 客户端产物（下载中心如实显示未构建 + 构建命令）；「部署修正方案」（语义待用户确认）；设备令牌轮换/吊销接口 |

---

## 6. 可运行性与工程事实（本轮采集）

| 项 | 实测值 |
|---|---|
| API | `app.openapi()['paths']` **119** 条；`@router.*` 装饰器 **137** 个；`/api/v1/status` 服务分组 **20** 个（新增 `redteam`） |
| 数据 | 迁移 head `0019_recon_cookie_redirect`；**38 张表**（36 ORM + `alembic_version` + 无模型死表 `network_evidence`）；`attack_tools` 32 行、`capability_catalog` 17 行（10 available）、`analysis_runs` 13 行、`egress_profiles` 2 行、`content_jobs` 3 行、`content_matches` 10 行、`crawl_runs` 5 行、`reports` 1 行、`lab_devices` 1 行、`lab_tasks` 2 行、`lab_events` 13 行 |
| 数据量 | 项目 1、环境 1（active）、实验室 1、目标 3（1 启用）、任务 3（2 `EXECUTED` / 1 `PLANNED` 负向对照）、步骤 4、执行 1、证据 2、工具 3、能力 17（10 available）、攻击工具台账 32、分析运行 13、出口配置 2、内容任务 3（均 EXECUTED）、命中 10、场景 8、导入 1、用户 5（`yeling` 超级管理员 / `yeling-view` 只读观察者 / `yeling-user` 普通测试用户 / 两个开发验收账号） |
| 测试 | 后端 **274 passed / 0 failed / 258.29 s**；前端 **41 passed / 6 files**（`--pool=threads --maxWorkers=2`）；监控 48 passed；`npx tsc --noEmit` exit 0；`npm run build` 29.48 s |
| 前端 | 路由条目 28 条（`frontend/src/router/index.tsx` 实测 `path="` 计数）；新增 `/redteam`（设备中心）与 `/access-control`（限制中心 + 账号权限），浏览器 CDP 实测并截图 4 张 |
| 能力 | 17 条（10 `available` = 3 Runner + 7 只读探针，7 `planned`）；新增 `web.cookie_attributes`、`web.redirect_behavior` |
| 安全边界 | 能力调用要求 `authorization_status=authorized` + 隔离等级 `isolated/strict`；目标必须先在环境登记；凭据接口 `extra="forbid"` 拒收明文密码/私钥/Token；设备任务只接合成数据 |

---

## 7. 缺陷与风险（按严重度）

| 编号 | 级别 | 问题 | 影响 | 状态 |
|---|---|---|---|---|
| R-1 | P0 | ~~任务级端到端被策略门禁阻断~~ | 最终完成标准无法验收 | **已解除（2026-12-24 实测）**：授权登记 + 环境检查 + 目标固定后，`TASK-0D17D035` 跑到 `EXECUTED`、4 步、2 条证据 |
| R-2 | P0 | 仓库无 `.git/`、无 CI | 变更不可回溯，所有"CI 通过"类历史声明不可复现 | BLOCKED（等授权 `git init`） |
| R-3 | P0 | ~~项目授权信息无录入接口~~ | 任何项目都无法通过创建前策略 | **接口已可用**（`POST /projects/{id}/authorization`，实测 200）；**界面录入仍缺**，管理员只能用 API |
| R-4 | P1 | 场景类型声明不含 `local` | 本地环境走场景需靠 `_local_isolated_equivalent` 等同等效放行 | 已可放行（实测 `scenario_conditions` 通过）；界面尚未明确提示「local 属等同等效」，仍需产品决策 |
| R-5 | P1 | `authz_runner` 明文凭据写入 `task_executions.output` | 违反"不展示凭据"约束 | 待修 |
| R-6 | P2 | 13 个钱包裸 SQL 未纳管 | 钱包链上能力无实现（报告中心已解除本条） | 待办 |
| R-7 | P1 | 工具导入无隔离试跑、导入详情无页面 | A3 只到"适配关系注册" | 待办 |
| R-8 | P2 | 7 个占位页、任务页未接 steps/events、凭据中心无页面 | 控制台不完整 | 待办 |
| R-9 | P2 | `import_id` 与 `{import_ref}` 命名不一致；`GET /tools/imports/{ref}` 无前端 | 接口口径不统一 | 待办 |
| R-10 | P1 | 任务 `target` 必须传目标 ID（传 URL → `target_registered=False`） | 管理员按直觉填 URL 必被拒 | 后端已确定口径（本轮实测）；**任务页界面仍未限定只能选已登记目标**，待修 |
| R-11 | P1 | ~~`POST /analysis/runs` 遇畸形主机名（`http://.0.0.1:8020/`）抛 `UnicodeError` → ASGI 500~~ | 页面内执行直接失败，前端拿不到结构化错误 | **已修（2026-12-24）**：`resolve_host_ips` 捕获 `UnicodeError/OSError/ValueError`；`plan_analysis.normalize` 增加主机名与端口的合法性校验，非法输入改 **422**；补 2 条回归（`test_malformed_host_is_rejected_with_422`、`test_resolve_host_ips_never_raises_on_illegal_name`） |
| R-12 | P1 | 地区级检索无外部测绘数据源 | 「地区」输入只能给方案与合规提示 | 待决策（接 FOFA/Shodan/ZoomEye 涉及密钥与配额） |

---

## 8. 到"最终完成标准"还差什么（按依赖顺序）

**已完成（2026-12-24 实测）**

1. ~~R-3 项目授权录入接口~~ → `POST /projects/{id}/authorization` 实测 200，`project_authorization` 通过。
2. ~~A2 环境识别与激活~~ → 被动识别接口 + 环境页抽屉已落地；`/check` 通过后 `environment_active` 通过（`ENV-D003D8BE`）。
3. ~~目标 DNS 固定~~ → 环境检查写入 `verified_ips`，`target_dns_pinned` 通过。

**仍缺（按依赖顺序）**

4. **R-10 任务页目标选择**：界面只允许选已登记目标，禁止手填 URL；顺带把 `/steps`、`/execute-async`、`/result` 接到任务详情页（现在只有 API）。
5. **R-3 界面**：项目授权录入表单（现在只能用 API），并在环境页明确提示 `local` 走的是 `_local_isolated_equivalent` 等同等效。
6. **A4 网络与域名测试**：第一条真实 runner（端口与服务识别，限定授权 CIDR、限速、留证据），走 A1 统一契约。
7. **A2 主动连接器**：SSH/Agent 远程主机纳管、Docker/VM 自动发现、移动设备识别，与现有被动识别合并成独立「连接中心」页。
8. **A9 编排**：在 `task_steps` 基础上做多能力 DAG、单步重跑、结果对比。
9. **A10 发现与防御关联**：发现（finding）统一模型与页面；防御事件关联（告警/拦截）。报告中心已落地，不再是缺口。
10. **2.8 运行维护**：Windows 服务托管、SQLite 定时备份与恢复演练、升级回滚流程。
11. **R-2 Git 基线**：`git init -b main` + 首次基线提交（需管理员授权）。

---

## 9. 可复现命令

```powershell
# 后端测试（243 项）
cd D:\D\MyRemote-Admin-1.0-main
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q

# 迁移与表结构
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify

# 前端
cd frontend; npm run test:ci; npm run build

# 监控（矩阵解析，应为 58 项 / 47.1%）
cd ..\development-monitor; .\.venv\Scripts\python.exe -m pytest -q

# 路由与能力事实
$env:PYTHONPATH="D:\D\MyRemote-Admin-1.0-main"
.\backend\venv\Scripts\python.exe -c "from backend.main import app; print(len(app.openapi()['paths']))"
```

---

## 10. 附：本报告的自我限制

- 第 4 节 4.1 是 P0 解锁前的首轮（第 5 步被拒），4.2 是解锁后的复测（1–9 步真实跑通）。两轮都保留原始结论，未改写历史。
- 4.2 的第 10 步「生成报告」已于同批次补齐并实测（`RPT-19FA11904A`）：报告内容全部来自真实执行记录与证据哈希，`integrity` 6 项自检通过，未写入任何手填结论；证据 2 条同属 `EXE-4D5A300E26CF`（原始 HTTP 响应 + 发现集），不是两次执行。
- A2 的「识别」与「激活」是两件事：识别只写 `recognition`，激活只由 `/check` 决定。界面文案与测试都按这个口径断言。
- 能力层"可执行"的证据来自真实 HTTP 调用（`web.http_baseline` 对 8020 返回 `executed`、HTTP 200、1 次请求），不等于任务层可执行。
- 58 项矩阵与 47.1% 来自矩阵结构化状态（`development-monitor` 解析实测），未按页面数或文件数估算。
- 观察者只读的"人工验收签字"未做，只能给自动化与实测证据。
