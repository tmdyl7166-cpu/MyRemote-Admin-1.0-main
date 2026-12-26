# LOCAL_AI 后端 API 合同（API Contract）

- 文档编号：`ARCH-LOCAL-AI-006`
- 阶段：`TASK-LOCAL-AI-P1-001`
- 版本：1.0（2026-12-26）
- 关联：`LOCAL_AI_PLATFORM_ARCHITECTURE.md` §7 / `LOCAL_AI_PERMISSION_MATRIX.md` / `LOCAL_AI_EVENT_CONTRACT.md` / `docs/status/LOCAL_AI_P0_REPOSITORY_AUDIT.md`
- 现状基线：`backend/api/v1/` 30 个路由文件，**244 API 操作 / 206 唯一路径**（P0 实测，`app.openapi()` 交叉核对）；现有 API 全部保留兼容。
- **P1 不编写任何新 API 实现、不为未实现功能创建返回假数据的接口。** 本文是 P3–P10 新 API 的合同与命名规划。

---

## 1. 总则

1. **前缀**：新 API 使用 `/api/v1/`（沿用现有前缀）；不新建 `/api/v2` 或平行网关。资源命名使用复数 kebab-case（`/knowledge-bases`、`/evaluations`），资源引用使用业务 ref（如 `{model_ref}`、`{agent_ref}`）。
2. **旧 API 兼容**：现有 244 操作/206 路径的路径、方法、请求/响应语义、权限校验在 P1–P12 保持兼容；不得为了新平台改名/删除旧端点。旧端点如需扩展字段，只做向后兼容的新增（option）。
3. **路由层薄、服务层厚**：路由只做参数/Schema 校验、取得 `AuthzContext`、调用领域/服务层；不在路由里写业务规则；ORM 不含执行流程；Agent/Worker 不直接访问 DB。
4. **唯一授权入口**：每个新端点必须声明所需作用域（GLOBAL/PROJECT/PRIVATE/SHARED）与操作（READ/CREATE/UPDATE/DELETE/EXECUTE/PUBLISH/APPROVE/ADMINISTER），并通过 `AuthzContext`（`ensure_project`/`require`/`has`/`scope_query`）校验；权限矩阵见 `LOCAL_AI_PERMISSION_MATRIX.md`。
5. **未实现就如实返回**：新端点只有在对应阶段真实实现后才注册路由；未实现的能力不得注册返回 mock/硬编码数据的端点。现有明确标注 `not_implemented` 的响应（如旧能力调用/Developer Center 未实现项）保持如实语义，不伪造成功。
6. **可追溯**：每个请求必须具备/生成 `request_id`（现有 `X-Request-ID` 回显）与 `trace_id`（新链路/P10 起全链路透传）；写操作写 `audit_log`；执行类/领域事件遵守 `LOCAL_AI_EVENT_CONTRACT.md`。

---

## 2. 请求规范

| 项目 | 约定 |
|---|---|
| 方法与路由 | 遵循 REST：`GET` 查询、`POST` 创建/动作、`PATCH` 部分更新、`PUT` 整体配置替换、`DELETE` 归档/删除（需遵守删除规则）；动作类用子资源路径（`/runs`、`/cancel`、`/verify`、`/publish`） |
| Content-Type | `application/json; charset=utf-8`；文件/大对象使用受控上传端点或存储引用，不把模型/索引大文件放进普通 JSON |
| 认证 | 沿用现有 JWT Bearer（登录 `POST /api/v1/auth/login`）；Worker/设备令牌沿用现有机制，不能当用户令牌使用（已有测试） |
| 路径/查询参数 | `snake_case`；资源 ref 做路径参数；列表过滤用 query（`project_ref`、`status`、`q`、`created_after` 等）；项目相关请求必须传/落到 `project_ref`（或由资源解析并校验项目权限） |
| 请求体 | 使用 Pydantic Schema（`*Request`）；拒绝未知敏感明文（如 Provider 配置中的 `api_key`/`secret`/`password` 字段返回 422，只接受 `credential_ref`）；幂等动作支持 `Idempotency-Key` 头或请求体 `idempotency_key`（运行/执行类，参照工作流 `(definition_id, idempotency_key)` 唯一约束） |
| 批量 | 默认不提供隐式批量越权接口；批量查询按分页限制；批量删除/执行需显式设计与审批（后续阶段） |
| 最大体/超时 | 沿用现有服务配置与网关限制；超时/取消/预算通过 D09 执行控制返回明确错误码与状态 |

---

## 3. 响应规范

### 3.1 新 API 标准响应封装（P3 起统一使用；旧 API 保持现状不强制改造）

**成功（单对象）**：

```json
{
  "data": { "model_ref": "MDL-...", "name": "local-coder-7b", "status": "READY" },
  "meta": {
    "request_id": "req-...",
    "trace_id": "trace-...",
    "span_id": "span-..."
  },
  "error": null
}
```

**成功（列表/分页）**：

```json
{
  "data": [ { "...": "..." } ],
  "meta": {
    "request_id": "req-...",
    "trace_id": "trace-...",
    "page": 1,
    "page_size": 20,
    "total": 42,
    "has_next": true
  },
  "error": null
}
```

**失败**：

```json
{
  "data": null,
  "meta": { "request_id": "req-...", "trace_id": "trace-..." },
  "error": {
    "code": "TOOL_NOT_READY",
    "message": "工具当前状态为 REGISTERED，只有 READY 可以调用",
    "details": { "resource_type": "TOOL", "resource_id": "nmap" }
  }
}
```

**约定**：

- 新 API 成功 HTTP 2xx；创建 `201`；异步受理 `202`（返回 `run_ref`/`task_id` 与查询方式）；无内容 `204` 可用但需统一文档。
- `error` 字段在成功时固定 `null`；失败时 `data=null`；`error.details` 不得包含 Secret/Token/内部堆栈。
- 旧端点继续使用现有 FastAPI 响应结构（如 `{"detail": ...}` 或旧模型），**不做破坏性包装改造**；如需统一，在 P2/P10 通过版本兼容或新端点渐进实现并更新 `docs/api/`。
- 响应中的资源状态枚举必须与领域状态一致（见 §6）；未实现/不可用状态用明确枚举/错误码，不得以 `READY` 伪装。

### 3.2 分页/排序/过滤

- 查询参数：`page`（默认 1，≥1）、`page_size`（默认 20，最大 100，超出按 422 或截断为 100 需统一实现并写明）、`sort`（白名单字段，如 `created_at`、`-created_at`）、过滤参数按资源定义（`project_ref`、`status`、`category`、`q`）。
- `meta` 返回 `page`、`page_size`、`total`、`has_next`（总数可用时）或 `next_cursor`（大列表/事件流可用 cursor，二选一并在端点文档写明）。
- 项目过滤强制生效：普通项目成员默认仅返回其有权项目；`project_ref` 指定无权项目返回 404（按不存在处理）或 403（遵循现有 `AuthzContext` 行为，不新增枚举泄漏）。

---

## 4. 错误码规范

### 4.1 HTTP 状态码

| HTTP | 含义 | 典型 `error.code` |
|---|---|---|
| 400 | 请求格式/参数语义错误 | `INVALID_ARGUMENT`、`INVALID_STATE` |
| 401 | 未认证/令牌无效/过期 | `AUTH_REQUIRED`、`AUTH_INVALID` |
| 403 | 已认证但无权限（含观察方写操作、Agent 越权、非项目成员） | `PERMISSION_DENIED` |
| 404 | 资源不存在或无权访问（按不存在处理） | `RESOURCE_NOT_FOUND` |
| 409 | 冲突/状态不允许/幂等冲突/依赖阻塞 | `STATE_CONFLICT`、`DUPLICATE_RESOURCE`、`DEPENDENCY_BLOCKED`、`IDEMPOTENCY_CONFLICT` |
| 422 | Schema 校验失败（Pydantic/字段类型/敏感字段拒绝） | `VALIDATION_ERROR`、`SECRET_FIELD_FORBIDDEN` |
| 429 | 频率/并发/预算限额 | `RATE_LIMITED`、`BUDGET_EXCEEDED` |
| 500 | 内部错误（响应只给脱敏摘要+request_id） | `INTERNAL_ERROR` |
| 503 | 依赖服务不可用（模型/Provider/Worker/向量存储等） | `SERVICE_UNAVAILABLE`、`MODEL_UNAVAILABLE`、`PROVIDER_UNHEALTHY` |

> 现有旧端点可能使用 `{"detail": "..."}` 与既有状态码；新端点使用本表 + `error.code`；领域级错误码统一在 `backend/core/errors`（规划）或各领域错误枚举中定义，禁止无码字符串。

### 4.2 领域错误码（规划，按阶段实现）

| 领域 | 错误码示例 | 含义/HTTP |
|---|---|---|
| 通用/权限 | `PERMISSION_DENIED`(403)、`RESOURCE_NOT_FOUND`(404)、`STATE_CONFLICT`(409)、`VALIDATION_ERROR`(422) | 与现有行为兼容 |
| Model | `MODEL_NOT_READY`、`MODEL_FILE_MISSING`、`MODEL_LOAD_FAILED`、`MODEL_CONFLICT` | 409/503/422 |
| Provider | `PROVIDER_UNHEALTHY`、`PROVIDER_DISABLED`、`PROVIDER_BINDING_MISSING`、`CREDENTIAL_REF_INVALID`、`PROVIDER_ERROR` | 503/409/422/502（按实现） |
| Agent | `AGENT_NOT_PUBLISHED`、`AGENT_BINDING_INVALID`、`AGENT_BUDGET_EXCEEDED`、`AGENT_STEP_FAILED`、`PLAN_FAILED` | 409/422/429 |
| Tool | `TOOL_NOT_READY`、`TOOL_NOT_FOUND`、`TOOL_DEPENDENCY_MISSING`、`TOOL_APPROVAL_REQUIRED`、`TOOL_EXECUTION_FAILED`、`TOOL_TIMEOUT` | 沿用现有工具调用明确原因 + 新码 |
| Capability | `CAPABILITY_NOT_READY`、`CAPABILITY_UNAUTHORIZED`、`CAPABILITY_DEPENDENCY_MISSING`、`CAPABILITY_VERIFICATION_FAILED` | 409/403/422 |
| Knowledge | `KNOWLEDGE_BASE_NOT_READY`、`KNOWLEDGE_INDEX_MISSING`、`KNOWLEDGE_EMBEDDING_UNAVAILABLE`、`KNOWLEDGE_EMPTY` | 409/503 |
| Workflow | `GRAPH_INVALID`、`GRAPH_VERSION_NOT_PUBLISHED`、`WORKFLOW_RUN_NOT_FOUND`、`WORKFLOW_WAITING_APPROVAL`、`WORKFLOW_IDEMPOTENCY_CONFLICT` | 沿用现有工作流语义（422/409） |
| Execution | `QUEUE_FULL`、`TASK_LEASE_EXPIRED`、`EXECUTION_CANCELLED`、`EXECUTION_TIMEOUT`、`WORKER_UNAVAILABLE`、`BUDGET_EXCEEDED` | 429/409/503 |
| Evaluation | `EVALUATION_SUITE_INVALID`、`EVALUATION_RUN_FAILED`、`EVALUATION_CASE_ERROR` | 422/409 |
| 未实现 | `NOT_IMPLEMENTED` | 403/409/501 仅在现有显式未实现接口保留；新 API 未实现不注册路由 |

---

## 5. 权限、审计与追踪

1. **权限声明**：每个新端点必须在路由文档/代码注释/Schema 元数据中声明：所需作用域、所需动作、所需权限码（现有码或候选码）。实现时用 `AuthzContext` 校验，禁止仅前端菜单隐藏；鉴权失败返回 403/404 并审计拒绝（沿用 `audit_denial` 思路）。
2. **审计**：所有写操作（CREATE/UPDATE/DELETE/EXECUTE/PUBLISH/APPROVE/ADMINISTER）需写 `audit_log`（复用现有 `audit_log` 字段：actor/action/object/result/前后脱敏摘要/risk/source_ip/correlation_id，后续可加 `trace_id`/`span_id`）；禁止在审计中写明文 Secret。
3. **trace_id**：新 API 入口生成/接收 `trace_id` 并放入 `meta.trace_id`；向下传给服务/队列/事件；与现有 `X-Request-ID`/`correlation_id` 共存（`X-Request-ID` 继续回显；P10 起支持 `traceparent`/`X-Trace-ID` 映射）；响应头回显 `X-Request-ID`（及 P10 后 `X-Trace-ID`）。
4. **幂等**：运行/执行/能力验证/评估等可重试创建使用 `idempotency_key`，重复返回同一资源并标记 `idempotent_replay: true`（沿用工作流现有模式）；冲突返回 409。
5. **删除/归档**：`DELETE` 默认软删除/归档；若被依赖/运行引用返回 409 `DEPENDENCY_BLOCKED`；硬删除需 SA 权限+依赖检查 0+明确确认（不在 P1 实现）。
6. **Provider Secret**：请求 Schema 禁止 `api_key`/`secret`/`password`/`private_key` 明文；只接受 `credential_ref`；响应永不含 Secret（列表/详情/错误/导出/日志）；脱敏由响应序列化层与事件层共同保证。
7. **审批职责分离**：`APPROVE` 端点校验审批人权限且审批人 ≠ 发起人；不能只依赖前端按钮；审批结果写审计与事件。

---

## 6. 状态枚举规范

| 对象/场景 | 状态枚举（沿用现有或规划） | 说明 |
|---|---|---|
| 工具生命周期（既有） | 15 态（`tool_state.py` 定义） | 不改；`READY` 为唯一可执行态；API 返回实际 `lifecycle_state` |
| 工作流版本（既有） | `DRAFT` / `FROZEN` / 发布（`current_version` 指向） | 沿用现有行为，不改 |
| 工作流运行（既有） | 现有实现值（如 `SUCCEEDED`/`PARTIAL`/`FAILED`/`WAITING_APPROVAL`/`CANCELLED` 等，以 `workflow_engine.py` 为准） | P6 扩展新节点沿用旧状态 + 兼容新状态；不改变旧 4 节点语义 |
| 工具执行（既有） | 以 `tool_execution_runs`/`tool_run.py` 为准（QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED/TIMEOUT 等） | 新工具/能力调用复用 |
| 模型版本（规划） | `REGISTERED` / `VALIDATING` / `READY` / `FAILED` / `DEPRECATED` / `RETIRED` | P3 实现 |
| 模型实例（规划） | `STOPPED` / `LOADING` / `READY` / `UNHEALTHY` | P3 实现 |
| Provider / 请求（规划） | Provider：`ENABLED`/`DISABLED`/`DEGRADED`/`UNHEALTHY`；请求：`PENDING`/`RUNNING`/`SUCCEEDED`/`FAILED`/`CANCELLED`/`TIMEOUT` | P4 实现 |
| Agent（规划） | 定义/版本：`DRAFT`/`FROZEN`/`PUBLISHED`/`DEPRECATED`/`ARCHIVED`；执行：`QUEUED`/`RUNNING`/`WAITING_APPROVAL`/`SUCCEEDED`/`FAILED`/`CANCELLED`/`TIMEOUT` | P5 实现 |
| 能力档案（规划） | `UNINSTALLED` / `CONFIG_REQUIRED` / `READY` / `DEGRADED` / `UNAVAILABLE` / `DEPRECATED`；验证：`PENDING`/`PASSED`/`FAILED`/`ERROR` | P7 实现 |
| 知识库（规划） | `CREATING`/`INDEXING`/`READY`/`DEGRADED`/`FAILED`/`ARCHIVED` | P8 实现 |
| 评估（规划） | `QUEUED`/`RUNNING`/`SUCCEEDED`/`FAILED`/`CANCELLED`；用例 `PASSED`/`FAILED`/`ERROR` | P10/P11 实现 |
| 统一事件（合同） | 见 `LOCAL_AI_EVENT_CONTRACT.md` §3 | P10 实现；旧事件表原值兼容 |

> 新 API 返回状态不得自造与领域模型冲突的别名；如旧/新命名不同，API 响应内保留 `status` 原值并提供 `status_label`（仅展示用，不用于判定）。

---

## 7. 逻辑 API 规划（P1 仅规划，**不实现、不注册、不返回假数据**）

### 7.1 用户建议的 9 个资源入口与现状

| 逻辑入口 | 现状（P0 实测） | 规划归属阶段 | 合同说明 |
|---|---|---|---|
| `GET /api/v1/models` | **不存在**（PLANNED） | P3 | 列表：`ModelArtifact`/`ModelVersion` 摘要，分页+过滤；权限：GLOBAL 元数据 READ / PROJECT 成员； Schema：`ModelListResponse`（`data[]` 字段：`model_ref`、`name`、`version`、`format`、`quantization`、`context_length`、`status`、`capabilities[]`、`project_ref`、`updated_at`）；服务边界：Model Domain Service → D02 仓储；错误：`MODEL_*`；测试：列表分页/项目过滤/未认证 401/观察方 403 写不适用 |
| `GET /api/v1/providers` | **不存在**（PLANNED） | P4 | 列表/脱敏配置（只显示 `credential_ref` 指纹/状态，不返回 Secret）；权限 GLOBAL/PROJECT READ；`ProviderListResponse`（`provider_ref`、`kind`、`display_name`、`enabled`、`health_status`、`model_bindings_count`）；服务：Provider Domain；测试：Secret 永不出现（响应/日志/审计） |
| `GET /api/v1/agents` | **不存在**（PLANNED） | P5 | 列表（定义/版本摘要）；`AgentListResponse`（`agent_ref`、`name`、`role`、`visibility`、`latest_version`、`status`、`project_ref`）；权限矩阵见 AGENT 表；测试：项目隔离/观察方只读/未发布状态如实 |
| `GET /api/v1/tools` | **已存在**（`backend/api/v1/tools.py`，当前为工具台账/生命周期视图） | 既有 + P7 扩展 | **保留旧端点/响应兼容**；P7 在既有资源上扩展版本/依赖/类型与调用；不新建第二套 `/tools` |
| `GET /api/v1/capabilities` | **已存在**（`backend/api/v1/capabilities.py`，旧攻方能力目录，4 操作） | 既有 + P7 迁移扩展 | **保留旧端点兼容**；P7 以统一能力档案为事实来源，旧 `capability_catalog` 迁入 `legacy_source`；现有 `POST /capabilities/{key}/invoke` 语义迁移但旧调用方保持可用 |
| `GET /api/v1/knowledge-bases` | **不存在**（PLANNED） | P8 | 列表：`kb_ref`、`name`、`kind`、`status`、`project_ref`、`doc_count`、`index_status`；权限：项目成员 READ / 观察方只读；服务：Knowledge Domain；测试：项目过滤、未授权 404/403、无索引时明确 `INDEXING`/`FAILED` |
| `GET /api/v1/workflows` | **已存在**（`backend/api/v1/workflows.py`，13 操作：定义/版本/运行/审批/预算/取消） | 既有 + P6 扩展 | **保留旧端点/响应兼容**；P6 在既有节点/版本/运行合同上增加条件/并行/子流程/Agent 节点字段；不改变现有 4 节点行为 |
| `GET /api/v1/executions` | `/api/v1/executions/*` 已有 6 条控制面端点（budgets/cancel/cancel-requests/events/processes）；**无统一执行列表** | 既有 + P10 扩展 | 保留现有控制面端点；P10 统一执行列表规划为 `GET /api/v1/executions/runs`（避免与现有控制面路由语义冲突；若需 `GET /api/v1/executions` 需单独评审路由顺序与兼容性，P1 不实现）；返回 `execution_ref/kind/status/trace_id/project_ref/run_id` |
| `GET /api/v1/evaluations` | **不存在**（PLANNED） | P10/P11 | 列表：`suite_ref`、`name`、`target_domain`、`latest_run`、`status`、`project_ref`；权限：项目成员 READ；服务：Evaluation Domain；测试：空态真实、无 mock 指标 |

### 7.2 规划中的端点总表（P3–P11，均为 PLANNED，P1 不创建）

| 领域/阶段 | 方法与路径（规划） | 作用 | 请求/响应要点 | 权限（逻辑） | 服务边界 |
|---|---|---|---|---|---|
| Model P3 | `GET /api/v1/models` | 模型列表 | 分页/过滤；`ModelSummary` | GLOBAL/PROJECT READ | ModelService |
| Model P3 | `POST /api/v1/models` | 登记模型制品/版本 | `ModelCreateRequest`（路径引用/哈希/能力，不上传大文件到 JSON） | GLOBAL 仅 SA；PROJECT 管理权限 | ModelService → artifact/version |
| Model P3 | `GET /api/v1/models/{model_ref}` | 模型详情 | 版本/能力/实例/健康摘要 | 同上 READ | ModelService |
| Model P3 | `POST /api/v1/models/{model_version_ref}/instances` | 加载/启动实例（llama.cpp） | 参数/预算；返回 `instance_ref`/状态 | EXECUTE/管理权限 | ModelRuntime + Execution |
| Model P3 | `POST /api/v1/models/{model_version_ref}/test-runs` | 模型测试/性能 | 返回 `test_run_ref`，202 异步可选 | EXECUTE | ModelService → Queue |
| Provider P4 | `GET /api/v1/providers` | Provider/配置列表（脱敏） | `ProviderSummary` 不含 Secret | GLOBAL/PROJECT READ | ProviderService |
| Provider P4 | `POST /api/v1/providers/configurations` | 创建配置（`credential_ref`） | 拒绝明文 secret 字段（422） | 管理权限 + `credential.read` | ProviderService |
| Provider P4 | `POST /api/v1/providers/configurations/{config_ref}/health-checks` | 健康检查 | 返回状态/延迟 | EXECUTE/管理 | ProviderService |
| Provider P4 | `GET /api/v1/providers/requests` | 调用日志（脱敏摘要） | 分页/trace_id 过滤 | READ + 项目范围 | ProviderService |
| Agent P5 | `GET /api/v1/agents` | Agent 列表 | `AgentSummary` | READ | AgentService |
| Agent P5 | `POST /api/v1/agents` | 创建 Agent 定义 | `AgentCreateRequest` | PROJECT 管理权限/SA | AgentService |
| Agent P5 | `POST /api/v1/agents/{agent_ref}/versions` | 保存/冻结版本与绑定 | 版本不可变；发布另动作 | UPDATE/PUBLISH | AgentService |
| Agent P5 | `POST /api/v1/agents/{agent_ref}/versions/{version}/publish` | 发布版本 | 需绑定合法/资源 READY | PUBLISH | AgentService |
| Agent P5 | `POST /api/v1/agents/{agent_ref}/executions` | 发起 Agent 执行 | `goal`/`project_ref`/`budget`；返回 `agent_execution_ref` 202 | EXECUTE + 项目范围 | AgentService → Orchestrator(P5)/Queue |
| Agent P5 | `GET /api/v1/agent-executions/{execution_ref}` | 查看执行/步骤/结果 | 状态、步骤、trace_id | READ + 项目 | AgentService |
| Tool P7 | `GET /api/v1/tools`（扩展现有） | 工具目录（兼容旧字段） | 保留旧响应，扩展 `tool_kind`/`version`/`dependencies` | READ（旧规则） | 既有 ToolService |
| Tool P7 | `POST /api/v1/tools/{tool_key}/runs`（现有） | 调用工具 | 复用现有 `tool_run` 参数/契约 | 现有 `execution.run` + 状态 READY | 既有 `tool_run` |
| Capability P7 | `GET /api/v1/capabilities`（扩展现有） | 统一能力档案列表 | 迁移后返回档案摘要/Schema/依赖/验证/最近调用/指标 | READ | CapabilityService |
| Capability P7 | `GET /api/v1/capabilities/{capability_ref}`（扩展旧路径兼容） | 能力档案详情 | 依赖模型/工具/知识库/Agent/工作流 + 验证记录 | READ | CapabilityService |
| Capability P7 | `POST /api/v1/capabilities/{capability_ref}/verifications` | 运行能力验证 | 真实测试用例执行，返回验证结果/证据 | EXECUTE/VERIFY | CapabilityService → Execution |
| Workflow P6 | 既有 `/api/v1/workflows*` 扩展 | 新节点/版本/运行/审批/取消 | 不改变旧 4 节点响应字段；新增字段可选 | 既有 `task.*`/`execution.*` + 审批 | 既有 WorkflowService |
| Knowledge P8 | `GET /api/v1/knowledge-bases` | 知识库列表 | 分页/状态 | READ + 项目范围 | KnowledgeService |
| Knowledge P8 | `POST /api/v1/knowledge-bases` | 创建知识库 | `kind`/embedding 绑定/项目 | 管理权限 | KnowledgeService |
| Knowledge P8 | `POST /api/v1/knowledge-bases/{kb_ref}/documents` | 登记/导入文档版本 | 存储引用/哈希，不接受超限大文本 | UPDATE | KnowledgeService |
| Knowledge P8 | `POST /api/v1/knowledge-bases/{kb_ref}/indexes` | 构建/重建索引 | 异步任务 202；返回 `index_ref` | EXECUTE/管理 | KnowledgeService → Queue |
| Knowledge P8 | `POST /api/v1/knowledge-bases/{kb_ref}/retrievals` | 检索 | 查询/过滤/top_k；返回引用与分数 | EXECUTE/READ + 项目范围 | KnowledgeService |
| Execution P10 | `GET /api/v1/executions/runs`（规划，见 §7.1） | 统一执行列表/详情 | 跨模型/Agent/工具/工作流/评估运行；`trace_id` 过滤 | READ + 项目范围 | ExecutionService/Observability |
| Evaluation P10/P11 | `GET /api/v1/evaluations` | 评估套件/运行列表 | `suite_ref`/`target_domain`/`latest_run` | READ | EvaluationService |
| Evaluation P10/P11 | `POST /api/v1/evaluations/suites` / `POST /api/v1/evaluations/suites/{suite_ref}/runs` | 创建套件/发起评估 | 异步 202；结果可追 `eval_run_ref` | 管理/EXECUTE | EvaluationService → Queue |
| Observability P10 | `GET /api/v1/observability/events`（规划，或由统一事件查询服务提供） | 按 `trace_id`/`run_id`/`project_ref` 查事件时间线 | 分页/过滤；脱敏摘要 | READ + 项目范围 | ObservabilityService |

> 上表均为**逻辑合同**，P1 不新增路由/不写实现/不建空接口；具体字段名以各阶段实现前的 Schema 评审为准，但必须遵守本文件规范与权限/事件/领域文档。每个新端点实现时必须同时交付：Pydantic Request/Response Schema、权限校验、服务调用代码、错误处理、自动化测试（成功/失败/权限/项目隔离），并在 `docs/api/` 登记。

---

## 8. 版本兼容策略

1. **URL 版本**：`/api/v1/` 内向后兼容扩展；破坏性变更需新版本前缀或经用户批准的迁移方案（P1 不改变）。
2. **Schema 演进**：新增响应字段只能可选追加；枚举新增值需客户端兼容；删除/重命名字段仅允许在明确废弃周期 + 新旧并存后经确认进行。
3. **旧能力目录/工具/工作流端点**：P6/P7 扩展时必须保持旧调用方/旧测试（如现有工作流探针 34/34、工具/能力端点）兼容。
4. **未实现不注册**：未实现阶段不注册占位路由；旧接口中已有 `not_implemented` 语义的保持如实返回。
5. **文档同步**：每个阶段实施时更新 `docs/api/`（01–07 体系）与 `docs/README.md`；`docs/api/02_API_INTERFACE_CATALOG.md` 等脚本生成文档保持机制，禁止手改生成文件。

---

## 9. API 测试要求（每个新端点必须满足）

| 测试类别 | 必须覆盖 |
|---|---|
| 认证/权限 | 未认证 401；观察方写/执行 403；非项目成员 403/404；跨项目访问拒绝；Agent 越权绑定拒绝；SA 正常；Provider Secret 不回显测试 |
| 输入校验 | 缺字段/类型错 422；敏感字段（明文 secret）422；分页边界（page=0、page_size>max）；无效枚举 |
| 业务成功/失败 | 正常路径 2xx；状态冲突 409；依赖缺失/未就绪明确错误码；未实现状态不伪造成功 |
| 幂等/并发（如适用） | 同 `idempotency_key` 重放返回同一资源；重复审批 409；并发状态迁移只成功一次 |
| 项目隔离 | 不同项目用户查询/操作对方资源被拒；列表不泄漏；事件/证据/知识检索同样过滤 |
| 审计/事件 | 写操作产生 `audit_log`；执行类产生符合 Event Contract 的事件（含 `trace_id`、`span_id`），事件 payload 脱敏断言 |
| 兼容回归 | 旧端点响应/旧测试不回归（既有 244 操作不被破坏） |

---

## 10. P1 检查项

- 文档存在；包含 `/api/v1/`、`request_id`、`trace_id`、分页、错误码、审计、权限、状态枚举、版本兼容、9 个逻辑资源入口及现状（哪些已存在/PLANNED）、明确“不实现假接口”。
- 检查现有后端代码相对 `8831e4e` 未改动（`backend/` diff 空）、`docs/api/` 未声称新接口已实现；P1 自动化检查输出 PASS/FAIL 与证据。
- 当前 OpenAPI 仍为 244 操作 / 206 路径（业务代码未变；若 P1 期间环境变化则记录）；无新增路由。

---

## 11. P3-A 实施追加（2026-12-26，`TASK-LOCAL-AI-P3-001`）

- **已实现 `/api/v1/models*` 共 23 个端点**（OpenAPI 实测 **224 paths / 267 operations**；P0 基线 206/244）：overview、scan、runtime status/capabilities、instances 列表/详情/status/health-check/load/stop、versions、capabilities、test-runs 全局列表、models 列表/创建/详情/PATCH/DELETE、模型下 versions/instances/test-runs 列表与创建/发起测试；逐项权限/审计/失败码见 `docs/status/LOCAL_AI_P3_API_MAPPING.md`。
- **错误合同**：`HTTPException(detail={"code": "<DOMAIN_CODE>", "message": "<中文说明>"})`；Pydantic 请求体 `extra="forbid"`；全部端点 JWT + `AuthzContext`；写方法经 `RBAC_WRITE_PREFIXES` 对 observer 拒绝 403；审计 `model.scan/register/update/delete/instance.create/instance.load/instance.stop/instance.health_check/test_run.create`（test_run 不记 prompt）。
- **脱敏**：响应/审计不含绝对路径、`process_identity`、可执行路径、环境变量值、prompt 原文；`GET /instances/{ref}/status` 只读不改库。
- **状态字段**：`runtime_poc_status` 固定 `RUNTIME_NOT_TESTED`；真实运行 POC `NOT_RUN`。
- **未实现（仍 PLANNED，P4+）**：`/api/v1/providers*`、Agent/知识库/评估/新 DAG 节点等；P3-A 不注册 Provider 路由，不进入 P4。详见 `LOCAL_AI_P3_API_MAPPING.md`、`LOCAL_AI_P3_ACCEPTANCE.md`。