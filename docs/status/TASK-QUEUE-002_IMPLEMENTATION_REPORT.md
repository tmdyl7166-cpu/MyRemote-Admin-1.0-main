# TASK-QUEUE-002 实施报告：多节点能力派发 + 执行代次栅栏（0032 / worker-agent）

- 批次：Phase 3 第三批（TASK-QUEUE-002）
- 日期：2026-12-26
- 分支：`main`（**未提交任何改动**）；基线提交 `3ab023be`（含 TASK-QUEUE-001 的 80 个文件，已 push）
- 迁移：`0031_task_queue_workers` → **`0032_node_dispatch_generation`（真实库已升级，升级前备份 `test_database.db.bak-20261226010645`）**
- 阶段状态：**TESTED**（专项测试 29 项、后端全量 507 passed、真实 HTTP 探针 35/35、前端 tsc/专项/full vitest/build 全通过、真实库迁移 + 生成器全部有实测证据）；**未** `PRODUCTION_ACCEPTED`：尚未由实际操作者在正式授权环境走查页面并签收

## 一、审计结果（改动前的真实状态）

0031 交付了持久化队列与 Worker 台账，但只解决"谁来领"，没解决"该派给谁"和"旧执行者会不会覆盖新结果"。逐项核对后的真实缺口：

1. **Worker 没有能力描述**：`workers` 只有 `capability_tags`（自由文本标签）。任务无法表达"需要 Linux / 需要 x86_64 / 需要 curl / 需要 2GB 内存"，调度器也无从判断。
2. **派发条件只看"能不能领"**：`claim_job` 只检查 Worker 在线、并发未满、条目 QUEUED。任何在线 Worker 都能领任何任务——Windows 节点会领走只该在 Linux 跑的任务。
3. **领取没有代次**：`TaskQueue` 无 `generation`。租约过期重排后，旧 Worker 只要还拿着旧 `lease_token`，`finish_job` 就可能把新执行者的条目改成自己的结果（租约窗口内的"双写"）。数据库层面没有栅栏。
4. **重排没断开旧执行者**：`release_expired` 把条目改回 QUEUED 但保留 `worker_pk`/`started_at`，页面会显示"排队中 + 挂着旧 Worker"。
5. **排队取消留下僵尸任务**：`request_cancel` 对 QUEUED 条目只把条目改 CANCELLED，任务本身仍挂 QUEUED；下次启动 `reconcile_startup` 会把它当孤儿标 `UNKNOWN`（等于把"用户取消"记成"结果未知"）。
6. **租约巡检寄生在本机 Worker 线程里**（本批实测才暴露的架构级缺陷）：`LOCAL_WORKER_RUNTIME._sweep_loop` 每 20s 调 `release_expired`。设 `LOCAL_WORKER_ENABLED=false`（纯控制面 + 外部 Worker 的标准部署形态）后**没有任何进程扫过期租约**，外部 Worker 掉线会让条目永久停在 RUNNING。探针第 28 项因此真实 FAIL，随后按"修代码而不是放宽断言"处理。
7. **没有外部 Worker 部署物**：只有进程内 `LocalWorkerRuntime`。跨机部署无包、无配置、无重连、无协议文档。
8. **端点快照无法归类机器凭证**：`api_registry.infer_auth` 只认 JWT / device_token / public，新增的 Worker 协议端点会被判成 `unknown`（`test_developer_center` 断言 unknown==0 会真实失败）。

结论：本批必须把"能力"和"代次"变成数据模型与协议的一部分，并把租约巡检从 Worker 线程提升为控制面职责。

## 二、现有代码复用情况

| 复用对象 | 方式 |
| --- | --- |
| `task_queue` / `workers` / `worker_events`（0031） | 只**加列**，不新建队列表、不新建执行器、不新建 Worker 表 |
| `authz` / `scope_query` / `write_audit` / `RBAC_WRITE_PREFIXES` | 全部沿用；本批**不新增权限码**（permissions 仍 51、role_permissions 仍 105）；Worker 协议端点走 `X-Worker-Token`（机器凭证，无 JWT） |
| `policy_engine` | 未改：任务执行前仍过同一套策略闸门，探针中被拒即真实被拒 |
| `test_tasks` / `task_executions` / `task_events` | 队列条目仍只引用它们；新增 `queue_cancel` 事件沿用 `UNIFIED_STATUSES` 映射 |
| `execution_nodes`（0030） | Worker 可绑定 `node_pk`；节点 `disabled/draining` 时其 Worker 不领新任务 |
| `LocalWorkerRuntime` | 保留，改为每次启动重报本机自检能力，并把 `generation` 透传到 start/finish |
| 测试工厂 `backend/tests/factories.py` | 全部沿用，仅补 `TestTasks` 等导入 |

## 三、真正实现的功能

### 3.1 数据模型（0002 迁移内容见第五节）

- `task_queue`：`generation`（NOT NULL，默认 1）、`requirements`（JSON，可空=不限制）。
- `workers`：`os_name`、`arch`、`cpu_cores`、`memory_mb`、`declared_tools`、`runtime_versions`、`network_caps`、`environments`。

### 3.2 能力归一与匹配（`services/task_queue.py`）

- `REQUIREMENT_KEYS=("os","arch","tools","env_types","min_memory_mb")`；`CAPABILITY_LIST_KEYS=("declared_tools","network_caps","environments")`。
- `normalize_os_name` / `normalize_arch`：`windows|win|nt→windows`、`darwin|mac→macos`、`amd64|x86-64|x64→x86_64`、`aarch64→arm64`、`i386|i686→x86`（探针里 `Windows`/`AMD64` 归一为 `windows`/`x86_64` 已实测）。
- `normalize_requirements`：白名单键；`tools`/`env_types` 小写化后排序去重；`min_memory_mb` 非正整数直接丢弃；空结果返回 `None`（=不限制），避免"空 dict 也当限制"把任务饿死。
- `match_job_to_worker(job, worker) -> (bool, reason)`：无要求即匹配；有要求逐项比对 Worker **自报**能力，缺字段一律不匹配并给出中文原因（系统/架构/缺工具/环境/内存），不允许"缺字段当通过"。

### 3.3 领取与代次栅栏

- `claim_job`：先排除停用/排空的 Worker 与已绑定节点 `disabled/draining` 的 Worker，再判 `running_tasks >= max_concurrency`，取候选 50 条逐条 `match_job_to_worker`，命中后 `UPDATE ... WHERE status='QUEUED'` 并 `generation = generation + 1`（CAS，双 Worker 竞争只有一个 rowcount=1）。
- `start_job(..., generation)` / `finish_job(..., generation)`：代次不符抛 `InvalidLease`；`finish` 的 UPDATE 追加 `generation == generation`，即使并发也写不进。
- 诚实边界（写进 docstring）：代次栅栏解决**数据库写入**的互斥，**不能**让旧 Worker 的进程/网络副作用停下——那是 TASK-EXECUTION-004 的硬取消职责。本批不宣称"旧进程已停止"。

### 3.4 租约巡检升为控制面职责

- 新增 `worker_runtime.QueueSweeper` + `start_queue_sweeper()` / `stop_queue_sweeper()` / `queue_sweeper_status()`，随应用 lifespan 启停，**与 `LOCAL_WORKER_ENABLED` 无关**（`ENVIRONMENT=test` 不自动起，避免测试互相干扰）。
- `LocalWorkerRuntime._sweep_loop` 只保留心跳，不再扫租约（避免双巡检）。
- `release_expired` 重排分支新增 `worker_pk=None`、`started_at=None`，事件 payload 带 `previous_worker_ref` 与 `generation`。

### 3.5 取消收敛

- `request_cancel` 对 QUEUED 条目：条目 CANCELLED + 任务收敛 CANCELLED + 写 `queue_cancel` 任务事件。RUNNING/LEASED 仍只登记 `cancel_requested`（`effective=false`），不谎称已停止。

### 3.6 Worker 侧 HTTP 协议（4 个端点）

`POST /workers/{ref}/capabilities`、`POST /workers/{ref}/jobs/claim`、`POST /workers/{ref}/jobs/{job_ref}/start`、`POST /workers/{ref}/jobs/{job_ref}/finish`。全部 `X-Worker-Token`；claim 无人可领返回 **204**（空队列不是错误）；他 Worker 名下条目 **404**；代次不符 **409**；`finish` 只接受 `SUCCEEDED/FAILED/TIMEOUT`（不允许 Worker 直接写 CANCELLED/DEAD_LETTER）。

### 3.7 外部 Worker 部署包 `worker-agent/`（纯标准库，无第三方依赖）

`worker_agent/{config,client,capabilities,runner,main}.py` + `worker.yaml` + `scripts/run.sh` / `run.ps1` + `Dockerfile` + `README.md`。能力自检与后端同批 `PROBE_TOOLS`（`shutil.which` 命中才上报）；`http_probe` 执行器真实发 HTTP GET 并记录状态码/耗时/安全响应头；`echo` 只做协议自检并在 README 明确"不算测试结果"；409 视为"已被重新派发"并放弃该条目；SIGINT/SIGTERM 优雅退出。

### 3.8 端点快照的机器凭证归类

`api_registry` 新增 `worker_token` 分类（对外仍是 `DEVICE_TOKEN`），覆盖 `heartbeat` + 4 条协议端点。理由：这些端点有真实鉴权，标 `unknown` 会让"未知鉴权端点=0"的质量断言失效；标 `public` 更错。

### 3.9 前端

`/range/queue` 队列表新增「代次（G1/G2…）」「派发要求（要求标签，空显示"不限制"）」列；Worker 表新增「节点能力」（`os · arch · N 核 · XGB` + 工具/环境标签，未上报显示 warning「未上报」）。数据全部来自真实 API 字段，前端不补默认值。

## 四、修改和新增文件

新增（未提交）：

- `backend/alembic/versions/0032_node_dispatch_generation.py`
- `backend/tests/test_task_queue_dispatch.py`（16 用例）
- `scripts/audit/probe_queue002_api.py`（35 项真实探针）
- `worker-agent/`（`worker_agent/*.py`、`worker.yaml`、`requirements.txt`、`README.md`、`Dockerfile`、`.gitignore`、`scripts/run.sh`、`scripts/run.ps1`）
- `docs/status/TASK-QUEUE-002_IMPLEMENTATION_REPORT.md`（本文件）
- `docs/architecture/WORKER_DISTRIBUTED_ARCHITECTURE.md`

修改：

- `backend/db/models.py`（`Workers` +8 列、`TaskQueue` +`generation`/`requirements`）
- `backend/services/task_queue.py`（能力归一/匹配、代次、取消收敛、重排断开旧执行者、序列化字段、`__all__`）
- `backend/services/worker_runtime.py`（本机能力自检、`generation` 透传、`QueueSweeper`、巡检移出 Worker 线程）
- `backend/api/v1/task_queue.py`（能力上报 + claim/start/finish、请求模型、`Response` 导入）
- `backend/api/v1/tasks.py`（`QueueDispatchRequest`、`execute-async` 透传、202 响应带 `generation`/`requirements`）
- `backend/main.py`（lifespan 启动/停止 `queue_sweeper`）
- `backend/developer_center/registry/api_registry.py`（`worker_token` 分类）
- 基线同步：`test_migrations.py`、`test_execution_nodes.py`、`test_tool_health.py`、`test_tool_lifecycle.py`、`test_authz_rbac_isolation.py`、`test_project_profile.py`、`test_project_scope_extensions.py`（硬编码 `0031` head → `head_revision()`）、`test_developer_center.py`（213→217）、`test_task_queue.py`（升级目标动态取 head + 隔离夹具收敛取消任务）
- 前端：`frontend/src/services/taskQueue.ts`、`frontend/src/pages/TaskQueuePage.tsx`、`frontend/src/test/taskQueue.test.tsx`
- 生成器产物：`docs/api/api_inventory_snapshot.json`、`docs/api/02_API_INTERFACE_CATALOG.md`、`docs/api/03_PAGE_API_MAPPING.md`、`docs/architecture/DATABASE_SCHEMA.md`
- 状态文档：`docs/status/CURRENT_PROJECT_STATE.md`、`docs/status/FEATURE_ACCEPTANCE_MATRIX.md`、`docs/status/DEVELOPMENT_GAP_ANALYSIS.md`、`docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`、`docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`、`docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`

## 五、数据库和迁移

`0032_node_dispatch_generation`（`down_revision = "0031_task_queue_workers"`）：

- `task_queue.generation`：INTEGER NOT NULL `server_default='1'`。
- `task_queue.requirements`：JSON NULL。
- `workers`：`os_name`/`arch`（String 32）、`cpu_cores`/`memory_mb`（Integer）、`declared_tools`/`network_caps`/`environments`（JSON）、`runtime_versions`（JSON）。
- 幂等：每个加列前走 `_has_column()` 守卫；`downgrade()` 逆序删 8 列 + 2 列，不动 0030/0031 已有结构。

实测证据：

1. 独立库升级/降级/再升级 `var/tmp/mig0032_roundtrip.py` 四项全 PASS（新列存在 / `generation` 默认 1 且 `requirements` NULL / 降级到 0031 列消失 / 再升级成功）；同一路径也在 `test_task_queue_dispatch.py::test_migration_0032_roundtrip_on_isolated_database` 内固化。
2. **真实库**：`0031 → 0032` 已执行，自动备份 `test_database.db.bak-20261226010645`；`migrate verify` 返回 `database revision is at head: 0032_node_dispatch_generation`。
3. 迁移后结构核对（真实库）：`task_queue` 新列 `['generation','requirements']`；`workers` 8 列齐全；索引 `ix_task_queue_status`/`ix_task_queue_available_at`/`ix_task_queue_lease_expires_at`/`uq_task_queue_open_task`/`ix_workers_status`/`ix_workers_last_heartbeat_at` 均在。
4. 数据未丢：迁移前后 `test_tasks 3 / task_executions 2 / task_events 29 / evidence_records 4 / reports 1 / users 5` 完全一致。

## 六、API 变化

新增 4 条路径 / 4 个方法（OpenAPI 实测 `routes=217`、`openapi_paths=183`、`operations=217`）：

| 方法 | 路径 | 鉴权 |
| --- | --- | --- |
| POST | `/api/v1/workers/{worker_ref}/capabilities` | `X-Worker-Token`（401/422/200） |
| POST | `/api/v1/workers/{worker_ref}/jobs/claim` | `X-Worker-Token`（无人可领 204） |
| POST | `/api/v1/workers/{worker_ref}/jobs/{job_ref}/start` | `X-Worker-Token`（代次不符 409） |
| POST | `/api/v1/workers/{worker_ref}/jobs/{job_ref}/finish` | `X-Worker-Token`（代次不符 409；只收 SUCCEEDED/FAILED/TIMEOUT） |

语义扩展：

- `POST /tasks/{task_id}/execute-async` 接受可选 body：`{requirements, priority, max_attempts}`；202 响应的 `job` 块新增 `generation`、`requirements`（探针实测 `generation=1`、`requirements={}`）。
- `GET /task-queue/jobs` / `GET /task-queue/jobs/{ref}`：条目新增 `generation`、`requirements`。
- `GET /workers` / `GET /workers/{ref}`：Worker 新增 8 个能力字段 + `capabilities_reported`。

隔离与审计：Worker 协议端点用令牌自证身份，不返回他人条目（404）；能力上报写审计 `worker.capabilities`（探针实测审计表出现该 action）。

## 七、前端变化

- `/range/queue` 队列表：新增「代次」「派发要求」列；派发要求按 `key=value` 展示，数组用 `/` 连接，无要求显示"不限制"（不显示空白/未知）。
- Worker 表：新增「节点能力」列（`windows · x86_64 · 6 核 · 10GB` + 工具/环境标签）；`capabilities_reported=false` 时明确显示「未上报」，不假装具备。
- 无新增导航项（页面沿用 0031 的 `/range/queue`），不重复建第二个队列/Worker 页面。

## 八、真实工具调用结果

`scripts/audit/probe_queue002_api.py`：**35/35 PASS**（副本库 → 0032 → `LOCAL_WORKER_ENABLED=false` 启 uvicorn:8017 → **真实拉起 `python -m worker_agent` 子进程**）。日志 `var/tmp/probe_queue002.log`。

关键真实证据：

| 检查 | 实测值 |
| --- | --- |
| 无 Worker 时保持真实 QUEUED | `{'status': 'QUEUED', 'worker': None}` |
| 能力归一 | `{'os': 'windows', 'arch': 'x86_64'}`（输入 `Windows`/`AMD64`） |
| 能力上报鉴权 | 缺令牌 401 / 错令牌 401 / 空体 422 / 正确 200 |
| 外部 Worker 真领真跑 | 条目 `SUCCEEDED`，`worker_ref=WRK-…`（不是服务端本地 Worker） |
| 生成代次 | 领取后 `generation=2` |
| 本机自检能力 | `windows / x86_64 / 6 核 / 10017MB / [git, curl, nslookup]` |
| 能力不匹配 | 任务持续 `QUEUED`、`generation` 仍 1、无 worker |
| 旧代次 start | **409** `队列条目 JOB-… 已进入第 5 代，旧代次 4 不得启动` |
| 旧代次 finish | **409** `… 已进入第 5 代，旧代次 4 的结果被拒绝` |
| 被拒后条目未被改写 | 仍 `LEASED` / `generation=5` |
| 租约过期巡检 | `{'status': 'QUEUED', 'generation': 5, 'worker': None}`（旧执行者被断开） |
| 排队取消 | `effective=true` → 任务 `CANCELLED` |
| 审计 | 出现 `worker.capabilities` |
| 外部 Worker 进程 | 探针结束时仍存活（未崩溃退出） |

补充：代次栅栏的两条 409 是**用真实 `lease_token` + 旧 `generation`** 打出来的，拒绝原因文本就是代次本身；不是"状态不对""令牌不对"造成的伪通过（这一点在首轮探针里是弱证据，已按"修证据而不是改断言"重做）。

## 九、测试命令

```powershell
cd D:\D\MyRemote-Admin-1.0-main; $env:PYTHONPATH="."

# 队列专项（两个文件）
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_task_queue.py -q -p no:cacheprovider
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_task_queue_dispatch.py -q -p no:cacheprovider

# 后端全量
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider

# 真实 HTTP 探针（副本库，不触碰真实库）
.\backend\venv\Scripts\python.exe scripts\audit\probe_queue002_api.py

# 前端
cd frontend; npx tsc --noEmit; npx vitest run src/test/taskQueue.test.tsx; npx vitest run --maxWorkers=1; npm run build

# 真实库迁移 + 生成器
cd ..; .\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade; .\backend\venv\Scripts\python.exe -m backend.db.migrate verify
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_docs.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_database_schema_doc.py
.\backend\venv\Scripts\python.exe scripts\audit\phase0_facts.py
```

## 十、真实运行结果

| 项 | 结果 |
| --- | --- |
| `test_task_queue.py`（001 基线，含基线同步修正） | **13 passed** |
| `test_task_queue_dispatch.py`（002 专项） | **16 passed** |
| 后端全量 | **507 passed / 0 failed / 551.71s**（001 基线 491 + 16 专项） |
| 真实 HTTP 探针 | **35/35 PASS** |
| 前端 `tsc --noEmit` | 通过（0 error） |
| 前端专项 `taskQueue.test.tsx` | **6 passed**（原 3 + 新增 3） |
| 前端全量 vitest（`npx vitest run --maxWorkers=1`） | **18 files / 110 tests passed / 0 failed / 872.38s**（001 基线 107 + 队列页新增 3） |
| `npm run build` | **通过，27.36s**（`TaskQueuePage-9LDV-0-f.js 17.40 kB`；最大包 `vendor-antd 601.86 kB / gzip 164.99 kB`，与 001 基线同级，500 kB 警告为历史既有） |
| 真实库迁移 | `0032_node_dispatch_generation`，`verify` 通过，备份 `test_database.db.bak-20261226010645` |
| 生成器 | `routes=217 / openapi_paths=183 / operations=217 / tables=56 / pages=49`；`217 endpoints in 30 modules`；`49 pages, missing 0, uncalled 41, no-service 11`；`tables 56 orm 54 rev 0032_node_dispatch_generation` |

## 十一、失败项目与修正记录

| 失败 | 归因 | 处理 |
| --- | --- | --- |
| 后端全量首轮 13 failed | 0032 让 head 前移：7 个测试文件硬编码 `0031_task_queue_workers`；`test_developer_center` 断言 213 端点 | 全部改为 `head_revision()` 动态取 + 213→217 并注明 0032 的 4 条协议端点。**不是**改测试预期掩盖缺陷，是基线同步 |
| `test_developer_center` 二轮 `unknown auth_kind == 4` | 新增协议端点被 `infer_auth` 判成 unknown | 在注册表新增 `worker_token` 分类（对外 DEVICE_TOKEN），不是把断言放宽成 `<=4` |
| 探针第 28 项「租约过期被巡检重排」FAIL（34/35） | **真实缺陷**：巡检寄生在 `LocalWorkerRuntime`，`LOCAL_WORKER_ENABLED=false` 时无人巡检 | 新增进程级 `QueueSweeper` 随 lifespan 启停 + 单测 `test_control_plane_sweeper_requeues_expired_lease_without_local_worker`；探针改严格判定（必须 QUEUED 无 worker 或代次递增）后 35/35 |
| 探针首版 fencing 检查"假通过" | 条目已被领取完成，409 来自状态冲突而非代次 | 改为构造 `LEASED + generation=5 + 真实 lease_token`，用旧代次打，并断言 detail 含"第 5 代" |
| `test_task_queue.py` 迁移用例失败 | 硬编码 HEAD 常量与 `head_revision()` 冲突 | 升级目标改动态取；隔离夹具补"取消遗留条目时同步收敛任务状态" |

## 十二、未落地部分（明确标注，不冒领）

- **`/range/nodes` 独立节点中心页面**：本批只在 `/range/queue` 增列，节点中心的完整形态（节点/工具版本/执行历史/令牌轮换聚合页）未做。
- **派发策略只实现"能力匹配 + 拉取式 least-loaded"**：`Round Robin`、`Preferred Node`、`Manual Assignment`（管理员指定节点/能力/环境）未实现。当前模型是 Worker 主动轮询领取，忙的 Worker 不轮询，天然 least-loaded；但"管理员强制指定节点"没有入口。
- **旧执行进程的生命周期控制**：代次栅栏只保证结果写不进，**不能**终止旧进程/回收其网络副作用（TASK-EXECUTION-004 硬取消范围）。
- **跨项目 Worker/节点可见性**：Worker 台账沿用 `node.read`/`node.manage` 的既有口径（全局运维视角），未做按项目的 Worker 隔离；任务的跨项目隔离仍由 `task_queue.campaign_id` + `scope_query` 保证（001 已测）。
- **PostgreSQL 实际迁移与索引验证**：本机无 PostgreSQL 实例，`0032` 的 PostgreSQL 分支（`postgresql_where` 等）与索引未在真库验证——**未通过**，不能算 TESTED。
- 工具状态机与真实工具接入（TASK-TOOL-001）、工作流引擎（TASK-WORKFLOW-001）、执行控制增强（TASK-EXECUTION-004）未开始。

## 十三、依赖外部条件

- 无新增第三方 Python 依赖（`worker-agent` 纯标准库；后端未加包）。
- 跨机部署需要第二台机器或容器运行时（本机 Docker 未安装，`worker-agent/Dockerfile` 未在真容器构建验证）。
- 真实工具能力（nmap/zap 等）本机 NOT_FOUND，`declared_tools` 因此只报 `git/curl/nslookup`——这是诚实结果，不是缺陷。

## 十四、文档更新

- 新增本报告 + `docs/architecture/WORKER_DISTRIBUTED_ARCHITECTURE.md`。
- `docs/status/CURRENT_PROJECT_STATE.md`：追加 §0-H（0032 口径：迁移、端点 217、paths 183、表 56、测试基线 507）。
- `docs/status/FEATURE_ACCEPTANCE_MATRIX.md`：新增 §4.8「多节点能力派发与执行代次」并更新记录。
- `docs/status/DEVELOPMENT_GAP_ANALYSIS.md`：关闭"节点能力派发 / 租约代次 / 外部 Worker 包"，新增"节点中心页 / 派发策略 / PostgreSQL 实测"三条差距。
- `docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`：Phase 3 进度（001 ✅、002 ✅ 待提交、TOOL-001 起未开始）。
- `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`：`task_queue.generation/requirements`、`workers` 8 列字段字典。
- `docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`：4 条 Worker 协议端点。
- 生成器产物已重跑（`api_inventory_snapshot.json`、`02`、`03`、`DATABASE_SCHEMA.md`）。

## 十五、回滚与风险

- **回滚**：`alembic.command.downgrade(build_alembic_config(url), "0031_task_queue_workers")` 会删 10 列（不动数据行）；真实库升级前备份 `test_database.db.bak-20261226010645` 可直接回退。
- **行为变化风险**：
  1. `claim_job` 现在会因能力不匹配跳过任务——若线上 Worker 从未上报能力（`capabilities_reported=false`），**带 requirements 的任务将永远 QUEUED**。这是刻意行为（不猜能力），但需要在页面上能看出"为什么不派"（当前靠"派发要求"列 + Worker"未上报"提示）。
  2. 巡检移到控制面后，每 20s 会扫一次 `LEASED/RUNNING` 过期条目；大表下需关注索引 `ix_task_queue_lease_expires_at`（已存在）。
  3. Worker 协议端点 204 语义（无任务）与 404（非本人条目）必须被客户端区分，`worker-agent` 已按此实现。
- **数据风险**：`requirements` 为 JSON 列，SQLite 下无 schema 约束，非法值靠 `normalize_requirements` 在写入时清洗（越权直写数据库可绕过，属运维边界）。
- **已知不一致**：`api_registry` 新增 `worker_token` 后，`api_endpoints.auth_kind` 的历史行会在下次启动快照时被重算（changed>0 一次），属预期。

## 阶段状态

**TESTED** —— 迁移（独立库往返 + 真实库升级 + 数据完整性）、能力匹配与代次栅栏（16 专项用例）、控制面巡检（单测 + 探针）、外部 Worker 真实执行（35/35 探针）、后端全量 507 passed、前端 tsc/专项/full vitest/build、生成器全部有实测证据。
**不声称 PRODUCTION_ACCEPTED**：尚未由实际操作者在正式授权环境完成页面走查与签收；PostgreSQL 分支未实测；`/range/nodes` 与派发策略未实现。
