# 工作流引擎架构（TASK-WORKFLOW-001 / 迁移 0034）

> 本文只描述**已经落地并能被真实 HTTP 调用验证**的行为。设计约束一句话：
> **不新建执行器**——`tool` 节点直接复用统一执行引擎（`backend/services/tool_run.py`），
> 工作流只负责"按依赖排序 + 冻结版本 + 记录节点结果"。

## 1. 定位与边界

| 维度 | 结论 |
| --- | --- |
| 它解决什么 | 把多次工具调用按依赖串成一条可复现的流程，并允许在中间插入人工审批 |
| 它不解决什么 | 不是通用 DAG 计算引擎，不支持脚本节点、条件分支表达式、循环、并行扇出重试 |
| 执行主体 | `tool` 节点**必须**落到 `attack_tools` 已登记的工具上，走统一执行引擎（状态机 / 环境隔离 / 双授权 / 证据哈希全部沿用） |
| 与队列的分工 | 工作流自己持有 `ThreadPoolExecutor(max_workers=2, thread_name_prefix="workflow-run")`；队列用于节点内的工具执行，两者不互相替代 |
| 权限 | **不新增权限码**（保持 51 权限 / 105 授权行）：读 `task.read`，建改冻结发布 `task.create`/`task.update`，发起运行 `task.update` + 环境写权限，审批 `task.approve` |

## 2. 数据模型（6 张表）

```
workflow_definitions   一条流程的定义（workflow_ref=WF-*，project_id 决定作用域）
   └── workflow_versions     版本快照（graph JSON + content_hash + status DRAFT/FROZEN）
         └── workflow_runs   一次运行（run_ref=WFR-*，version_id 指向冻结快照）
               ├── workflow_node_runs  每个节点一行（node_run_ref=WFN-*，tool_run_ref 回指 TRUN-*）
               ├── workflow_approvals  审批单（approval_ref=WFA-*，PENDING/APPROVED/REJECTED）
               └── workflow_events     append-only 事件（event_ref=WFE-*）
```

关键约束：

- `workflow_runs` 上有 `UniqueConstraint(definition_id, idempotency_key)`——幂等的**物理保证**，不是应用层先查后写。
- `workflow_versions.content_hash` 建索引；冻结后用 `graph_hash()` 复算一致才允许发布。
- 索引共 26 个（`ix_workflow_*`），覆盖 `workflow_ref`/`run_ref`/`status`/`project_id`/`definition_id`/`created_at` 等所有列表与详情查询路径。
- 迁移 `0034_workflow_engine.py`：每张表 `_has_table()` 幂等守卫，`downgrade()` 逆序删 6 表且不动 0030–0033。

## 3. 图模型与校验

节点类型仅四种，白名单硬编码在 `NODE_TYPES = ("start", "tool", "approval", "end")`：

| 类型 | 必填字段 | 可选字段 | 行为 |
| --- | --- | --- | --- |
| `start` | `key`, `type` | `title` | 直接判成功 |
| `tool` | `key`, `type`, `tool_key` | `params`, `timeout_seconds`, `on_failure` | 调统一执行引擎，等终态 |
| `approval` | `key`, `type` | `title`, `instruction` | 落审批单并把整条 run 挂起 |
| `end` | `key`, `type` | `title` | 直接判成功 |

`validate_graph()` 在**创建与新增版本时**执行，任何一条不满足即 422（中文原因原样返回）：

1. `nodes`/`edges` 必须是数组，节点 key 非空且唯一；
2. 节点类型必须在白名单内（`节点 x 的类型必须是 start/tool/approval/end，收到 'script'`）；
3. 边两端的 key 必须存在（`边引用了不存在的节点：start -> ghost`）；
4. `_topo_order()` 用 **Kahn 拓扑排序**，排不完即存在环（`图里存在环，无法确定执行顺序：[...]`）；
5. 必须恰好各有一个 `start` 与 `end`（`图里必须有一个 end 节点`）；
6. `tool` 节点必须引用 `attack_tools` 已登记的 `tool_key`（`工具节点引用了未登记的工具：['not_a_real_tool']`）。

`canonical_graph()` 把图规范化（节点按 key 排序、边去重排序、字段裁剪），保证**同一张图无论字段顺序如何都得到同一个 `content_hash`**。

## 4. 版本生命周期

```
创建 → v1 DRAFT
        ├── PATCH 只能改 name/description/enabled（图内容不可改）
        ├── POST /versions 追加 v2 DRAFT（图变了必须新版本）
        ├── freeze：DRAFT → FROZEN，写 frozen_at；重复冻结 409
        └── publish：把 definitions.current_version 指向某个 FROZEN 版本，status=PUBLISHED
```

- **草案不可运行**：`create_run()` 检查 `current_version` 与版本状态，草案/未发布直接 409（`工作流还没有发布版本，先冻结并发布`）。
- **发布不复制图**：run 记录 `version_id`，执行时读的是那一版快照，之后再加新版本也不影响历史 run 的可复现性。

## 5. 运行推进（`execute_run`）

```
取 version.graph → 拓扑序 → 按序逐节点：
  上游有未成功的（非 SUCCEEDED）→ 本节点 SKIPPED，原因写明 blocked_by
  start/end  → SUCCEEDED
  approval   → 建审批单 + 节点 WAITING_APPROVAL + run WAITING_APPROVAL → **线程退出**
  tool       → 节点 RUNNING（attempt+1）→ 统一执行引擎 → 成功/失败
                失败且 on_failure=block           → 立即收口 run FAILED，剩余节点 SKIPPED
                失败且 on_failure=skip_downstream → 传递下游标 SKIPPED，继续
                失败且 on_failure=continue        → 只记在节点上，继续
收口：统计 succeeded/failed/skipped，写 run.output.nodes
```

终态计算（`_close_run`）**不会把部分失败算成成功**：

| 节点情况 | run 终态 |
| --- | --- |
| 有 block 失败 | `FAILED` |
| 有失败或跳过，但仍有成功 | `PARTIAL` |
| 全部成功 | `SUCCEEDED` |

`run.output.nodes` 记录每个节点的 `status` / `tool_run_ref` / `error`，是事后回溯的唯一依据。

## 6. 工具节点如何复用统一执行引擎

`_run_tool_node()` 只做三件事，不自己起进程、不自己拼指纹：

1. 校验工具已登记、run 有执行环境、`params.target_id` 属于该环境；
2. `tool_run_service.enqueue_run(...)` 入队（这一步会触发 READY 状态、环境隔离、双授权的真实预检，
   预检不过直接返回"工具预检未通过：…"，节点 FAILED）；
3. `tool_run_service.wait_for_run(run_ref, timeout=node_timeout+30)` 等终态，把 `tool_run_ref`
   写回 `workflow_node_runs`。

因此**节点失败原因就是工具层的真实原因**（例如探针实测：`工具预检未通过：工具当前状态为 REGISTERED（已登记），只有 READY 可以调用`），不做二次包装。

## 7. 人工审批

- `approval` 节点执行时插一行 `workflow_approvals`（PENDING），节点 `WAITING_APPROVAL`，run `WAITING_APPROVAL`，**执行线程立即退出**，不占线程。
- `POST /workflows/runs/{run_ref}/approvals/{approval_ref}`：
  - `approve` → 审批单 APPROVED + 节点 SUCCEEDED，然后**重新提交执行**（`_execute_safe_resume`）从挂起处继续；
  - `reject` → 审批单 REJECTED + 节点 FAILED + 传递下游 SKIPPED + run FAILED；
  - 已决定的审批单再决定 409（`审批单已是 REJECTED，不能重复决定`）。
- 审批需要 `task.approve`，且必须能访问该 run 所属项目，否则 404（不泄露存在性）。

## 8. 幂等

```
POST /workflows/{ref}/runs  {environment_id, version?, input?, idempotency_key?}
```

- 命中 `(definition_id, idempotency_key)` → 返回**同一条 run**，`idempotent_replay=true`，不重复执行，并写 `run.idempotent_hit` 事件；
- 未命中 → 新建 run（`QUEUED`）并提交线程池，202 + `poll`；
- 探针实测：同一 key 两次请求 → 同一 `run_ref`、`replay=true`、库里只有 1 行、账本 1 条 `idempotent_hit`。

## 9. 接口与权限口径

| 端点 | 方法 | 权限 |
| --- | --- | --- |
| `/api/v1/workflows` | GET / POST | `task.read` / `task.create` |
| `/api/v1/workflows/node-types` | GET | `task.read`（不需要项目上下文） |
| `/api/v1/workflows/runs` | GET | `task.read`（按项目作用域收口） |
| `/api/v1/workflows/runs/{run_ref}` | GET | `task.read` + 能访问该项目 |
| `/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}` | POST | `task.approve` |
| `/api/v1/workflows/{workflow_ref}` | GET / PATCH | `task.read` / `task.update` |
| `/api/v1/workflows/{workflow_ref}/versions` | POST | `task.update` |
| `/api/v1/workflows/{workflow_ref}/versions/{version_no}` | GET | `task.read` |
| `/api/v1/workflows/{workflow_ref}/versions/{version_no}/freeze` | POST | `task.update` |
| `/api/v1/workflows/{workflow_ref}/publish` | POST | `task.update` |
| `/api/v1/workflows/{workflow_ref}/runs` | POST | `task.update` + 环境写权限 |

路由注册顺序有硬要求：`/node-types`、`/runs`、`/runs/{run_ref}`、`/runs/{run_ref}/approvals/{approval_ref}` 必须排在 `/{workflow_ref}` 之前，否则会被通配路径吃掉。

跨项目读写一律 404（不泄露存在性）；观察方（无写权限码）写操作由 `main.py::observer_read_only_guard` 在路由前拦成 403，文案「观察方仅有查看权限，不能执行管理或写操作」——这是平台既有全局口径，工作流模块不另立规则。

## 10. 审计与可观测

| 审计动作 | 触发点 | risk |
| --- | --- | --- |
| `workflow.create` | 创建工作流 | medium |
| `workflow.version.freeze` | 冻结版本 | medium |
| `workflow.publish` | 发布 | medium |
| `workflow.run.start` | 发起运行（幂等重放不写） | high |
| `workflow.approval.{approve,reject}` | 审批决定 | high |

运行期事件（`workflow_events`）：`run.created` / `run.started` / `run.finished` / `run.idempotent_hit` / `node.started` / `node.succeeded` / `node.failed` / `node.skipped` / `approval.requested` / `approval.decided`。

## 11. 已知边界（明确不做）

1. 运行中**硬取消**与超时强杀：当前只能拒绝新运行，无法中止已在执行线程里的节点 → 归 TASK-EXECUTION-004；
2. 预算（时间/次数/资源）三级控制：未实现 → 归 TASK-EXECUTION-004；
3. 条件分支 / 循环 / 并行扇出：图模型不支持（只按拓扑序串行推进）；
4. `tool` 节点超时只是**等待超时**（`node.timeout_seconds + 30s`），被等的工具进程仍按工具自己的超时收敛；
5. 工作流层面的跨运行聚合（同一流程多次运行的对比）：未实现。
