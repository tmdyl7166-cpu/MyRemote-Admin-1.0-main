# LOCAL_AI 统一事件合同（Event Contract）

- 文档编号：`ARCH-LOCAL-AI-004`
- 阶段：`TASK-LOCAL-AI-P1-001`
- 版本：1.0（2026-12-26）
- 关联：`LOCAL_AI_PLATFORM_ARCHITECTURE.md` §5 / `LOCAL_AI_DOMAIN_MODEL.md` D10 / `LOCAL_AI_PERMISSION_MATRIX.md` / `docs/status/LOCAL_AI_P0_GAP_LIST.md` G-10
- 状态：**合同已定稿；P1 不实现事件生产者/消费者/存储迁移**（P10 落地完整事件接入与实时观测）。现有旧事件表全部保留、不删除、不做大规模历史迁移。

---

## 1. 目标与问题陈述

P0 实测当前存在多套事件数据源（各自字段、各自用途）：

| 现有表 | 行数（P0 基线） | 当前用途 | 缺失 |
|---|---:|---|---|
| `api_calls` | 2,765 | Developer Center HTTP 请求观测（`correlation_id`、method/path/status/duration_ms/actor） | 无 `trace_id`/`span_id`；不覆盖模型/Agent/工具内部步骤 |
| `audit_log` | 13 | 操作审计（actor/action/result/risk/correlation_id） | 非执行事件；无父子 span |
| `task_events` | 29 | 旧任务事件 | 旧任务域专用；无统一 trace |
| `workflow_events` | 36 | 工作流运行/节点事件 | 仅工作流内部；无跨模块 `trace_id` |
| `worker_events` | 0 | Worker 心跳/注册事件 | 未接入统一 trace |
| `execution_control_events` | 64 | 取消/超时/预算/进程控制事件 | 仅控制面 |
| `tool_state_events` | 0 | 工具 15 态迁移账本 | 状态迁移，不是调用事件 |
| `finding_events` | 0 | 发现项生命周期事件 | 仅 Findings |

**问题**：无法在一个任务视图中串联“模型请求 → Agent 步骤 → 工具调用 → DAG 节点 → Worker → 结果/证据”。本文件定义**统一事件 Envelope、事件类型、trace/span 关联规则、脱敏规则与旧表兼容策略**，作为 P10 实现及以后所有新模块的共同合同。

---

## 2. 统一事件 Envelope（必须字段）

每个新事件（以及 P10 后统一事件存储）必须符合以下 Envelope，字段名与大小写固定为 snake_case：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `event_id` | string (UUID/ULID) | 是 | 全局唯一事件 ID（建议 `EVT-` 前缀或 UUID；同一事件重放幂等由产生方保证） |
| `event_type` | string enum | 是 | 见 §3 事件类型表，固定大写 snake |
| `event_version` | integer | 是 | Envelope/事件 schema 版本；初版 `1`；不兼容变更必须递增 |
| `occurred_at` | datetime (UTC ISO8601) | 是 | 事件实际发生时间（产生方时钟） |
| `recorded_at` | datetime (UTC ISO8601) | 是 | 事件被存储/接收的时间（与 occurred_at 区分，允许延迟） |
| `project_ref` | string / null | 否（仅系统级事件可空） | canonical project ref；项目相关事件必填，用于项目隔离与筛选 |
| `trace_id` | string | 是 | 一次用户任务的全局链路 ID；同一任务跨模块统一（§4） |
| `span_id` | string | 是 | 当前步骤的 span ID；同一 trace 内唯一 |
| `parent_span_id` | string / null | 否 | 父步骤 span ID；根 span 为空 |
| `run_id` | string / null | 否 | 运行级引用：workflow run / agent execution / evaluation run / tool run 的统称，按事件所属运行填写具体业务 ref |
| `node_run_id` | string / null | 否 | 工作流节点运行 ref（`workflow_node_runs` 业务引用）；非工作流事件为空 |
| `task_id` | string / null | 否 | `task_queue` 任务 ref（队列任务 ID） |
| `worker_id` | string / null | 否 | Worker 标识（`workers.worker_id` / 外部 worker 标识） |
| `actor_type` | string enum | 是 | `user` / `agent` / `worker` / `system` / `device`（新领域建议 user/agent/worker/system；device 用于旧设备体系兼容） |
| `actor_id` | string / null | 否 | 操作者 ID/业务引用（用户 ID、agent_ref、worker_ref、system 固定值）；不填密码/token |
| `resource_type` | string | 是 | 资源类型：MODEL / PROVIDER / AGENT / TOOL / CAPABILITY / KNOWLEDGE_BASE / WORKFLOW / EXECUTION_ENVIRONMENT / TASK / EVIDENCE / EVALUATION / API / OTHER |
| `resource_id` | string / null | 否 | 资源业务引用（如 `model_version_ref`、`tool_key`、`run_ref`、`evidence_ref`） |
| `status` | string | 是 | 事件结果/阶段状态（如 `STARTED/SUCCEEDED/FAILED/CANCELLED/SKIPPED/HEALTHY/UNHEALTHY/INFO`；具体事件类型见 §3） |
| `duration_ms` | integer / null | 否 | 步骤耗时（毫秒）；开始类事件为空或 0 |
| `error_code` | string / null | 否 | 标准化错误码（与 API/运行错误码对齐，如 `PERMISSION_DENIED`、`TIMEOUT`、`PROVIDER_ERROR`）；成功为空 |
| `payload_summary` | object (JSON) | 是（可为空对象） | 必要摘要/受控资源引用；**不得包含敏感字段**（§6），控制大小（建议 ≤ 4 KB 序列化后；大内容存证据/文件并只存引用） |
| `source_system` | string | 是 | 产生该事件的系统/模块：`api`、`developer_center`、`audit`、`model_runtime`、`provider`、`agent`、`tool`、`capability`、`knowledge`、`workflow`、`worker`、`execution_control`、`evaluation` 等 |

**兼容/扩展字段（可选，不破坏 Envelope）**：

| 字段 | 类型 | 说明 |
|---|---|---|
| `legacy_event_table` | string / null | 旧事件表名（如 `workflow_events`、`execution_control_events`、`api_calls`） |
| `legacy_event_id` | string / null | 旧表中的主键/业务引用（如 `event_ref`、`id`、`correlation_id` 对应行 ID） |
| `parent_event_id` | string / null | 可选：显式事件父子关系（与 span 体系互补） |
| `schema_uri` | string / null | 可选：特定事件类型的详细 JSON Schema 地址/版本 |

**JSON Schema 草案（供 P10 实现时校验；P1 不落库）**：

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "local-ai/event-envelope/v1",
  "title": "LocalAIEventEnvelope",
  "type": "object",
  "required": [
    "event_id", "event_type", "event_version", "occurred_at", "recorded_at",
    "trace_id", "span_id", "actor_type", "resource_type", "status",
    "payload_summary", "source_system"
  ],
  "properties": {
    "event_id": {"type": "string", "minLength": 8},
    "event_type": {"type": "string", "enum": [
      "MODEL_REQUEST", "MODEL_RESPONSE", "PROVIDER_HEALTH_CHANGED",
      "AGENT_STARTED", "AGENT_STEP_COMPLETED", "AGENT_FAILED",
      "TOOL_INVOKED", "TOOL_COMPLETED", "TOOL_FAILED",
      "KNOWLEDGE_RETRIEVED",
      "WORKFLOW_STARTED", "WORKFLOW_NODE_STARTED", "WORKFLOW_NODE_COMPLETED", "WORKFLOW_NODE_FAILED",
      "WORKER_HEARTBEAT", "WORKER_TASK_CLAIMED", "WORKER_TASK_COMPLETED",
      "EXECUTION_CANCELLED", "APPROVAL_REQUESTED", "APPROVAL_DECIDED",
      "EVALUATION_COMPLETED"
    ]},
    "event_version": {"type": "integer", "minimum": 1},
    "occurred_at": {"type": "string", "format": "date-time"},
    "recorded_at": {"type": "string", "format": "date-time"},
    "project_ref": {"type": ["string", "null"]},
    "trace_id": {"type": "string", "minLength": 1},
    "span_id": {"type": "string", "minLength": 1},
    "parent_span_id": {"type": ["string", "null"]},
    "run_id": {"type": ["string", "null"]},
    "node_run_id": {"type": ["string", "null"]},
    "task_id": {"type": ["string", "null"]},
    "worker_id": {"type": ["string", "null"]},
    "actor_type": {"type": "string", "enum": ["user", "agent", "worker", "system", "device"]},
    "actor_id": {"type": ["string", "null"]},
    "resource_type": {"type": "string"},
    "resource_id": {"type": ["string", "null"]},
    "status": {"type": "string"},
    "duration_ms": {"type": ["integer", "null"], "minimum": 0},
    "error_code": {"type": ["string", "null"]},
    "payload_summary": {"type": "object"},
    "source_system": {"type": "string"},
    "legacy_event_table": {"type": ["string", "null"]},
    "legacy_event_id": {"type": ["string", "null"]}
  },
  "additionalProperties": true
}
```

---

## 3. 事件类型规划

> 以下为**事件类型规划**，**不代表 P1 已实现全部事件生产者**。P1 只定义合同；各事件由对应阶段实现（P3 模型、P4 Provider、P5 Agent、P6 工作流扩展、P7 工具/能力、P8 知识库、P10 Worker/执行/统一观测）。现有旧事件表可先写入“兼容映射”，不要求立即改写全部生产者。

| 事件类型 | 触发时机 | 产生领域/阶段 | 建议 `resource_type` | 建议 `status` | 必带关联字段 |
|---|---|---|---|---|---|
| `MODEL_REQUEST` | 向模型发起请求（或运行实例加载/测试请求开始） | D02/D03（P3/P4） | MODEL / MODEL_VERSION | `STARTED`/`PENDING` | `trace_id`、`span_id`、`parent_span_id`、`run_id?`、`project_ref?`、`resource_id=model_version_ref` |
| `MODEL_RESPONSE` | 模型请求返回（成功/失败/超时/取消） | D02/D03（P3/P4） | MODEL / MODEL_VERSION | `SUCCEEDED`/`FAILED`/`CANCELLED`/`TIMEOUT` | 同上 + `duration_ms`、`error_code?`、`payload_summary.tokens` |
| `PROVIDER_HEALTH_CHANGED` | Provider 健康状态变化（健康检查/熔断/恢复） | D03（P4） | PROVIDER | `HEALTHY`/`DEGRADED`/`UNHEALTHY` | `resource_id=config_ref`、`trace_id`（系统探测 trace）、`payload_summary.previous_status/current_status` |
| `AGENT_STARTED` | Agent 执行开始（含规划开始） | D04（P5） | AGENT / AGENT_EXECUTION | `STARTED`/`RUNNING` | `trace_id`、`span_id`、`run_id=agent_execution_ref`、`project_ref` |
| `AGENT_STEP_COMPLETED` | Agent 完成一个规划/工具/模型步骤 | D04（P5） | AGENT_STEP / TOOL / MODEL | `SUCCEEDED`/`SKIPPED` | `trace_id`、`parent_span_id`、`run_id=agent_execution_ref`、`node_run_id?` |
| `AGENT_FAILED` | Agent 执行失败/超时/取消 | D04（P5） | AGENT_EXECUTION | `FAILED`/`TIMEOUT`/`CANCELLED` | `trace_id`、`run_id=agent_execution_ref`、`error_code`、`duration_ms` |
| `TOOL_INVOKED` | 工具调用开始（经权限/预检通过） | D05（P7/P10） | TOOL / TOOL_INVOCATION | `STARTED`/`QUEUED` | `trace_id`、`span_id`、`resource_id=tool_key`、`run_id=tool_run_ref`、`task_id?`、`worker_id?`、`project_ref` |
| `TOOL_COMPLETED` | 工具调用成功完成 | D05（P7/P10） | TOOL_INVOCATION | `SUCCEEDED` | 同 `TOOL_INVOKED` + `duration_ms`、`payload_summary.result_summary/evidence_ref` |
| `TOOL_FAILED` | 工具调用失败/取消/超时 | D05（P7/P10） | TOOL_INVOCATION | `FAILED`/`TIMEOUT`/`CANCELLED` | 同上 + `error_code` |
| `KNOWLEDGE_RETRIEVED` | 知识库检索完成（返回结果/空结果/失败） | D07（P8/P10） | KNOWLEDGE_BASE / KNOWLEDGE_RETRIEVAL | `SUCCEEDED`/`EMPTY`/`FAILED` | `trace_id`、`span_id`、`run_id=retrieval_ref`、`project_ref`、`resource_id=kb_ref`、`duration_ms`、`payload_summary.hit_count` |
| `WORKFLOW_STARTED` | 工作流运行开始 | D08（现有/P6） | WORKFLOW / WORKFLOW_RUN | `STARTED`/`RUNNING` | `trace_id`、`run_id=workflow_run_ref`、`project_ref`、`resource_id=definition_ref` |
| `WORKFLOW_NODE_STARTED` | 工作流节点开始执行 | D08（现有/P6） | WORKFLOW_NODE | `STARTED`/`RUNNING` | `trace_id`、`span_id`、`parent_span_id`、`run_id=workflow_run_ref`、`node_run_id`、`resource_id=node_key` |
| `WORKFLOW_NODE_COMPLETED` | 工作流节点成功完成（含被跳过/部分？建议 SKIPPED 也归 COMPLETED 的 status） | D08（现有/P6） | WORKFLOW_NODE | `SUCCEEDED`/`SKIPPED` | 同上 + `duration_ms`、`payload_summary.tool_run_ref?` |
| `WORKFLOW_NODE_FAILED` | 工作流节点失败/超时/取消 | D08（现有/P6） | WORKFLOW_NODE | `FAILED`/`TIMEOUT`/`CANCELLED` | 同上 + `error_code` |
| `WORKER_HEARTBEAT` | Worker 心跳/在线状态上报 | D09（现有/P10） | WORKER | `ONLINE`/`DEGRADED` | `worker_id`、`trace_id`（系统 heartbeat trace 或 `system` 固定 trace 规则见 §4.4）、`payload_summary.capabilities`（摘要） |
| `WORKER_TASK_CLAIMED` | Worker 领取任务 | D09（现有/P10） | TASK | `CLAIMED`/`RUNNING` | `trace_id`、`task_id`、`worker_id`、`project_ref?`、`run_id?` |
| `WORKER_TASK_COMPLETED` | Worker 完成任务（成功/失败/取消统一事件，status 区分） | D09（现有/P10） | TASK | `SUCCEEDED`/`FAILED`/`CANCELLED` | `trace_id`、`task_id`、`worker_id`、`run_id?`、`duration_ms`、`error_code?` |
| `EXECUTION_CANCELLED` | 执行被取消/超时强杀生效 | D09（现有 0035） | EXECUTION / TOOL_INVOCATION / WORKFLOW_RUN | `CANCELLED`/`TIMEOUT` | `trace_id`、`run_id`/`task_id`、`payload_summary.cancel_ref` |
| `APPROVAL_REQUESTED` | 工作流审批/任务审批/高风险工具审批请求挂起 | D08/D05/D01（现有 + P6） | APPROVAL | `PENDING`/`WAITING_APPROVAL` | `trace_id`、`run_id`/`node_run_id`、`project_ref`、`payload_summary.approval_ref` |
| `APPROVAL_DECIDED` | 审批通过/驳回 | D08/D05/D01（现有 + P6） | APPROVAL | `APPROVED`/`REJECTED` | 同上 + `payload_summary.decided_by/decided_at` |
| `EVALUATION_COMPLETED` | 一次评估运行完成（成功/失败） | D11（P10/P11） | EVALUATION / EVALUATION_RUN | `SUCCEEDED`/`FAILED` | `trace_id`、`run_id=eval_run_ref`、`project_ref`、`duration_ms`、`payload_summary.score_summary` |

**状态命名约定**：`STARTED`/`RUNNING`/`QUEUED`/`CLAIMED` 表示进行中；`SUCCEEDED`/`PARTIAL`/`SKIPPED`/`APPROVED`/`HEALTHY`/`ONLINE` 表示成功/正常；`FAILED`/`TIMEOUT`/`CANCELLED`/`REJECTED`/`EMPTY`/`DEGRADED`/`UNHEALTHY` 表示失败/异常/非成功。旧字段（如工作流节点状态 `waiting_approval`、工具 15 态）在兼容映射中保留原值，不强行改写旧表语义。

---

## 4. Trace 关联规则

### 4.1 同一个用户任务使用同一个 `trace_id`

```text
用户请求 / 前端动作
  → API 请求（HTTP，注入/回显 X-Request-ID；新链路生成 trace_id）
  → Agent（规划 / 步骤）
  → Model Provider（推理/Embedding/Rerank）
  → Tool（工具调用）
  → Workflow（DAG 运行 / 节点）
  → Worker（队列任务/进程）
  → Evidence（证据落盘/校验）
  → Result（结果校验/返回/展示）
```

- 同一任务链路的所有事件必须携带同一个 `trace_id`；由入口（API Gateway/请求上下文）创建并向下游透传。
- 异步任务（队列/Worker/工作流）必须把 `trace_id` 随任务负载持久化（`task_queue` 任务元数据/业务表字段/工作流上下文），Worker 领取后继续沿用；不能因为跨进程/跨 Worker 丢失。
- 重试默认沿用原 `trace_id`，重试步骤使用新的 `span_id` 并设置 `parent_span_id` 指向原步骤（或新建 `retry_span`）；重新规划（re-plan）可在同一 `trace_id` 下新增规划 span，若产生新运行记录则在 `run_id` 区分。
- 取消/超时事件使用原任务 `trace_id`，保证可从原请求追到取消结果。

### 4.2 `span_id` 与 `parent_span_id`

- 每个独立执行步骤有自己的 `span_id`（同一 trace 内唯一，建议随机短 ID 如 16 hex）。
- 父子关系用 `parent_span_id` 表示：API 根 span → Agent run span → Model request span / Tool invocation span / Knowledge retrieval span；Workflow run span → Node run span → 子 Tool/Model span。
- 允许并行兄弟 span（相同 `parent_span_id`），按 `span_id`/`occurred_at` 排序；`parent_span_id` 为 null 的事件是该 trace 的根（通常只有 1 个 API/入口根 span）。
- 没有独立步骤的轻量事件可复用最近的 span；但**不得伪造跨任务的 parent**。

### 4.3 其他 ID 语义

| 字段 | 语义 | 示例 |
|---|---|---|
| `run_id` | 运行实例统一引用：按事件来源填具体业务 ref：workflow_run_ref、agent_execution_ref、tool_run_ref、eval_run_ref、retrieval_ref | `WRUN-xxxx` / `AEX-xxxx` / `TRUN-xxxx` |
| `node_run_id` | 仅工作流节点运行 ref | `WNR-xxxx` |
| `task_id` | 队列任务引用（`task_queue` 业务 ID/ref） | `TASKQ-xxxx` |
| `worker_id` | Worker 标识 | `WRK-xxxx` / `worker-agent` 注册 ID |
| `resource_id` | 事件作用的资源业务引用 | model_version_ref / provider config_ref / tool_key / capability_ref / kb_ref / definition_ref / evidence_ref |

### 4.4 系统级 trace（无用户请求的事件）

健康检查、Worker 心跳、定时预算巡检等系统事件没有用户请求：必须使用 `actor_type="system"`，`trace_id` 使用稳定的系统链路规则（如 `sys:<source_system>:<scope_ref>:<date-hour>` 或独立随机 trace_id 但同一周期/同一探测序列一致），`project_ref` 可空；不得复用无关用户任务的 trace_id。具体格式由 P10 实现时确定并写入事件 schema 说明。

### 4.5 关联示例

```mermaid
flowchart TD
  A["API 请求 span=root trace=T1"] --> B["Agent 规划 span=S-agent trace=T1 parent=root"]
  B --> C["Model 请求 span=S-model trace=T1 parent=S-agent"]
  C --> D["Tool 调用 span=S-tool trace=T1 parent=S-agent"]
  D --> E["Workflow 运行 span=S-wf trace=T1 parent=S-agent"]
  E --> F["Node A span=S-nodeA trace=T1 parent=S-wf"]
  F --> G["Tool 调用 span=S-toolA trace=T1 parent=S-nodeA"]
  E --> H["Node B span=S-nodeB trace=T1 parent=S-wf"]
  H --> I["Worker 任务 span=S-worker trace=T1 parent=S-nodeB"]
  G --> J["Evidence span=S-evidence trace=T1 parent=S-nodeA"]
  I --> J
  J --> K["Result 返回 span=S-result trace=T1 parent=root"]
```

---

## 5. 旧事件表兼容策略

**原则**：不删除旧事件表、不改变旧表读写语义、P1 不做大规模历史事件迁移；统一事件模型必须能够**关联**旧记录。

| 旧表 | `source_system` | 兼容映射目标事件类型（建议） | `legacy_event_table` / `legacy_event_id` | 迁移/改造阶段 |
|---|---|---|---|---|
| `api_calls` | `developer_center` | 请求开始/完成可映射 `TOOL_*`? 不强行映射；保留 HTTP 观测表；新事件引用其 `request/correlation_id` | `api_calls` / 行 `id` 或 `correlation_id` | P10：可选加 `trace_id`/`span_id` 列；不重写历史行 |
| `audit_log` | `audit` | `APPROVAL_*` 等审计类可通过独立审计记录保留；不把审计当执行事件 | `audit_log` / 行 `id` | 不清洗；新增审计继续写 `audit_log` + 可选统一事件 |
| `task_events` | `legacy_task` | 不强行迁移；旧任务视图保持；如需要可映射 `WORKER_TASK_*` 摘要 | `task_events` / 行 `id` | P10 按需只读兼容视图 |
| `workflow_events` | `workflow` | `WORKFLOW_STARTED` / `WORKFLOW_NODE_STARTED` / `WORKFLOW_NODE_COMPLETED` / `WORKFLOW_NODE_FAILED` / `APPROVAL_*` | `workflow_events` / `event_ref` | P6 扩展节点类型时同步产出兼容事件；P10 统一接入 |
| `worker_events` | `worker` | `WORKER_HEARTBEAT` / `WORKER_TASK_CLAIMED` / `WORKER_TASK_COMPLETED` | `worker_events` / 行 `id` | P10 |
| `execution_control_events` | `execution_control` | `EXECUTION_CANCELLED`（取消/超时类） | `execution_control_events` / 行 `id`/`event_ref` | P10 |
| `tool_state_events` | `tool` | 非调用事件：作为工具生命周期审计/状态事件；可映射 `TOOL_INVOKED` 之外的补充审计（如 CONFIG_REQUIRED/READY 变化） | `tool_state_events` / `event_ref` | 保留；P7 统一能力档案读取 |
| `finding_events` | `findings` | 不映射为执行事件；作为发现项生命周期事件/评估证据 | `finding_events` / 行 `id` | P9/P10 |
| `evidence_records` | `evidence_service` | 不是事件表，但事件 `payload_summary.evidence_ref` 引用它；必要时发 `TOOL_COMPLETED` 等带 evidence_ref | `evidence_records` / `evidence_id` | 保留 |

**兼容落地要求（P10 执行）**：

1. 统一事件表（规划 `observability_events`）冗余 `legacy_event_table`、`legacy_event_id`、`source_system`，允许通过 `(legacy_event_table, legacy_event_id)` 反查旧记录。
2. 旧表可继续按原格式写入；写入旧事件的地方可同时/通过桥接器生成统一 Envelope（双写期间以旧表为准，统一事件用于跨模块 trace 查询）；不得为迁移而中断旧功能。
3. 历史事件不做批量回填/不删除；如需回填仅按需增量（且保留关联），P1–P9 不做。
4. `trace_id` 的传播：现有 `correlation_id`（HTTP/审计）继续保留；P10 起在 API 入口生成/接收 `trace_id`（可用 `X-Trace-ID` / W3C `traceparent` 映射）并写入 `api_calls`（按需加列）与业务表/队列负载；在没有 `trace_id` 的旧记录中允许为 null，新记录不得缺失。

---

## 6. 数据安全与脱敏规则

**事件（含 `payload_summary`、错误信息、日志）绝对不得保存**：

- 密码（password / passphrase / 口令）；
- Token（JWT、Bearer token、设备令牌、会话 token、API token、refresh token）；
- 私钥（private key、SSH key、证书私钥）；
- API Secret / 云访问密钥 / 加密密钥（API key、secret、access key）；
- 未脱敏认证头（`Authorization`、`Cookie`、`Set-Cookie`、`X-Device-Token` 等）；
- 不必要的原始敏感输入（完整 prompt/响应原文、用户原始隐私数据、未脱敏文档正文、凭据明文）。

**允许保存**：

- 资源引用/业务 ID（`project_ref`、`run_id`、`evidence_ref`、`capability_ref`、`tool_key`、`model_version_ref` 等）；
- 必要摘要：状态、耗时、Token 计数、结果数量、截断后的错误码/错误摘要（≤ 约定长度）、哈希（SHA-256）；
- 受控路径引用（不暴露宿主机敏感目录细节的存储引用）；
- 脱敏后的参数/结果摘要（如 `{"param_keys": [...], "rows": 3}`，不包含参数值中的密钥）。

**脱敏实施要求（P10 / 各生产者）**：

1. 统一使用中央脱敏工具（可复用/扩展现有 `backend/developer_center` 与 `audit` 中的 `[REDACTED]` 处理思路），对 key 名匹配 `password|passwd|secret|token|authorization|cookie|api[_-]?key|private[_-]?key|credential` 的值一律替换 `[REDACTED]`，且不误伤 `authorization_requirement` 等业务字段名。
2. 错误信息入库前裁剪堆栈与凭据，只保留 `error_code` + 脱敏消息摘要（≤ 500 字符）；响应体/模型输出原文只存证据引用（受控证据存储）或摘要哈希。
3. Provider 配置/凭据：`ProviderConfiguration` 仅存 `credential_ref`；`ProviderRequest`/事件禁止记录 `Authorization`、API key、完整 endpoint userinfo；详见 `LOCAL_AI_PERMISSION_MATRIX.md` Secret 规则。
4. 日志/事件导出、前端展示同样遵守脱敏；提供测试：构造含敏感字段样例，断言输出 `[REDACTED]` 或省略。

---

## 7. 事件合同与项目隔离/权限

- 事件写入时保留 `project_ref`（项目相关事件必填）；查询事件/时间线必须按调用者可见项目过滤（`AuthzContext.campaign_ids` / `scope_query` 等价逻辑），不允许仅凭 `trace_id` 跨项目读取。
- `payload_summary` 只存调用者有权看到的资源引用；跨项目共享资源的事件仍需按事件所属项目授权。
- `actor_type=agent`/`worker` 的事件需记录其代表/所属调用者（可在 payload 摘要中保留 `initiated_by`）用于审计；事件本身不构成授权依据，每次执行仍需重新权限检查（见权限矩阵）。

---

## 8. `development-monitor` 定位与事件边界

P0 已证明 `development-monitor/` 是独立 FastAPI + WebSocket + SQLite + React 项目（默认 `127.0.0.1:8787`），主后端/前端未引用，独立测试 10 文件/49 用例。

**P1 决定（ADR-010）**：

1. `development-monitor` 定位为**开发期辅助工具**（开发过程采集：文件变更/Git/测试进度/AI 任务上报），**不是平台运行监控后端**。
2. 不将其 SQLite 数据合并到主平台数据库；不让它与主平台重复实现任务队列、执行控制或模型注册中心；不拥有第二套 AI 模型注册中心。
3. 可参考其 WebSocket 实时事件展示技术（作为 P10 Observability 前端实时展示的技术参考，不直接复制数据层）。
4. 统一未来事件字段约定：其未来如需展示平台运行事件，应消费主平台 Observability API（P10）输出，字段遵守本 Event Contract；在 P10 前保持独立、不强行改造。
5. 主平台前端“实时展示”数据来源 = 主平台 Observability API（P10 落地），不是 development-monitor。

---

## 9. 事件生产/接入责任矩阵（规划）

| 阶段 | 事件生产者范围 | 说明 |
|---|---|---|
| P1（本阶段） | **无新增生产者** | 只定义合同与 JSON Schema；旧事件表保留原样（P1 不改代码） |
| P3 Model | `MODEL_REQUEST`/`MODEL_RESPONSE`（模型加载/测试优先） | 先接入模型测试运行；不阻塞模型中心主流程 |
| P4 Provider | Provider 请求/健康事件 | 统一调用层产生，写 `trace_id`/`span_id`，脱敏 |
| P5 Agent | `AGENT_STARTED`/`AGENT_STEP_COMPLETED`/`AGENT_FAILED` | 每个步骤 span 化 |
| P6 Workflow | 扩展节点产生 `WORKFLOW_NODE_*` 兼容事件 | 不重写旧 4 节点行为；新节点接入合同 |
| P7 Tool/Capability | `TOOL_INVOKED`/`TOOL_COMPLETED`/`TOOL_FAILED`、能力验证/调用 | 复用 `tool_execution_runs` 并关联 legacy 表 |
| P8 Knowledge | `KNOWLEDGE_RETRIEVED` | 检索记录与 trace 关联 |
| P10 Observability | 统一事件存储/查询 API、Worker/执行事件、实时展示 | 汇总所有来源；旧表兼容映射；不加空壳页 |
| P11 Evaluation | `EVALUATION_COMPLETED` | 评估结果与能力指标 |

---

## 10. P1 未实现声明与验收要点

- P1 **没有**实现统一事件存储表、事件写入服务、事件查询 API、WebSocket 实时推送、旧事件迁移；这些属于 P10。
- P1 交付：本文件（Envelope 字段、20 类事件规划、trace/span 规则、旧表兼容、脱敏规则、development-monitor 定位）+ 权限/API/前端文档中的一致性引用 + `docs/status/evidence/local_ai_p1_architecture_check.json` 校验。
- 验收检查项（脚本校验）：文件存在；包含全部 22 个 Envelope 字段名；包含全部 21 个事件类型名（其中 `AGENT_STEP_COMPLETED` 等）；包含 `trace_id`、`span_id`、`parent_span_id` 规则；包含敏感字段规则；包含旧表兼容字段 `legacy_event_table`/`legacy_event_id`/`source_system`；包含 `development-monitor` 定位声明；P10 前不得声称事件实现完成。