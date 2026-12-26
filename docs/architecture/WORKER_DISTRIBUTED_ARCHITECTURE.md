# Worker 分布式执行架构（TASK-QUEUE-001 / 002 已实现部分）

> 本文只描述**当前代码里真实存在并能跑通**的机制，以及明确的边界。
> 未实现的东西统一列在最后一节，不写成"设计中"来暗示已完成。

## 1. 角色划分

| 角色 | 代码位置 | 职责 |
| --- | --- | --- |
| 控制面（API 进程） | `backend/main.py`、`backend/api/v1/task_queue.py` | 入队、台账、能力匹配、代次栅栅、审计、租约巡检 |
| 队列服务层 | `backend/services/task_queue.py` | 唯一的状态机与 CAS 入口（不执行任何工具） |
| 执行者台账 | 表 `workers` / `worker_events` | 注册、令牌、心跳、能力、并发占用 |
| 进程内 Worker | `backend/services/worker_runtime.py::LocalWorkerRuntime` | 单机部署时的默认执行者（N 领取线程 + 1 心跳线程） |
| 外部 Worker | `worker-agent/`（纯标准库） | 跨机/容器部署，走 HTTP 协议领取与回传 |
| 执行器 | `backend/services/executor.py` | 真正执行工具/场景（被 Worker 调用，不直连 API 线程） |

关键约束：**队列服务层不执行工具**，执行只在 `executor.execute_task`；**API 请求线程不跑任意脚本**。

## 2. 数据模型（迁移 0031 + 0032）

`task_queue`（一行 = 一次执行请求）：

| 列 | 含义 |
| --- | --- |
| `job_ref` | 对外编号（`JOB-XXXXXXXX`），唯一 |
| `status` | `QUEUED / LEASED / RUNNING / SUCCEEDED / FAILED / TIMEOUT / CANCELLED / DEAD_LETTER` |
| `attempt` / `max_attempts` | 尝试次数与上限（重试计数列名是 `attempt`） |
| `priority` / `available_at` | 优先级与最早可领时间（退避用） |
| `lease_token` / `lease_expires_at` / `lease_seconds` | 租约三件套 |
| `worker_pk` | 当前有效执行者（重排时会被清空） |
| `generation` | **执行代次**：每次成功领取 +1，旧代次回写被拒 |
| `requirements` | 派发要求 JSON（`os/arch/tools/env_types/min_memory_mb`），空=不限制 |
| `cancel_requested` | 取消请求（RUNNING 时只是登记，不谎称已停止） |

`workers`：

| 列 | 含义 |
| --- | --- |
| `worker_ref` / `name` / `host` / `process_id` / `version` | 身份 |
| `token_hash` / `token_hint` / `token_rotated_at` | 令牌只存 `sha256` + 末 6 位提示，明文只在注册响应出现一次 |
| `configured_status` | 人工设置（`online/offline/draining/disabled`） |
| `status` | 计算值：`online` 只由心跳产生 |
| `last_heartbeat_at` / `heartbeat_age_seconds` | 心跳与年龄（`WORKER_HEARTBEAT_TIMEOUT_SECONDS=90`） |
| `max_concurrency` / `running_tasks` / `available_slots` | 并发预算 |
| `node_pk` | 可选绑定 `execution_nodes`（节点停用/排空则其 Worker 不领新任务） |
| `os_name/arch/cpu_cores/memory_mb/declared_tools/runtime_versions/network_caps/environments` | **0032 能力列**，全部由 Worker 本机自检上报 |

## 3. 生命周期

```
注册（管理员）──► 明文令牌一次 ──► Worker 落 worker.yaml
      │
      ├─ 能力上报 POST /workers/{ref}/capabilities
      ├─ 心跳     POST /workers/{ref}/heartbeat（15s）
      └─ 领取     POST /workers/{ref}/jobs/claim
                     │  CAS: UPDATE ... WHERE status='QUEUED' 且能力匹配
                     ▼
                  LEASED（generation+1，租约 300s）
                     │  POST .../jobs/{job_ref}/start（带 generation）
                     ▼
                  RUNNING（续租）
                     │  POST .../jobs/{job_ref}/finish（只收 SUCCEEDED/FAILED/TIMEOUT）
                     ▼
              终态 + task_events + task_executions
```

`claim` 的四种响应必须被客户端正确区分：**200 领到 / 204 暂时没有可领（不是错误）/ 404 该条目不属于本 Worker / 409 代次已过期（放弃，不要重试写回）**。

## 4. 能力匹配

1. 任务侧：`requirements` 只接受白名单键；`tools`/`env_types` 小写排序去重；`min_memory_mb` 非法值丢弃；空 dict 归一为 `None`（=不限制）。
2. Worker 侧：能力由本机自检（`platform` + `os.cpu_count` + 内存 + `shutil.which`）后上报；**取不到的字段不报**，缺失即视为不具备。
3. 匹配：`match_job_to_worker` 逐项比对，缺字段不匹配并给出中文原因。
4. 归一：`windows|win|nt`、`darwin|mac`、`amd64|x86-64|x64`、`aarch64`、`i686` 统一到固定值，避免"写法不同导致永不匹配"。

不匹配的任务**保持 QUEUED**（探针实测 generation 仍为 1），不会伪造成执行中。

## 5. 执行代次栅栏（fencing）

问题：租约过期后条目被重派给新 Worker，旧 Worker 若还在跑并回写，会把新执行者的结果覆盖。

做法：
- `generation` 在每次成功领取时 `+1`。
- `start_job` / `finish_job` 都要求传入本次领取时的 `generation`；不一致直接 `InvalidLease`。
- `finish` 的 `UPDATE ... WHERE generation = :generation` 让并发情况下也写不进。
- 事件与序列化（`job_to_dict`）都带 `generation`，页面与探针都能看到"这条是第几代"。

**边界（必须说清）**：代次只保证**数据库写入互斥**，不会让旧进程停下、也不会回收它已经对测试目标产生的网络副作用。这属于 TASK-EXECUTION-004 的硬取消范围。当前系统对"同一目标被两个执行者同时操作"的防护是"尽快重排 + 让新执行者重跑"，不是"物理隔离"。

## 6. 租约巡检是控制面职责

- `worker_runtime.QueueSweeper` 随应用 lifespan 起停，每 20s 调 `task_queue.release_expired`。
- 与 `LOCAL_WORKER_ENABLED` **无关**：纯控制面 + 外部 Worker 的部署形态同样会巡检。
- 重排动作：`status=QUEUED`、`worker_pk=None`、`started_at=None`、`available_at=now+退避(30s)`；超过 `max_attempts` 进 `DEAD_LETTER`。
- 为什么改：0031 时巡检寄生在 `LocalWorkerRuntime._sweep_loop`，关掉本机 Worker 就没人巡检，外部 Worker 掉线会让条目永久 RUNNING（由探针第 28 项真实暴露）。

## 7. 外部 Worker 部署包 `worker-agent/`

```
worker-agent/
  worker_agent/{config,client,capabilities,runner,main}.py   # 纯标准库
  worker.yaml                                                 # 令牌/控制面地址/并发/执行器
  scripts/run.sh, scripts/run.ps1                             # Linux / Windows 启动
  Dockerfile, .gitignore, requirements.txt, README.md
```

配置优先级：`worker.yaml` < 环境变量（`MR_CONTROL_PLANE_URL`/`MR_WORKER_REF`/`MR_WORKER_TOKEN`/`MR_MAX_CONCURRENCY`/`MR_EXECUTORS`…）。缺 `worker_ref`/`token` 直接启动失败，不做"默认令牌"。

执行器契约：`ExecutorResult(status, summary, detail, error, evidence_hint)`；
- `http_probe`：真实 HTTP GET，记录状态码/耗时/安全响应头；
- `echo`：仅协议自检，README 明确"不算测试结果"；
- 未知执行器：返回失败，不假装成功。

自检：`python -m worker_agent --print-capabilities` / `--once`（领一次就跑，用于排障）。

## 8. 与既有体系的关系

- 权限：Worker 协议端点用 `X-Worker-Token` 自证，不需要用户 JWT；管理动作（注册/停用/轮换令牌）仍走 `node.manage`。
- 项目隔离：任务的跨项目隔离仍由 `task_queue.campaign_id` + `scope_query` 保证（不可见一律 404）。
- 策略：执行前仍过 `policy_engine`（环境隔离证据等），Worker 不能绕过。
- 审计：`worker.register` / `worker.capabilities` / `worker.status` / `worker.rotate_token` / `task_queue.cancel` / `task_queue.retry`。
- 观测：每条协议端点会被 developer-center 端点快照登记为 `auth_kind=worker_token`（对外 `DEVICE_TOKEN`）。

## 9. 未实现（不得当成已具备）

1. `/range/nodes` 独立节点中心页面（当前只在 `/range/queue` 增列展示）。
2. `Round Robin` / `Preferred Node` / `Manual Assignment` 派发策略（当前是拉取式：Worker 主动轮询，忙则不轮询，天然 least-loaded）。
3. 执行进程级硬取消、超时终止、资源预算（TASK-EXECUTION-004）。
4. 按项目的 Worker/节点隔离（当前 Worker 台账是全局运维视角）。
5. PostgreSQL 上的迁移与索引实测（本机无实例）。
6. Docker 镜像真实构建验证（本机未装 Docker）。
7. 工具级能力与 `tool_installations` 联动（等 TASK-TOOL-001：工具装了什么、版本多少，应由工具中心登记而不是 Worker 只报"which 到了"）。
