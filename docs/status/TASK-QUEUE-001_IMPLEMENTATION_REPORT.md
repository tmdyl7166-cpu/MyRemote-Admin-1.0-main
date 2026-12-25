# TASK-QUEUE-001 实施报告：持久化任务队列 + Worker 注册心跳（task_queue / workers / worker_events）

- 批次：Phase 3 第二批
- 日期：2026-12-25
- 分支：`main`（未提交任何改动）；基线提交 `790ffb83`
- 迁移：`0030_execution_nodes` → **`0031_task_queue_workers`（真实库已升级，升级前备份 `test_database.db.bak-20261225235735`）**
- 阶段状态：**TESTED**（专项测试 + 真实 HTTP 探针 47/47 + 后端全量 + 前端 tsc/vitest/build 均通过；**未**进入 PRODUCTION_ACCEPTED：尚未在正式授权环境由实际操作者验收）

## 一、审计结果（改动前的真实状态）

1. 旧异步执行是**进程内**实现：`backend/services/execution_runner.py` 用 `ThreadPoolExecutor(4)` + 进程内 `set` 记录活跃任务，队列不落库。
2. 更严重的是启动收敛逻辑：`reconcile_stale_executions()` 在进程启动时把**所有** `QUEUED/RUNNING` 执行一律标为 `UNKNOWN` —— 进程重启等于**丢弃排队任务**，且没有任何"谁在执行"的台账。
3. 没有 Worker 概念：无注册、无心跳、无并发上限、无租约、无重试退避、无死信。多进程/多机部署时会出现同一任务被重复执行或永远不执行。
4. `task_events.status` 只接受 `UNIFIED_STATUSES`（PLANNED/APPROVED/ATTEMPTED/EXECUTED/DETECTED/BLOCKED/RECEIVED/FAILED/UNKNOWN/SUBMITTED/REJECTED/CANCELLED/PAUSED/QUEUED/RUNNING/PARTIAL），队列内部状态不能直接写入事件表。
5. 真实库当时停在 `0030`；`task_queue`/`workers`/`worker_events` 三张表不存在。

结论：必须把"执行请求 → 排队 → 领取 → 续租 → 执行 → 回写"变成数据库驱动，否则 Phase 3 后续（节点调度、分布式 Worker、取消/超时/重试）没有承载物。

## 二、现有代码复用情况

| 复用对象 | 方式 |
| --- | --- |
| `test_tasks` / `test_campaigns` | `task_queue.task_id` → `test_tasks.id` CASCADE，`campaign_id` → `test_campaigns.id` CASCADE，项目隔离沿用既有 `campaign_id` 口径 |
| `task_events` | 入队/领取/开始/结束事件继续写 `task_events`，事件名保持 `execution_queued` 等既有语义，新增 `TASK_EVENT_STATUS_MAP` 把队列状态映射到 `UNIFIED_STATUSES` |
| `task_executions` | 执行仍走既有 `executor`，`execution_id` 从最新 `task_executions` 行取出，不新建结果表 |
| `execution_nodes`（0030） | Worker 可绑定 `node_pk`（SET NULL），节点台账与 Worker 台账分离，不重复建设 |
| `authz` / `scope_query` / `write_audit` / `RBAC_WRITE_PREFIXES` | 全部沿用；本批**不新增权限码**（队列读用 `task.read`，取消/重试用 `task.update`，Worker 台账用 `node.read`/`node.manage`），因此 permissions 仍 51、role_permissions 仍 105 |
| `policy_engine` | 未改：任务执行前仍过同一套策略闸门（本批探针中被拒绝即为真实拒绝） |

## 三、真正实现的功能

1. **持久化队列**：`task_queue` 一行 = 一次执行请求；`job_ref` 唯一；部分唯一索引 `uq_task_queue_open_task` 保证同一任务同时只有一条未结束条目（SQLite 与 PostgreSQL 双 `WHERE`）。
2. **CAS 领取**：`claim_job` 用 `UPDATE ... WHERE status='QUEUED'` + `rowcount` 判定，天然防双领；领取即 `LEASED` + 租约到期时间 + `worker_pk`。
3. **租约与巡检**：`renew_lease` 续租；`release_expired` 先重排过期租约（`RETRY_BACKOFF_SECONDS=30`），超过 `max_attempts` 进 `DEAD_LETTER`。
4. **取消两种语义**：`QUEUED` 立即 `CANCELLED` 且 `effective=true`；`RUNNING/LEASED` 只登记 `cancel_requested`（`effective=false`），执行结束后按请求记 `CANCELLED` 并说明"本轮结果已产生"。**不谎称已中断。**
5. **重试**：`retry_job` 保留 `attempt` 计数，仅对非未结束条目开放。
6. **Worker 台账**：注册（明文令牌只返回一次，库里只存 `sha256` + 末 6 位提示）、心跳（`X-Worker-Token`，无 JWT）、能力标签、并发上限、`configured_status`（人工）与 `status`（自报/计算）分离；**online 只能由心跳产生**，人工只能设 offline/draining/disabled；令牌轮换旧令牌立即失效。
7. **启动收敛修正**：`worker_runtime.reconcile_startup()` 改为"先按租约重排，只把**没有队列条目的孤儿任务**标 `UNKNOWN`"，排队任务不再因重启丢失；`reconcile_stale_executions()` 保留为兜底函数（既有测试直接调用它）。
8. **执行链改造**：`POST /tasks/{task_id}/execute-async` 改为入队（`mode="queued"`，返回 `job{job_ref,status,priority,attempt,max_attempts}` 与 `poll{job,steps,executions}`），重复提交返回 409；`execution_runner.py` 重写为兼容层，保留 `is_task_active` / `submit_task_execution` / `reconcile_stale_executions` / `create_queued_event` 签名。
9. **本地 Worker 运行时**：`LocalWorkerRuntime`（1 个 Worker 行 + N 领取线程 + 1 巡检线程），`LOCAL_WORKER_ENABLED=True` 时随应用 lifespan 启停；`ENVIRONMENT=test` 不自动启动，避免测试互相抢队列。诚实边界写进 docstring：无法中断已在跑的进程内调用；超时是**事后判定**。
10. **前端**：新增 `/range/queue`（任务队列与 Worker）真实页面，队列条目（尝试次数、租约过期、取消请求、失败原因）、Worker 台账（在线计算、并发占用、令牌摘要）、取消/重试/停用/轮换令牌全部走真实 API。

## 四、修改和新增文件

新增：

- `backend/alembic/versions/0031_task_queue_workers.py`
- `backend/services/task_queue.py`
- `backend/services/worker_runtime.py`
- `backend/api/v1/task_queue.py`（`router` = `/task-queue`，`workers_router` = `/workers`）
- `backend/tests/test_task_queue.py`
- `scripts/audit/probe_queue001_api.py`
- `frontend/src/services/taskQueue.ts`
- `frontend/src/pages/TaskQueuePage.tsx`
- `frontend/src/test/taskQueue.test.tsx`
- 本报告

修改：

- `backend/db/models.py`（`Workers` / `WorkerEvents` / `TaskQueue`，`text` 导入）
- `backend/services/execution_runner.py`（重写为队列兼容层）
- `backend/api/v1/tasks.py`（`/execute-async` 走队列）
- `backend/main.py`（注册路由、`RBAC_WRITE_PREFIXES` 加两条前缀、lifespan 收敛 + 本地 Worker 启停）
- `backend/core/config.py`（`LOCAL_WORKER_ENABLED`、`LOCAL_WORKER_CONCURRENCY`）
- `backend/tests/test_task_steps.py`（异步用例改为显式起 Worker 并断言 `queued`）
- 基线同步：`test_migrations.py`（HEAD=0031 + 三表）、`test_developer_center.py`（端点 200→213）、`test_execution_nodes.py`、`test_tool_health.py`、`test_authz_rbac_isolation.py`、`test_project_profile.py`、`test_project_scope_extensions.py`、`test_tool_lifecycle.py`（revision 串）
- 前端：`frontend/src/config/navigation.tsx`（`range-queue`）、`frontend/src/router/index.tsx`（`range/queue`）
- 生成器产物：`docs/api/api_inventory_snapshot.json`、`docs/api/02`、`docs/api/03`、`docs/architecture/DATABASE_SCHEMA.md`、`docs/status/phase0_facts.json`

## 五、数据库和迁移

- 新增三表：`workers`、`worker_events`、`task_queue`（外键→`test_tasks` CASCADE、`test_campaigns` CASCADE、`execution_nodes` SET NULL；`created_by`/`requested_by` → `users` SET NULL）。
- 索引：`ix_task_queue_status_available`、`ix_task_queue_task`、`ix_task_queue_campaign`、`ix_task_queue_worker`；部分唯一索引 `uq_task_queue_open_task`（`status IN ('QUEUED','LEASED','RUNNING')`）。
- 幂等：`_has_table()` 守卫，重复升级不报错；`downgrade()` 逆序删索引再删表，不带走 0030 表。
- 已实测：独立临时库升级/降级往返；部分唯一索引真实拦截"同一任务两条未结束条目"；终态后可再入队；降级后再升级幂等。
- 真实库：`0030 → 0031` 已执行，`migrate verify` 通过，升级前已自动备份。

## 六、API 变化

新增 12 条路径 / 13 个方法（OpenAPI 已核实）：

| 方法 | 路径 | 权限 |
| --- | --- | --- |
| GET | `/api/v1/task-queue/summary` | `task.read` |
| GET | `/api/v1/task-queue/jobs` | `task.read` |
| GET | `/api/v1/task-queue/jobs/{job_ref}` | `task.read` |
| POST | `/api/v1/task-queue/jobs/{job_ref}/cancel` | `task.update` |
| POST | `/api/v1/task-queue/jobs/{job_ref}/retry` | `task.update` |
| GET | `/api/v1/workers/summary` | `node.read` |
| GET | `/api/v1/workers` | `node.read` |
| POST | `/api/v1/workers` | `node.manage` |
| GET | `/api/v1/workers/{worker_ref}` | `node.read` |
| GET | `/api/v1/workers/{worker_ref}/events` | `node.read` |
| POST | `/api/v1/workers/{worker_ref}/heartbeat` | `X-Worker-Token`（无 JWT） |
| POST | `/api/v1/workers/{worker_ref}/status` | `node.manage` |
| POST | `/api/v1/workers/{worker_ref}/rotate-token` | `node.manage` |

隔离：所有读路径走 `ctx.scope_query(..., TaskQueue.campaign_id)`，不可见一律 **404**（不泄露存在性）；写操作全部 `write_audit`（`task_queue.cancel`/`task_queue.retry`/`worker.register`/`worker.status`/`worker.rotate_token`）。

`POST /tasks/{task_id}/execute-async` 语义变化：响应由"内存异步已提交"变为 `mode="queued"` + `job_ref`；已有未结束条目或状态非 APPROVED 时 409，`detail` 说明原因。

## 七、前端变化

- 新增页面 `/range/queue`"任务队列与 Worker"（导航：05 远程靶场 › 执行）：队列汇总卡（总数/排队/执行中/租约过期/死信/Worker 在线）、队列条目表（状态、优先级、尝试次数、Worker、时间、失败原因）、取消/重试（确认弹窗说明 RUNNING 只登记请求）、Worker 台账（状态与心跳年龄、并发占用、令牌摘要、停用/排空/置离线/轮换令牌）、条目与 Worker 详情抽屉（含未结束条目与历史）。
- 空队列显示明确空态文案，不显示"成功"；后端错误原样展示。
- 导航项与路由同步登记；`tsc --noEmit`、`vitest`（3 passed）、`npm run build` 通过。

## 八、工具调用结果（真实）

- 真实 HTTP 探针 `scripts/audit/probe_queue001_api.py`：**47/47 PASS**（副本库 + uvicorn 8016 + 真实 JWT + 真实 Worker 令牌）。
  关键证据：启动时自动注册的本地 Worker 出现在 `/workers`；注册返回明文令牌一次且库里只有 sha256；旧令牌轮换后 401、新令牌 200；`POST /execute-async` 返回 202 + `job_ref`；Worker 真实领取 → 真实执行 → 策略/执行结果写回（本次任务真实执行结果为 `failed`，`task_executions` 产生 `EXE-0B8CE8F91C66`，条目如实记 `FAILED`，任务状态 `FAILED`）；排队条目取消 `effective=true` → `CANCELLED`；项目 B 成员列表空、详情 404、取消 404；审计记录四项 action。
- 本批**未新增外部工具调用**（Git/nm 等适配器属 Phase 2 未完成部分，本批不涉及）。

## 九、测试命令

```powershell
# 后端专项
cd D:\D\MyRemote-Admin-1.0-main; $env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_task_queue.py -q

# 受影响基线
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_migrations.py backend\tests\test_developer_center.py backend\tests\test_execution_nodes.py backend\tests\test_tool_health.py backend\tests\test_task_steps.py -q

# 后端全量
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider

# 真实 HTTP（副本库，不触碰真实库）
.\backend\venv\Scripts\python.exe scripts\audit\probe_queue001_api.py

# 前端
cd frontend; npx tsc --noEmit; npx vitest run --maxWorkers=1; npm run build

# 真实库迁移
cd ..; .\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade; .\backend\venv\Scripts\python.exe -m backend.db.migrate verify
```

## 十、真实运行结果

| 项 | 结果 |
| --- | --- |
| `test_task_queue.py` | 13 passed |
| 受影响基线（migrations/developer_center/execution_nodes/tool_health） | 39 passed |
| `test_task_steps.py` | 4 passed |
| 后端全量 | **491 passed / 0 failed / 579.61s**（上轮 478 + 13 专项） |
| 真实 HTTP 探针 | **47/47 PASS** |
| 前端 `tsc --noEmit` | 通过（0 error） |
| 前端专项 `taskQueue.test.tsx` | 3 passed |
| 前端全量 vitest | **107 passed / 18 files / 916.68s**（上轮 104/17 + 3 专项） |
| `npm run build` | 通过（29.08s，产出含 `TaskQueuePage-*.js`） |
| 真实库迁移 | `0031_task_queue_workers`，`verify` 通过 |
| 生成器 | routes=213 / paths=179 / tables=56 / pages=49 / permissions=51 / role_permissions=105 |

1. 后端全量：`491 passed, 29 warnings in 579.61s`（日志 `var/tmp/full_backend_queue001.log`）。
2. 前端全量：`Test Files 18 passed (18) / Tests 107 passed (107) / Duration 916.68s`（日志 `var/tmp/full_frontend_queue001.log`）。

## 十一、失败项目

1. 探针首轮 41/47，修正后 46/47，最终 47/47。失败原因与修正：
   - `worker_to_dict` 的 `token_hint` 未加 `…` 前缀（与节点口径不一致）→ 已统一为 `…`+末 6 位（产品代码修正，非放宽断言）。
   - 副本库环境不满足策略闸门（`isolation_evidence` 需 `passed=true` 且 `execution_node` 与配置一致）→ 探针改为真实写入完整隔离证据，执行由真实 Runner 打真实目标；执行结果 `failed` 如实入库。
   - `OpenAPI` 相对路径请求失败 → 改绝对 URL。
2. 观察到的**真实业务失败**（非缺陷，是诚实行为）：本地目标无监听 → 执行 `failed` → 条目 `FAILED`、任务 `FAILED`，未谎报成功。

## 十二、未落地部分

- **分布式 Worker**：目前只有本机 Worker 运行时（单机多线程）；跨机 Worker 靠 `X-Worker-Token` + 心跳已具备接入条件，但**没有独立 Worker 部署包/容器**，也没有节点级调度（把任务派给指定节点）。→ Phase 3 剩余批次。
- **执行中硬取消**：进程内调用无法中途打断，取消只在步骤边界与结束后生效（已写入 docstring 与页面提示）。
- **超时**：事后判定，不打断进程。
- **工作流编排**（顺序/条件/依赖/审批节点/版本）未做。
- **三级模式参数驱动执行器**（并发、步骤数、预算、运行时间、证据留存）仍未完全落到队列层。
- `tool_installations` / `tool_execution_records` 等 Phase 2 剩余表与适配器未做。
- Phase 4–12 全部未起步。

## 十三、依赖外部条件

- 无新增外部依赖。本批全部能力在本机可跑通。
- 后续分布式 Worker 需要：允许部署第二台执行机（或容器）；否则只能标 `CONFIG_REQUIRED`。

## 十四、文档更新

- 新增本报告。
- `docs/status/CURRENT_PROJECT_STATE.md`：更新 head 迁移、表数（56）、端点（213）、paths（179）、pages（49）、测试基线，并追加 §0-G。
- `docs/status/FEATURE_ACCEPTANCE_MATRIX.md`：新增 §4.7「任务队列与 Worker」并更新记录。
- `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`：新增 `task_queue` / `workers` / `worker_events` 字段字典。
- `docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`：新增 13 个端点与时点。
- `docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`：Phase 3 拆分（已完成/剩余）。
- `docs/status/DEVELOPMENT_GAP_ANALYSIS.md`：队列缺口关闭说明。
- 生成器产物已重跑（API 快照、02、03、DATABASE_SCHEMA、phase0_facts）。

## 十五、回滚与风险

- **回滚**：`.\\backend\\venv\\Scripts\\python.exe -m backend.db.migrate` 不支持降级参数时，用 `alembic.command.downgrade(build_alembic_config(url), "0030_execution_nodes")`；降级只删三张新表，不动既有表。真实库升级前备份 `test_database.db.bak-20261225235735`。
- **行为变化风险**：`/execute-async` 从"立即提交内存线程"变为"入队等 Worker"。若 `LOCAL_WORKER_ENABLED=false` 且没有外部 Worker，任务会一直 `QUEUED`（真实、可见，不丢）。这是刻意的诚实降级，已写入配置注释。
- **数据风险**：`task_queue.task_id` CASCADE 删除任务会连带删队列条目（预期）；`uq_task_queue_open_task` 依赖 SQLite 部分索引，PostgreSQL 分支已同步给出 `postgresql_where`，但**未在 PostgreSQL 上实测**（当前项目只用 SQLite）。
- **已知不一致**：`worker_to_dict` 的 `token_hint` 加了 `…` 前缀，若有外部脚本读原值需同步调整（仓内无此脚本）。

## 阶段状态

**TESTED** —— 代码、迁移、API、前端、专项测试、真实 HTTP 探针（47/47）、后端全量、前端 tsc/vitest/build、真实库迁移与生成器全部有实测证据；`PRODUCTION_ACCEPTED` 需在正式环境由实际操作者走查 `/range/queue` 后才能声明，故本批不声称生产验收。
