# TASK-EXECUTION-004 实施报告：硬取消 / 超时 / 三级预算（迁移 0035）

> 批次：Phase 3 第五批（TASK-EXECUTION-004）。上游 0033 交付统一执行引擎与 15 态状态机、0034 交付工作流引擎；
> 本批**只加执行控制层**（迁移 0035：5 张控制表 + 2 个预留列 + 1 个受控探针种子），不新建队列、不新建执行器、
> 不新建 RBAC 体系、不新增权限码。所有"已通过"均以本机实测日志、真实 HTTP 探针与真实 PID 观测为准；
> 未验证的内容在 §十一 明确标注，不做任何"代码写完即完成"的表述。

## 一、任务前基线（动手前记录，未改动任何文件）

| 项 | 记录值 | 取证 |
| --- | --- | --- |
| HEAD | `c7178c1d`（"更新"，用户把上一批 66 项改动自行提交） | `git log -1 --oneline` |
| 分支 | `main` | `git rev-parse --abbrev-ref HEAD` |
| `git status --short` | **0 项** | 实施前清空 |
| `git diff --stat` / `git diff --check` | 空 / 退出 0 | 同上 |
| 最近提交 | `c7178c1d 更新` / `3ab023be TASK-TOOL-001` / `790ffb83 DOC-001` / `8bdac5b5 更新TASK-AUTH-001` | `git log -6` |
| 迁移版本 | **`0034_workflow_engine`** | `python -m backend.db.migrate verify` |

> 任务书假定"已有 66 项未提交改动"；实际动手前工作区是干净的（用户已提交），因此本批改动全部为新增，
> 不需要与既有未提交改动混存。**本批没有执行任何 `git reset --hard` / `git clean` / 自动 commit / push。**

## 二、审计结果（改动前的真实状态）

| 审计项 | 改动前事实 | 结论 |
| --- | --- | --- |
| 取消能力 | `task_queue.request_cancel` 对 `QUEUED` 立即改 `CANCELLED`；对 `LEASED/RUNNING` 只置 `cancel_requested`，**不终止任何进程** | 有"登记"，没有"停得住"；必须补真实终止通道 |
| 超时能力 | `tool_run` 用 `wait_for_run(timeout)` 等待，`workflow_engine` 用节点 `timeout_seconds` 控制等待 | 只是"等不到就算了"，**被等的子进程继续跑**，是真实孤儿源 |
| 预算 | 工具台账有 `resource_budget`（`max_seconds/max_requests/max_output_bytes`），只在 `precheck` 里做形式校验 | 没有运行期额度账户，没有跨层继承与累计，**不是可执行闸门** |
| 进程管理 | `backend/services/executor.py` 是进程内 Runner 链；`steps.py` 无子进程；没有任何 PID 台账 | 一旦真的起子进程，取消/超时/崩溃都没有回收手段 |
| 状态语义 | 只有 `QUEUED/RUNNING/SUCCEEDED/FAILED/BLOCKED`，取消与超时无处落 | 取消、超时、失败必须分开，否则前端与审计无法区分 |
| 权限基线 | 51 权限码 / 105 授权行 | 取消复用 `task.update`、预算配置复用 `tool.manage`，**不新增权限码** |
| 端点基线 | 236 operations / 199 paths / 31 modules | 新增 8 个 operation 后到 244 |

真实子进程 Runner 的现状必须点明：`tool_adapters` 里的 `http_probe/dns_probe/tls_probe/host_audit` 都是
**进程内 Python**（无独立 PID），只有 `nmap/zaproxy/syft/grype` 这类 CLI 适配器才会派生操作系统进程。
本批因此引入一个**受控子进程探针**（`proc_probe`，命令白名单只有 `sleep_probe` / `tree_probe` 两条），
用它可以真实地起进程、起父子进程树、被取消、被超时终止 —— 这是验证"硬取消"的必要条件，
而不是为了测试开放任意命令执行。

## 三、真正实现的能力

### 3.1 进程生命周期（`backend/services/process_control.py`）

1. **Windows Job Object**：`CreateJobObjectW` + `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` + `AssignProcessToJobObject`，
   子进程一启动就被放进作业；取消/超时用 `TerminateJobObject` 终止**整棵树**，进程退出后 `WaitForSingleObject`
   回收句柄。**Job 句柄随宿主进程死亡而关闭 → 作业内后代被操作系统一起杀掉**（这条用真实崩溃测试验证，见 §八-12）。
2. **POSIX**：`start_new_session=True` 建独立进程组，`os.killpg(pgid, SIGTERM)` → 宽限期 → `SIGKILL`。
3. **可信命令白名单**：`TRUSTED_COMMANDS = {"sleep_probe": [...], "tree_probe": [...]}`，参数带类型与范围校验，
   `build_trusted_argv()` 只产出 `sys.executable -m backend.services.probes.<key>`。
   **不存在任何"拼接 shell 命令"的路径**，取消也不走 shell。
4. **`pid_alive()`**：Windows `OpenProcess + GetExitCodeProcess`，POSIX `os.kill(pid, 0)`。
   终止后必须等到 `pid_alive() == False` 才允许写终态（防止"报 CANCELLED 但进程还活着"）。
5. **注册表 + 竞态处理**：`register/unregister/processes_for/request_cancel/shutdown_all`；
   `EXEC_PROC_GATE` 环境变量 + gate 文件解决"父进程正在起子进程时取消先到"的窗口 —— 取消先到则
   **不启动任何进程**并抛 `ProcessControlCancelled`，运行如实记为"进程启动前被取消"。
6. **运行期子进程可见性**：`_refresh_children()` 在运行期解析探针写出的 `child_pid=`，把后代 PID 补进台账，
   因此父子树取消能证明 `child_pids` 全部死亡、`tree_killed=True`。

### 3.2 取消链路（真实顺序，缺一步都算没实现）

```
POST /api/v1/executions/cancel
→ 鉴权（task.update）+ 项目作用域（跨项目 404）+ 观察方闸门（403）
→ 目标状态检查（终态不可取消 → 409，已成功不可被标成取消成功）
→ execution_cancel_requests 落请求（同目标幂等复用，重放返回同一 request）
→ 写 execution.cancel.requested 事件
→ 终止真实进程：tool_run / workflow_run / task 三类目标 → process_control.terminate_target
→ 等 pid_alive 全为 False（未退出 → 409 并写 execution.cancel.failed，不谎报）
→ 更新目标状态（CANCELLED / CANCELLING → CANCELLED）+ 关联工作流节点 CANCELLED + 下游 SKIPPED
→ 写 execution.cancel.completed；预算按已发生时长结算并清空预留
→ 写审计 execution.cancel.<kind>
```

语义边界写在代码里也写在文档里：**进程内 Python 适配器只能协作式取消**（无 PID，无法强杀），
接口返回 `effective=false, supervised=false` 并给出原因，不假装硬终止。

### 3.3 超时（三级，全部用单调时钟）

| 层级 | 实现 | 终止行为 |
| --- | --- | --- |
| 节点级 | `_run_tool_node(node_timeout=...)` → 子运行 `deadline_seconds` | 节点 `TIMEOUT`，子运行 `TIMEOUT`，`record_timeout`，下游按失败策略 SKIPPED |
| 单次运行级 | `run_deadline_ms()` 取运行级预算剩余毫秒；执行线程用 `time.monotonic()` 判期限 | 终止受监督进程树 + `TIMEOUT` 终态 |
| Workflow 级 | `_run_budget_limits(graph)` 运行级 `max_runtime_ms`（工具节点超时和 + 60s 余量） | 运行 `TIMEOUT`，未启动节点 SKIPPED |

- `time.monotonic()` 是唯一时间源；数据库里只记 `deadline_at` 与真实 `elapsed_ms`，系统时钟跳变不影响期限判定。
- `TIMEOUT` 与 `FAILED`、`CANCELLED` 是三个不同终态，**事件也不同**（`execution.timeout` vs `execution.cancel.*`）。

### 3.4 三级预算（仓库原先没有这套语义，本批定义并落地）

**第一级 节点预算**（`scope_ref = "<run_ref>:<node_key>"`）：`max_runtime_ms` / `max_output_bytes` / `max_operations`。
**第二级 单次运行预算**（`scope_ref = "<run_ref>"`）：同上三项 + 运行级并发与窗口。
**第三级 项目预算**（`scope_ref = "<project_id>"`）：三项 + `max_concurrent_runs` / `max_runs_per_window` / `max_nodes`。

- **继承与收紧**：`_levels_chain()` 由内到外列出节点 → 运行 → 项目；`reserve_budget()` 逐层条件扣减，
  任一层不足即整笔拒绝（回滚 + 写 `execution.budget.rejected`）。下级配置只能更严，不能突破上级。
- **硬顶**：`HARD_CAPS`（`max_runtime_ms 1800000` / `max_output_bytes 4 MiB` / `max_operations 400` /
  `max_concurrent_runs 8` / `max_runs_per_window 200` / `max_nodes 200`），任何一层都不能配到超过硬顶。
- **并发一致性**：`UPDATE ... SET used = used + :n WHERE used + reserved + :n <= :limit` + `rowcount` 判定，
  不是"先读后写"；`consume_budget()` 也必须检查 `rowcount`，避免静默超额。
- **累计与不可绕过**：工作流每个工具节点在**启动前**预留 1 次操作、在**节点结束后**按真实耗时结算；
  失败运行同样消耗 1 次操作（本批修掉的真实缺陷，见 §九-12），因此"反复失败重试"不能逃逸额度；
  幂等重放不新建预算、不重置用量；并发运行在项目层累计（专项测试断言两次并发 `used_operations=2`、`active_runs=0`）。
- **耗尽后的行为**：新执行请求在执行入口被拒（409 / `ToolRunBlocked`）；已运行的任务剩余额度不足时走
  真实终止链路（`mark_exhausted` + 收口），而不是"下次再说"。

### 3.5 状态与事件

- 运行状态新增 `CANCELLING / CANCELLED / TIMEOUT`；工作流 run 新增 `RUN_CANCELLED / RUN_TIMEOUT`，
  节点新增 `NODE_CANCELLED / NODE_TIMEOUT`，全部并入各自的 `*_TERMINAL` 集合。
- 事件（`execution_control_events`）：`execution.cancel.requested` / `.cancel.completed` / `.cancel.failed` /
  `execution.timeout` / `execution.process.terminated` / `.process.exit` / `execution.budget.consumed` /
  `.budget.exhausted` / `.budget.rejected` / `execution.recovered`。
  每条带 `project_id` / `workflow_ref` / `run_ref` / `node_ref` / `execution_ref` / `actor_id` / `actor_name` /
  `created_at` / `detail`；`detail` 只放标识、PID、额度、原因，**不写凭据、环境变量、敏感参数**。

## 四、修改和新增文件

新增：

- `backend/alembic/versions/0035_execution_control.py`（5 表 + 2 列 + `proc_probe` 种子 + 逆序 downgrade）
- `backend/services/process_control.py`（Job Object / POSIX 进程组 / 可信白名单 / 注册表 / `terminate_target`）
- `backend/services/probes/__init__.py`、`sleep_probe.py`、`tree_probe.py`（固定 helper，不接受任意命令）
- `backend/services/execution_control.py`（三级预算 + 取消链 + 超时 + 事件账本 + `recover_interrupted`，约 1600 行）
- `backend/services/tool_adapters/proc_probe.py`（受控子进程探针适配器，已注册进 `ADAPTER_CLASSES`）
- `backend/api/v1/executions.py`（6 条执行控制路由）
- `backend/tests/test_execution_control.py`（**20 条**：取消/超时/预算/隔离/权限/崩溃恢复/重试预算）
- `backend/tests/exec_crash_child.py`（崩溃恢复测试用的真实子进程入口，非产品代码）
- `scripts/audit/probe_execution004_api.py`（真实 HTTP 探针）
- `frontend/src/services/executionControl.ts`、`frontend/src/test/executionControl.test.tsx`
- `docs/architecture/EXECUTION_CONTROL_ARCHITECTURE.md`、本报告

修改：

- `backend/db/models.py`（5 个控制模型 + 两处 `budget_reservation` 列）
- `backend/services/tool_run.py`（新状态、入队预留、结算时机、受监督进程、取消/超时收口、失败重试不返还操作额度）
- `backend/services/workflow_engine.py`（run/node 新状态、运行与节点预算、取消/超时收口、节点 `budget` 字段）
- `backend/services/task_queue.py`（`request_cancel` 执行中真终止 + 如实回报 `effective/supervised`）
- `backend/services/tool_adapters/base.py`（`AdapterContext` 增 `process_hook`/`deadline_seconds`/`precheck`）
- `backend/services/tool_adapters/__init__.py`（注册 `ProcProbeAdapter`，适配器 8 → 9）
- `backend/api/v1/workflows.py`（`POST /runs/{run_ref}/cancel`、`GET /runs/{run_ref}/budget`）
- `backend/main.py`（挂 `executions` router、`RBAC_WRITE_PREFIXES` 加前缀、lifespan 调 `recover_interrupted`）
- `backend/tests/test_developer_center.py`（端点基线 236 → 244）、`test_tool_lifecycle.py`（适配器 9 个、种子 39）、
  `test_workflow_engine.py`（0034 往返改为 `>= 34`）
- 前端：`services/workflowEngine.ts`、`services/toolState.ts`、`pages/RangeWorkflowsPage.tsx`、`pages/ToolLifecyclePage.tsx`

## 五、数据库与迁移（0035）

| 表 | 列 | 说明 |
| --- | --- | --- |
| `execution_budgets` | 12 | `budget_ref` UNIQUE、`scope_kind`(node/run/project)、`scope_ref`、`project_id`、`limits` JSON、`enabled`、`window_seconds`；唯一 `uq_execution_budget_scope(scope_kind, scope_ref)` |
| `execution_budget_usage` | 12 | 每窗口一行：`used_runtime_ms/output_bytes/operations` + `reserved_*` + `active_runs/runs_started`；唯一 `uq_execution_budget_window(budget_id, window_start)` |
| `execution_processes` | 19 | `process_ref`、`target_kind/target_ref`、`project_id`、`pid/parent_pid/job_name`、`command_key/argv`、`state`、`kill_reason`、`tree_killed`、`child_pids`、`exit_code`、`stdout_bytes/stderr_bytes`、起止时间 |
| `execution_cancel_requests` | 12 | `request_ref`、`target_kind/target_ref`、`reason`、`status`(REQUESTED/APPLIED/FAILED)、`detail`、`actor_id`、起止时间 |
| `execution_control_events` | 12 | `event_ref`、`event_type`、`project_id/workflow_ref/run_ref/node_ref/execution_ref`、`actor_id/actor_name`、`detail`、`created_at` |
| `tool_execution_runs.budget_reservation` | 新增列 | 在途预留（JSON），结算后必须清空 |
| `workflow_runs.budget_reservation` | 新增列 | 同上 |

- 迁移链：`0034_workflow_engine` → **`0035_execution_control`**（head）。
- 每张表/每列都有 `_has_table` / `_has_column` 幂等守卫；`downgrade()` 逆序删 5 表 2 列，不动 0030–0034。
- 种子 `proc_probe`：`lifecycle_state='READY'`、`enabled=1`、`exec_mode='builtin'`、`timeout_seconds=120`，
  已存在则跳过（**不是**为了测试而放开任意命令，见 §3.1-3）。
- 迁移验证顺序：**先在副本库**（`var/tmp/verify_0035_migration.py`，无参跑 `var/tmp/dbcopy_0035.db`）全 PASS，
  再 `--real` 升真实库；真实库升级前自动备份 `test_database.db.bak-20261226124011` 与 `...124010`。
- `migrate verify` → `0035_execution_control`；**没有手工改 `alembic_version`**。

## 六、API 变化（8 个 operation，全部复用既有鉴权与项目作用域）

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/v1/executions/cancel` | `task.update`（项目作用域） | 三类目标 `task` / `tool_run` / `workflow_run`；跨项目 404 / 终态 409 / 幂等重放 |
| GET | `/api/v1/executions/cancel-requests` | `task.read` | 取消请求与真实终止结果分别可见 |
| GET | `/api/v1/executions/events` | `task.read` | 执行控制事件（可按 project/run 过滤） |
| GET | `/api/v1/executions/processes` | `task.read` | 进程台账 + `live` 计数 |
| GET | `/api/v1/executions/budgets` | `task.read` | 三层预算 `metrics{limit,used,reserved,remaining}` + 耗尽原因 |
| PUT | `/api/v1/executions/budgets` | `tool.manage` | 未知键 422，超硬顶夹紧并留痕 |
| POST | `/api/v1/workflows/runs/{run_ref}/cancel` | `task.update` | 工作流运行取消（复用同一链路） |
| GET | `/api/v1/workflows/runs/{run_ref}/budget` | `task.read` | 运行级 + 节点级预算视图 |

OpenAPI：236 → **244 operations**（`/api/v1/executions` 已加入 `RBAC_WRITE_PREFIXES`，观察方写 403）。

## 七、前端变化

- `frontend/src/services/executionControl.ts`：`cancelExecution` / `listCancelRequests` / `listExecutionEvents` /
  `listExecutionProcesses` / `listBudgets` / `upsertBudget` + `budgetPercent` / `budgetExhausted` +
  `BUDGET_METRIC_META` / `BUDGET_LEVEL_META`。
- `RangeWorkflowsPage.tsx`：运行表新增「操作」列（只有 `QUEUED/RUNNING/WAITING_APPROVAL` 给取消按钮，
  其它显示"终态"）；运行抽屉新增「取消运行（终止真实进程）」、执行预算面板（层级/范围/已用/上限/百分比/耗尽原因）、
  受监督进程表（PID/子进程/状态/终止原因/整树终止/退出时间）、执行控制事件时间线；StatCard 增「取消 / 超时」。
- `ToolLifecyclePage.tsx`：轮询终态集合加 `CANCELLED/TIMEOUT`；执行结果 Alert 带取消按钮与独立配色。
- **前端不伪造终态**：取消成功与否只认后端返回的 `status` / `effective`，`effective=false` 时显示警告而不是"已取消"。

## 八、真实测试与真实进程证据

（数据见 §十，测试清单见下）

| # | 测试 | 真实证据 |
| --- | --- | --- |
| 1 | 排队任务取消 | 未启动进程，状态 `CANCELLED`，事件齐全 |
| 2 | 运行中简单子进程取消 | 真实 `proc_probe` PID 被终止，`pid_alive=False` |
| 3 | 父子进程树取消 | `tree_killed=True`，父与子 PID 全部不存活 |
| 4 | 取消后 PID 不再存活 | 逐个 PID 用 `pid_alive()` 断言 |
| 5 | 执行超时 | run `TIMEOUT`（**不是** FAILED / CANCELLED），PID 已死，`execution.timeout` 落库 |
| 6 | 取消与超时并发 | 只有一个终态，另一请求记为幂等重放 |
| 7 | 重复取消幂等 | 同一 `request_ref`，不新建请求 |
| 8 | 已成功任务不可取消 | 409，不被标成取消成功 |
| 9 | 节点预算耗尽 | 节点 `TIMEOUT`，下游 SKIPPED，节点预算消耗落库 |
| 10 | 运行级预算耗尽 | 下游节点不启动，run `TIMEOUT` 收口 |
| 11 | 项目预算耗尽 | 第 N+1 次直接拒绝 + `execution.budget.rejected` |
| 12 | 服务异常退出后的状态恢复 | **独立进程跑真实执行 → 宿主进程被强杀 → Job Object 让后代一起死（PID 观测）→ `recover_interrupted()` 收口 FAILED + `execution.recovered` + 预留归零** |
| 13 | 重试无法绕过预算 | 两次真实失败各消耗 1 次操作额度，第三次在执行入口被拒 |
| 14 | 多节点并发预算累计 | 两次并发后项目 `used_operations=2`、`active_runs=0`，第三次被拒 |
| 15 | 不同项目预算隔离 | A 满额不影响 B（B 无限制指标不出现在剩余视图里） |
| 16 | 观察方不能取消/不能改预算 | 取消 403、`PUT /budgets` 403 |
| 17 | 跨项目取消 404 | 他项目成员取消 404，且不泄露存在性 |
| 18 | 审计与预算消耗持久化 | `audit_log` + `execution_budget_usage.used_*` + `budget_reservation` 清空 |

真实 HTTP 探针 `scripts/audit/probe_execution004_api.py`（副本库迁移 0035 + 独立 uvicorn）覆盖同一批语义，
并且**只用 HTTP + 数据库 + PID 观测**做断言，不调用服务内部函数。

## 九、失败与修正记录（都是真实缺陷，不是放宽断言）

| # | 现象 | 真实原因 | 处理 |
| --- | --- | --- | --- |
| 1 | 预算用量总是读到旧值 | `_usage_row` 命中 identity map，跨会话读不到最新 `used` | 读前 `db.refresh()` |
| 2 | 超额预留静默通过 | `consume_budget` 不检查 `rowcount` | 检查 `rowcount`，并按刷新后的真实 `used` 抛错 |
| 3 | 项目级累计永远是 0 | `upsert_budget` 只写了传入的键，没对 `HARD_CAPS` 做全量 `setdefault` | 全量补默认上限 |
| 4 | 单次运行就把项目操作额度吃满 | `enqueue_run` 把 `max_operations` 全额预留 | 一次运行预留 1 次操作 |
| 5 | 终端状态已可见但预算还占着预留 | `_finish` 早于结算 | 结算提前到写终态之前 |
| 6 | 运行级预算"跑完才记账"= 假闸门 | 只在结束时结算 | 改节点前预留、节点后结算 |
| 7 | FAILED 之后下游还在跑 | `_close_run` 只在 FAILED 时跳下游（TIMEOUT/CANCELLED 漏了） | 三种终态都跳下游 |
| 8 | 节点 `budget` 字段被丢弃 | `validate_graph` 未透传 | 透传并进 `NODE_TYPE_GUIDE.optional_fields` |
| 9 | 重复取消返回 409 | 幂等判断缺失 | 改为重放同一 `request_ref` |
| 10 | 进程台账被旧快照覆盖 | 运行中快照晚到覆盖了 EXITED | EXITED 后拒绝旧快照 |
| 11 | 父进程拉起的子进程运行期不可见 | 只在结束时解析 `child_pid` | `on_update` 回调运行期刷新 |
| 12 | 节点 `TIMEOUT` 路径不记节点预算 | `consume_budget` 放在 `finalize` 之后 | 提前到状态映射后、finalize 前 |
| 13 | **失败/异常运行把"操作"额度退回去了** | `_settle_budget(actual={runtime_ms})` 未含 `operations`，`settle()` 按 `actual` 记 0 | 已进入 RUNNING 后异常退出记 `operations=1`；只有"未启动"才 0 |

第 13 条是本批最后补的真实缺陷，正是任务书"重试不能绕过预算"要防的漏洞：修前反复失败重试可以无限次执行。

