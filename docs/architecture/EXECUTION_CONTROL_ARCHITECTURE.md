# 执行控制架构：硬取消、超时与三级预算（TASK-EXECUTION-004 / 迁移 0035）

> 适用范围：`backend/services/process_control.py`、`backend/services/execution_control.py`、
> `backend/services/tool_run.py`、`backend/services/workflow_engine.py`、
> `backend/services/task_queue.py`、`backend/api/v1/executions.py`、`backend/api/v1/workflows.py`。
>
> 本文记录的是**已经落地并被真实测试覆盖**的语义。改动前请先看 §9「不能做的事」。

## 1. 为什么需要这一层

0033 的统一执行引擎（`tool_run`）把工具调用落库、跑适配器、写证据，0034 的工作流引擎把节点按依赖串起来。
但两者在**执行控制**上都是"只改状态"：

| 改动前的真实问题 | 后果 |
| --- | --- |
| 取消只能把数据库状态写成 `CANCELLED`，Python 里跑的适配器照跑 | 取消是假的，用户看到"已取消"但进程还在干活 |
| 工具进程是 `subprocess.run(timeout=)`，超时只杀直接子进程 | 子进程拉起的孙进程变孤儿，继续持有网络/文件 |
| 没有运行时长、输出量、操作次数的强制上限 | 一个跑飞的适配器能把机器和磁盘吃满 |
| 预算概念只在早期设计文档里以"HTTP 预算"形式存在，且只针对单次 HTTP 调用 | 没有节点 / 运行 / 项目三层，无法在真实执行入口拦截 |

因此本批新增 **进程控制层 + 执行控制服务 + 迁移 0035**，把"能停、能限、能留痕"做成真实能力，
而不是新增几个状态字段。

## 2. 状态模型（严格区分，不互相混用）

### 2.1 任务队列（`task_queue.status`，0031/0032 既有语义保持不变）

`QUEUED` → `LEASED` → `RUNNING` → `SUCCEEDED` / `FAILED` / `CANCELLED` / `TIMEOUT` / `DEAD_LETTER`

### 2.2 工具执行（`tool_execution_runs.status`）

`QUEUED` → `RUNNING` → `SUCCEEDED` / `FAILED` / `BLOCKED` / `CANCELLED` / `TIMEOUT`

0035 新增的两个终态是**独立终态**，不与 `FAILED` 合并：取消是"人让它停"，超时是"它超过期限被停"。

### 2.3 工作流运行 / 节点（`workflow_runs.status` / `workflow_node_runs.status`）

- run：`QUEUED` / `RUNNING` / `WAITING_APPROVAL` / `SUCCEEDED` / `PARTIAL` / `FAILED` / **`CANCELLED`** / **`TIMEOUT`**
- node：`PENDING` / `RUNNING` / `WAITING_APPROVAL` / `SUCCEEDED` / `FAILED` / `SKIPPED` / **`CANCELLED`** / **`TIMEOUT`**

run 进入 `CANCELLED` / `TIMEOUT` / `FAILED` 三种终态时，所有非终态节点一律标 `SKIPPED` 并写原因，
不会留下"运行结束了但节点还 PENDING"的悬空态。

### 2.4 受监督进程（`execution_processes.state`）

`SPAWNED` → `RUNNING` → `TERMINATING` → `EXITED`

`kill_reason` 取值：`CANCEL` / `TIMEOUT` / `BUDGET` / `SHUTDOWN`（正常退出为空）。
`tree_killed=true` 表示终止时连后代进程一起收了。

### 2.5 "正在取消"如何表达

取消是**两步**：先落 `execution_cancel_requests`（`PENDING`），再由 Worker 终止进程后 `APPLIED`。
进程尚未退出时，取消接口返回的 `status` 仍是目标当前态（例如 `RUNNING`）且 `effective=false`，
后端**不会**提前把任务写成 `CANCELLED`。前端据此显示"正在取消"而不是伪造终态。

## 3. 进程控制层（`process_control.py`）

### 3.1 Windows：Job Object

1. `CreateJobObjectW` 建作业，`SetInformationJobObject` 设 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`（`0x2000`）；
2. `CreateProcess` 起子进程后 `AssignProcessToJobObject` 把进程放进作业；
3. 取消/超时：`TerminateJobObject(job, 1)` —— 一次性结束作业内**所有**后代进程；
4. `WaitForSingleObject` 等进程退出并回收句柄。

### 3.2 POSIX：进程组

`start_new_session=True`（`setsid`）拉起子进程，终止时 `os.killpg(pgid, SIGKILL)`，
再 `waitpid` 回收。等价于"杀掉整个进程组"。

### 3.3 父进程逃逸竞态：`EXEC_PROC_GATE`

`tree_probe` 这类探针会在父进程里再拉子进程。如果在"父进程已起、子进程未起"的窗口里正好取消，
`TerminateJobObject` 之后父进程仍可能把子进程拉起来（子进程继承作业前有一瞬窗口）。
解决方式：探针在拉起子进程前等待 `EXEC_PROC_GATE` 指定的 gate 文件/事件，
`SupervisedProcess.terminate()` 先置终止标记再放行 gate，保证"取消先到 → 子进程根本不会出生"。

### 3.4 可信命令白名单（不是任意 Shell）

```python
TRUSTED_COMMANDS = {
    "sleep_probe": [("seconds", "float", 0, 600)],
    "tree_probe":  [("seconds", "float", 0, 600), ("child_seconds", "float", 0, 600)],
}
```

`build_trusted_argv()` 只按白名单拼参数并做类型/区间校验，**不接受自由字符串命令**。
取消链路本身也从不执行 Shell：终止只走 Job Object / `killpg`。

### 3.5 登记与回收

- `register()` / `unregister()` 维护进程注册表，`processes_for(target_kind, target_ref)` 供取消链路按目标反查；
- 监控线程运行期解析子进程 PID（`_refresh_children()`）并通过 `on_update` 回调刷新台账，
  这样"父子树取消"测试能在运行期查到子 PID，而不是只在退出后才看到；
- `_finalize()` 汇总 `child_pids = 已解析 ∪ 快照解析`，写 `exited_at` / `exit_code` / `elapsed_ms`；
- `shutdown_all()` 在服务退出时统一终止，`reset_for_tests()` 仅测试用。

### 3.6 硬终止 vs 协作式取消

- **子进程型执行**（`proc_probe` 等 Python 适配器 + 受控脚本）：取消/超时是**操作系统级硬终止**，
  `pid_alive()` 复核为 `False`，`execution_processes` 有对应的 `kill_reason`。
- **进程内 Python 代码**：Python 无法从外部安全强杀线程，只能靠检查 `ProcessControlCancelled` /
  取消标记做**协作式取消**。`task_queue.request_cancel` 在没有受监督进程时返回
  `supervised=false, effective=false` 并写明"只能协作式取消"，**不虚报硬取消**。

## 4. 取消链路（真实顺序）

```
POST /api/v1/executions/cancel
  → 鉴权（task.update，项目作用域；观察方 403）
  → 项目隔离（跨项目 404，不泄露存在性）
  → 目标状态检查（已成功/已失败等终态 → 409，禁止把成功改成取消）
  → 幂等（已有 APPLIED 请求 → 原样回放，replay=true，不写第二条）
  → 落 execution_cancel_requests(PENDING) + 事件 execution.cancel.requested
  → 置目标 cancel_requested
  → 终止受监督进程（Job Object / killpg），等退出、回收
  → 事件 execution.process.terminated / execution.process.exit
  → 更新目标状态（CANCELLED / 队列 CANCELLED）
  → 事件 execution.cancel.completed（失败则 execution.cancel.failed + 真实原因）
  → 工作流：节点/运行状态同步收敛，下游 SKIPPED
  → 审计 execution.cancel.<target_kind>
```

关键约束：

- 只有目标**真的**停下才返回 `effective=true`；进程未退出时如实返回 `false`；
- 取消请求与实际终止结果**分开留痕**（请求行 + 进程行 + 两类事件）；
- 并发取消 / 取消与完成 / 取消与超时竞争时，先落库的一方赢，其余请求回放或 409，
  不会出现两个冲突终态。

## 5. 超时

| 层级 | 来源 | 实现 |
| --- | --- | --- |
| 节点级 | 图节点 `timeout_seconds`（默认 120） | 作为 `SupervisedProcess` 的看门狗期限 |
| 单次执行级 | `tool_run.enqueue_run(deadline_seconds=)` / 运行预算剩余 | 与工具 `timeout_seconds` 取 **min**，只收紧不放宽 |
| 工作流级 | 运行级预算 `max_runtime_ms` | `execute_run` 循环用 `time.monotonic()` 判定 `run_deadline` |

- 运行时间一律用**单调时钟** `time.monotonic()`，系统时间跳变不影响期限；
- 超时后：写 `execution.timeout` 事件 → 真实终止进程（`kill_reason=TIMEOUT`）→ 节点标 `TIMEOUT` →
  运行标 `TIMEOUT` → 下游 `SKIPPED` → 结算预算；
- `TIMEOUT` 不会被写成 `FAILED`，也不会被写成手动 `CANCELLED`。

## 6. 三级预算（仓库原先没有该语义，本节即定义）

本仓库此前的"预算"只有 `phase 1.2` 的 HTTP 请求预算（单次抓取的超时/体积限制），
**不存在节点 / 运行 / 项目三层预算**。因此按任务书要求在此明确立义：

### 6.1 第一级：节点预算（`scope_kind='node'`，`scope_ref='<run_ref>:<node_key>'`）

约束单个工作流节点：

| 指标 | 说明 |
| --- | --- |
| `max_runtime_ms` | 该节点允许的执行时长（同时决定进程看门狗期限） |
| `max_output_bytes` | 该节点允许的输出体积 |
| `max_operations` | 该节点允许的请求/操作次数 |

节点可在图里用 `budget: {max_runtime_ms, max_output_bytes, max_operations}` 收紧，
**只能比节点 `timeout_seconds` 更严，不能放宽**；未声明时默认 `timeout+1s` 的运行额度
（这一 1 秒余量保证"跑满期限"体现为 `TIMEOUT`，而不是被误判成"预算耗尽"）。

### 6.2 第二级：单次运行预算（`scope_kind='run'`，`scope_ref='<run_ref>'`）

约束一次完整任务 / 工作流：总执行时间、累计资源消耗、总输出量、总操作次数、最大并发节点数、节点数上限。
工作流创建运行时由 `_run_budget_limits()` 依据图推导（工具节点超时和 + 60s、工具节点数、并发 4），
工具运行由 `enqueue_run` 依据工具 `resource_budget` 推导。

### 6.3 第三级：项目预算（`scope_kind='project'`，`scope_ref='<project_id>'`）

约束项目在统计窗口内（默认 86400s）的并发运行数、累计运行时间、资源额度、请求/操作配额
（`max_concurrent_runs` / `max_runs_per_window` / 累计 `runtime_ms` / `operations`）。

### 6.4 继承、收紧与累计

- 有效额度 = 三层 `min`；下级预算无法突破上级，节点预算不能覆盖项目预算；
- `_levels_chain()` 统一给出"节点 → 运行 → 项目"的检查顺序，任何一层不足即拒绝；
- **预留 + 结算**两段式：执行前 `reserve_budget()` 用条件 UPDATE
  `used + reserved + amount <= limit` 原子扣减（rowcount≠1 → 回滚并写 `execution.budget.rejected`）；
  结束 `settle_recorded()` 按实际用量结算并释放预留，运行行 `budget_reservation` 记录未结清预留；
- 并发安全：额度检查与扣减在同一条 SQL 里完成，不靠"先读后写"；
- 重试 / 幂等重放不新建预算行、不重置用量（`upsert_budget` 按 `(scope_kind, scope_ref)` 唯一键复用）；
- 预算不足时**在入口拒绝**：工具运行入队即 409（`BudgetRejected`），工作流节点用 `ops=1` 预留在启动前完成，
  额度不够 → `execution.budget.exhausted` + 运行 `TIMEOUT` + 下游 `SKIPPED`，节点**不启动**。

### 6.5 硬顶（`HARD_CAPS`）

| 键 | 硬顶 |
| --- | --- |
| `max_runtime_ms` | 1 800 000（30 分钟） |
| `max_output_bytes` | 4 MiB |
| `max_operations` | 400 |
| `max_concurrent_runs` | 8 |
| `max_runs_per_window` | 200 |
| `max_nodes` | 200 |

超硬顶的配置在 `_clamp_limits()` 里被**夹到硬顶并留痕**（审计记 `requested_limits` 与生效 `limits`），
未知键直接 422，不会静默放大额度。

## 7. 事件与留痕（`execution_control_events`）

| 事件 | 触发点 |
| --- | --- |
| `execution.cancel.requested` | 取消请求落库 |
| `execution.cancel.completed` | 目标真的停下 |
| `execution.cancel.failed` | 终止失败，写真实原因 |
| `execution.timeout` | 任一层超时 |
| `execution.process.terminated` | 进程被终止（含 `pid` / `kill_reason` / `tree_killed`） |
| `execution.process.exit` | 进程退出并回收（含 `exit_code` / `elapsed_ms`） |
| `execution.budget.consumed` | 预算结算 |
| `execution.budget.exhausted` | 额度耗尽 |
| `execution.budget.rejected` | 预留被拒（含 level / metric / limit / used） |
| `execution.recovered` | 服务重启后回收中断运行 |

每条事件带 `project_id` / `workflow_ref` / `run_ref` / `node_ref` / `execution_ref` / `actor_id` /
`actor_name` / `created_at` / `detail`。`detail` 只放标识、PID、额度、原因这类非敏感信息，
**不写凭据、环境变量、命令敏感参数**（`argv` 只记可信白名单命令的参数）。

## 8. API 与前端

| 方法 | 路径 | 权限 |
| --- | --- | --- |
| POST | `/api/v1/executions/cancel` | `task.update`（项目作用域） |
| GET | `/api/v1/executions/cancel-requests` | `task.read` |
| GET | `/api/v1/executions/events` | `task.read` |
| GET | `/api/v1/executions/processes` | `task.read` |
| GET | `/api/v1/executions/budgets` | `task.read` |
| PUT | `/api/v1/executions/budgets` | `tool.manage` |
| POST | `/api/v1/workflows/runs/{run_ref}/cancel` | `task.update` |
| GET | `/api/v1/workflows/runs/{run_ref}/budget` | `task.read` |

**不新增权限码**（51 码 / 105 授权行不变），`/api/v1/executions` 已加入 `RBAC_WRITE_PREFIXES`，
观察方写请求由既有闸门 403。

前端：

- `frontend/src/services/executionControl.ts`：取消 / 取消请求 / 事件 / 进程 / 预算的调用与展示工具；
- `RangeWorkflowsPage.tsx`：运行表取消按钮（仅 `QUEUED/RUNNING/WAITING_APPROVAL`）、
  运行抽屉的「取消运行（终止真实进程）」、预算面板（已用/上限/百分比/耗尽原因）、
  受监督进程表（PID / 子进程 / 终止原因 / 整树终止）、执行控制事件时间线；
- `ToolLifecyclePage.tsx`：工具执行结果的取消按钮 + `CANCELLED` / `TIMEOUT` 独立标签；
- 前端**不做本地状态推断**：取消成功与否以后端返回的 `status` / `effective` 为准。

## 9. 明确的能力边界（不要误标为"已支持"）

1. **进程内适配器的取消是协作式的**。`http_probe` 这类在 Worker 线程里同步跑的适配器，没有独立 PID，
   无法被操作系统级强杀；只能靠取消标记尽早返回。对外必须表述为"协作式取消"，不得宣称硬终止。
2. **Job Object 只在 Windows 生效**，POSIX 走 `killpg`。其他平台（如 Windows 上未启用作业对象的降级路径）
   只能杀直接子进程，后代进程可能残留 —— 该情况会在进程行 `tree_killed=false` 上体现，不会假装成功。
3. **预算统计窗口固定为滚动窗口**（`window_seconds`），不是自然日/自然月；跨窗口不累计。
4. **超时判定依赖监控线程调度**：系统极端负载下实际终止时间可能略晚于 `deadline_at`（毫秒级到百毫秒级），
   文档与界面都以 `exited_at - started_at` 的真实耗时为准。
5. **项目预算的统计口径是"已结算 + 已预留"**，因此并发高峰时 `remaining` 会短暂偏小，这是刻意的保守设计。
