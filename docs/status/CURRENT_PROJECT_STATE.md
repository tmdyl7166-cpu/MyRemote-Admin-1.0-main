# 当前项目状态（CURRENT_PROJECT_STATE）

> 快照时间：2026-12-26（UTC+8） · 仓库：`D:\D\MyRemote-Admin-1.0-main`
> 本文件只记录**实测可复核**的事实；所有数字都给出取证方式。历史阶段报告不得作为事实来源。

---

> **对最终落地声明的判定（2026-12-24）**：见 `FINAL_DECLARATION_COMPLIANCE.md` —— 九条定位按最新实测重判；任务级端到端流程已在真实任务上走通 10 步（见 §6），剩余缺口是统一发现模型与防御事件关联。

**文档位置（2026-12-24 起）**：全部项目文档已从仓库根目录迁入 `docs/`：状态与验收在 `docs/status/`、路线与计划在 `docs/planning/`、架构与数据在 `docs/architecture/`、阶段报告在 `docs/reports/phases/`、截图在 `docs/acceptance/`；索引见 `docs/README.md`。根目录只保留 `README.md`。迁移前备份：`D:\D\docs-root-backup-20261224.zip`。

## 0-J. TASK-WORKFLOW-001 快照（2026-12-26，工作流引擎结论以本小节为准）

> 本轮在既有执行底座上**只加表、不改执行器**（迁移 0034：6 张 `workflow_*` 表 + 26 索引）：把「任务/工具」之上
> 的一层编排做成可发布、可审计、可审批的真实引擎；`tool` 节点直接复用 `tool_run`（同一套状态机、同一份证据写盘），
> 不新建第二条执行通道。架构与边界见 `docs/architecture/WORKFLOW_ENGINE_ARCHITECTURE.md`，完整报告见
> `TASK-WORKFLOW-001_0034_IMPLEMENTATION_REPORT.md`。
>
> 下方 §0-I（TOOL-001）的「0033 / 223 操作 / 188 paths / 524 后端 / 19 files 117 tests / 58 表」**已被本节取代**；
> TOOL-001 的 15 态状态机、统一执行引擎、4 个内置适配器、真实探测驱动状态等结论仍然成立。

| 项 | 当前实测值 | 取证方式 |
|---|---|---|
| HEAD / 分支 | `3ab023be`（"TASK-TOOL-001"，含 QUEUE-001 全部 80 文件）/ `main`；**本批改动全部未提交** | `git log -1`、`git status --short` |
| 迁移 head | **`0034_workflow_engine`**（6 表 + 26 索引；**不新增权限码**） | `python -m backend.db.migrate verify` / 启动日志 `database schema revision verified: 0034_workflow_engine` |
| 真实库 | 已升级 0033 → 0034（自动备份 `test_database.db.bak-20261226113157`）；**64 表**；`attack_tools` 仍 38 行、`task_queue` / `tool_execution_runs` 仍 0 行（不预置假数据） | 迁移日志 + `var/tmp/verify_0034_real_db.py` 只读核验 PASS（6 表列数 11/11/23/21/14/11、26 个 `ix_workflow_*` 索引） |
| 权限码 / 授权行 | **51 / 105**（不变：读 `task.read`；建/改/冻结/发布 `task.create`+`task.update`；发起运行 `task.update` + 环境写；审批 `task.approve`） | 真实库只读查询；探针权限项 |
| OpenAPI | **236 operations / 199 paths / 31 modules**（+13 条 workflow 端点） | `gen_api_inventory.py` → `routes=236 openapi_paths=199 operations=236 tables=64 pages=50`；启动日志 `discovered=236 identities=236 paths=199` |
| 前端页面 | **50**（新增 `/range/workflows`：定义表 / 运行表 / 新建（JSON 图）/ 详情抽屉（版本冻结·发布）/ 运行抽屉（节点明细 + `tool_run_ref` + 审批决策 + 事件时间线）） | `gen_api_docs.py` → `50 pages, missing 0, uncalled 42, no-service 11`；`03_PAGE_API_MAPPING.md` 有 `RangeWorkflowsPage` 段 |
| 图校验 | 节点 key 唯一、类型仅 `start/tool/approval/end`、边两端必须存在、Kahn 拓扑查环、必须各一个 start 与 end、`tool` 节点必须引用已登记 `tool_key`；同图 `graph_hash` 稳定 | 探针 5 类非法图全 422 + 中文原因；`test_workflow_engine.py` 校验用例 |
| 版本生命周期 | `DRAFT → FROZEN`（`content_hash` 固定，重复冻结 409）→ `publish`（`current_version` 指向冻结版）；草案/未发布发起运行 409；`PATCH` 只改元数据 | 探针「冻结 200 / 重复冻结 409 / 发布 current_version=1 / 草案运行 409」；专项测试 |
| 运行推进 | 拓扑序逐节点推进；上游非 SUCCEEDED → SKIPPED 并写 `blocked_by`；策略 `block` / `skip_downstream` / `continue`；终态 SUCCEEDED / PARTIAL / FAILED（**部分失败不算成功**） | 探针真实运行 3/3 SUCCEEDED；block 策略下 run FAILED 且 end SKIPPED |
| 工具节点 | 复用 `tool_run.enqueue_run` + `wait_for_run`，节点行回写 `tool_run_ref`；预检失败原因原样透传 | 探针 `tool_run_ref=TRUN-07277022` 且该记录 `platform=windows`；nmap 节点失败原因=「工具当前状态为 REGISTERED…只有 READY 可以调用」 |
| 审批 | `approval` 节点落 `workflow_approvals` 并挂起（run `WAITING_APPROVAL`）；通过则恢复执行，驳回则下游 SKIPPED + run FAILED；重复决定 409 | 探针「挂起 → 驳回 → FAILED + gate FAILED + end SKIPPED + 重复 409」；`test_workflow_engine.py` 通过/驳回两条 |
| 幂等 | `(definition_id, idempotency_key)` 唯一约束；命中返回同一 run + `idempotent_replay=true` 并写 `idempotent_hit` 账本 | 探针「同 key 两次 → 同 run_ref / 库里 1 行 / 账本 1 条」 |
| 审计 | `workflow.create` / `workflow.publish` / `workflow.run.start` / `workflow.version.freeze` / `workflow.approval.reject` | 探针 `audit_log` 计数（3 / 3 / 3 / 3 / 1） |
| 后端全量测试 | **536 passed / 0 failed / 619.96s**（0033 基线 524 + 12 专项；两处基线同步：端点 223→236、0033 往返不再写死 head） | `pytest backend\tests -q -p no:cacheprovider`；`var/tmp/pytest_full_workflow001_b.log` |
| 前端 | `tsc --noEmit` exit 0；`workflowEngine.test.tsx` **7 passed**；全量 vitest **20 files / 124 tests passed / 0 failed / 935.08s**；`npm run build` **通过 24.77s** | `var/tmp/vitest_full_workflow001_b.log`、`var/tmp/build_workflow001.log`、`var/tmp/regression_workflow001.log`（四项 EXIT 全 0） |
| 真实 HTTP 探针 | **RESULT PASS 34/34**（副本库迁移 0034 + uvicorn 8020，真实工具节点实跑） | `scripts/audit/probe_workflow001_api.py` |
| 本轮明确不做 | 运行级硬取消/超时强杀与三级预算（EXECUTION-004）、条件分支/并行扇出、跨运行结果对比、真实账号页面走查、PostgreSQL 实测 | `NOT_IMPLEMENTED`，见报告 §12 |

> 纪律复核：迁移 / 引擎 / 11 条端点 / 前端页面 = **TESTED**（后端 536、前端 20 files、真实 HTTP 34/34 全绿）；
> "真实账号走查 + PostgreSQL 实测 + 硬取消/超时"仍缺，故本批**不标** `PRODUCTION_ACCEPTED`。

## 0-I. TASK-TOOL-001（第二批）快照（2026-12-26 凌晨，工具状态机与统一执行结论以本小节为准）

> 本轮在 0027 的工具台账上**只加列 + 加表**（迁移 0033：`attack_tools` 16 列 + `tool_state_events` + `tool_execution_runs`）：
> 工具从"六阶段视图"升级为"15 态状态机 + 单一可执行态 READY"；新增统一执行引擎，用 4 个内置 Python 适配器
> （http/dns/tls/host_audit）做**真实网络与本机调用**，证据写盘并双记 SHA-256；外部二进制（nmap/zap/syft/grype）
> 本机全部 `NOT_FOUND`，只能如实 `CONFIG_REQUIRED`，"未安装"绝不伪造成功。完整报告见
> `TASK-TOOL-001_0033_IMPLEMENTATION_REPORT.md`，适配器与执行链细节见 `docs/architecture/TOOL_ADAPTER_ARCHITECTURE.md`。
>
> 下方 §0-H（QUEUE-002）的「0032 / 217 操作 / 183 paths / 507 后端 / 110 前端 / 56 表」**已被本节取代**；
> QUEUE-002 的能力派发、代次栅栏、控制面巡检、外部 worker-agent 结论仍然成立。

| 项 | 当前实测值 | 取证方式 |
|---|---|---|
| HEAD / 分支 | `3ab023be`（"TASK-TOOL-001"，含 QUEUE-001 全部 80 文件）/ `main`；**本批改动全部未提交** | `git log -1`、`git status --short` |
| 迁移 head | **`0033_tool_state_machine_runs`**（16 列 + 2 表 + 4 内置工具种子；**不新增权限码**） | `python -m backend.db.migrate verify` / `head_revision()` |
| 真实库 | 已升级 0032 → 0033（自动备份 `test_database.db.bak-20261226015058`）；**58 表**；业务行数不变（`test_campaigns 1 / test_environments 1 / environment_targets 4 / test_tasks 3 / task_executions 2 / task_events 29 / evidence_records 4 / reports 1 / analysis_runs 15 / users 5`）；`tool_state_events` / `tool_execution_runs` 仍 0 行；`attack_tools` 38 行（4 内置 `INSTALLED`，其余 `REGISTERED`） | 迁移日志 + `var/tmp/verify_0033_real_db.py` 只读核验 PASS |
| 权限码 / 授权行 | **51 / 105**（不变：`tool.read` 已属 redteam 等全局角色，观察员 403；`tool.manage` 仅全局/超管） | 真实库只读查询；探针第 5 项 |
| OpenAPI | **223 operations / 188 paths / 30 modules**（+6 条：`state-machine`、`runs`、`runs/{run_ref}`、`{tool_key}/state` GET/POST、`{tool_key}/runs`） | `gen_api_inventory.py` → `routes=223 openapi_paths=188 operations=223 tables=58 pages=49` |
| 前端页面 | **49**（沿用 `/tools/lifecycle`：新增「15 态状态机」区、「发起真实执行」面板、「工具真实执行记录」面板） | `gen_api_docs.py` → `49 pages, missing 0, uncalled 41, no-service 11` |
| 状态机 | 15 态；**只有 `READY` 可执行**；非法迁移写 `rejected` 账本再 409；系统动作人工提交 409；`enable` 回 `REGISTERED` 需再经健康检查 | `test_tool_state_and_runs.py` 17 passed；探针「15 态且仅 READY 可执行」「非法动作 409」「系统动作 409」「禁用→恢复→健康检查回 READY」 |
| 真实执行 | 统一引擎：前置校验（状态/环境隔离/双授权/目标在范围与 pinning）→ `QUEUED` + 2 线程池 → 证据写盘双 SHA-256 → 契约校验 → 终态；`BLOCKED` 且未装/未配置时**先降级台账再写终态** | 探针：http_probe `SUCCEEDED`（200 / 28 字节 / 正文 SHA-256 一致 / 安全头缺失 4 项 / 证据 204 字节哈希一致 / integrity failed=0）；dns `127.0.0.1`；host_audit `windows`；nmap 409 |
| 审计 / 账本 | `tool.state`（人工迁移，含 before/after）、`tool.run.start`（发起执行）、`tool.health_check`；每次迁移（含被拒）落 `tool_state_events` | 探针「rejected 账本 2 条」「tool.state 审计 ≥2」「tool.run.start 审计」 |
| 后端全量测试 | **524 passed / 0 failed / 669.49s**（0032 基线 507 + 17 专项；`test_developer_center` 端点 217→223） | `pytest backend\tests -q -p no:cacheprovider` |
| 前端 | `tsc --noEmit` exit 0；`toolState.test.tsx` **7 passed**、`toolLifecycle.test.tsx` **6 passed**；全量 vitest **19 files / 117 tests passed / 0 failed / 988.70s**；`npm run build` **通过 28.12s** | 实测日志 `var/tmp/vitest_full_tool001.log` |
| 真实 HTTP 探针 | **RESULT PASS 39/39**（副本库迁移 0033 + uvicorn 8018 + 真实 HTTP 目标服务 8019） | `scripts/audit/probe_tool001_state_api.py` |
| 本轮明确不做 | 取消后硬终止、超时强杀与三级预算（EXECUTION-004）、外部二进制自动安装、真实账号页面走查、PostgreSQL 实测、工作流（WORKFLOW-001） | `NOT_IMPLEMENTED`，见报告 §12 |

> 纪律复核：状态机 / 执行引擎 / 4 个内置适配器 / 6 条端点 / 前端面板 = **TESTED**；
> "硬取消与超时"归下一批、"真实账号走查 + PostgreSQL 实测"仍缺，故本批**不标** `PRODUCTION_ACCEPTED`。

## 0-H. TASK-QUEUE-002 快照（2026-12-26 凌晨，多节点能力派发与执行代次结论以本小节为准）

> 本轮在 0031 的队列/Worker 上**只加列、不新建第二套队列**（迁移 0032 `task_queue.generation/requirements` + `workers` 8 个能力列）：Worker 本机自检并上报能力 → 任务可声明 `requirements` → 领取时逐条匹配 → 每次领取 `generation+1` 形成栅栏 → 旧执行者回写被 409 拒绝；租约巡检从本机 Worker 线程提升为**控制面进程级**职责；新增外部 Worker 部署包 `worker-agent/`（纯标准库 + Dockerfile）。完整报告见 `TASK-QUEUE-002_IMPLEMENTATION_REPORT.md`，协议与边界见 `docs/architecture/WORKER_DISTRIBUTED_ARCHITECTURE.md`。
>
> 下方 §0-G（QUEUE-001）的「0031 / 213 操作 / 179 paths / 491 后端 / 107 前端」**已被本节取代**；QUEUE-001 的 CAS 领取、租约、死信、取消两义、令牌轮换结论仍然成立。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| HEAD / 分支 | `3ab023be`（"TASK-TOOL-001"，含 QUEUE-001 全部 80 文件）/ `main`；**本批改动全部未提交** | `git log -1`、`git status --short` |
| 迁移 head | **`0032_node_dispatch_generation`**（`task_queue` +2 列、`workers` +8 列；**不新增权限码**） | `python -m backend.db.migrate verify` → `at head: 0032_node_dispatch_generation` |
| 真实库 | 已升级 0031 → 0032（自动备份 `test_database.db.bak-20261226010645`）；**56 表**；迁移前后 `test_tasks 3 / task_executions 2 / task_events 29 / evidence_records 4 / reports 1 / users 5` 完全一致；`task_queue`/`workers` 仍 0 行（不预置假 Worker） | 迁移日志 + `var/tmp/verify_0032_real_db.py` 只读核对 |
| 权限码 / 授权行 | **51 / 105**（不变：Worker 协议端点用 `X-Worker-Token`，管理动作仍 `node.read`/`node.manage`，任务仍 `task.read`/`task.update`） | 真实库只读查询；探针第 4 项 |
| OpenAPI | **217 operations / 183 paths / 30 modules**（+4 条 Worker 协议端点：`capabilities` / `jobs/claim` / `jobs/{ref}/start` / `jobs/{ref}/finish`） | `gen_api_inventory.py` → `routes=217 openapi_paths=183 operations=217 tables=56 pages=49` |
| 前端页面 | **49**（沿用 `/range/queue`，队列表 +「代次」「派发要求」，Worker 表 +「节点能力」） | `gen_api_docs.py` → `49 pages, missing 0, uncalled 41, no-service 11` |
| 能力模型 | `requirements` 白名单键 `os/arch/tools/env_types/min_memory_mb`；空=不限制；`os/arch` 归一（`Windows→windows`、`AMD64→x86_64`）；Worker 能力全部本机自检（`shutil.which` 命中才报） | `test_task_queue_dispatch.py` 16 passed；探针「能力字段归一」「本机自检能力」 |
| 派发 | 拉取式：Worker 轮询 `claim`，忙则不轮询（天然 least-loaded）；领取前判停用/排空/绑定节点 `disabled draining`/并发未满/能力匹配，然后 CAS `UPDATE ... WHERE status='QUEUED'` | `test_claim_requires_capability_match`、`test_claim_skips_exhausted_and_disabled_workers`、`test_two_workers_compete_for_one_job_only_one_wins` |
| 执行代次 | 每次领取 `generation+1`；`start`/`finish` 带代次，不符 409；被拒后条目不被改写。**只保证写入互斥，不终止旧进程**（硬取消归 EXECUTION-004） | 探针「旧代次 start/finish = 409 且原因就是代次」×3；`test_generation_fence_*` |
| 租约巡检 | 控制面进程级 `QueueSweeper`（20s，随 lifespan 起停，**与 `LOCAL_WORKER_ENABLED` 无关**）；重排时清 `worker_pk`/`started_at`，超 `max_attempts` 进 `DEAD_LETTER` | 探针「租约过期→QUEUED 且 worker=None」；`test_control_plane_sweeper_requeues_expired_lease_without_local_worker` |
| 外部 Worker | `worker-agent/`（纯标准库）：注册→能力上报→心跳→N 领取线程，`http_probe` 真实 HTTP GET；204=没任务、404=非本人条目、409=代次过期放弃 | 探针**真实拉起子进程**领取并跑完 `SUCCEEDED`（worker_ref 非服务端本地 Worker） |
| 后端全量测试 | **507 passed / 0 failed / 551.71s**（001 基线 491 + 16 专项） | `pytest backend\tests -q -p no:cacheprovider` |
| 前端 | `tsc --noEmit` exit 0；`taskQueue.test.tsx` **6 passed**；全量 `vitest` **110 passed / 18 files / 872.38s**；`build` **27.36s** | 实测日志 `var/tmp/full_frontend_queue002.log`、`var/tmp/build_queue002.log` |
| 真实 HTTP 探针 | **RESULT PASS 35/35**（副本库迁移 0032 + uvicorn 8017 + `LOCAL_WORKER_ENABLED=false` + 真实 `worker-agent` 子进程） | `scripts/audit/probe_queue002_api.py`，日志 `var/tmp/probe_queue002.log` |
| 本轮明确不做 | `/range/nodes` 节点中心页、`Round Robin`/`Preferred Node`/`Manual Assignment` 派发策略、旧执行进程硬取消与超时终止、工具状态机（TOOL-001）、工作流（WORKFLOW-001）、PostgreSQL 实测 | `NOT_IMPLEMENTED`，见报告 §12 |

> 纪律复核：能力派发 / 代次栅栏 / 控制面巡检 / 外部 Worker 包 = **TESTED**；「节点中心页面 + 多种派发策略 + PostgreSQL 实测 + 硬取消」仍 **NOT_IMPLEMENTED**。`PRODUCTION_ACCEPTED` 需在实际部署环境由操作者走查 `/range/queue` 签收。

## 0-G. TASK-QUEUE-001 快照（2026-12-25 深夜，任务队列与 Worker 结论以本小节为准）

> 本轮把"执行请求"从进程内 `ThreadPoolExecutor` + 内存 `set` 改成**数据库持久化队列 + Worker 台账**（迁移 0031 `task_queue` / `workers` / `worker_events`）：入队 → CAS 领取 → 租约续租 → 执行 → 回写，重启不再丢排队任务。完整报告见 `TASK-QUEUE-001_IMPLEMENTATION_REPORT.md`。
>
> 下方 §0-F（NODE-001）的「0030 / 53 表 / 200 操作 / 167 paths / 48 页面 / 478 后端 / 104 前端」**已被本节取代**；NODE-001 的节点台账语义与 46/46 探针结论仍然成立。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| HEAD / 分支 | `790ffb83`（"DOC-001"）/ `main`；全部改动**未提交** | `git log -1`、`git status --short` |
| 迁移 head | **`0031_task_queue_workers`**（新增 `task_queue` / `workers` / `worker_events`；**不新增权限码**） | `python -m backend.db.migrate current` → `0031_task_queue_workers` |
| 真实库 | 已升级到 0031（自动备份 `test_database.db.bak-20261225235735`）；**56 表**；三张新表各 **0 行**（不预置假 Worker）；`project_memberships` 仍 **0 行** | `gen_database_schema_doc.py` → `tables 56 orm 54 rev 0031_task_queue_workers`；只读查询 |
| 权限码 / 授权行 | **51 / 105**（不变：队列读 `task.read`、取消/重试 `task.update`、Worker 台账 `node.read`/`node.manage`） | 真实库只读查询；`test_task_queue.py` 13 passed |
| OpenAPI | **213 operations / 179 paths / 30 modules**（+12 条 `/task-queue*`、`/workers*`） | `gen_api_inventory.py` → `routes=213 openapi_paths=179 operations=213 tables=56 pages=49` |
| 前端页面 | **49**（新增 `/range/queue`「任务队列与 Worker」） | `gen_api_docs.py` → `03 mapping: 49 pages, missing 0` |
| 队列语义 | `job_ref` 唯一；部分唯一索引 `uq_task_queue_open_task` 保证同一任务只有一条未结束条目（SQLite/PostgreSQL 双 `WHERE`）；CAS 领取防双领；租约过期先重排（退避 30s），超 `max_attempts` 进 `DEAD_LETTER` | `test_task_queue.py`、`probe_queue001_api.py` |
| 取消语义 | `QUEUED` 立即 `CANCELLED`（`effective=true`）；`RUNNING/LEASED` 只登记 `cancel_requested`（`effective=false`），结束后按请求记 `CANCELLED`；**不谎称已中断进程内调用** | 同上（探针两条取消检查） |
| 启动收敛 | `reconcile_startup()`：先按租约重排，只把**无队列条目的孤儿任务**标 `UNKNOWN`；`reconcile_stale_executions()` 保留为兜底 | `test_task_queue.py::test_reconcile_startup_*` |
| Worker | 注册明文令牌只返回一次（库里 `sha256` + `…` 末 6 位）；心跳用 `X-Worker-Token`（无 JWT）；`online` 只能由心跳产生，人工只能 offline/draining/disabled（设 online → 422）；轮换后旧令牌 401 | 同上（探针五条检查） |
| 执行链 | `POST /tasks/{id}/execute-async` → `mode="queued"` + `job_ref`，重复提交 409；本地 Worker 随 lifespan 启停（`ENVIRONMENT=test` 不自动起） | `test_task_steps.py` 4 passed；探针真实领取→执行→回写 |
| 项目隔离 | 队列读走 `TaskQueue.campaign_id` 作用域；项目 B 成员列表空、详情 404、取消 404 | `probe_queue001_api.py` 三条检查 |
| 后端全量测试 | **491 passed / 0 failed / 579.61s**（上轮 478 + 13 专项） | `pytest backend\tests -q -p no:cacheprovider` |
| 前端 | `tsc --noEmit` exit 0；`vitest` **107 passed / 18 files / 916.68s**；`build` **29.08s** | 实测日志 |
| 真实 HTTP 探针 | **RESULT PASS 47/47**（副本库迁移 0031 + uvicorn 8016 + 真实 JWT + 真实 Worker 令牌 + 真实执行） | `scripts/audit/probe_queue001_api.py` |
| 本轮明确不做 | 分布式 Worker 部署包、按节点派发、执行中断硬取消、超时打断、工作流编排、三级模式参数驱动队列 | `NOT_IMPLEMENTED`，见报告 §12 |

> 纪律复核：队列/Worker 的 迁移/服务/API/权限/前端 = **TESTED**；「跨机分布式 Worker 与节点调度」仍 **NOT_IMPLEMENTED**，页面与报告均已写明。生产验收（`PRODUCTION_ACCEPTED`）需在正式环境由实际操作者走查 `/range/queue`。

## 0-F. TASK-NODE-001 快照（2026-12-25 深夜，执行节点台账结论以本小节为准）

> 本轮把"执行节点"从 `test_environments.config["execution_node"]` 的字符串标记，做成**有实体、有令牌、有心跳、有状态计算、有历史**的台账（迁移 0030 `execution_nodes` / `execution_node_events`），在线与否由**最后一次真实心跳**计算（120 秒阈值），不是人工可改的 flag。完整报告见 `TASK-NODE-001_IMPLEMENTATION_REPORT.md`。
> 下方 §0-E（TOOL-002）的「0029 / 51 表 / 193 操作 / 161 paths / 49 权限码 / 466 后端 / 99 前端」**已被本节取代**；TOOL-002 的健康检查语义与 25/25 探针结论仍然成立。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| HEAD / 分支 | `790ffb83`（"DOC-001"）/ `main`；全部改动**未提交** | `git log -1`、`git status --short` |
| 迁移 head | **`0030_execution_nodes`**（新增 `execution_nodes` / `execution_node_events`；+2 权限码） | `python -m backend.db.migrate current` → `0030_execution_nodes` |
| 真实库 | 已升级到 0030（自动备份 `test_database.db.bak-20261225230939`）；**53 表**；`execution_nodes` / `execution_node_events` 各 **0 行**（不预置假节点）；`project_memberships` 仍 **0 行** | `gen_database_schema_doc.py` → `tables 53 orm 51 rev 0030_execution_nodes`；只读查询 |
| 权限码 / 授权行 | **51 / 105**（+`node.read` 红/蓝/观察、+`node.manage` 仅 superadmin 共 5 行） | 真实库只读查询；`test_authz_rbac_isolation.py` 28 passed |
| OpenAPI | **200 operations / 167 paths / 28 modules**（+7 条 `/execution-nodes*`） | `gen_api_inventory.py` → `routes=200 openapi_paths=167 operations=200 tables=53 pages=48` |
| 前端页面 | **48**（`/range/nodes` 由说明页改成真实台账页） | `gen_api_docs.py` → `03 mapping: 48 pages, missing 0` |
| 在线判定 | 由 `last_heartbeat_at` + 120 秒阈值计算 `online / offline / heartbeat_timeout`，`disabled` / `draining` 优先；读接口不写库；`status=online` 人工设置 → 422 | `test_execution_nodes.py` 12 passed、`probe_node001_api.py` 46/46 PASS |
| 令牌 | 明文只在注册/轮换响应出现一次；库里只存 `sha256` + `…` 末 6 位；心跳用 `X-Node-Token`（无 JWT）；错令牌与不存在节点统一 401 | 同上（探针核对哈希与响应体） |
| 项目隔离 | 平台级节点（`project_id IS NULL`）持 `node.read` 可见；项目节点非成员 404、无项目角色的账号列表 403；项目 B 成员读项目 A 节点 404 | `probe_node001_api.py` 项目 B 成员三条检查 |
| 后端全量测试 | **478 passed / 0 failed / 704.01s**（上轮 466 + 12 专项） | `pytest backend\tests -q -p no:cacheprovider` |
| 前端 | `tsc --noEmit` exit 0；`vitest` **104 passed / 17 files / 882.44s**；`build` **28.21s** | 实测日志 |
| 真实 HTTP 探针 | **RESULT PASS 46/46**（副本库迁移 0030 + uvicorn 8015 + 真实 JWT + 真实节点令牌） | `scripts/audit/probe_node001_api.py` |
| 本轮明确不做 | 任务按节点派发、节点侧执行器进程、节点资源（CPU/内存）采集、节点离线告警、浏览器点击级走查 | `NOT_IMPLEMENTED`，见报告 §12 |

> 纪律复核：节点 迁移/服务/API/权限/前端 = **TESTED**；「能不能接活并真跑工具」仍 **NOT_IMPLEMENTED**，页面底部已如实写明。

## 0-E. TASK-TOOL-002 快照（2026-12-25 深夜，工具健康检查历史结论以本小节为准）

> 本轮给工具调用体系补上**检查历史**：把 `/tools/lifecycle` 的"实时评估"变成"可回溯的检查记录"（迁移 0029 `tool_health_checks`），并区分 manual / api / scheduled 三种触发；两次检查之间做真实差异（版本变了、装了/卸了、适配器丢了）。完整报告见 `TASK-TOOL-002_IMPLEMENTATION_REPORT.md`。
> 下方 §0-D（FIND-001）的「0028 / 50 表 / 191 操作 / 160 paths / 459 后端 / 97 前端」**已被本节取代**；FIND-001 的发现项语义与隔离结论仍然成立。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| HEAD / 分支 | `790ffb83`（"DOC-001"）/ `main`；全部改动**未提交** | `git log -1`、`git status --short` |
| 迁移 head | **`0029_tool_health_checks`**（新增 `tool_health_checks`，无新权限码） | `python -m backend.db.migrate verify` → `at head` |
| 真实库 | 已升级到 0029（自动备份 `test_database.db.bak-20261225221108`）；**51 表**；`project_memberships` 仍 **0 行**；`tool_health_checks` **0 行**（不预置假记录） | `gen_database_schema_doc.py` → `tables 51 orm 49 rev 0029`；只读查询 |
| 权限码 / 授权行 | **49 / 100**（未新增；读用 `tool.read`，触发用 `tool.manage`） | 真实库只读查询 |
| OpenAPI | **193 operations / 161 paths / 27 modules**（+2 条 `/tools/health-checks` GET/POST） | `gen_api_inventory.py` → `routes=193 openapi_paths=161 operations=193 tables=51 pages=47` |
| 前端页面 | **47**（未新增页面；`/tools/lifecycle` 页内新增"健康检查历史"面板 + 单页 2 条用例） | `gen_api_docs.py` → `03 mapping: 47 pages, missing 0` |
| 检查语义 | 一次检查一行、只追加；`ready` 仅在六阶段 ①–⑤ 全通过时为 true，本机无 nmap 时为 `NOT_INSTALLED / ready=false / blocked_at=installation`；无上下文检查不伪造兼容与授权 | `backend/services/tool_health.py`、`test_tool_health.py` 7 passed |
| 差异与汇总 | 与同工具上一条比较 `version_changed / installation_changed / adapter_changed / path_changed`；两次同状态检查 `changes` 为空（不伪造差异）；`summary.missing` 真实列出本机 31 个缺失工具 | `probe_tool002_health_api.py` 25/25 PASS |
| 后端全量测试 | **见 §0-E.1**（本轮最终代码状态实测） | `pytest backend\tests -q -p no:cacheprovider` |
| 真实 HTTP 探针 | **RESULT PASS 25/25**（副本库迁移 0029 + uvicorn 8014 + 真实 JWT + 37 个工具全量检查） | `probe_tool002_health_api.py` |
| 本轮明确不做 | 周期性调度（Phase 9 Automation Center 触发 `scheduled`）、健康检查进报告中心、工具自动禁用/重新启用审批流 | `NOT_IMPLEMENTED`，见报告 §12 |

| 项 | 实测值 |
| --- | --- |
| 后端全量测试 | **466 passed / 0 failed / 727.60s**（上一轮 459 + 7 专项） |
| 前端 | `tsc --noEmit` exit 0；`vitest` **99 passed / 16 files**；`build` **27.54s** |
| 副本库迁移探针 | 一并在 `test_tool_health.py::test_migration_0029_roundtrip_on_isolated_database` 覆盖（upgrade → downgrade → 再 upgrade） |

> 纪律复核：健康检查服务/API/权限/迁移/前端 = **TESTED**；浏览器点击级验收仍未做（缺可登录测试账号），因此不标 `PRODUCTION_ACCEPTED`。

## 0-D. TASK-FIND-001 快照（2026-12-25 夜，统一发现项结论以本小节为准）

> 本轮把"发现项"从执行结果里的一个 JSON 数组，做成**持久化、可去重、可流转、可追溯、按项目隔离**的业务对象（迁移 0028）。完整报告见 `TASK-FIND-001_IMPLEMENTATION_REPORT.md`。
> 下方 §0-C（TOOL-001）的「0027 / 48 表 / 47 权限 / 94 授权 / 187 操作 / 157 paths / 46 页面 / 447 后端 / 92 前端」**已被本节取代**；TOOL-001 的六阶段生命周期与四适配器结论仍然成立。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| HEAD / 分支 | `790ffb83`（"DOC-001"）/ `main`；全部改动**未提交** | `git log -1`、`git status --short` |
| 迁移 head | **`0028_findings_and_events`**（新增 `findings` + `finding_events` + 2 权限码） | `python -m backend.db.migrate verify` → `at head` |
| 真实库 | 已升级到 0028（自动备份 `test_database.db.bak-20261225212719`）；**50 表**；`project_memberships` 仍 **0 行** | `gen_database_schema_doc.py` → `tables 50 orm 48 rev 0028`；只读查询 |
| 权限码 / 授权行 | **49 / 100**（`finding.read`、`finding.manage`；redteam 21、blueteam 15、observer 15、superadmin 49） | 真实库只读查询 + 副本库探针 |
| OpenAPI | **191 operations / 160 paths / 27 modules**（+4 条 `/findings` 端点，只有 1 个写方法 PATCH） | `gen_api_inventory.py` → `routes=191 openapi_paths=160 operations=191 tables=50 pages=47` |
| 前端页面 | **47**（新增 `/findings`，红方 `outcomes` 子组） | `gen_api_docs.py` → `03 mapping: 47 pages, missing 0, uncalled 34, no-service pages 12` |
| 发现项语义 | 指纹 `sha256(project\ tool\ kind\ subject)` 去重；`occurrences` 累加；严重级只升不降；`fixed/verified` 再次出现自动重开；七态白名单流转；`passed=True` 的检查不入库；无项目不落库并回 `skipped_reason` | `backend/services/findings.py`、`test_findings.py` 12 passed |
| 对象级隔离 | 列表 `scope_query` SQL 级收口；详情/PATCH 走 `ensure_campaign`，跨项目按编号探测 = 404；观察方 PATCH = 403（写闸门），蓝方 PATCH = 404（缺 `finding.manage`） | `probe_find001_api.py` 逐条 PASS |
| 后端全量测试 | **459 passed / 0 failed / 565.55s**（上一轮 447 + 12 专项） | `pytest backend\tests -q -p no:cacheprovider` |
| 前端 | `tsc --noEmit` exit 0；`vitest` **97 passed / 16 files**（1108.84s）；`build` **29.58s** | 本轮最终代码状态实测 |
| 副本库迁移探针 | **RESULT PASS 17/17**（upgrade → downgrade → upgrade → replay，业务行全程不变） | `probe_0028_migration.py` |
| 真实 HTTP 探针 | **RESULT PASS 27/27**（副本库迁移 + uvicorn 8013 + 真实 JWT） | `probe_find001_api.py` |
| 本轮明确不做 | 发现项进报告中心、发现项与蓝方事件的 `DETECTED/NOT_DETECTED/UNKNOWN` 关联、浏览器真实走查 | `NOT_IMPLEMENTED` / 未验证，见报告 §12 |

> 纪律复核：发现项服务/API/隔离/迁移 = **TESTED**；浏览器点击级验收 = **未做**（缺可登录测试账号），因此不标 `PRODUCTION_ACCEPTED`。

## 0-C. TASK-TOOL-001 快照（2026-12-25 夜，工具调用体系第一段结论以本小节为准）

> 本轮把"工具已安装 = 工具可调用"拆成六阶段：**登记 → 安装检测 → 适配检测 → 环境兼容 → 授权检查 → 真实执行**，并给执行器输出加统一契约 `tool_result`，给第一批安全工具（Nmap / ZAP / Syft / Grype）写了只读适配器。完整报告见 `TASK-TOOL-001_IMPLEMENTATION_REPORT.md`。
> 下方 §0-B（PI-001）的「OpenAPI 155/185、页面 45、前端 88 passed、后端 428 passed」已被本节取代；PI-001 的 48 表 / 47 权限 / 94 授权 / 0 成员关系 / 0 档案扫描行仍然成立。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| HEAD / 分支 | `790ffb83`（"DOC-001"）/ `main`；TASK-TOOL-001 改动全部未提交（23 项 `git status`） | `git log -1`、`git status --short` |
| 迁移 head | `0027_tool_lifecycle_seed`（只补登 `syft` / `grype` 两行 `attack_tools`，**不新增表**） | `python -m backend.db.migrate verify` → `at head`；`probe_0027_migration.py` RESULT PASS |
| 数据库表数 | **48**（不变） | `gen_database_schema_doc.py` → `tables 48 orm 46 rev 0027_tool_lifecycle_seed` |
| 权限码 / 授权行 | **47 / 94**（本轮**未新增**任何权限码） | `SELECT count(*) FROM permissions / role_permissions` |
| 真实库 `attack_tools` | **34**（0027 后；`syft`、`grype` 初始 `not_installed`） | 只读查询；真实库已升级到 0027（手工备份 `test_database.db.bak-20261225204215`、migrate 自动备份 `test_database.db.bak-20261225204218`） |
| OpenAPI | **157 paths / 187 operations**（+2 条只读 `/tools/lifecycle`、`/tools/lifecycle/{tool_key}`）；**无任何每工具执行 API** | `gen_api_inventory.py` → `routes=187 openapi_paths=157 operations=187 tables=48 pages=46` |
| 前端页面 | 46（新增 `/tools/lifecycle`） | `gen_api_docs.py` → `03 mapping: 46 pages, missing 0, uncalled 34, no-service pages 12` |
| 本机工具新探测 | `nmap / zaproxy / syft / grype / docker / wazuh-agent` 均 **NOT_FOUND**（不在 PATH）；`ZAP_API_BASE_URL` 未配置 | `Get-Command` 实测；与 `/tools/lifecycle` 返回的 `NOT_INSTALLED` 一致 |
| 六阶段生命周期接口 | 2 条只读 GET（列表登录可读；带上下文复用 `project.read`，跨项目 404） | `test_tool_lifecycle.py` 19 passed；`probe_tool001_api.py`（副本库 + 真实 uvicorn）见报告 §6.5 |
| 统一输出契约 | `task_executions.output["tool_result"]`（`tool-result/1.0`），旧 output 键全部保留 | `test_tool_lifecycle.py` 契约用例 |
| 真实 EXECUTED 证据 | 只有内置 `web_security_runner`（专项用例走通一次执行后阶段 ⑥=EXECUTED）；**四个外部工具真实执行未验证**（本机未安装，只有假二进制 fixture 与 ZAP 本地桩） | 报告 §6.1 / §7 |
| 后端全量测试 | **447 passed / 0 failed / 572.02s**（PI-001 基线 428 + 新专项 19） | `pytest backend\tests -q -p no:cacheprovider`（`var\tmp\tool001_full_pytest3.log`） |
| 前端 | `tsc --noEmit` exit 0；`vitest` **92 passed / 92**（1053.31s）；`build` **26.69s** | 本轮最终代码状态实测 |
| 本轮明确不做 | 外部工具接入任务执行链；任务引擎增强（持久化调度 / Worker / 取消 / 重试 / 状态统一 / L1-L3 驱动执行器）；AI 推理 / 真实构建 / 测试调度 / 部署 / 运行日志 / 定时任务 | 均 `NOT_IMPLEMENTED`，无对应代码 |
| `project_memberships` | 真实库仍 **0 行**（未写入任何成员关系） | 只读查询 |

> 纪律复核：外部工具真实执行 = **未验证**；适配器 + 生命周期 + 隔离 = **TESTED**；任何 `PRODUCTION_ACCEPTED` 一律未标。

## 0-B. TASK-PI-001 快照（2026-12-25 深夜，项目情报 MVP 结论以本小节为准）

> 本轮把"项目"从"名称 + 状态 + 描述 + `project_id`"升级为**能关联源码仓库、版本、技术栈和静态分析成果的项目档案**。完整报告见 `TASK-PI-001_IMPLEMENTATION_REPORT.md`；范围边界以用户批准的三条拍板为准（`analysis_runs` 语义不变、PI-001 只批只读 MVP、真实库成员授权暂不授权）。
> 下方 §0-A（DOC-001）与 §0（AUTH-002）的表数 / 迁移号 / 测试数**已被本节取代**，引用请用本节。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| 迁移 head | `0026_project_source_profiles` | `python -m backend.db.migrate verify` → `at head` |
| 数据库表数 | **48**（ORM 46 + `network_evidence` + `alembic_version`） | `gen_database_schema_doc.py` → `tables 48 orm 46 rev 0026` |
| 权限码 / 授权行 | **47 / 94**（新增 `developer.center.project.manage`，只进 superadmin） | `SELECT count(*) FROM permissions / role_permissions` |
| OpenAPI | **155 paths / 185 operations / 0 重复** | `gen_api_inventory.py` → `routes=185 openapi_paths=155 operations=185 tables=48 pages=45` |
| 新增接口 | 5 条（`GET/PUT /projects/{id}/profile`、`POST/GET /projects/{id}/source-scans`、`GET /projects/{id}/source-scans/{scan_ref}`） | `docs/api/02_API_INTERFACE_CATALOG.md` API-112…116 |
| 新增表 | `project_profiles`（19 列，`project_id` UNIQUE）、`project_source_scans`（23 列） | `DATABASE_SCHEMA.md` §2.12 |
| 项目成员关系 | 真实库仍 **0 行**（用户明确"暂不授权"，只用副本库验证隔离） | `SELECT count(*) FROM project_memberships` |
| 真实库扫描/档案数据 | `project_profiles` **0 行**、`project_source_scans` **0 行**（真实库无成员关系 → 无人触发写接口，属预期） | `DATABASE_SCHEMA.md` 表行数 |
| 真实扫描能力（副本库） | 本仓库：commit `8bdac5b5a12879f4b04b8609ca272b62db6579c2`、`file_total=749`、`primary_kind=python` | 真实 HTTP 探针 + 证据 JSON |
| 后端全量测试 | **428 passed / 0 failed / 677.34s** | `pytest backend\tests -q` |
| 前端 | `tsc --noEmit` exit 0；`vitest` **88 passed / 14 files / 973.09s**；`build` **44.39s** | 本轮最终代码状态实测 |
| 本轮明确不做 | llama.cpp / AI 推理、真实构建、测试调度、部署、运行日志与错误日志、定时任务 | 页面与 API 均标 `NOT_IMPLEMENTED`，无对应代码 |

### 0-B.1 本轮修掉的三类"基线失配"（不是产品缺陷，是测试基线落后于迁移）

| 位置 | 现象 | 处理 |
| --- | --- | --- |
| `backend/tests/test_migrations.py:17` | `HEAD = "0025_project_scope_extensions"` → 6 条迁移用例失败 | 改为 `0026_project_source_profiles`（迁移号常量本就该随 head 前进） |
| `test_authz_rbac_isolation.py:635-638`、`test_project_scope_extensions.py:998-1000` | 断言 `permissions 46 / role_permissions 93 / revision 0025` | 按 0026 口径改 `47 / 94 / 0026`，**未删任何用例** |
| `test_developer_center.py:38` | 断言方法级端点 `180` | 改 `185`（+5 条 projects 端点），并补注释说明增量来源 |
| `test_project_profile.py`（本轮新写） | 临时造全局角色 `pytest-pi-manager-*` 污染了 `test_project_scope_extensions.py:773` 的角色集合断言 | 用例内 `try/finally` 清理 `role_permissions` / `user_roles` / `project_memberships` / `project_profiles` / `roles`，**不放宽既有断言** |

> 纪律复核：`project_memberships` 仍为 0 行是用户明确定下的状态，不是缺陷；因此本节所有隔离结论最高只到 **TESTED**（专项测试 + 真实 HTTP 探针 + 副本库），**PRODUCTION_ACCEPTED 一律未标**；真实账号的浏览器走查本轮仍无法进行（`yeling` 密码未知），已如实记未验证。

## 0-A. TASK-DOC-001 审计快照（2026-12-25 晚，DOC 审计结论以本小节为准）

> 本节只回答"开发管理中心现在到底能做什么"。完整判定见 `DOC_CURRENT_IMPLEMENTATION_AUDIT.md`，缺口与方案见 `DOC_MISSING_FEATURES.md`、`DOC_INTEGRATION_GAP_REPORT.md`、`TASK-PI-001_IMPLEMENTATION_PLAN.md`。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| 审计时 HEAD | `8bdac5b5`（`main`，`origin/main...main = 0 0`，AUTH-002 未提交） | `git rev-parse` / `git status` |
| 能力判定（22 类 + 证据与报告 = 23 项） | TESTED 9 / CONFIGURED 1 / CODE_ONLY 2 / NOT_IMPLEMENTED 11 / PRODUCTION_ACCEPTED 0 | `DOC_CURRENT_IMPLEMENTATION_AUDIT.md` §2 |
| 统一项目档案 | **不存在**（`test_campaigns` 仅 10 字段） | E2E step 2 字段清单 + `db/models.py` |
| 开发中心 `NOT_IMPLEMENTED` | 19 项，其中项目业务侧 9 项 | `backend/api/v1/developer_center.py` |
| 端到端闭环 | **24 VERIFIED / 0 FAILED / 10 NOT_AVAILABLE** | `scripts/audit/doc_e2e_closure.py` → `docs/status/doc_e2e_result.json`（副本库） |
| 三库区分 | 开发测试库 / 本地真实库 `test_database.db` / 副本库；**无生产库** | `DOC_CURRENT_IMPLEMENTATION_AUDIT.md` §7 |
| 本轮代码修复 | 4 处响应体补 `project_id`（analysis/crawler/content/laboratories 序列化器） | `git diff` 四个 service 文件各 +1 行 |

## 0. TASK-AUTH-002 快照（2026-12-25 晚，本文件内以本节数字为准）

> 下面 §1、§2 等章节写于更早批次，其中的表数 / 迁移号 / 测试数 / OpenAPI 规模已被本轮取代；引用请用本节 + `FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md §11` + `TASK-AUTH-002_IMPLEMENTATION_REPORT.md`。

| 项 | 当前实测值 | 取证方式 |
| --- | --- | --- |
| 迁移 head | `0025_project_scope_extensions` | `python -m backend.db.migrate current` |
| 数据库表数 | **46** | `PRAGMA` / `gen_database_schema_doc.py`（`tables 46 orm 44`） |
| 权限码 / 角色授权行 | **46 / 93**（superadmin 46 + redteam 19 + blueteam 14 + observer 14） | `SELECT count(*) FROM permissions / role_permissions` |
| OpenAPI | **152 paths / 180 operations / 0 重复** | `gen_api_inventory.py` → `routes=180 openapi_paths=152 operations=180` |
| 项目成员关系 | **0 行**（未自动授权，只输出清单） | `GET /admin/project-scope/handover`（`auto_assignment=false`） |
| 待归属历史数据 | analysis 14 / crawl 5 / content 3 / egress 2 / laboratory 1 | `GET /admin/project-scope/unassigned` |
| 五组模块项目隔离 | 已落码 + 已在真实库 0025 生效 | 专项 `test_project_scope_extensions.py` 24 条 |
| 开发中心两层权限 | 全局 `developer.center.read` / 项目 `developer.center.project.read` | 7 个全局端点 + 4 个 `/project/*` 端点 |
| 前端成员管理页 | `/access-control/members`（`ProjectMembersPage.tsx`） | `tsc --noEmit` exit 0、`vitest` 81 passed、`build` 24.23s |
| 后端全量测试 | 见 §0.1 | `pytest backend\tests -q`（最终代码状态重跑） |

### 0.1 后端全量测试（本轮最终代码状态）

| 批次 | 结果 |
| --- | --- |
| 新增专项 `test_project_scope_extensions.py` | **24 passed** |
| `test_authz_rbac_isolation` + `test_migrations` + `test_developer_center` | **48 passed**（TASK-AUTH-001 的 28 条全保留） |
| 全量 `pytest backend\tests -q` | **384 passed / 0 failed / 448.93s**（2026-12-25 本轮最终代码状态实测，较 AUTH-001 的 360 净增 24 条新专项） |

> 说明：`project_memberships` 仍为 0 行是**任务要求**（只输出授权清单，由管理员显式确认），不是缺陷；因此在真实库里还没有任何"项目成员视角"的浏览器走查，本节所有隔离结论的 TESTED 层级来自专项测试与真实库接口探针，PRODUCTION_ACCEPTED 一律未标。

## 1. 一句话结论

MyRemote-Admin-1.0 目前是一个**能跑起来、能登录、能管项目/环境/场景/工具/任务/证据/策略，并能对指定输入做方案分析、受限执行、按图/按词找线索、并把结果翻译成自然语言的后端 + 前端骨架**；执行侧有 3 个受限 Runner + 7 条只读侦察探针（DNS/TLS/安全响应头/策略文件/端口面/Cookie 属性/跳转与 HSTS）+ 可配置的攻方出口（代理/证书/IP 查询）+ 本地图片相似度与名称匹配、已登记目标同源的真实爬虫采集；另外有**同意优先的红方设备测试中心**（设备登记 / 范围授权 / 合成样本任务 / 证据哈希，Windows 代理真机跑通）与**超级管理员限制中心 + 模块权限分配**，并可在 GitHub Codespaces / 云主机容器里以 `0.0.0.0` 监听、经预览域名真实登录（公网入口已实测）；**「开发管理中心」已完成 P1（数据底座 + 只读管理入口 + 受控扫描）**：迁移 `0020` 建 `api_endpoints`/`api_calls`/`audit_log`，`0021` 增量补列（`auth_type`/`permission_level`/`discovery_source`/`is_active`、`actor_type`/`route_class`/`endpoint_id`/`endpoint_identity`、`actor_type`/`source_ip`），启动快照注册 **150 方法级端点 / 126 唯一路径**，请求观测（含 `route_class`/`actor_type`/端点关联）与 5 类审计点接入真实库，7 条接口（含 `GET /modules`、`POST /endpoints/scan`）+ `/developer-center` 页面（总览 / 接口清单 / 模块统计 / 调用记录 / 审计记录）已上线；其余 11 个中心仍未实现并在页面上显式标注（见 `docs/status/DEVELOPER_CENTER_IMPLEMENTATION.md` §15、§15.6）；九大业务子系统里有 **1 个（Attack Simulation）具备可用闭环**，其余 8 个处于占位或未开始。功能验收矩阵实时完成度 **47.6%（59 项 / 0 告警，31 达成 / 8 部分 / 20 未开始；设备中心与限制中心为平台级能力，记在基线段不计入九大子系统）**。对照《攻方最终落地能力说明》22 章，**1 章基本达标、11 章部分、1 章占位、9 章未开始**，不具备"完成认定"条件。

---

## 2. 可运行性（本机实测）

| 能力 | 状态 | 证据 |
| --- | --- | --- |
| 后端启动 | 可启动 | `uvicorn backend.main:app`，`GET /api/v1/status` 返回 `{"database":"ok","services":[...19 组...]}`，`app.openapi()['paths']` = **142**（含平台结构 2 条、红方活动台账 1 条、自动批准策略 2 条、远程靶场 3 条 path、信息获取能力 3 条） |
| 数据库迁移 | **可用** | `python -m backend.db.migrate upgrade` → `0023_info_capability`；`verify` → at head，exit 0；库中 **44 张表**（`0022` 建 `range_targets`/`range_checks`，`0023` 建 `info_capability_records`，升级前自动备份 `test_database.db.bak-20261225132226`）；`users` 5 行；`attack_tools` 32 行、`capability_catalog` 17 行（10 available）、`analysis_runs` 14 行、`egress_profiles` 2 行、`content_jobs` 3 行、`content_matches` 10 行、`crawl_runs` 5 行、`lab_devices` 1 行、`test_campaigns` 1 行、`range_targets` 2 行、`range_checks` 2 行、`task_approvals` 4 行、`evidence_records` 4 行、**`info_capability_records` 0 行（只建结构，无采集器）**；`api_endpoints` 168 / `audit_log` 含 `range.*` 4 行 |
| 后端测试 | **可运行** | `pytest backend\tests -q` → **332 passed, 0 failed**(292.99s，2026-12-25 FRONT-09/10 批次复跑；`p5_pytest.log`。上一批 274.63s / `p3_pytest.log` 同为 332 passed) |
| 前端测试 | 通过 | `npx vitest run` → **12 files / 81 passed**（533.85s，2026-12-25 FRONT-09 批次实测，新增 `frontendIa.test.tsx` 13 条；`p5_vitest2.log`，首跑 `p5_vitest.log` 因机器同时跑 Python 脚本出现 4 个 `Failed to start forks worker`，机器空闲后复跑全绿）。**说明**：与后端 pytest 并行跑会 `Failed to start forks worker`，必须串行 |
| 前端构建 | 通过 | `npm run build` 生成 dist（**27.61s**，2026-12-25 实测）；`npx tsc --noEmit` exit 0 |
| 任务执行 | 同步 + 异步两条路径 | `POST /tasks/{ref}/execute` 走线程池（不阻塞事件循环）；`POST /tasks/{ref}/execute-async` → 202，后台执行，`GET /tasks/{ref}/steps` 查步骤 |
| 监控服务 | 运行中 | 仅监听 `127.0.0.1:8787`，**20 个 REST + 1 个 `/ws`**（无鉴权，仅本机可访问） |
| 监控测试 | 通过 | `development-monitor` 内 `pytest` → **48 passed / 8.58s**（2026-12-25 复跑）；`/api/tests` 实测已记录 backend / frontend / monitor 三类 |
| 云端公网入口（Codespaces / 云主机） | **前后端均已实测** | `backend/core/config.py` 的 `detect_cloud_runtime()` 识别 `CODESPACES`/`GITPOD_WORKSPACE_ID`/`CLOUD_RUNTIME`/`DEV_CONTAINER` 等布尔标记与 `CODESPACE_NAME` 等名称型变量（非空即真），`resolved_host()` 云端给 `0.0.0.0`、本机 `127.0.0.1`、显式 `HOST` 优先；`CORS_ORIGIN_REGEX` 仅放 `https` 的已知预览域名后缀。真机实测：`CODESPACES=true` → `0.0.0.0:8000`；无该变量 → `127.0.0.1:8011`；vite `0.0.0.0:5173`；带 `Host: demo-5173.app.github.dev` 首屏 200 无 `Blocked request`；同域名 `/api/v1/health` 200（`schema_revision=0019`）、真实登录 200（`yeling`/admin/superuser/「夜灵」）；`evil.example.com` 不回 ACAO。配套：`.devcontainer/devcontainer.json`（5173 public、8000 private）、`.devcontainer/setup.sh`、`scripts/start_cloud.sh`、`backend/tests/test_cloud_entry.py`(6 条) |
| 开发管理中心 / 控制中心（Developer Center） | **P1 已落地（只读 + 受控扫描）** | 迁移 `0020` + `0021`：`api_endpoints`（身份 = `HTTP_METHOD + NORMALIZED_PATH`，故 150 方法级 / 126 唯一路径 / 150 identity；`permission_level` SUPERUSER 17 / ADMIN 28 / AUTHENTICATED 94 / DEVICE_TOKEN 3 / PUBLIC 8 / UNKNOWN 0，无 NULL）、`api_calls`（correlation_id/method/path/status/duration_ms/actor + `actor_type`/`route_class`/`endpoint_id`/`endpoint_identity`，异步队列批量落库，不读请求体、不落 Authorization/Cookie）、`audit_log`（操作人/类型/动作/对象/前后脱敏摘要/结果/risk/`source_ip`/correlation_id）。启动快照注册用 `walk_routes()` 逐层累加前缀（FastAPI 0.168.4 的 `_IncludedRouter` 把 `/api/v1` 放在 `include_context.prefix`，子路由 `route.path` 是相对路径），启动建请求匹配索引（`request_index=150`），请求期只匹配不解析 AST；`rescan()` 支持手动重扫并重建索引。中间件生成并回显 `X-Request-ID`（developer-center 自身不落库但仍注入 correlation_id 供审计使用）。审计接入 `limits.update`（含失败分支）/`limits.reset`/`user.create`/`user.update`/`tool.update` + 扫描自审计，敏感字段 `[REDACTED]` 且不误伤 `authorization_requirement`。接口 7 条：`GET /overview`、`/endpoints`、`/endpoints/{identity}`、`/modules`、`POST /endpoints/scan`（进程内锁防并发）、`/calls`、`/audit`（`get_current_admin_user`），`IMPLEMENTED` 6 项 / `NOT_IMPLEMENTED` 11 项显式返回。页面 `/developer-center`：4 张统计卡（150 端点 / 126 路径 / 24h 请求 / 24h 审计 / 失效 0）+ 5 个 Tab + 手动扫描 Popconfirm + 未实现清单。真机验收 `scripts/audit/p1_acceptance.py` → PASS（30 checks），连续 3 次重启 `inserted=0 removed=0 active=150`，证据 `docs/status/developer-center-p1-acceptance.json`，截图 `docs/acceptance/`。**未做**：Provider、工具管理、工作流、实时监控整合、防御中心、网络/服务、系统配置只读视图、自动化测试、运行诊断、部署管理、外部项目（UDA-Manager 只登记） |
| 凭据引用中心 | 后端可用，前端未接入 | 只存引用不存秘密；明文秘密字段 422；全局校验错误脱敏；轮换/停用/可用性接口齐全 |
| 环境连接测试 | 后端可用（TCP） | `connect-test` 真实 socket，开放/关闭端口结果可区分；只允许环境内登记主机 |
| 角色权限 | 前后端均已落地 | `users.role`（admin/observer）；观察用户所有写方法 403；顶栏与首页按角色显示"管理员/观察者只读"，观察者无新建入口 |
| 管理员控制台聚合 | 前后端已连通 | `GET /admin/dashboard`、`/admin/system` 真实表计数；首页"管理员控制台 · 真实聚合"面板已消费该接口，浏览器实测项目 1 / 环境 1 / 工具 3；截图 `docs/acceptance/` |
| 账号与展示名 / 开发者广告位 | 前后端已连通 | `0017_user_display_name` 给 `users` 加 `display_name`；`GET/POST /admin/users`、`PATCH /admin/users/{username}` 三条接口仅超级管理员可用；真机账号 `yeling`（展示名「夜灵」/ admin / superuser，密码由用户指定）与 `yeling-view`（展示名「只读访客」/ observer）：夜灵 `/auth/me` 回 `display_name=夜灵` 且 `/admin/users` 200，只读账号读 200、写与 `/admin/users` 全 403；登录页与侧栏底部渲染「夜深孤人罪，灵归万重楼」+ 三类业务 + `t.me/lygg666`（侧栏菜单独立滚动、广告位固定底部）；截图 `login-brand-promo-20261224.png`、`superadmin-yeling-20261224.png`、`readonly-account-20261224.png`。**未做**：账号管理页面（只有接口） |
| 环境识别（A2） | 前后端已连通 | `POST /environments/{id}/recognize` + `0007`/`0011` 迁移；真实识别 `ENV-D003D8BE`：`Server: SimpleHTTP/0.6 Python/3.12.10`、依赖 3/3、可执行能力 2 项、8 条 planned 明示不可执行；识别不改 `status`/`isolation_verified`；环境页「识别」按钮 + 结果抽屉，截图 `docs/acceptance/environment-recognition-20261224.png` |
| 测试报告中心（第 10 步） | 前后端已连通 | `reports` 表 + `POST /tasks/{task_ref}/reports`（仅管理员、非 EXECUTED→409）+ `GET /reports` + `GET /reports/{ref}` + `GET /reports/{ref}/download?format=markdown html`；实测 `TASK-0D17D035` → `RPT-19FA11904A`（4 步 / 2 证据 / `integrity` 6 项全通过 / md 3060 B、html 5182 B）；`/reports` 页浏览器实测列表与详情，截图 `docs/acceptance/reports-center-20261224.png` |
| 三级攻防模式控制器 | 前后端已连通（超级管理员独占） | `0013_operation_modes` 迁移；`GET /operation-modes`（三档可切换性+blockers）、`POST /operation-modes/switch`、`GET /operation-modes/history`、`POST /laboratories`、`POST /laboratories/{ref}/restore-test`；真机 `LAB-594B794B`：`L1→L2` 200 冻结 `MPV-7782D8A8`、`L3` 409（5 项检查失败）、`restore-test` 409（无 Docker）；任务冻结 L2 后降级 → 提交 403；`/operation-modes` 页浏览器实测，截图 `docs/acceptance/operation-modes-20261224.png`。**未实现**：模式参数尚未驱动执行器并发/证据频率、L3 无靶场、无防御关联 |
| 攻方能力统一接口 | 后端可用，前端已接入（A1） | `capability_catalog` **17 条**（**10 条**真实可执行 = 3 执行器 + 7 只读探针，7 条 planned 明示不可执行）；`/capabilities`、`/capabilities/inventory`、`/capabilities/{key}`、`POST /capabilities/{key}/invoke`；真实调用本机 8020 → `executed`（HTTP 200，1 次请求）；`planned` 能力返回 `not_implemented`；网络故障返回 `error`；页面主表已改为「能做什么 / 能拿到什么 / 现在能用吗」三列自然语言 |
| 攻方工具台账（A3 第二层） | 前后端已连通 | `attack_tools` 32 条（offense/defense/lab/reverse/base 五组）；`GET /attack-tools`、`GET /attack-tools/summary`、`POST /attack-tools/detect`（仅管理员，真实 `shutil.which` + 版本命令，5s 超时）；真机 installed 3/32（git / nodejs / python），其余如实 not_installed；`/capabilities` 新增「工具台账」页签（分组筛选 / 重新探测 / 安全边界列），截图 `docs/acceptance/capability-center-tools-20261224.png` |
| 目标分析与执行 | 前后端已连通 | `analysis_runs` 表 + 5 条接口（`/analysis/inputs`、`/analysis/plans`、`/analysis/runs` 仅管理员、列表、详情）；五类输入（域名/网址/IP/网段/地区）+ 环境与目标双闸门 + 逐步执行 + `results_hash`；真机 `RUN-8692F70617` EXECUTED 3/3（HTTP 200 / 安全头 0-6 / 策略文件 0-2），`/target-analysis` 页浏览器实测，截图 `docs/acceptance/target-analysis-20261224.png`、`target-analysis-run-20261224.png`。**限制**：地区级需外部测绘数据源（未接入，只给方案与合规提示）、网段级需 Nmap（本机未装） |
| 工具接入中心 | 后端第一层，前端未接入 | `POST /tools/imports`（JSON/base64/本地路径，256 KiB 上限、sha256 幂等、只存不执行）+ 语言/依赖/风险识别 + `adapter_ok` 健康检查 + 管理员审批注册进 `test_tools` |
| 攻击方出口与证书 | 前后端已连通 | `egress_profiles` 表 + 9 个端点（配置增删改查、启用/停用/测试、`GET /egress/exit-ip`）；四类：HTTP/SOCKS 代理、IP 查询 API、客户端证书；密钥只存环境变量名、证书只存路径、`endpoint` 剥 userinfo；代理模式强制 `waiver_acknowledged=true` 且结果里固定写 `pinning_waived` + 原因；真机：代理 `127.0.0.1:8899` 测试通过（`EGR-D4DE3642BA`）、入口 IP `127.0.0.1`；`/egress` 页浏览器实测，截图 `docs/acceptance/egress-profiles-20261224.png` |
| 图片相似 / 名称匹配 | 前后端已连通 | `content_jobs` + `content_matches` + 6 个端点（模式列表、预览、任务列表/创建/详情/解读）；图片模式本地 dHash64 + 灰度差算相似度、参考图只存 sha256 与感知哈希；名称模式比对正文与图片 alt；上限 3 页 / 24 图 / 单页 512 KiB / 单图 2 MiB；环境须 authorized + isolated/strict + 隔离已验证且主机已登记；只填地区 → `BLOCKED`（`region_provider_missing`）；真机：`CJ-93318F4CAB` 3 图比对命中 2（100.00% / 92.59%），`CJ-7CE7F52CB4` 与 `CJ-1F4016518F` 各命中 4 处；`/content-match` 页浏览器实测，截图 `docs/acceptance/content-match-keyword-20261224.png`、`content-match-image-20261224.png` |
| 结果自然语言解读 | 前后端已连通 | `services/interpret.py` 按真实证据生成"这次拿到了什么 / 拿这些能做什么 / 现在做不到的部分 / 下一步建议"；`GET /analysis/runs/{ref}/interpretation`、`GET /content/jobs/{ref}/interpretation`；前端 `InterpretationPanel` 在 `/target-analysis` 与 `/content-match` 渲染，字段缺失时降级提示；规则模板拼证据，不含 LLM 自由生成、不落库 |
| 爬虫采集 | 前后端已连通 | 独立目录 `backend/services/crawler/`（policy/fetch/extract/engine 四层）+ `crawl_runs` 表 + 6 个端点（`GET /crawler/guide`、`POST /crawler/preview`、`GET/POST /crawler/runs`、详情、解读）；只爬已登记目标同源，robots 真解析（403/429/5xx/网络不可达 → 禁止），硬上限 10 页 / 深度 3 / 单页 512 KiB；不执行 JS、不登录、不提交表单、跨源只记 skipped、不存正文与图片二进制；真机 `CR-0901DE7221` EXECUTED（3 页 / 3 图 / 4 链接 / 「ACME」7 处命中，`/private` 被 robots 拦下），失败样本 `CR-46C44CF38B` 如实记 ERROR；`/crawler` 页浏览器实测四步，截图 `docs/acceptance/crawler-run-20261224.png` |
| 红方设备测试中心（同意优先） | 前后端已连通，Windows 代理真机跑通 | `0018` 建 `lab_devices`/`lab_consents`/`lab_tasks`/`lab_events`；`/redteam` 15 条路由 + `/redteam` 页面（登记、设备台账、范围授予/撤销、下发合成样本任务、事件流）；真机 `LD-C0600CBA`（windows / DESKTOP-N6KDEMN / Windows 11）登记 → 授予 photo → `clients/windows/agent.py --once` 心跳转 ONLINE → 下发 `LT-EEB76811` → 代理生成合成照片条目并 DONE，`evidence.sha256` 前缀 `1aa7d08673457832`；授予 contact 后 `LT-910CE133` 同样 DONE；离线时下发被拒 `{"code":"device_offline"}`；用设备令牌调 `POST /projects` → 403（设备令牌不能当用户令牌用）；截图 `docs/acceptance/redteam-devices-20261224.png`。**边界**：只有合成数据（`synthetic=true` 强制），无远程命令/文件投递/屏幕采集能力；iOS/Android 客户端未构建，下载中心如实显示"未构建"+构建命令 |
| 平台限制中心 + 模块权限 | 前后端已连通 | `services/platform_limits.py` 5 个 key（只读维护模式 / 要求设备在线 / 单设备排队上限 / 爬虫页数上限 / 密码最小长度），未落库即默认值，重置=删行回默认；`GET/PATCH /admin/limits`、`POST /admin/limits/reset`、`GET /admin/permissions` 共 4 条，全部仅超级管理员；`users.permissions` JSON + operator 角色，中间件 `OPERATOR_WRITE_PREFIXES` 只放 `/api/v1/redteam`；`MAINTENANCE_ALLOWED_WRITE_PATHS` 保留限制接口自身，避免开了维护模式后关不掉；`/access-control` 页浏览器实测（截图 `docs/acceptance/access-control-20261224.png`） |
| 普通用户（operator）与只读对比 | 前后端已连通 | 真机 `yeling-user`（展示名「普通测试用户」/ operator / `permissions=["redteam"]`）登录后 `/auth/me` 回 `role=operator, permissions=["redteam"]`，可登记设备、看设备台账；`yeling-view`（observer）打开 `/access-control` 显示"当前账号没有权限"，写接口全 403。截图 `operator-account-20261224.png`、`readonly-no-permission-20261224.png` |
| Git 版本管理 | **不可用（BLOCKED）** | 仓库无 `.git/`，`git status` 报 not a repository |
| CI | **不可用（BLOCKED）** | 无 `.github/workflows`，无远程仓库 |

---

## 3. 已实现的能力（按层）

### 3.1 后端（运行态 124 条 path，`app.openapi()` 实测）

- 身份与权限：JWT 登录、`/auth/me`（含 `role` 与 `permissions`）、`role=admin/observer/operator`；观察者写操作由中间件统一 403；operator 只能写被授予模块前缀的接口（当前仅 `/api/v1/redteam`）。
- 红方设备测试中心：`/redteam`（15 条路由：入口说明、公共入口设备识别、下载中心、设备登记/列表/详情、心跳、范围授予、全量撤销、任务创建/列表/领取/完成、事件流）。设备端用 `X-Device-Token` 认证；任务完成必须回传 `synthetic=true` 的合成样本。
- 项目管理：`/projects` 全 CRUD。
- 环境与目标：`/environments`（13 个端点，覆盖隔离等级、授权状态、目标、启停、检查、凭据绑定、TCP 连接测试）。
- 场景：`/scenarios`（含分类与只读查询，8 条种子场景）。
- 工具注册：`/tools`（含 `/tools/runners` 与超管启停；**不提供任意脚本上传**）。
- 凭据引用：`/credentials`（7 个端点，只存引用不存秘密）。
- 管理员：`/admin/dashboard`、`/admin/system`（真实聚合，未实现模块显式标注）、`/admin/users` 三条（列表/创建/更新，含 `permissions`）、`/admin/limits` 三条（读/改/重置为默认）、`/admin/permissions`（权限目录）。限制中心与权限接口全部 `_require_superuser`。
- 攻方能力：`/capabilities`（4 个端点：目录、盘点、单条、调用）。统一结果 `status∈executed/blocked/not_implemented/error/dry_run`。
- 攻方工具台账：`/attack-tools`（3 个端点：台账、汇总、本机真实探测，探测仅管理员）。
- 目标分析与执行：`/analysis`（6 个端点：输入指南、方案、执行、列表、详情、结果解读；执行仅管理员）。
- 攻击方出口：`/egress`（9 个端点：配置列表/创建/更新/删除、启用/停用/测试、出口 IP 查询；测试与写操作仅管理员）。
- 内容匹配：`/content`（6 个端点：模式、预览、任务列表/创建/详情、任务解读；创建仅管理员）。
- 爬虫采集：`/crawler`（6 个端点：能力说明、方案预览、任务列表/创建/详情、任务解读；创建仅管理员；同步执行，上限硬钳制）。
- 工具接入：`/tools/imports`（5 个端点：导入、列表、详情、健康检查、审批）。导入只存不执行；`/tools` 列表新增 `runnable` 判定。
- 任务：`/tasks`（18 个端点，提交/审批/执行/暂停/恢复/取消/事件/执行记录/步骤/证据/策略评估）。
- 证据：`/evidence`（校验、下载、只读）。
- 事件：`/events`。
- 策略：16 项检查的 Policy Engine，产出 `policy_evaluations` 并在前端 Policy Center 展示审批。
- 开发管理中心（P1）：`/developer-center` 7 条接口（`overview` / `endpoints` / `endpoints/{identity}` / `modules` / `endpoints/scan`(POST) / `calls` / `audit`，`get_current_admin_user`）+ 启动快照注册（150 方法级 / 126 唯一路径）+ 请求匹配索引 + 请求观测中间件（`X-Request-ID`、`route_class`、`actor_type`、端点关联）+ `audit_log` 写入函数（5 类接入点，带 `source_ip`/`correlation_id`）。

### 3.2 执行侧

- 真实 Runner **3 个**：`web_security`（HTTP 探测，受超时/字节上限/目标白名单约束）、`authz`（越权检查）、`data_integrity`（数据一致性）。
- 只读侦察探针 **5 个**（`services/recon_probes.py`，不装工具、不发载荷、只读）：`dns_profile`（A/AAAA/MX/TXT/NS）、`tls_certificate`（证书链/有效期/SAN）、`http_security_headers`（HSTS/CSP/XCTO/XFO/Referrer/Permissions 六项，走 `HttpBudget` 1 次请求）、`policy_files`（robots.txt + /.well-known/security.txt）、`port_surface`（固定 16 端口 0.4s TCP connect，只接 IP 字面量）。
- 爬虫通道 **一条独立链路**：`services/crawler/` 走同一出口客户端（支持代理/证书，代理运行时透传 `pinning_waived`），同源 BFS + robots 逐条判定，`extract.py` 只用标准库 `html.parser` 取标题/正文/链接/图片 alt，结果以 `results_hash` 规范化留痕。
- 出口与内容侧 **两条独立通道**：`services/egress.py` 走 `httpx.Client(proxy/cert/verify)` 并如实记录 `pinning_waived`（代理模式下对端 IP 固定校验不成立，不做假校验）；`services/content_match.py` 本地算图相似度（dHash64 0.6 + 16×16 灰度差 0.4，Pillow），抓取仍受页数/图片数/字节上限约束。
- 8 条种子场景中，NET/APP/DEF 类**复用 `web_security_runner`**，属于能力名覆盖不足。
- **已有** `task_steps` 步骤模型（`0007_task_steps`）：执行器按"策略校验 / 执行前纵深校验 / Runner 执行 / 证据归档"逐步落库，`step_started/step_finished` 写入事件流，`GET /tasks/{ref}/steps` 可查。
- 能力层只放行 `isolated` / `strict` 隔离等级 + `authorized` 授权的环境；目标必须已在 `environment_targets` 登记。

### 3.3 前端（26 个页面路由，含 `/login` 与兜底重定向；其中 6 个仍为占位页）

- 已接真实 API 的页面：登录、Dashboard、项目、环境、攻击模拟、任务、工具、证据、策略、设置、攻方能力中心（`/capabilities`，含「工具台账」）、报告中心（`/reports`）、攻防模式（`/operation-modes`）、目标分析与执行（`/target-analysis`）、攻击方出口与证书（`/egress`）、图片相似 / 名称匹配（`/content-match`）、测试环境管理、红方设备中心（`/redteam`）、限制中心与权限分配（`/access-control`）、爬虫采集（`/crawler`）、开发管理中心（`/developer-center`，P1 只读阶段）。
- **占位页 6 个**（`ModuleStatusPage`）：区块链钱包、防御情报、链接模拟、优化中心、测试应用工厂、漏洞分析（其中 `/reports` 已替换为真实报告中心）。
- 无 mock 业务数据、无假写入入口；后端缺口在页面上如实标注。

### 3.4 数据层

- 库中 **41 张表**（head `0021_developer_center_alignment`，`sqlite_master` 实测，`scripts/audit/_p1_db_facts.py` 可复跑）。
- P1 新增 3 张表：`api_endpoints`（端点快照，身份 = `METHOD + NORMALIZED_PATH`，含权限等级/认证类型/发现来源/`is_active`/`metadata_json`/`route_hash`/`status`/`first_seen_at`/`last_seen_at`，24 列）、`api_calls`（调用观测，correlation_id/method/path/status/duration_ms/actor + `actor_type`/`route_class`/`endpoint_id`/`endpoint_identity`，18 列，只存元数据）、`audit_log`（管理审计，前后脱敏摘要/result/risk/`source_ip`/correlation_id，15 列）。`0021` 只做增量加列与回填，未重写 `0020`。
- 上一批次新增 2 张表：`attack_tools`（工具台账，32 行种子）、`analysis_runs`（手动输入→方案→执行留痕）；`capability_catalog` 新增 `plain_purpose`/`plain_results`/`requires_tools`/`plan_hint`/`probe_key` 5 列。
- 上一批次新增 4 张模式相关表：`laboratories`、`mode_policy_versions`、`operation_mode_configs`、`operation_mode_history`；`test_tasks` 加 `laboratory_id`/`operation_mode`/`mode_policy_version` 三列。
- `capability_catalog`（15 行种子）、`tool_imports`（导入登记，只存元信息与静态分析结论）。
- 13 个钱包相关裸 SQL **未纳管**，钱包子系统无库表。
- 详见 `DATABASE_SCHEMA.md`。

### 3.5 开发基础设施（非产品）

- `development-monitor/`：独立监控服务（FastAPI + SQLite + WebSocket）+ 采集 Agent（watchdog / Git 只读 / 测试解析 / AI 任务事件）+ React 看板，八区域 + 时间线 + 差距分析。
- 能力覆盖 15 项中的 5 项完成 / 6 项部分 / 3 项缺失 / 1 项阻塞，详见 `DEV_INFRA_AUDIT.md`。

---

## 4. 九大子系统进度（来自 `FEATURE_ACCEPTANCE_MATRIX.md`，监控 `/api/progress` 实时解析）

| 子系统 | 完成度 | 判定 |
| --- | --- | --- |
| Attack Simulation | 79.0% | 具备"场景→任务→策略→执行→证据→报告"闭环；另有三级模式控制器（AS-15）、工具台账与真实探测（AS-16）、手动输入→方案→执行（AS-17）、攻方出口与证书（AS-18）、图片/名称匹配（AS-19）、结果自然语言解读（AS-20） |
| Defense Intelligence | 8.8% | 占位页，仅 UDA 目录存在，无接口无表 |
| Link Simulation | 8.8% | 占位页，无 Runner、无表 |
| Test Application Factory | 8.8% | 占位页，无构建/产物能力 |
| Vulnerability Analysis | 7.0% | 占位页，无漏洞模型 |
| Tool Registry | 68.6% | 注册/查询/启停可用，缺统一执行引擎抽象与隔离试跑 |
| Evidence Center | 76.7% | 哈希校验 + 下载 + 报告可用；网络证据表未接 |
| Optimization Center | 11.7% | 占位页，无覆盖率/回归对比 |
| Blockchain & Wallet Security | 7.0% | 占位页，13 个裸 SQL 未纳管 |

**总体 47.6%**（59 项功能：31 达成 / 8 部分 / 20 未开始，0 告警）。该数字只由矩阵计算（`development-monitor` 的 `parse_matrix` 实测），**不来自文件数或页面数**。本轮新增的设备中心与限制中心属平台级能力，按既有口径记在矩阵基线段（不在九大子系统内），因此总数仍 59。

---

## 5. 阻塞项与风险（P0/P1）

| 级别 | 问题 | 影响 | 状态 |
| --- | --- | --- | --- |
| P0 | ~~`POST /tasks/{ref}/execute` 在 `async def` 中同步执行任务，阻塞事件循环~~ | — | **已修（Phase 1.4）**：改走线程池，并新增 `/execute-async`（202 + 后台线程 + 步骤轮询） |
| P0 | 仓库无 Git | 版本回溯、代码审计、监控 Git 区块、"提交后显示 Commit"验收项全部阻塞 | 未修（`git init` 需批准） |
| P1 | ~~`POST /analysis/runs` 遇畸形主机名（如 `http://.0.0.1:8020/`）抛 `UnicodeError` → ASGI 500~~ | 浏览器页内实测复现，非法输入把整个请求打挂 | **已修**：`resolve_host_ips` 捕获 `UnicodeError/OSError/ValueError`，`plan_analysis` 增加主机名合法性校验并改 422；补 2 条回归 |
| P1 | 地区级资产检索无外部测绘数据源（FOFA/Shodan/ZoomEye/图片反查一类） | 「地区」在方案分析与内容匹配里都只能记录或阻断，不能出资产 | 未修（是否接入、用谁的密钥/配额需用户拍板） |
| P2 | 出口代理无池化调度（`ip_lookup` 只做真实查询，不自动轮换） | 大规模多出口轮换需人工切换配置 | 未实现（代理池调度列入 A4 之后） |
| P2 | 内容任务同步执行（前端 120s 超时） | 大范围抓取会顶到超时，无队列/断点续跑 | 未实现（异步化列入 A9 前后） |
| P2 | 出口页「测试目标」只有提示文案，未做输入框 | 连通测试固定打默认目标，想改目标需走 API | 待补（前端表单项） |
| P2 | 网段级测绘依赖本机 Nmap | `/24` 输入只给方案不执行 | 未修（工具台账显示 Nmap not_installed） |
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

1. 按 `NEXT_DEVELOPMENT_ROADMAP.md` v4.0（S1–S20 + 攻方能力 A1–A11）：~~A2 环境连接与识别~~ **已完成被动识别层**；~~A3 第一层导入/审批~~ **已完成**；~~工具台账 + 只读探针（A3 第二层）~~ **已完成 32 条台账 + 5 条探针**；下一步 **A4 第二批真实扫描能力**（`network.port_surface` 已 available，补齐 `web.asset_enum`/`web.tech_fingerprint` 的 runner 与真实调用证据后再由 `planned` 转 `available`）→ **A9 攻击链编排**。
2. 与 A2/A9 可并行：**S5 执行节点与调度**；**S9 剩余**（全局控制栏组件、其余 16 页写入口按角色收敛、`/admin/system` 顶部条）。
3. 用户批准后 `git init` + 首次基线提交，解除 Git 阻塞。
4. 收尾项：`authz_runner` 输出脱敏、前端接入 `/steps` 与 `/execute-async`、工具导入的隔离试跑、能力中心/工具导入两个前端页面。
5. **产品内部 AI 属 S20 之后的可选扩展**，不得成为平台运行的必要条件；开发期本地 AI 只是外部工具。



