# LOCAL_AI 数据库总体设计（Database Design）

- 文档编号：`ARCH-LOCAL-AI-003`
- 阶段：`TASK-LOCAL-AI-P1-001`
- 版本：1.0（2026-12-26）
- 关联：`LOCAL_AI_DOMAIN_MODEL.md` / `LOCAL_AI_EVENT_CONTRACT.md` / `LOCAL_AI_PERMISSION_MATRIX.md` / `docs/status/LOCAL_AI_P0_REPOSITORY_AUDIT.md`
- 实测基线：Alembic head `0035_execution_control`；迁移 35 个线性链（`0001_baseline_core` → `0035_execution_control`）；实际 **69 表**；ORM **67 表**；主库 0 写入（SHA-256 与 P0 一致）。

> **P1 不新增数据库迁移、不创建空表、不删除/修改任何现有表。** 本文是 P3–P8/P10 建表与迁移的架构合同；文中所有 `PLANNED` 表名均为逻辑实体，不等于已存在。

---

## 1. 设计原则

1. **不为看起来架构完整而建空表**：表在对应功能真正开发阶段（P3–P8/P10）按实际读写需要创建；P1 只形成逻辑实体、关系、存储类型与迁移规则。
2. **新旧分离、关联复用**：AI 新领域使用独立表与 `project_ref` / `run_ref` / `trace_id` / `execution_ref` 关联旧系统；**不把 AI 数据塞进 `test_campaigns`、`test_tasks`、`attack_tools` 旧业务语义**（工具扩展除外，见 §4/§5）。
3. **只增不破**：不删除历史字段/表；不以重命名重构旧表；新增列必须 nullable 或带 server default；新表外键沿用现有命名习惯；旧 API/旧查询保持兼容。
4. **文件/向量/事件/关系型分工**：关系库存元数据与引用；模型文件/证据/知识原文存文件存储；向量存向量索引；执行事件存事件存储/事件表；所有大文件与索引不入 Git。
5. **唯一事实来源**：`capability_catalog` 在 P7 迁移为 `CapabilityProfile` 的 legacy 来源，不形成两套能力来源；工具继续由 `attack_tools` + 15 态生命周期承载，不另建平行工具注册中心。
6. **可迁移/可回滚**：每个阶段迁移必须可在数据库副本上 `upgrade → downgrade → upgrade` 往返验证，有备份与回滚步骤；禁止在生产/主库上直接试验。
7. **P0 映射基线保留**：P0 的 36 项迁移映射分类统计（KEEP 4 / EXTEND 16 / MIGRATE 3 / ISOLATE 12 / RETIRE 1 / MERGE 0，另 NEW 5）保持不变；逐项内容见 `LOCAL_AI_P0_MIGRATION_MATRIX.md`，数据库设计只定义旧表归属与未来扩展，不改写映射分类。

---

## 2. 现有 69 张表的领域归属（实测清单）

> 合计：67 个 ORM 表 + `network_evidence`（无 ORM，0 行）+ `alembic_version` = 69 表。

| 归属 | 现有表（数量） | 说明 |
|---|---|---|
| D01 Identity & Project（含审计/平台配置） | `users`、`roles`、`permissions`、`role_permissions`、`user_roles`、`project_memberships`、`platform_limits`、`audit_log`、`credentials`（9） | 唯一身份/RBAC/项目范围；`credentials` 为凭据引用（非明文），D03 复用 |
| D01 项目载体（legacy campaign 语义） | `test_campaigns`（1） | 当前承载 `campaign_id` 与项目成员关系；P1 以 `campaign_id` 为 `canonical_project_ref`，不改业务语义 |
| D05 Tool（既有） | `attack_tools`、`test_tools`、`tool_imports`、`tool_state_events`、`tool_execution_runs`、`tool_health_checks`（6） | 工具注册中心、15 态生命周期、统一执行、健康检查、导入；`test_tools`/`tool_imports` 保留为旧工具接入兼容 |
| D06 Capability（legacy） | `capability_catalog`（1） | 旧攻方能力目录 17 行；P7 迁移到统一能力档案，旧表降级为来源适配器 |
| D08 Workflow（既有） | `workflow_definitions`、`workflow_versions`、`workflow_runs`、`workflow_node_runs`、`workflow_approvals`、`workflow_events`（6） | P1 保留；P6 兼容扩展节点/字段 |
| D09 Execution（既有） | `task_queue`、`workers`、`worker_events`、`execution_nodes`、`execution_node_events`、`execution_budgets`、`execution_budget_usage`、`execution_processes`、`execution_cancel_requests`、`execution_control_events`（10） | 队列/Worker/节点/预算/进程/取消/控制事件；P10 按需扩展 AI 任务关联 |
| D10 Observability（既有） | `api_endpoints`、`api_calls`（2） | Developer Center 的 API 注册/调用观测；与审计 `audit_log` 合并承载现有观测 |
| 专业研究能力包（旧业务，保留） | `test_tasks`、`test_environments`、`environment_targets`、`environment_checks`、`attack_scenarios`、`policy_evaluations`、`task_approvals`、`task_events`、`task_executions`、`task_steps`、`evidence_records`、`analysis_runs`、`reports`、`laboratories`、`mode_policy_versions`、`operation_mode_configs`、`operation_mode_history`、`egress_profiles`、`content_jobs`、`content_matches`、`crawl_runs`、`lab_devices`、`lab_consents`、`lab_tasks`、`lab_events`、`range_targets`、`range_checks`、`info_capability_records`、`project_profiles`、`project_source_scans`、`findings`、`finding_events`（32） | 均为既有真实/保留表；**AI 新领域不得写入 `test_tasks` 等旧任务表**；其中 `findings`/`finding_events` 可作评估证据来源、`project_profiles`/`project_source_scans` 可作知识库与开发工作台输入 |
| 无 ORM 遗留表 | `network_evidence`（1，0 行） | 见 §8 处置决策 |
| Alembic 元数据 | `alembic_version`（1） | 迁移版本表 |

> 核对：9+1+6+1+6+10+2+32+1+1 = **69**。各表列/索引/外键/行数见 `docs/status/evidence/local_ai_p0_database_inventory.json`。

---

## 3. 目标逻辑实体清单与存储类型

### 3.1 D01 Identity & Project（既有，不改表；按需扩展）

| 逻辑实体 | 物理载体（阶段） | 存储类型 | 项目隔离 | 版本管理 | 说明 |
|---|---|---|---|---|---|
| User / Role / Permission / RolePermission / UserRole | 既有 `users`/`roles`/`permissions`/`role_permissions`/`user_roles` | 关系型 | 全局（角色/权限）/用户全局 | 否（变更审计） | 不新建第二套 RBAC |
| Project | 既有 `test_campaigns`（`campaign_id`） | 关系型 | 项目自身 | 否 | `canonical_project_ref = campaign_id`；未来独立 AI Project 用 `project_ref_aliases` |
| ProjectMembership | 既有 `project_memberships` | 关系型 | `campaign_id → test_campaigns.id` | 否 | 唯一成员/项目角色来源 |
| ProjectResourceGrant | `project_resource_grants`（PLANNED，P7） | 关系型 | `project_ref` + 资源类型/引用 | 否（审计） | 仅跨项目显式共享/授权时建表 |
| ProjectRefAlias | `project_ref_aliases`（PLANNED，仅当引入独立 AI Project 实体时） | 关系型 | — | 否 | `alias_ref PK`、`canonical_project_ref`、`source_system`、`created_at`；P1 不建表 |
| AuditRecord | 既有 `audit_log` | 关系型（事件/审计） | 可带 `campaign_id`/对象 | 只追加 | 追加 `trace_id`/`span_id` 兼容列（P10，按需） |

### 3.2 D02 Model（PLANNED，P3）

| 逻辑实体 | 规划表名 | 存储类型 | 项目隔离 | 版本管理 | 关键关系/约束 |
|---|---|---|---|---|---|
| ModelArtifact | `model_artifacts` | 关系型（元数据） | `project_ref` 可空=GLOBAL；项目私有按项目隔离 | 否（制品级） | PK/`artifact_ref` unique；模型文件不入库/NOT in Git |
| ModelVersion | `model_versions` | 关系型（元数据）+ 文件引用 | 随 artifact | **是**（`version` + `file_hash`） | `artifact_ref → model_artifacts.artifact_ref`；`file_path_ref` 为受控存储引用（不存文件本体） |
| ModelInstance | `model_instances` | 关系型（运行态元数据） | 随 model_version/artifact | 否（运行态） | `model_version_ref → model_versions.version_ref`；`runtime/endpoint/pid/port/status`；不存日志正文 |
| ModelCapability | `model_capabilities` | 关系型 | 随 model_version | 随版本 | `model_version_ref` + `capability_key` 唯一；`verified` 由 `model_test_runs` 支撑 |
| ModelTestRun | `model_test_runs` | 关系型（结果）+ 证据引用 | `project_ref` | 否（运行记录） | `trace_id`、`model_version_ref`、`evidence_ref → evidence_records`；状态机见领域模型 |

### 3.3 D03 Provider（PLANNED，P4）

| 逻辑实体 | 规划表名 | 存储类型 | 项目隔离 | 版本管理 | 关键关系/约束 |
|---|---|---|---|---|---|
| ProviderDefinition | `provider_definitions` | 关系型 | 全局（builtin 否） | 定义版本字段 | `provider_key` unique；`kind/capabilities` |
| ProviderConfiguration | `provider_configurations` | 关系型（配置引用） | `project_ref` 可空=GLOBAL | 否 | `config_ref` unique；`credential_ref → credentials.credential_id`（**禁止明文 secret 列**）；`base_url` 禁止内嵌 userinfo/密钥 |
| ProviderModelBinding | `provider_model_bindings` | 关系型 | 随 config | 否 | `config_ref` + `model_version_ref`；Provider 模型名 → ModelVersion |
| ProviderHealthCheck | `provider_health_checks` | 关系型（事件/记录） | 随 config | 否（时间序列） | `config_ref`、`status`、`latency_ms`、`error_code`、`checked_at` |
| ProviderRequest | `provider_requests` | 关系型（调用日志摘要，可分区/归档） | `project_ref` | 否 | `request_ref` unique；`trace_id`/`span_id` 索引；只存摘要与 Token 计数，不存 prompt/response 原文与认证头 |

### 3.4 D04 Agent（PLANNED，P5）

| 逻辑实体 | 规划表名 | 存储类型 | 项目隔离 | 版本管理 | 关键关系/约束 |
|---|---|---|---|---|---|
| AgentDefinition | `agent_definitions` | 关系型 | `project_ref`（GLOBAL 模板可空） | 否（定义级） | `agent_ref` unique；`visibility` PRIVATE/PROJECT/SHARED；`owner_id → users.id` |
| AgentVersion | `agent_versions` | 关系型 | 随 definition | **是**（不可变版本 + `content_hash`） | `agent_ref` + `version` 唯一；`DRAFT → FROZEN → PUBLISHED` |
| AgentModelBinding | `agent_model_bindings` | 关系型 | 随 version | 随版本 | `agent_version_ref`、`purpose`、`model_version_ref`、参数 |
| AgentToolBinding | `agent_tool_bindings` | 关系型 | 随 version | 随版本 | `agent_version_ref`、`tool_ref → attack_tools.tool_key`、`allowed_actions`、`requires_approval` |
| AgentKnowledgeBinding | `agent_knowledge_bindings` | 关系型 | 随 version | 随版本 | `agent_version_ref`、`knowledge_base_ref`、`top_k`、过滤条件 |
| AgentCapabilityBinding | `agent_capability_bindings` | 关系型 | 随 version | 随版本 | `agent_version_ref`、`capability_ref → capability_profiles.capability_ref`、`version` |
| AgentExecution | `agent_executions` | 关系型（运行记录） | `project_ref` | 否 | `agent_execution_ref` unique；`trace_id`/`run_id` 索引；`status`、`budget_ref`、结果摘要 |
| AgentMemoryRecord | `agent_memory_records` | 关系型（摘要）+ 受控引用 | `project_ref` | 否（可过期） | 只存摘要/引用/过期时间；敏感原文不落库 |

### 3.5 D05 Tool（既有 + P7 扩展）

| 逻辑实体 | 物理载体 | 存储类型 | 项目隔离 | 版本管理 | 说明 |
|---|---|---|---|---|---|
| ToolDefinition | **既有 `attack_tools`**（统一视图） | 关系型 | 工具可全局/专业包；项目使用权限由 D01 决定 | 工具版本另建 | 唯一工具注册中心；不重建 15 态状态机 |
| ToolVersion | `tool_versions`（PLANNED P7）或 `attack_tools` 兼容扩展字段 | 关系型 | 随工具 | **是**（version + manifest hash） | P7 结合 15 态与现有 `attack_tools` 字段设计，优先最小增量 |
| ToolDependency | `tool_dependencies`（PLANNED P7） | 关系型 | 随工具 | 随版本 | Python/Node/二进制/服务/凭据引用/依赖检测状态 |
| ToolPermission | 逻辑衍生（`AuthzContext` + 风险等级 + 项目范围），**不建独立表** | 派生/策略 | `project_ref` + role/permission | 否 | 调用时实时检查；`requires_approval` 进入审批流 |
| ToolInvocation | **既有 `tool_execution_runs`** | 关系型 + 证据引用 | `campaign_id`/项目字段；P7/P10 补 `trace_id` 关联（按需） | 否（运行记录） | `run_ref` 唯一；参数/结果摘要、证据、状态、耗时 |

> 逻辑实体名与物理表映射（不建重复表）：`tool_definitions` → 既有 `attack_tools`（ToolDefinition 统一视图，不另建 `tool_definitions` 物理表）；`tool_versions` → P7 `tool_versions`；`tool_dependencies` → P7 `tool_dependencies`；`tool_permissions` → 由现有权限/风险/项目范围策略派生（不建独立表）；`tool_invocations` → 既有 `tool_execution_runs`（不另建 `tool_invocations` 物理表）。所有对 `attack_tools` 的扩展只增不破，保留 15 态与旧工具数据（ADR-004）。

> 工具类扩展（Python/Node.js/HTTP API/MCP/内置/专业研究工具）通过 P7 的 ToolDefinition 扩展字段/版本表接入；**不为了改名重建旧生命周期**、不改 `tool_state.py` 15 态迁移规则。

### 3.6 D06 Capability（P7 新建 + 迁移）

| 逻辑实体 | 规划表名 | 存储类型 | 项目隔离 | 版本管理 | 关键关系/约束 |
|---|---|---|---|---|---|
| CapabilityProfile | `capability_profiles` | 关系型 | `project_ref` 可空=GLOBAL | 否（档案级，状态随验证变） | `capability_ref` unique；`legacy_source` 可记录 `capability_catalog:<key>`；唯一事实来源 |
| CapabilityVersion | `capability_versions` | 关系型 | 随 profile | **是**（version + schemas + changelog） | `capability_ref` + `version` 唯一；`input_schema`/`output_schema` JSON |
| CapabilityDependency | `capability_dependencies` | 关系型 | 随 version | 随版本 | `dependency_type ∈ MODEL/TOOL/KNOWLEDGE/AGENT/WORKFLOW` + `dependency_ref` + `required/verified` |
| CapabilityVerification | `capability_verifications` | 关系型（结果/证据引用） | 随 profile/项目 | 否（按时间） | `trace_id`、`status`、`evidence_ref`、`latency_ms`、`checked_at` |
| CapabilityInvocation | `capability_invocations`（或既有运行表视图） | 关系型（调用摘要） | `project_ref` | 否 | `invocation_ref` unique；关联 `trace_id`、`run_id`、`actor_type/id`、`status`、`duration_ms` |
| CapabilityMetric | `capability_metrics` | 关系型（聚合/时间窗） | 随 profile/项目 | 否（时间窗） | `success_rate`、p50/p95、资源、sample_count；由事件/调用记录聚合 |

### 3.7 D07 Knowledge（PLANNED，P8）

| 逻辑实体 | 规划表名 | 存储类型 | 项目隔离 | 版本管理 | 关键关系/约束 |
|---|---|---|---|---|---|
| KnowledgeBase | `knowledge_bases` | 关系型 | `project_ref` 可空=GLOBAL | 否（档案级） | `kb_ref` unique；`kind`（document/code/project/standard/research/crawler_rules） |
| KnowledgeDocument | `knowledge_documents` | 关系型（元数据） | 随 kb | 否（文档级） | `doc_ref` unique；`kb_ref`、`source_type`、`source_ref`、`current_version_ref` |
| KnowledgeDocumentVersion | `knowledge_document_versions` | 关系型（元数据）+ 文件存储引用 | 随文档 | **是**（`content_hash`、不可变） | 原文件存受控存储（`storage_ref`），不存 DB，不入 Git |
| KnowledgeChunk | `knowledge_chunks` | 关系型元数据 + 向量索引条目 | 随文档/项目 | 随版本（可重建） | `chunk_ref`、`version_ref`、`ordinal`、`token_count`、`content_hash`、向量 key；向量本体不在关系库（或按向量库实现） |
| KnowledgeIndex | `knowledge_indexes` | 关系型元数据 + 外部向量索引 | 随 kb | **是**（重建生成新 index 版本/记录） | `index_ref` unique；`vector_store_ref` 为本地受控目录/外部索引引用；不入 Git |
| KnowledgeRetrieval | `knowledge_retrievals` | 关系型（检索日志摘要） | `project_ref` | 否 | `retrieval_ref` unique；`trace_id`、`kb_ref`、`query_summary`（脱敏）、`latency_ms`、结果摘要 |
| EmbeddingModelBinding | `embedding_model_bindings` | 关系型 | 随 kb | 随绑定 | `kb_ref`、`model_version_ref → model_versions`、`dimension`、`params` |

### 3.8 D08 Workflow（既有 6 表，P6 按需扩展）

| 逻辑实体 | 物理载体 | 存储类型 | 项目隔离 | 版本管理 | 说明 |
|---|---|---|---|---|---|
| WorkflowDefinition | `workflow_definitions` | 关系型 | 现有项目字段/权限 | 定义级 | P6 不重命名、不改旧语义 |
| WorkflowVersion | `workflow_versions` | 关系型（`graph` JSON、`graph_hash`、`content_hash`） | 随 definition | **是**（`DRAFT → FROZEN → PUBLISHED`） | 新节点类型通过向后兼容 schema 扩展 |
| WorkflowRun | `workflow_runs` | 关系型 | 随 definition/run | 运行记录 | 保留幂等键 `(definition_id, idempotency_key)` |
| WorkflowNodeRun | `workflow_node_runs` | 关系型 | 随 run | 运行记录 | 节点详情：model/agent/tool/input/output/duration/resource/retry（P6 扩展） |
| WorkflowApproval | `workflow_approvals` | 关系型 | 随 run | 否 | 挂起/通过/驳回 |
| WorkflowEvent | `workflow_events` | 关系型（事件账本） | 随 run | 只追加 | 通过 Event Contract 映射到统一事件（兼容关联） |

### 3.9 D09 Execution（既有 10 表 + 可选关联表）

| 逻辑实体 | 物理载体 | 存储类型 | 项目隔离 | 版本管理 | 说明 |
|---|---|---|---|---|---|
| QueueTask | `task_queue` | 关系型（队列） | `campaign_id`/项目字段 | 否（运行态） | P10 扩展 AI 任务 kind，不改变现有领取/租约/代次语义 |
| Worker | `workers` / `worker_events` | 关系型 | 节点归属环境/项目 | 否 | 令牌/心跳/能力标签 |
| ExecutionNode | `execution_nodes` / `execution_node_events` | 关系型 | 节点台账 | 否 | 现有；P10 接入更多 Worker 类型 |
| ExecutionBudget / Usage | `execution_budgets` / `execution_budget_usage` | 关系型 | 预算 `scope_kind` node/run/project | 否 | 复用三级预算；P10 增加模型 Token/Agent 预算维度（向后兼容） |
| ExecutionProcess | `execution_processes` | 关系型 | 随 run | 否 | PID/进程组/退出码/终止原因 |
| ExecutionCancelRequest | `execution_cancel_requests` | 关系型 | 随 target | 否 | 幂等取消请求 |
| ExecutionControlEvent | `execution_control_events` | 关系型（事件） | 随 target | 只追加 | 映射到统一事件 |
| AiExecutionLink（规划） | `ai_execution_links`（PLANNED，P10） | 关系型（关联索引） | `project_ref` | 否 | `execution_ref`、`execution_kind`、`trace_id`、`run_id`、`target_table/target_ref`；用于统一关联 ProviderRequest/AgentExecution/KnowledgeRetrieval/ToolInvocation/WorkflowRun/EvaluationRun |

### 3.10 D10 Observability（既有 + PLANNED）

| 逻辑实体 | 物理载体 | 存储类型 | 项目隔离 | 版本管理 | 说明 |
|---|---|---|---|---|---|
| EventEnvelope | `observability_events`（PLANNED P10，统一事件存储；可先兼容写入旧表 + 新表） | 关系型/追加事件（可归档） | `project_ref`（可空：系统事件） | 事件不可变；`event_version` 字段 | 字段见 `LOCAL_AI_EVENT_CONTRACT.md`；旧事件表通过 `legacy_event_table/legacy_event_id/source_system` 关联，不删除旧表 |
| Trace / Span | 由事件按 `trace_id`/`span_id`/`parent_span_id` 派生（逻辑视图，不必单独建表） | 派生查询/索引 | `project_ref` | 否 | 同一任务统一 `trace_id` |
| API/调用观测 | 既有 `api_endpoints`、`api_calls` | 关系型 | 请求项目/对象字段 | 否 | 与 `X-Request-ID`/`correlation_id` 兼容，后续扩展 `trace_id` 传播 |
| AuditRecord | 既有 `audit_log` | 关系型（审计） | 对象所属项目 | 只追加 | 不存敏感明文；操作审计继续由各写接口接入 |
| MetricSnapshot | `observability_metrics`（PLANNED，P10/P11） | 关系型时序/聚合 | `project_ref` | 否 | CPU/RAM/磁盘/推理速度/成功率等；按需实现 |

### 3.11 D11 Evaluation（PLANNED，P10/P11）

| 逻辑实体 | 规划表名 | 存储类型 | 项目隔离 | 版本管理 | 关键关系/约束 |
|---|---|---|---|---|---|
| EvaluationSuite | `evaluation_suites` | 关系型 | `project_ref` | **是**（suite version） | `suite_ref` unique；`target_domain`、`status` |
| EvaluationCase | `evaluation_cases` | 关系型 | 随 suite | 随 suite 版本 | `case_ref` unique；`input_ref`、`expected`、`weight` |
| EvaluationRun | `evaluation_runs` | 关系型（运行记录） | `project_ref` | 否（运行记录） | `eval_run_ref` unique；`trace_id`、`status`、`summary`、时间 |
| EvaluationResult | `evaluation_results` | 关系型（结果）+ 证据引用 | 随 run | 否 | `result_ref` unique；`status`、`score`、`latency_ms`、`resource`、`evidence_ref`、`failure_reason` |

---

## 4. 存储类型与数据边界

| 数据类型 | 存放位置 | 是否进 Git | 保留/版本规则 | 示例 |
|---|---|---|---|---|
| 关系型元数据（实体、配置、关系、状态） | SQLite（本地开发/现有）/ 目标 PostgreSQL；SQLAlchemy + Alembic | 仅代码/迁移文件进 Git，数据库文件不进 | 实体表按业务版本字段（`version`/`content_hash`）；状态可变 | ModelVersion 元数据、ProviderConfiguration、AgentVersion、CapabilityProfile、WorkflowDefinition、EvaluationRun |
| 模型权重/GGUF/量化文件 | 受控本地模型目录（`LOCAL_AI_MODEL_STORE`，规划配置） | **否** | 文件哈希 + 版本记录；只存路径引用与 SHA-256 | `ModelVersion.file_path_ref/file_hash/file_size` |
| 证据/原始文件 | 现有 `EVIDENCE_STORAGE_PATH` 文件存储 + `evidence_records` 索引 | **否**（证据数据不入 Git） | 不可变/双 SHA-256；运行引用不可覆盖 | 工具输出、模型测试证据、知识原文快照 |
| 知识原文/分块缓存 | 受控知识存储目录（规划） | **否** | 文档版本化（`KnowledgeDocumentVersion.content_hash`）；chunk 可由版本重建 | `KnowledgeDocumentVersion.storage_ref` |
| 向量索引 / Embedding | 本地向量存储目录/服务（P8 选型，不入 DB/Git） | **否** | 索引版本/重建记录（`KnowledgeIndex`）；可重建 | `vector_store_ref`、chunk 向量键 |
| 统一事件 / 运行日志 | 事件存储（P10 规划 `observability_events`；现有旧事件表兼容）/ 日志文件 | **否**（运行日志不入 Git） | 事件不可变、只追加；按项目/时间归档；脱敏摘要 | EventEnvelope、ProviderRequest 摘要、WorkflowEvent、ExecutionControlEvent |
| 派生指标/评估结果 | 关系型聚合表/查询视图 | 否 | 由事件/运行记录重新计算；标注口径与窗口 | CapabilityMetric、EvaluationResult、Trace/Span 视图 |
| 临时运行产物/缓存/DB 备份 | 本地运行目录（现有 `var/`、根目录备份、`evidence/`） | **否**（`.gitignore` 已忽略运行证据/DB/日志；历史误跟踪项待确认清理） | 按保留策略清理；P1 不删 | `test_database.db`、`*.log`、`evidence/` |

**版本管理规则**：

- 需要不可变版本：`ModelVersion`、`AgentVersion`、`WorkflowVersion`、`CapabilityVersion`、`KnowledgeDocumentVersion`、`KnowledgeIndex`、`EvaluationSuite`、`CapabilityProfile/Version`。
- 只追加：事件类（`workflow_events`、`execution_control_events`、统一事件、`audit_log`、`evidence_records`）。
- 运行记录：`ModelTestRun`、`ProviderRequest`、`AgentExecution`、`CapabilityInvocation`、`KnowledgeRetrieval`、`ToolInvocation`、`WorkflowRun/NodeRun`、`EvaluationRun/Result`；不覆盖历史，重试产生新记录或明确 `retry_of`。
- 配置/定义类：`ProviderConfiguration`、`AgentDefinition`、`KnowledgeBase`、`CapabilityProfile`、`WorkflowDefinition` 可更新元数据，但发布/运行必须引用冻结版本，历史运行引用不随配置改变。

---

## 5. ER 关系图

### 5.1 目标 AI 领域 ER（逻辑，PLANNED 表用 `(P#)` 标注）

```mermaid
erDiagram
  USERS ||--o{ PROJECT_MEMBERSHIPS : has
  ROLES ||--o{ PROJECT_MEMBERSHIPS : grants
  TEST_CAMPAIGNS ||--o{ PROJECT_MEMBERSHIPS : scopes
  TEST_CAMPAIGNS ||--o{ PROVIDER_CONFIGURATIONS : owns
  TEST_CAMPAIGNS ||--o{ AGENT_DEFINITIONS : owns
  TEST_CAMPAIGNS ||--o{ KNOWLEDGE_BASES : owns
  TEST_CAMPAIGNS ||--o{ WORKFLOW_DEFINITIONS : owns
  TEST_CAMPAIGNS ||--o{ EVALUATION_SUITES : owns
  CREDENTIALS ||--o{ PROVIDER_CONFIGURATIONS : referenced_by

  MODEL_ARTIFACTS ||--o{ MODEL_VERSIONS : versions
  MODEL_VERSIONS ||--o{ MODEL_INSTANCES : runs
  MODEL_VERSIONS ||--o{ MODEL_CAPABILITIES : declares
  MODEL_VERSIONS ||--o{ PROVIDER_MODEL_BINDINGS : maps
  PROVIDER_DEFINITIONS ||--o{ PROVIDER_CONFIGURATIONS : configures
  PROVIDER_CONFIGURATIONS ||--o{ PROVIDER_MODEL_BINDINGS : exposes
  PROVIDER_CONFIGURATIONS ||--o{ PROVIDER_HEALTH_CHECKS : checks
  PROVIDER_CONFIGURATIONS ||--o{ PROVIDER_REQUESTS : logs

  AGENT_DEFINITIONS ||--o{ AGENT_VERSIONS : versions
  AGENT_VERSIONS ||--o{ AGENT_MODEL_BINDINGS : binds_model
  AGENT_VERSIONS ||--o{ AGENT_TOOL_BINDINGS : binds_tool
  AGENT_VERSIONS ||--o{ AGENT_KNOWLEDGE_BINDINGS : binds_kb
  AGENT_VERSIONS ||--o{ AGENT_CAPABILITY_BINDINGS : binds_cap
  AGENT_VERSIONS ||--o{ AGENT_EXECUTIONS : runs
  AGENT_EXECUTIONS ||--o{ AGENT_MEMORY_RECORDS : remembers

  ATTACK_TOOLS ||--o{ TOOL_EXECUTION_RUNS : invokes
  ATTACK_TOOLS ||--o{ TOOL_VERSIONS : versions_P7
  TOOL_VERSIONS ||--o{ TOOL_DEPENDENCIES : depends_P7
  AGENT_TOOL_BINDINGS }o--|| ATTACK_TOOLS : tool_ref

  CAPABILITY_PROFILES ||--o{ CAPABILITY_VERSIONS : versions
  CAPABILITY_VERSIONS ||--o{ CAPABILITY_DEPENDENCIES : depends
  CAPABILITY_VERSIONS ||--o{ CAPABILITY_VERIFICATIONS : verifies
  CAPABILITY_VERSIONS ||--o{ CAPABILITY_INVOCATIONS : invokes
  CAPABILITY_PROFILES ||--o{ CAPABILITY_METRICS : measures
  CAPABILITY_CATALOG ||..o{ CAPABILITY_PROFILES : legacy_source_P7

  KNOWLEDGE_BASES ||--o{ KNOWLEDGE_DOCUMENTS : contains
  KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_DOCUMENT_VERSIONS : versions
  KNOWLEDGE_DOCUMENT_VERSIONS ||--o{ KNOWLEDGE_CHUNKS : chunks
  KNOWLEDGE_BASES ||--o{ KNOWLEDGE_INDEXES : indexes
  KNOWLEDGE_BASES ||--o{ EMBEDDING_MODEL_BINDINGS : binds
  KNOWLEDGE_INDEXES ||--o{ KNOWLEDGE_RETRIEVALS : retrieves

  WORKFLOW_DEFINITIONS ||--o{ WORKFLOW_VERSIONS : versions
  WORKFLOW_VERSIONS ||--o{ WORKFLOW_RUNS : runs
  WORKFLOW_RUNS ||--o{ WORKFLOW_NODE_RUNS : nodes
  WORKFLOW_RUNS ||--o{ WORKFLOW_APPROVALS : approvals
  WORKFLOW_RUNS ||--o{ WORKFLOW_EVENTS : events
  WORKFLOW_NODE_RUNS ||--o{ TOOL_EXECUTION_RUNS : tool_run_ref
  WORKFLOW_NODE_RUNS ||--o{ PROVIDER_REQUESTS : model_trace_P6

  TASK_QUEUE ||--o{ WORKERS : dispatched_to
  WORKERS ||--o{ EXECUTION_NODES : hosts
  EXECUTION_BUDGETS ||--o{ EXECUTION_BUDGET_USAGE : usage
  EXECUTION_CONTROL_EVENTS }o--|| EXECUTION_NODES : controls
  AGENT_EXECUTIONS ||--o{ TOOL_EXECUTION_RUNS : invokes_via
  AGENT_EXECUTIONS ||--o{ PROVIDER_REQUESTS : calls_via
  AGENT_EXECUTIONS ||--o{ KNOWLEDGE_RETRIEVALS : retrieves

  EVALUATION_SUITES ||--o{ EVALUATION_CASES : cases
  EVALUATION_SUITES ||--o{ EVALUATION_RUNS : runs
  EVALUATION_RUNS ||--o{ EVALUATION_RESULTS : results
```

> 图中既有表（USERS、ROLES、TEST_CAMPAIGNS、CREDENTIALS、ATTACK_TOOLS、TOOL_EXECUTION_RUNS、WORKFLOW_*、TASK_QUEUE、WORKERS、EXECUTION_*、CAPABILITY_CATALOG）真实存在；其余为 P3–P11 按阶段规划的逻辑表。`TEST_CAMPAIGNS` 的角色为 `canonical_project_ref` 载体（`campaign_id`），不代表 AI 数据写入该表。

### 5.2 项目隔离关系

- **所有 AI 新领域表**必须有 `project_ref` 列（除非实体明确是 GLOBAL 定义，如 builtin `provider_definitions`），索引建在 `(project_ref, ...)` 上；按项目查询/写入必须经过 `AuthzContext` / `scope_query` 或等价服务层范围过滤。
- 项目成员关系仍以 `project_memberships(campaign_id → test_campaigns.id, user_id, role_id, is_active)` 为唯一来源；`project_ref` 解析到 `canonical_project_ref`（P1 = `test_campaigns.campaign_id`）。
- **兼容映射规则**：`legacy_project_ref → canonical_project_ref`（与 `LOCAL_AI_DOMAIN_MODEL.md` §2.1、ADR-015 一致）。当前 `legacy_project_ref` 取旧 `campaign_id` 语义，`canonical_project_ref = legacy_project_ref`；若后续引入独立 AI Project 实体（P2/P3 评估，P1 不建表），通过未来 `project_ref_aliases(alias_ref, canonical_project_ref, source_system, created_at)` 解析，不假设旧 `campaign_id` 等于所有未来 `project_id`。
- 跨项目共享（SHARED）必须通过显式 `ProjectResourceGrant`（P7）并记录审批/审计；禁止隐式跨项目可见。
- 子资源通过父资源继承项目范围：`agent_version → agent_definition.project_ref`、`knowledge_document → knowledge_base.project_ref`、`workflow_node_run → workflow_run → workflow_definition.project_ref` 等；任何列查询都要带项目过滤，防止越权聚合。
- 删除策略：**默认软删除/归档（status=DEPRECATED/ARCHIVED）**；被历史运行/审计/能力档案引用的资源禁止物理删除；必须删除时先检查依赖关系（运行记录、能力依赖、绑定关系），并要求超级管理员 + 审计（P7 落地）。

---

## 6. 主外键与引用约定

| 约定 | 规则 |
|---|---|
| 主键 | 新表沿用现有风格：内部 `id`（String UUID 或自增）+ 业务引用 `*_ref` unique（如 `artifact_ref`/`version_ref`/`execution_ref`）；一个业务实体同时有内部 id 与外部 ref 时，外键统一引用业务 ref 或内部 id 由实现时定，但同一领域内必须一致并写入迁移说明 |
| 外键 | 强关系使用 FK（如 `model_versions.artifact_id → model_artifacts.id`，`ondelete=RESTRICT` 或 `SET NULL`，禁止对历史运行相关数据 CASCADE 删除）；跨领域弱关联（如 `run_id`、`trace_id`、`project_ref`、`tool_ref`、`capability_ref`）用索引 + 业务校验，不强制数据库级 FK，避免跨阶段建表顺序耦合 |
| 项目引用 | `project_ref VARCHAR/String(64)`（存 canonical ref）；`test_campaigns.campaign_id` 为现有源；未来 `project_ref_aliases` 提供别名解析 |
| 时间 | 新表统一 `created_at`（非空）/`updated_at`（可空）；事件类必填 `occurred_at`/`recorded_at` |
| 幂等 | 运行/调用类：唯一约束如 `(definition_id, idempotency_key)`、`request_ref`、`invocation_ref`；重复请求返回已有记录（沿用工作流幂等模式） |
| 敏感字段 | 新表禁止存明文 Secret/Token/密码/私钥；Provider 配置只存 `credential_ref`；日志/事件只存摘要（见 Event Contract §6） |
| 索引 | 必建：`project_ref`、`trace_id`、`run_id`/`execution_ref`、`status`、`created_at`；所有 unique 业务引用；列表分页按 `(project_ref, created_at)` |

---

## 7. 迁移策略与 P1 为什么零迁移

### 7.1 P1 不新增迁移的决定（ADR-012）

- **理由**：P1 目标是产品定位与架构合同，不实现模型/Provider/Agent/知识库/评估；创建空表或只含审计字段的过渡表违反“不要为了看起来架构完整而创建大量空表”，也会提前锁定 P3–P8 未必正确的字段设计。当前不存在“P1 必须建表才能完成的功能”。
- **现状保持**：Alembic head 仍为 `0035_execution_control`；实际表 69、ORM 67 不变；主库 0 写入。
- **P1 产出的迁移合同**：本文 §3/§5/§6 + 每阶段迁移验收流程（§7.2）+ 数据库副本往返模板（§7.3）。

### 7.2 后续阶段迁移规则（P3 起必须遵守）

1. **需求依据**：每次新增迁移必须有对应阶段任务/设计依据（哪个领域、哪些实体、哪些查询/唯一约束/索引），禁止“先建表再说”。
2. **迁移文件**：Alembic 单 revision，`down_revision` 接当前 head（不得跳接/多分支）；表/列命名遵守 §3；新表必须可 `downgrade` 删除本迁移新增的对象（不得 drop 旧表/旧列）。
3. **只增不破**：对旧表只允许新增 nullable/default 列与索引；默认不改旧列类型/含义；旧 `workflow_*`、`attack_tools`、`task_queue` 等的扩展必须保持旧读写路径兼容（旧节点行为/状态语义不变）。
4. **副本验证（硬要求）**：迁移前后在 `test_database.db` 的**临时副本**验证：
   - `upgrade` 成功；`alembic current == head`；
   - ORM `Base.metadata` 与实际表一致（缺表/多表/列差异均须 0，除明确登记的 legacy 表）；
   - `downgrade -1` 成功 → `upgrade` 成功（往返）；
   - 关键旧表行数/样例数据未被破坏；
   - 迁移后关键旧测试通过（不得因迁移改坏旧行为）。
5. **备份与回滚**：沿用 `backend/db/migrate.py` 的自动备份机制（实际升级前备份主库）；每阶段验收记录写明备份文件名、回滚命令（`python -m backend.db.migrate downgrade <rev>` 或恢复备份文件）、验证结果；P12 纳入一键备份/恢复脚本。
6. **ORM 同步**：每个新表/新列必须在 `backend/db/models.py` 有对应 ORM 模型或明确说明归属；禁止再产生无 ORM 的孤立表。
7. **测试**：每个迁移必须配专项测试（表结构/唯一约束/项目隔离查询/升级降级往返）+ 旧全套回归不下降；在 `docs/status/` 记录证据。
8. **不预置假数据**：迁移只建结构/必要内置定义（如内置 ProviderDefinition 可选，需明确说明）；不插入 demo/假业务行；空表空态由页面如实展示。

### 7.3 迁移验证模板（P3 起实际执行）

```powershell
# 1) 备份并复制主库（只读源 + sqlite backup 到临时文件）
# 2) 在副本上：
$env:DATABASE_URL="sqlite:///var/tmp/<copy>.db"
.\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify
.\backend\venv\Scripts\python.exe -m backend.db.migrate downgrade <prev_rev>
.\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade
# 3) ORM vs 实际表对比 + 旧测试回归（见 scripts/audit/local_ai_p0_audit.py#inspect_database 可复用）
```

---

## 8. `network_evidence` 处理决策（G-16）

**事实**：实际 69 表 vs ORM 67 表；`network_evidence` 17 列、0 行，仅在 `backend/alembic/versions/0001_baseline_core.py:140` 创建，无 ORM 类、无 `backend/` 代码引用（`models.py`/`services/`/`api/v1/` 均无命中）；无列差异/数据。

**备选方案**：

| 方案 | 内容 | 优点 | 风险/成本 |
|---|---|---|---|
| A（选择） | **保留表，补齐 ORM 映射**：在 P2 的代码维护批次（非本 P1）于 `backend/db/models.py` 增加 `NetworkEvidence` 对应类并加 metadata 一致测试；不改表结构、不做迁移（表已由 0001 创建） | 消除 69 vs 67 漂移；零数据风险（0 行）；不动旧表 | 需确认 17 列类型/约束与 ORM 精确映射；测试成本小 |
| B | 新建迁移 drop 表 | 表数变 68/67 一致 | 不可逆 DDL，需备份/确认；未来若有证据数据需重来 |
| C | 维持现状不处理 | 零改动 | 69 vs 67 永久漂移，后续审计/迁移误判 |

**决定**：采用 **方案 A**。**P1 不删除表、不执行迁移、不改 `models.py`**（P1 不改业务代码）；将“补 `NetworkEvidence` ORM 映射 + 元数据一致性测试”登记在 P2 代码批次（或 P3 首个后端批次），由用户确认后执行。若用户明确要求退役，再按方案 B 走备份 + `downgrade/upgrade` 验证 + 确认流程。决策记录见 `LOCAL_AI_P1_DECISION_LOG.md` ADR-013。

---

## 9. 13 个根目录钱包裸 SQL 处置方案（G-17）

**事实**：`migrations/*.sql` 共 13 个文件，**不在 Alembic 链**、当前数据库 69 表中无对应表、P0 审计确认无表；P1 不执行、不删除、不移动。逐文件清单：

| # | 文件 | 声明的表（DDL 意图） | 用途（文件头注释） | P1 状态 | 处置建议（需确认） |
|---|---|---|---|---|---|
| 1 | `001_wallet_test_accounts.sql` | `wallet_test_accounts` | 专用测试钱包账户 | 保留原位、不执行 | 与其余 12 个一并归档；不转 Alembic |
| 2 | `002_wallet_test_chains.sql` | `wallet_test_chains` | Ethereum、TRON 测试链配置 | 保留原位、不执行 | 归档 |
| 3 | `003_wallet_contract_registry.sql` | `wallet_contract_registry` | 测试 Token 和 Permit2 合约登记 | 保留原位、不执行 | 归档 |
| 4 | `004_wallet_test_cases.sql` | `wallet_test_cases` | 钱包安全测试用例 | 保留原位、不执行 | 归档 |
| 5 | `005_permit_test_cases.sql` | `permit_test_cases` | EIP-2612 测试配置 | 保留原位、不执行 | 归档 |
| 6 | `006_permit2_test_cases.sql` | `permit2_test_cases` | Permit2 测试配置 | 保留原位、不执行 | 归档 |
| 7 | `007_wallet_signature_audits.sql` | `wallet_signature_audits` | 签名请求审计 | 保留原位、不执行 | 归档 |
| 8 | `008_tron_permission_snapshots.sql` | `tron_permission_snapshots` | TRON 权限状态快照 | 保留原位、不执行 | 归档 |
| 9 | `009_tron_permission_events.sql` | `tron_permission_events` | 多签权限变化事件 | 保留原位、不执行 | 归档 |
| 10 | `010_clipboard_test_events.sql` | `clipboard_test_events` | 剪贴板测试事件 | 保留原位、不执行 | 归档 |
| 11 | `011_message_integrity_events.sql` | `message_integrity_events` | 聊天消息完整性事件 | 保留原位、不执行 | 归档 |
| 12 | `012_wallet_security_reports.sql` | `wallet_security_reports` | 钱包安全报告 | 保留原位、不执行 | 归档 |
| 13 | `013_wallet_allowance_snapshots.sql` | `wallet_allowance_snapshots` | 授权额度状态快照 | 保留原位、不执行 | 归档 |

**处置建议（候选 RETIRE，不批准不执行）**：

1. P1：原文件保持不动，`migrations/` 下不新增 Alembic 文件；文档与 README 明确“13 个裸 SQL 未纳管、勿执行”。
2. 获用户确认后（建议 P12 或独立维护窗口）：将 13 个文件整体移入 `docs/_archive/legacy-wallet-sql/`（只读归档，不在 `migrations/` 留可执行入口），并加 `README.md` 说明来源与不再执行；**不删除**。
3. 不把这些 SQL 接入 Alembic（对应钱包功能未进入主产品数据库/表不存在）；若未来重启钱包研究能力，另行设计迁移与新表，不复用未验证旧 DDL。
4. P1 P1 决策记录：ADR-014；P1 自动化检查应断言 `migrations/*.sql` 仍为 13 个且 `backend/alembic/versions` 仍有 35 个迁移、head 仍 `0035_execution_control`。

---

## 10. 数据隔离/兼容/风险清单（P1 合同）

| 风险/约束 | 处理 |
|---|---|
| AI 数据误写入旧表 | 领域服务强制使用各自新表（P3+）；代码评审与测试断言 `test_tasks`/`test_campaigns` 不出现 AI 记录；`test_campaigns` 仅作项目边界 |
| 项目越权泄露 | 所有新表带 `project_ref`；服务层 `AuthzContext`/`scope_query`；跨项目共享走显式 grant + 审计；知识检索同样按项目过滤 |
| 版本引用漂移 | 运行时引用冻结版本（`version_ref`），不引用可变定义；历史运行不可被子资源修改影响 |
| 迁移失败/数据损坏 | 自动备份 + 副本往返（upgrade→downgrade→upgrade）+ ORM 一致性 + 回归测试；不在主库试验 |
| 大文件入库 | 模型/证据/知识原文/索引/日志/DB 不写 Git；`.gitignore` 扩展（P1 不清理，后续确认）；CI/检查扫描 |
| Secret 泄漏 | Provider 配置只存 `credential_ref`；日志/事件脱敏；详情 API 不回显；`SECRET_KEY` 轮换手册待确认执行 |
| 旧表重复/冲突 | 不重命名旧表；新表独立；`capability_catalog` 只作为迁移来源；P7 前不双写 |
| `network_evidence` 无 ORM | 方案 A：P2 补 ORM 映射，P1 不动 |
| 13 个裸 SQL | 候选归档退役，不执行，待确认 |

> 本文档与 `LOCAL_AI_DOMAIN_MODEL.md` 的实体命名一致；P3–P11 实际建表时若需调整字段，必须先更新本文档并记录决策，再写迁移。

---

## 11. P3-A 实施追加（2026-12-26，`TASK-LOCAL-AI-P3-001`）

- **已落地**：Alembic `0036_local_ai_models`（`down_revision=0035_execution_control`）新建 5 表 `model_artifacts`、`model_versions`、`model_instances`、`model_capabilities`、`model_test_runs`；字段/索引/外键/唯一约束以迁移与 `backend/db/models.py` 为准（实测 ORM 72 表；0036 表列与 ORM 列完全一致）。`model_instances.project_id` 指向 `test_campaigns.id`（`SET NULL`）；`model_artifacts.project_id` 同样用于 GLOBAL/项目私有隔离。
- **权限种子**：0036 幂等写入 `model.read`、`model.manage`、`model.execute` 并映射角色；当前 head 权限 54 / 角色权限 112。
- **不变量**：`storage_ref` 仅存相对路径；`process_identity` 不对外；`model_test_runs` 不存 prompt；注销为 `RETIRED`/`deleted_at` 软删除，不删磁盘文件。
- **主库状态**：`test_database.db` 仍为 `0035_execution_control` / 69 表 / SHA-256 `6f9f1612…e1b3`（**未迁移**）；部署前备份后执行 `python -m backend.db.migrate upgrade`。
- **验证**：隔离临时库 upgrade→downgrade→upgrade 单测通过（`backend/tests/test_local_ai_p3_migrations.py`）；详见 `docs/status/LOCAL_AI_P3_DATABASE_MIGRATION.md` 与 `docs/status/evidence/local_ai_p3_verification.json`。
- **未改变**：`network_evidence` 不补 ORM、不删表；不修改既有业务表；P4 Provider 表仍为 PLANNED。