# 当前项目状态（CURRENT_PROJECT_STATE）

> 快照时间：2026-12-24（UTC+8） · 仓库：`D:\D\MyRemote-Admin-1.0-main`
> 本文件只记录**实测可复核**的事实；所有数字都给出取证方式。历史阶段报告不得作为事实来源。

---

> **对最终落地声明的判定（2026-12-24）**：见 `FINAL_DECLARATION_COMPLIANCE.md` —— 九条定位按最新实测重判；任务级端到端流程已在真实任务上走通 10 步（见 §6），剩余缺口是统一发现模型与防御事件关联。

**文档位置（2026-12-24 起）**：全部项目文档已从仓库根目录迁入 `docs/`：状态与验收在 `docs/status/`、路线与计划在 `docs/planning/`、架构与数据在 `docs/architecture/`、阶段报告在 `docs/reports/phases/`、截图在 `docs/acceptance/`；索引见 `docs/README.md`。根目录只保留 `README.md`。迁移前备份：`D:\D\docs-root-backup-20261224.zip`。

## 1. 一句话结论

MyRemote-Admin-1.0 目前是一个**能跑起来、能登录、能管项目/环境/场景/工具/任务/证据/策略的后端 + 前端骨架**，执行侧只有 3 个受限 Runner；九大业务子系统里有 **1 个（Attack Simulation）具备可用闭环**，其余 8 个处于占位或未开始。功能验收矩阵实时完成度 **43.1%（54 项 / 0 告警）**。对照《攻方最终落地能力说明》22 章，**1 章基本达标、11 章部分、1 章占位、9 章未开始**，不具备"完成认定"条件。

---

## 2. 可运行性（本机实测）

| 能力 | 状态 | 证据 |
|---|---|---|
| 后端启动 | 可启动 | `uvicorn backend.main:app`，`GET /api/v1/status` 返回 `{"database":"ok","services":[...,"capabilities","tool_intake"]}` |
| 数据库迁移 | **可用** | `python -m backend.db.migrate upgrade` → `0013_operation_modes`；`verify` → at head，exit 0；库中 **27 张表**（新增 `laboratories` / `mode_policy_versions` / `operation_mode_configs` / `operation_mode_history`）；`reports` 1 行、`laboratories` 1 行、`mode_policy_versions` 2 行、`operation_mode_history` 2 行 |
| 后端测试 | **可运行** | `pytest backend\tests -q` → **206 passed, 0 failed**（2026-12-24 三级模式批次实测 178.64s；在 199 条上新增模式控制器 7 条） |
| 前端测试 | 通过 | `npm run test:ci` → **22 passed / 4 files**（65.49s；新增攻防模式页 2 条：三档差异+L3 阻断+真实切换请求、观察者只读） |
| 前端构建 | 通过 | `npm run build`（`tsc --noEmit && vite build`）生成 dist（25.18s）；`npx tsc --noEmit` 无输出；环境页新增识别抽屉（依赖/目标/能力三张表） |
| 任务执行 | 同步 + 异步两条路径 | `POST /tasks/{ref}/execute` 走线程池（不阻塞事件循环）；`POST /tasks/{ref}/execute-async` → 202，后台执行，`GET /tasks/{ref}/steps` 查步骤 |
| 监控服务 | 运行中 | 仅监听 `127.0.0.1:8787`，19 个接口（含 `/ws`） |
| 监控测试 | 通过 | `development-monitor` 内 `pytest` → **48 passed**；`/api/tests` 实测已记录 backend 157 / frontend 15 / monitor 48 三条 |
| 凭据引用中心 | 后端可用，前端未接入 | 只存引用不存秘密；明文秘密字段 422；全局校验错误脱敏；轮换/停用/可用性接口齐全 |
| 环境连接测试 | 后端可用（TCP） | `connect-test` 真实 socket，开放/关闭端口结果可区分；只允许环境内登记主机 |
| 角色权限 | 前后端均已落地 | `users.role`（admin/observer）；观察用户所有写方法 403；顶栏与首页按角色显示"管理员/观察者只读"，观察者无新建入口 |
| 管理员控制台聚合 | 前后端已连通 | `GET /admin/dashboard`、`/admin/system` 真实表计数；首页"管理员控制台 · 真实聚合"面板已消费该接口，浏览器实测项目 1 / 环境 1 / 工具 3；截图 `docs/acceptance/` |
| 环境识别（A2） | 前后端已连通 | `POST /environments/{id}/recognize` + `0007`/`0011` 迁移；真实识别 `ENV-D003D8BE`：`Server: SimpleHTTP/0.6 Python/3.12.10`、依赖 3/3、可执行能力 2 项、8 条 planned 明示不可执行；识别不改 `status`/`isolation_verified`；环境页「识别」按钮 + 结果抽屉，截图 `docs/acceptance/environment-recognition-20261224.png` |
| 测试报告中心（第 10 步） | 前后端已连通 | `reports` 表 + `POST /tasks/{task_ref}/reports`（仅管理员、非 EXECUTED→409）+ `GET /reports` + `GET /reports/{ref}` + `GET /reports/{ref}/download?format=markdown|html`；实测 `TASK-0D17D035` → `RPT-19FA11904A`（4 步 / 2 证据 / `integrity` 6 项全通过 / md 3060 B、html 5182 B）；`/reports` 页浏览器实测列表与详情，截图 `docs/acceptance/reports-center-20261224.png` |
| 三级攻防模式控制器 | 前后端已连通（超级管理员独占） | `0013_operation_modes` 迁移；`GET /operation-modes`（三档可切换性+blockers）、`POST /operation-modes/switch`、`GET /operation-modes/history`、`POST /laboratories`、`POST /laboratories/{ref}/restore-test`；真机 `LAB-594B794B`：`L1→L2` 200 冻结 `MPV-7782D8A8`、`L3` 409（5 项检查失败）、`restore-test` 409（无 Docker）；任务冻结 L2 后降级 → 提交 403；`/operation-modes` 页浏览器实测，截图 `docs/acceptance/operation-modes-20261224.png`。**未实现**：模式参数尚未驱动执行器并发/证据频率、L3 无靶场、无防御关联 |
| 攻方能力统一接口 | 后端可用，前端已接入（A1） | `capability_catalog` 11 条（3 条真实可执行）；`/capabilities`、`/capabilities/inventory`、`/capabilities/{key}`、`POST /capabilities/{key}/invoke`；真实调用本机 8020 → `executed`（HTTP 200，1 次请求，422ms）；`planned` 能力返回 `not_implemented`；网络故障返回 `error` |
| 工具接入中心 | 后端第一层，前端未接入 | `POST /tools/imports`（JSON/base64/本地路径，256 KiB 上限、sha256 幂等、只存不执行）+ 语言/依赖/风险识别 + `adapter_ok` 健康检查 + 管理员审批注册进 `test_tools` |
| Git 版本管理 | **不可用（BLOCKED）** | 仓库无 `.git/`，`git status` 报 not a repository |
| CI | **不可用（BLOCKED）** | 无 `.github/workflows`，无远程仓库 |

---

## 3. 已实现的能力（按层）

### 3.1 后端（86 个路由装饰器 / 运行态 77 条 path）

- 身份与权限：JWT 登录、`/auth/me`（含 `role`）、`role=admin/observer`；观察者写操作由中间件统一 403。
- 项目管理：`/projects` 全 CRUD。
- 环境与目标：`/environments`（13 个端点，覆盖隔离等级、授权状态、目标、启停、检查、凭据绑定、TCP 连接测试）。
- 场景：`/scenarios`（含分类与只读查询，8 条种子场景）。
- 工具注册：`/tools`（含 `/tools/runners` 与超管启停；**不提供任意脚本上传**）。
- 凭据引用：`/credentials`（7 个端点，只存引用不存秘密）。
- 管理员：`/admin/dashboard`、`/admin/system`（真实聚合，未实现模块显式标注）。
- 攻方能力：`/capabilities`（4 个端点：目录、盘点、单条、调用）。统一结果 `status∈executed/blocked/not_implemented/error/dry_run`。
- 工具接入：`/tools/imports`（5 个端点：导入、列表、详情、健康检查、审批）。导入只存不执行；`/tools` 列表新增 `runnable` 判定。
- 任务：`/tasks`（18 个端点，提交/审批/执行/暂停/恢复/取消/事件/执行记录/步骤/证据/策略评估）。
- 证据：`/evidence`（校验、下载、只读）。
- 事件：`/events`。
- 策略：16 项检查的 Policy Engine，产出 `policy_evaluations` 并在前端 Policy Center 展示审批。

### 3.2 执行侧

- 真实 Runner **3 个**：`web_security`（HTTP 探测，受超时/字节上限/目标白名单约束）、`authz`（越权检查）、`data_integrity`（数据一致性）。
- 8 条种子场景中，NET/APP/DEF 类**复用 `web_security_runner`**，属于能力名覆盖不足。
- **已有** `task_steps` 步骤模型（`0007_task_steps`）：执行器按"策略校验 / 执行前纵深校验 / Runner 执行 / 证据归档"逐步落库，`step_started/step_finished` 写入事件流，`GET /tasks/{ref}/steps` 可查。
- 能力层只放行 `isolated` / `strict` 隔离等级 + `authorized` 授权的环境；目标必须已在 `environment_targets` 登记。

### 3.3 前端（19 个页面路由 + 根/兜底重定向；其中 6 个仍为占位页）

- 已接真实 API 的 13 个页面：登录、Dashboard、项目、环境、攻击模拟、任务、工具、证据、策略、设置、攻方能力中心（`/capabilities`）、报告中心（`/reports`）、攻防模式（`/operation-modes`）。
- **占位页 6 个**（`ModuleStatusPage`）：区块链钱包、防御情报、链接模拟、优化中心、测试应用工厂、漏洞分析（`/reports` 已替换为真实报告中心）。
- 无 mock 业务数据、无假写入入口；后端缺口在页面上如实标注。

### 3.4 数据层

- 25 张 ORM 表 + 2 张附加表（`alembic_version`、`network_evidence`）= **库中 27 张**（head `0013_operation_modes`）。
- 本轮新增 4 张模式相关表：`laboratories`、`mode_policy_versions`、`operation_mode_configs`、`operation_mode_history`；`test_tasks` 加 `laboratory_id`/`operation_mode`/`mode_policy_version` 三列。
- 本轮新增 `capability_catalog`（11 行种子）、`tool_imports`（导入登记，只存元信息与静态分析结论）。
- 13 个钱包相关裸 SQL **未纳管**，钱包子系统无库表。
- 详见 `DATABASE_SCHEMA.md`。

### 3.5 开发基础设施（非产品）

- `development-monitor/`：独立监控服务（FastAPI + SQLite + WebSocket）+ 采集 Agent（watchdog / Git 只读 / 测试解析 / AI 任务事件）+ React 看板，八区域 + 时间线 + 差距分析。
- 能力覆盖 15 项中的 5 项完成 / 6 项部分 / 3 项缺失 / 1 项阻塞，详见 `DEV_INFRA_AUDIT.md`。

---

## 4. 九大子系统进度（来自 `FEATURE_ACCEPTANCE_MATRIX.md`，监控 `/api/progress` 实时解析）

| 子系统 | 完成度 | 判定 |
|---|---|---|
| Attack Simulation | 78.7% | 具备"场景→任务→策略→执行→证据→报告"闭环；新增三级模式控制器（AS-15） |
| Defense Intelligence | 7.0% | 占位页，仅 UDA 目录存在，无接口无表 |
| Link Simulation | 8.8% | 占位页，无 Runner、无表 |
| Test Application Factory | 8.8% | 占位页，无构建/产物能力 |
| Vulnerability Analysis | 7.0% | 占位页，无漏洞模型 |
| Tool Registry | 68.6% | 注册/查询/启停可用，缺统一执行引擎抽象与隔离试跑 |
| Evidence Center | 76.7% | 哈希校验 + 下载 + 报告可用；网络证据表未接 |
| Optimization Center | 11.7% | 占位页，无覆盖率/回归对比 |
| Blockchain & Wallet Security | 7.0% | 占位页，13 个裸 SQL 未纳管 |

**总体 43.1%**（54 项功能，0 告警）。该数字只由矩阵计算（`development-monitor` 的 `parse_matrix` 实测），**不来自文件数或页面数**。

---|---|---|
| Attack Simulation | 63.6% | 唯一具备"场景→任务→策略→执行→证据"闭环 |
| Defense Intelligence | 5.8% | 占位页，仅 UDA 目录存在，无接口无表 |
| Link Simulation | 8.8% | 占位页，无 Runner、无表 |
| Test Application Factory | 8.8% | 占位页，无构建/产物能力 |
| Vulnerability Analysis | 7.0% | 占位页，无漏洞模型 |
| Tool Registry | 64.0% | 注册/查询/启停可用，缺统一执行引擎抽象 |
| Evidence Center | 67.0% | 哈希校验 + 下载可用；网络证据表未接 |
| Optimization Center | 11.7% | 占位页，无覆盖率/回归对比 |
| Blockchain & Wallet Security | 7.0% | 占位页，13 个裸 SQL 未纳管 |

**总体 32.6%**（48 项功能，0 告警）。该数字只由矩阵计算，**不来自文件数或页面数**。

---

## 5. 阻塞项与风险（P0/P1）

| 级别 | 问题 | 影响 | 状态 |
|---|---|---|---|
| P0 | ~~`POST /tasks/{ref}/execute` 在 `async def` 中同步执行任务，阻塞事件循环~~ | — | **已修（Phase 1.4）**：改走线程池，并新增 `/execute-async`（202 + 后台线程 + 步骤轮询） |
| P0 | 仓库无 Git | 版本回溯、代码审计、监控 Git 区块、"提交后显示 Commit"验收项全部阻塞 | 未修（`git init` 需批准） |
| P1 | `authz_runner` 明文凭据写入执行输出与事件 | 违反"不采集/展示凭据"底线 | 未修（P14-1） |
| P1 | ~~无 `task_steps`、状态机缺状态~~ | — | **已修（Phase 1.4）**：`0007_task_steps` + `QUEUED/RUNNING/PARTIAL` + 启动收敛 UNKNOWN |
| P1 | 13 个裸 SQL 未纳管 | 钱包子系统不可运行 | 未修（Phase 2.0） |
| P1 | 根 `pytest.ini` 未限定 testpaths | 根级 `pytest` 跨项目误收集 | 未修（Phase 0 工具用显式路径规避） |
| P1 | ~~`test_phase_1_2_3_budget.py` 用墙钟阈值断言~~ | — | **已修**：改为行为断言（异常类型 + 连接关闭 + 文案），不再按秒判超时；复跑 `--suite all` 157/15/48 全绿 |
| P1 | `windows_credential_manager` 类型的凭据只做登记校验，未真实读取 | 连接器尚不能真正取用凭据完成认证 | 未实现（S10 连接器） |
| P1 | ~~观察者（非管理员）权限仍只有 `is_superuser` 二分~~ | — | **已修（第三批次，后端强制）**：`0009_user_role` + 中间件；前端按角色隐藏入口仍未做 |
| P1 | 前端页面测试用 5s 默认超时，高负载下误判失败 | 曾出现 1 failed/14 passed 的假失败（单跑 2.1s 通过） | **已修**：`vitest.config.ts` 放宽到 20s，断言强度不变；复跑 15 passed |
| P2 | 13 处文档与代码不一致、`test.txt` 遗留 | 误导后续开发 | 部分修复（README 目录与启动命令已校正） |
| P1 | ~~能力调用遇网络超时直接抛 500~~ | 真实冒烟实测（自探测导致 `httpx.ReadTimeout`）暴露；前端会拿到 HTML 错误页而非统一结构 | **已修**：`probe_http_baseline` 捕获 `RunnerBlocked` 之外的异常，收敛为 `status=error`；新增回归用例 |
| P2 | 工具导入不执行脚本，仅注册适配关系 | 管理员可能误读为"脚本已试跑" | 审批文案与文档已写明；隔离试跑列入路线 §5.4 |
| P2 | `/tools/imports/{import_ref}` 路由参数名与响应字段 `import_id` 不一致 | 前端易取错键 | 待统一命名（当前按 `import_id` 取值） |

> 本轮新增的安全修复：FastAPI 校验错误默认会把请求体内容回显在 422 的 `input` 字段里；已加全局处理器丢弃 `input`/`ctx`，避免误传的密钥随错误响应与日志外泄。

---

## 6. 与"最终落地声明"的差距（摘要，详见 `DEVELOPMENT_GAP_ANALYSIS.md`）

- 阶段定位：声明书要求 A→F 六阶段，当前处于 **阶段 B 中段**（执行骨架刚成形，远未到多 Runner、多平台、报告与优化）。
- 端到端十步流程（§26.6）：**已在真实任务上走通 10 步**（授权登记→环境检查/激活→目标固定→建任务→审批→异步执行→4 步落库→证据哈希→报告生成/导出）；缺的是统一发现模型与防御事件关联。
- 缺失的整块能力：链接模拟、测试应用工厂、漏洞分析、防御情报集成、优化中心、钱包安全、统一发现模型、防御事件关联、AI 辅助（按新原则**后置**）；报告导出已完成。

---

## 7. 下一步（不在本文件展开，见路线）

1. 按 `NEXT_DEVELOPMENT_ROADMAP.md` v4.0（S1–S20 + 攻方能力 A1–A11）：~~A2 环境连接与识别~~ **已完成被动识别层**（HTTP/TCP 指纹 + 依赖 + 能力可执行性；SSH/Agent 主动连接器仍待做）→ **A4 第一批真实扫描能力**（`network.port_surface`、`web.asset_enum`、`web.tech_fingerprint`，三条都走 A1 统一契约，齐备 runner+单测+真实调用证据后才由 `planned` 转 `available`）→ **A9 攻击链编排**。
2. 与 A2/A9 可并行：**S5 执行节点与调度**；**S9 剩余**（全局控制栏组件、其余 16 页写入口按角色收敛、`/admin/system` 顶部条）。
3. 用户批准后 `git init` + 首次基线提交，解除 Git 阻塞。
4. 收尾项：`authz_runner` 输出脱敏、前端接入 `/steps` 与 `/execute-async`、工具导入的隔离试跑、能力中心/工具导入两个前端页面。
5. **产品内部 AI 属 S20 之后的可选扩展**，不得成为平台运行的必要条件；开发期本地 AI 只是外部工具。
