# LOCAL_AI 领域模型（Domain Model）

- 文档编号：`ARCH-LOCAL-AI-002`
- 阶段：`TASK-LOCAL-AI-P1-001`
- 版本：1.0（2026-12-26）
- 关联：`LOCAL_AI_PLATFORM_ARCHITECTURE.md` / `LOCAL_AI_DATABASE_DESIGN.md` / `LOCAL_AI_PERMISSION_MATRIX.md` / `docs/status/LOCAL_AI_P0_MIGRATION_MATRIX.md`
- 说明：本文定义**逻辑领域对象与边界**，不代表 P1 已创建数据表或服务代码。物理表、迁移阶段与存储类型见 `LOCAL_AI_DATABASE_DESIGN.md`。

---

## 1. 领域总览（11 个核心领域）

| 编号 | 领域 | 核心职责 | 当前实现状态 | 主要阶段 |
|---|---|---|---|---|
| D01 | Identity & Project | 用户、角色、权限、项目、项目成员、项目资源授权、操作审计 | `REAL_IMPLEMENTED`（既有） | 复用 + 扩展 |
| D02 | Model | 模型登记、文件、版本、类型、能力、运行实例、健康、测试、性能 | `NOT_EXIST` | P3 |
| D03 | Provider | Provider 注册/配置/连接/健康/能力声明/模型映射/调用日志 | `NOT_EXIST` | P4 |
| D04 | Agent | Agent 定义/版本/角色/绑定/记忆/预算/运行记录 | `NOT_EXIST` | P5 |
| D05 | Tool | 工具定义/版本/依赖/权限/调用（兼容既有 15 态生命周期） | `REAL_IMPLEMENTED`（部分能力）+ 待扩展 | P7 |
| D06 | Capability | 统一能力档案/版本/依赖/验证/调用/指标 | `PARTIAL`（仅旧 `capability_catalog` 17 行） | P7 |
| D07 | Knowledge | 知识库/文档/版本/分块/索引/检索/重排/Embedding 绑定 | `NOT_EXIST` | P8 |
| D08 | Workflow | DAG 定义/版本/运行/节点/审批/事件 | `PARTIAL`（可执行基础，4 节点） | P6 |
| D09 | Execution | 队列/Worker/节点/执行控制/预算/进程/取消超时/证据/结果验证 | `PARTIAL`（本地执行真实，隔离未验证） | P10 |
| D10 | Observability | 统一事件、trace、span、指标、运行观测 | `PARTIAL`（多套旧事件表，缺统一 trace） | P10 |
| D11 | Evaluation | 基准套件/用例/运行/结果/能力评估/退化分析 | `NOT_EXIST` | P10/P11 |

领域依赖方向：`D01 → 全部`；`D02/D03/D05/D07 → D06 → D04/D08`；`D02~D08 → D09 → D10 → D11`；`D01` 为所有领域提供身份与项目范围。禁止反向依赖（如 D01 不依赖 Agent/Model；D05 不依赖 D04）。

---

## 2. D01 Identity & Project Domain

**职责**：用户、角色、权限、项目、项目成员、项目资源授权、操作审计。  
**复用现有实体（不得重建第二套认证/RBAC）**：`users`、`roles`、`permissions`、`role_permissions`、`user_roles`、`project_memberships`、`AuthzContext`、`test_campaigns`（当前承载项目/测试活动）、`audit_log`、`api_calls`。

**逻辑对象**：

| 对象 | 职责 | 关键字段/关系（逻辑） | 现有载体或阶段 |
|---|---|---|---|
| User | 平台用户 | `user_id`、`username`、`display_name`、`role`（legacy）、`is_superuser`、`status` | `users`（现有 5 行） |
| Role | 系统角色：`superadmin`（GLOBAL）、`redteam`/`blueteam`/`observer`（PROJECT） | `code`、`scope` | `roles`（4 行） |
| Permission / RolePermission | 51 个权限码及角色授权 | `code`、`role_code` | `permissions`、`role_permissions`、`rbac_catalog.py` |
| ProjectMembership | 用户与项目（含项目角色）关系 | `user_id`、`campaign_id → test_campaigns.id`、`role_id`、`is_active` | `project_memberships`（0 行） |
| ProjectResourceGrant（规划） | 非成员/跨项目资源的显式共享/授权 | `resource_type`、`resource_ref`、`project_ref`、`subject_type/id`、`actions`、`expires_at` | 规划 P7（不建表于 P1） |
| Project（规范引用） | 所有新领域引用的项目边界 | `project_ref`（canonical） | 当前复用 `test_campaigns.campaign_id`；未来独立实体的映射见 §2.1 |
| AuditRecord | 操作审计 | `actor`、`action`、`object_type/id`、`result`、`correlation_id`、`source_ip` | `audit_log`（现有） |

### 2.1 项目标识兼容映射（legacy_project_ref → canonical_project_ref）

P0 已核实：`project_memberships.campaign_id → test_campaigns.id`、`test_campaigns.campaign_id` 为对外业务引用；旧代码大量使用 `campaign_id` 与 `AuthzContext.ensure_project(project_ref)` / `campaign_ids`。

P1 决定：

- **`legacy_project_ref`**：旧体系中的 `test_campaigns.campaign_id`（如 `CMP-...`），同时是当前 `project_memberships` / 任务 / 环境 / 证据的项目边界来源。
- **`canonical_project_ref`**：新领域统一使用的稳定项目引用。**P1–P2 初始阶段直接等于 `legacy_project_ref`**（不新增字段、不改变任何权限行为）。
- 若 P2 之后引入独立的 AI 项目实体（与 `test_campaigns` 区分“安全测试项目”与“AI 研发项目”），必须通过映射表 `project_ref_aliases(alias_ref PK, canonical_project_ref, source_system, created_at)` 关联，**不能假设旧 `campaign_id` 自动等于所有未来 `project_id`**，也不能改变旧 `test_campaigns` 权限语义。
- 新领域表统一存 `project_ref` 字符串；读写入口必须调用 `AuthzContext.ensure_project(project_ref, permission)` 或等价项目范围校验；`AuthzContext` 之外不得自行拼接项目过滤。
- 兼容升级路径：读取优先 `canonical_project_ref` → `project_ref_aliases`（存在时）→ 直接按 `test_campaigns.campaign_id` 解析；任何迁移前先做双写/对照验证（P2 及以后）。

### 2.2 D01 生命周期/规则

- 用户/角色由超级管理员管理（`user.manage`/`role.manage`/`role.assign`）；项目成员由项目管理员或超级管理员管理（`project.manage_members`）。
- `observer` 为项目级只读：写方法由既有中间件统一 403（后端边界，不依赖前端隐藏菜单）。
- 旧 `users.role`（`admin`/`observer`/`operator`）是遗留字段：仅按现有中间件兼容，不作为新 AI 资源授权模型的基础；新 AI 权限统一走 `AuthzContext` + 项目成员关系 + `LOCAL_AI_PERMISSION_MATRIX.md`。

---

## 3. D02 Model Domain（P3 新建）

**职责**：模型登记、模型文件、模型版本、模型类型、模型能力、模型运行实例、模型健康状态、模型测试、模型性能记录。  
**核心原则**：模型文件与数据库元数据分离；模型文件（GGUF/权重/量化文件）存放在受控本地目录（如 `LOCAL_AI_MODEL_STORE`，规划配置），**绝不进入 Git**；数据库只存元数据、路径引用、哈希、版本和能力声明。

| 逻辑实体 | 职责 | 关键关系/字段（逻辑） | 生命周期/说明 |
|---|---|---|---|
| ModelArtifact | 模型制品（一个模型家族/制品） | `artifact_ref`、`name`、`family`、`format`（GGUF/…）、`license`、`project_scope`（GLOBAL/PROJECT）、`created_by` | `REGISTERED → VERIFIED → DEPRECATED → RETIRED`（规划） |
| ModelVersion | 具体版本（文件、哈希、量化、上下文长度） | `version_ref`、`artifact_ref`、`version`、`file_path_ref`、`file_hash`、`file_size`、`quantization`、`context_length`、`capabilities`、`status` | `REGISTERED → VALIDATING → READY / FAILED → DEPRECATED` |
| ModelInstance | 运行实例（llama.cpp 服务进程/端口/加载状态） | `instance_ref`、`model_version_ref`、`runtime`（llama.cpp）、`endpoint_ref`、`pid/port`、`status`（STOPPED/LOADING/READY/UNHEALTHY） | `STOPPED ↔ LOADING → READY → UNHEALTHY/STOPPED` |
| ModelCapability | 该模型版本声明的能力（chat/code/embedding/rerank/tool_call/vision/…） | `model_version_ref`、`capability_key`、`params`、`verified` | 由 ModelTestRun 验证，写入能力档案依赖 |
| ModelTestRun | 模型测试/性能记录 | `test_ref`、`model_version_ref`、`case_set`、`status`、`latency_ms`、`tokens_per_sec`、`memory`、`result_summary`、`trace_id` | `QUEUED → RUNNING → SUCCEEDED/FAILED/CANCELLED` |

**边界**：Model Domain 不直接接收用户任务；模型调用由 Provider（D03）统一抽象，由 Execution（D09）调度；模型实例健康写入统一事件（`MODEL_*`/`PROVIDER_HEALTH_CHANGED` 由观测合同定义）。

---

## 4. D03 Provider Domain（P4 新建）

**职责**：Provider 注册、配置、连接、健康检查、能力声明、模型映射、调用日志。  
**核心原则**：Provider 密钥不能明文存入普通业务表或日志；复用已有 `credentials` 凭据引用；Provider 详情 API 不允许回显 Secret。

| 逻辑实体 | 职责 | 关键关系/字段（逻辑） | 生命周期/说明 |
|---|---|---|---|
| ProviderDefinition | Provider 类型/实现定义（如本地 llama.cpp、OpenAI-compatible、其他远程） | `provider_key`、`kind`、`display_name`、`capabilities`、`version`、`builtin` | 注册后稳定；升级版本另记 |
| ProviderConfiguration | 某个 Provider 的实例配置（endpoint、模型映射、凭据引用） | `config_ref`、`provider_key`、`project_ref`（可全局）、`base_url`、`credential_ref → credentials.credential_id`、`timeout/limits`、`enabled` | `DRAFT → ENABLED → DISABLED`；Secret 仅通过 credential 引用解析 |
| ProviderModelBinding | Provider 暴露的模型 ↔ ModelVersion 映射 | `binding_ref`、`config_ref`、`provider_model_name`、`model_version_ref`、`context_length`、`priority` | 绑定后可被 Model Router 选择 |
| ProviderHealthCheck | Provider 健康检查记录 | `check_ref`、`config_ref`、`status`（HEALTHY/DEGRADED/UNHEALTHY）、`latency_ms`、`error_code`、`checked_at` | 由健康检查 Worker 产生；变更发 `PROVIDER_HEALTH_CHANGED` |
| ProviderRequest | 一次统一模型调用请求日志（摘要） | `request_ref`、`trace_id`、`span_id`、`project_ref`、`config_ref`、`model_version_ref`、`request_kind`（chat/embedding/rerank/tool_call）、`status`、`latency_ms`、`prompt_tokens`、`completion_tokens`、`error_code`、`payload_summary`（脱敏） | `PENDING → RUNNING → SUCCEEDED/FAILED/CANCELLED/TIMEOUT`；请求/响应原文不入库/不入日志 |

**边界**：Provider Domain 负责“怎么连、连哪个模型、凭据引用解析、健康与调用日志”；模型元数据/运行实例属于 D02；Agent/Workflow 不直接访问 Provider HTTP，由 Model Router/统一调用层调用 D03，并按 D10 合同写事件。

---

## 5. D04 Agent Domain（P5 新建）

**职责**：Agent 定义、版本、角色、模型绑定、工具绑定、知识库绑定、能力绑定、记忆策略、执行预算、运行记录。  
**硬约束**：Agent 不能绕过统一工具调用和执行权限系统；Agent 只可使用**已绑定且调用者有权访问**的模型、工具、知识库；不得直接访问数据库或任意宿主机命令。

| 逻辑实体 | 职责 | 关键关系/字段（逻辑） | 生命周期/说明 |
|---|---|---|---|
| AgentDefinition | Agent 身份/角色/目标/系统提示（元数据） | `agent_ref`、`name`、`role`、`description`、`project_ref`（或 GLOBAL 模板）、`owner_id`、`visibility`（PRIVATE/PROJECT/SHARED） | `DRAFT → ACTIVE → DEPRECATED → ARCHIVED` |
| AgentVersion | Agent 不可变配置版本 | `version_ref`、`agent_ref`、`version`、`system_prompt_ref`、`planning_policy`、`memory_policy`、`budget_policy`、`content_hash`、`status` | `DRAFT → FROZEN → PUBLISHED`（复用工作流版本冻结思路） |
| AgentModelBinding | 绑定的模型（按用途：planning/coding/embedding/rerank） | `agent_version_ref`、`purpose`、`model_version_ref`、`max_context`、`params` | 需 D02 就绪 + 调用者可用 |
| AgentToolBinding | 绑定的工具/版本/权限范围 | `agent_version_ref`、`tool_ref`、`tool_version`、`allowed_actions`、`requires_approval` | 仅 `READY` 工具可绑定/执行 |
| AgentKnowledgeBinding | 绑定的知识库与检索策略 | `agent_version_ref`、`knowledge_base_ref`、`top_k`、`filters` | 受项目范围与知识库权限约束 |
| AgentCapabilityBinding | 绑定的能力档案（声明 Agent 可用能力） | `agent_version_ref`、`capability_ref`、`capability_version`、`required` | 与 D06 唯一能力档案对齐 |
| AgentExecution | 一次 Agent 运行记录（规划 → 步骤 → 结果） | `agent_execution_ref`、`agent_version_ref`、`trace_id`、`project_ref`、`initiator`、`status`、`started_at`、`finished_at`、`budget_ref`、`result_summary` | `QUEUED → RUNNING → WAITING_APPROVAL → SUCCEEDED/FAILED/CANCELLED/TIMEOUT` |
| AgentMemoryRecord | Agent 记忆/上下文（短/长期） | `memory_ref`、`agent_execution_ref`/`agent_ref`、`project_ref`、`kind`、`summary`、`ref`、`expires_at` | 只存摘要/引用，不存密钥；随项目删除策略处理（规划） |

**生命周期**：Agent 定义创建（DRAFT）→ 配置绑定 → 保存版本（FROZEN）→ 发布（ACTIVE/PUBLISHED）→ 运行（AgentExecution，经 D09 队列 + D05/D07/D06 权限校验）→ 归档（ARCHIVED，保留历史运行记录）。所有运行写入统一事件 `AGENT_STARTED`/`AGENT_STEP_COMPLETED`/`AGENT_FAILED`。

---

## 6. D05 Tool Domain（扩展既有，不重建）

**职责**：统一管理工具定义、版本、依赖、权限、调用。**不重建旧 15 态生命周期**：保留 `attack_tools`、`tool_state_events`、`tool_execution_runs`、`tool_health_checks`、9 个 tool adapters、`tool_run` 与 `backend/services/tool_state.py`/`tool_lifecycle.py`。

**现状（P0 实测）**：`attack_tools` 39 行（lifecycle：REGISTERED 34 / INSTALLED 4 / READY 1）；`tool_state_events` 0；`tool_health_checks` 0；`tool_execution_runs` 7；9 个适配器（内置 Python：http_probe/dns_probe/tls_probe/host_audit/proc_probe；外部 CLI/服务：nmap/zap/syft/grype）。

| 逻辑实体 | 与现有表/代码映射 | 说明 |
|---|---|---|
| ToolDefinition | **既有 `attack_tools` 行**（统一视图） | `tool_key`、`name`、`group_key`、`exec_mode`、`lifecycle_state`（15 态）、`safety_note`、`plain_purpose`；未来可扩展 `tool_kind`（builtin/python/node/http_api/mcp/professional）但不改旧语义 |
| ToolVersion | 规划：工具版本/清单（P7 按需加表/字段） | `tool_ref`、`version`、`manifest`、`content_hash`、`status` |
| ToolDependency | 规划：依赖声明（Python/Node/二进制/服务/凭据引用） | `tool_ref`、`dependency_type`、`spec`、`required`、`check_status` |
| ToolPermission | 由 D01/AuthzContext + 工具风险等级推导（非独立表） | `tool_ref`、`action`、`scope`、`risk_level`、`requires_approval`、`project_ref` |
| ToolInvocation | **既有 `tool_execution_runs`** | `run_ref`、`tool_ref`、`project_ref`、`status`、`params_summary`、`result_summary`、`evidence_ref`、`trace_id`（P7/P10 加列或关联表，不改旧运行语义） |

**兼容策略**：P7 新增的通用工具（Python/Node.js/HTTP API/MCP 适配）通过工具定义扩展接入现有生命周期与 `tool_run`；**不为改名直接重建工具生命周期**。权限规则：只有 `lifecycle_state=READY` 且调用者具备权限/项目范围、风险审批满足时才可执行。

**旧专业工具**：nmap/zap/syft/grype 等归入专业研究能力包的工具来源；可被专业能力调用，也可在统一能力档案中作为依赖出现。

---

## 7. D06 Capability Domain（P7 迁移 + 新建）

**职责**：统一管理模型能力、Agent 能力、工具能力、知识库能力、工作流能力和专业研究能力，形成**唯一 AI 能力档案**。  
**现状**：只有旧 `capability_catalog`（17 行：available 10 / planned 7），字段面向攻方（`capability_key/name/category/attack_stage/kind/risk_level/runner_key/status` 等），缺少依赖模型/工具/知识库、版本、验证结果、最近调用、性能指标；`POST /api/v1/capabilities/{key}/invoke` 目前仅 `web_security_runner` 可直连，其余 blocked/not_implemented。

| 逻辑实体 | 职责 | 关键字段/关系（逻辑） | 状态/阶段 |
|---|---|---|---|
| CapabilityProfile | 统一能力档案：名称、类别（model/agent/tool/knowledge/workflow/professional）、来源（builtin/third_party/local_install）、状态、负责人/项目范围 | `capability_ref`、`name`、`category`、`source`、`project_scope`、`status`（UNINSTALLED/CONFIG_REQUIRED/READY/DEGRADED/UNAVAILABLE/DEPRECATED）、`description`、`legacy_source` | P7 建表；唯一事实来源 |
| CapabilityVersion | 能力版本与更新记录 | `version_ref`、`capability_ref`、`version`、`input_schema`、`output_schema`、`changelog`、`status`、`published_at` | P7 |
| CapabilityDependency | 依赖模型/工具/知识库/Agent/工作流 | `version_ref`、`dependency_type`（MODEL/TOOL/KNOWLEDGE/AGENT/WORKFLOW）、`dependency_ref`、`version_constraint`、`required`、`verified` | P7 |
| CapabilityVerification | 能力测试/验证结果（测试用例、结果、最近执行） | `verification_ref`、`capability_ref`、`version_ref`、`case_key`、`trace_id`、`status`（PENDING/PASSED/FAILED/ERROR）、`evidence_ref`、`latency_ms`、`checked_at` | P7（真实执行记录） |
| CapabilityInvocation | 能力调用记录 | `invocation_ref`、`capability_ref`、`version_ref`、`trace_id`、`run_id`、`project_ref`、`actor`、`status`、`duration_ms`、`result_summary` | P7（可关联既有运行表） |
| CapabilityMetric | 性能指标（耗时/资源/成功率） | `capability_ref`、`version_ref`、`window`、`success_rate`、`p50_ms`、`p95_ms`、`resource`、`sample_count` | P7/P10 聚合 |

**迁移映射（唯一事实来源规则）**：

- **P1–P6**：`capability_catalog` 仍是攻方能力运行入口的现状来源（不改代码）；新文档统一称其为“Legacy Capability Catalog”。
- **P7**：创建 `capability_profiles` 等统一档案；`capability_catalog` 每行按 `capability_key` 映射为 `CapabilityProfile`（`category=professional`/`source=builtin`，`legacy_source="capability_catalog:<capability_key>"`）；旧 `POST /capabilities/{key}/invoke` 通过适配器读取新档案，**不得让两套能力来源并行不一致**；迁移完成前双读核对，完成后 `capability_catalog` 只作历史数据/兼容视图，不再新增条目。
- 模型/Agent/工具/知识库/工作流新增时通过领域服务自动写入/同步 `CapabilityProfile` 与 `CapabilityVersion`（P7 落地），不再手工为每个能力写监控页面。

---

## 8. D07 Knowledge Domain（P8 新建）

**职责**：知识库、文档、代码索引、文档分块、Embedding、向量索引、检索、重排、版本管理。  
**核心原则**：实际索引文件、向量数据、原始知识文档不进入 Git；关系型数据库存元数据/版本/引用；向量存外部索引；检索必须遵守项目权限。

| 逻辑实体 | 职责 | 关键字段/关系（逻辑） | 生命周期/说明 |
|---|---|---|---|
| KnowledgeBase | 知识库（文档/代码/项目/技术标准/研究资料/爬虫规则等） | `kb_ref`、`name`、`kind`、`project_ref`（或 GLOBAL）、`visibility`、`embedding_model_binding_ref`、`status` | `CREATING → INDEXING → READY / DEGRADED / FAILED`；`ARCHIVED` |
| KnowledgeDocument | 文档/代码文件登记 | `doc_ref`、`kb_ref`、`source_type`（file/repo/crawler/manual）、`source_ref`、`title`、`language`、`mime`、`current_version_ref` | 引用源路径/仓库快照，不把大文件塞 DB |
| KnowledgeDocumentVersion | 文档版本 | `version_ref`、`doc_ref`、`content_hash`、`size`、`storage_ref`、`captured_at` | 不可变版本；更新生成新版本 |
| KnowledgeChunk | 文档分块（逻辑/物理元数据） | `chunk_ref`、`version_ref`、`ordinal`、`token_count`、`content_hash`、`storage_ref`/向量键 | 由索引任务产生；可重建 |
| KnowledgeIndex | 索引（版本/类型/状态/统计） | `index_ref`、`kb_ref`、`index_kind`（vector/keyword/hybrid）、`embedding_model_binding_ref`、`vector_store_ref`、`status`、`doc_count`、`chunk_count`、`built_at` | 实际向量存于配置的向量存储（P8），仓库外路径 |
| KnowledgeRetrieval | 一次检索记录 | `retrieval_ref`、`kb_ref`、`index_ref`、`trace_id`、`project_ref`、`query_summary`（脱敏）、`top_k`、`status`、`results_summary`、`latency_ms` | 检索必须过项目权限；事件 `KNOWLEDGE_RETRIEVED` |
| EmbeddingModelBinding | 绑定用于索引/检索的 Embedding 模型版本 | `binding_ref`、`kb_ref`、`model_version_ref`、`dimension`、`params` | 依赖 D02 模型能力 `embedding` 已就绪 |

**边界**：Knowledge Domain 只提供检索/索引/版本管理，不直接执行模型；Embedding 推理走 Provider/Model Router；知识库索引任务通过 D09 task_queue 调度（`knowledge.index` 类任务）；禁止在 Git 提交索引/向量文件。

---

## 9. D08 Workflow Domain（复用既有 + P6 扩展）

**职责**：DAG 图定义、版本、运行、节点、事件、审批。**P1 不改执行器、不改现有 4 种节点 `start/tool/approval/end` 行为**。

**现有实体（保留）**：

| 现有表 | 职责 | 逻辑归属 |
|---|---|---|
| `workflow_definitions` | 工作流定义（名称、描述、当前版本、状态等） | WorkflowDefinition |
| `workflow_versions` | 版本快照：`graph`、`graph_hash`、`content_hash`、`status`（DRAFT/FROZEN/发布）、版本号 | WorkflowVersion |
| `workflow_runs` | 一次运行（run_ref、版本、状态、幂等键、时间、结果） | WorkflowRun |
| `workflow_node_runs` | 节点运行（节点 key、类型、状态、`tool_run_ref`、输入/输出摘要、时间等） | WorkflowNodeRun |
| `workflow_approvals` | 审批节点挂起/决定 | WorkflowApproval |
| `workflow_events` | 工作流事件账本 | WorkflowEvent（兼容映射到统一事件） |

**现有能力（真实）**：结构校验、Kahn 拓扑/环检测、`graph_hash`、DRAFT→FROZEN→publish、`tool` 节点复用 `tool_run.enqueue_run/wait_for_run`、审批挂起/恢复/驳回、取消/超时（0035 执行控制）、`(definition_id, idempotency_key)` 幂等、事件账本。

**P6 规划扩展（P1 只定边界，不实现）**：新增节点类型（条件分支、并行扇出、循环、子工作流、Agent 节点）、节点级重试策略、局部重新执行、运行结果对比、动态规划结果转 DAG 草案（由 Orchestrator 产出）。

**兼容约束**：不重写 `workflow_engine.py`；新增节点类型/字段通过向后兼容迁移与版本化；旧运行记录/旧版本图保持可读可审计；新节点的运行必须继续经过 D09 执行控制/审批/证据/事件。

---

## 10. D09 Execution Domain（复用既有 + P10 扩展）

**职责**：统一承载模型任务、Agent 任务、知识库任务、工具任务、工作流任务的队列、Worker、执行节点、预算、进程、取消/超时、证据与结果验证；**不能把所有 AI 任务写入 `test_tasks`**。

**现有复用组件**：

| 组件/表 | 现有职责 | 在新架构中的角色 |
|---|---|---|
| `task_queue` | 持久化任务队列（CAS 领取、租约、代次栅栏、能力匹配、死信、取消/重试） | 所有异步执行（模型/Agent/知识库/工具/工作流）统一队列 |
| `workers` / `worker_events` | Worker 注册、心跳、能力标签、令牌轮换 | 执行节点 worker 台账 |
| `execution_nodes` / `execution_node_events` | 执行节点注册/租约/健康/事件 | 节点池与调度 |
| `tool_run` + `tool_execution_runs` | 统一工具执行（预检→QUEUED→执行→契约校验→证据双 SHA-256→终态） | Tool/专业工具的同步/异步执行通道 |
| `execution_control.py` + `execution_budgets` / `execution_budget_usage` / `execution_processes` / `execution_cancel_requests` / `execution_control_events` | 三级预算（node/run/project）、受监督进程、取消/超时、控制事件 | 所有 AI 执行的预算/取消/超时控制面（P10 扩展 Token/模型调用预算） |
| `process_control.py`、`worker-agent/` | 受监督子进程与外部 Worker 协议 | 本地/远程 Worker 运行底座 |
| `evidence_records`、`evidence_service` | 证据落盘与完整性校验 | AI 结果/工具输出/模型测试证据的统一证据存储 |

**逻辑执行关联（规划，P10 按需落表，不建空表）**：`ai_execution_links(execution_ref, execution_kind, trace_id, run_id, project_ref, actor_type, actor_id, target_table, target_ref, created_at)`，用于把 `provider_requests`/`agent_executions`/`knowledge_retrievals`/`tool_execution_runs`/`workflow_runs` 统一关联到一次 trace/执行；在未建表前通过各表 `trace_id`/`run_ref` 字段关联。

**任务类别约定（规划）**：`queue_task_kind ∈ {TOOL_INVOCATION, MODEL_TEST, AGENT_EXECUTION, KNOWLEDGE_INDEX, KNOWLEDGE_RETRIEVAL, WORKFLOW_STEP, EVALUATION_RUN}`；所有任务必须带 `trace_id`、`project_ref`、`actor_type/actor_id`、预算引用，并在执行前后校验权限（工具执行必须重新检查调用者权限）。P1 不改 `task_queue` 现有结构/行为。

---

## 11. D10 Observability Domain

**职责**：API 调用记录、Provider 请求记录、Agent 执行事件、Tool 调用事件、Knowledge 检索事件、Workflow 节点事件、Worker 事件、资源指标、统一事件与 trace。  
**现状**：多套事件表并存（`api_calls`、`audit_log`、`task_events`、`workflow_events`、`worker_events`、`execution_control_events`、`tool_state_events`、`finding_events`），`correlation_id` 仅 HTTP/审计链路；`api_endpoints` 185 行为旧启动快照；`development-monitor` 是独立 SQLite。

**逻辑对象**：

| 对象 | 职责 | 说明 |
|---|---|---|
| EventEnvelope | 统一事件信封（规范见 `LOCAL_AI_EVENT_CONTRACT.md`） | 字段固定：`event_id/event_type/event_version/occurred_at/recorded_at/project_ref/trace_id/span_id/parent_span_id/run_id/node_run_id/task_id/worker_id/actor_type/actor_id/resource_type/resource_id/status/duration_ms/error_code/payload_summary/source_system` |
| Trace | 一次用户任务的完整调用链 | 同一个 `trace_id` 贯穿 API → Agent → Provider → Tool → Workflow → Worker → Evidence → Result |
| Span | 链路上的一个独立步骤 | `span_id` + `parent_span_id` 构建父子关系 |
| LegacyEventLink | 旧事件表兼容关联 | `legacy_event_table`、`legacy_event_id`、`source_system`；不删除旧表、P1 不做大规模历史迁移 |
| MetricSnapshot（规划） | 资源/性能指标 | CPU/RAM/磁盘/推理速度/耗时/成功率；P10 落地 |

**兼容策略**：旧事件表全部保留可读；新模块写统一 Envelope 或写兼容事件并附关联；`development-monitor` 只作为开发期辅助工具（见 Event Contract §8），不作为平台运行监控后端。

---

## 12. D11 Evaluation Domain（P10/P11 新建）

**职责**：模型基准测试、Agent 成功率、工具调用成功率、DAG 完成率、知识检索准确度、代码测试通过率、失败案例与退化分析。

| 逻辑实体 | 职责 | 关键字段/关系（逻辑） |
|---|---|---|
| EvaluationSuite | 评估套件（目标领域、用例集合、版本） | `suite_ref`、`name`、`target_domain`（MODEL/AGENT/TOOL/CAPABILITY/KNOWLEDGE/WORKFLOW）、`project_ref`、`version`、`status` |
| EvaluationCase | 单个评估用例 | `case_ref`、`suite_ref`、`case_key`、`input_ref`、`expected`、`weight`、`tags` |
| EvaluationRun | 一次评估运行 | `eval_run_ref`、`suite_ref`、`trace_id`、`project_ref`、`initiator`、`status`（QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED）、`started_at`、`finished_at`、`summary` |
| EvaluationResult | 用例结果与指标 | `result_ref`、`eval_run_ref`、`case_ref`、`status`（PASSED/FAILED/ERROR）、`score`、`latency_ms`、`resource`、`evidence_ref`、`failure_reason` |

**指标口径（P10/P11 实现）**：模型延迟/吞吐/资源、Agent 任务成功率、工具调用成功率、DAG 完成率（SUCCEEDED/全部）、知识检索准确度（命中/相关性）、代码测试通过率、失败案例与版本退化对比。所有指标必须来自真实执行记录/统一事件，不得硬编码或 mock。

---

## 13. 领域间关系（逻辑 ER 概览）

```mermaid
erDiagram
  PROJECT ||--o{ PROJECT_MEMBERSHIP : has
  USER ||--o{ PROJECT_MEMBERSHIP : joins
  ROLE ||--o{ PROJECT_MEMBERSHIP : grants
  PROJECT ||--o{ PROVIDER_CONFIGURATION : scopes
  PROJECT ||--o{ AGENT_DEFINITION : scopes
  PROJECT ||--o{ KNOWLEDGE_BASE : scopes
  PROJECT ||--o{ WORKFLOW_DEFINITION : scopes
  PROJECT ||--o{ AUDIT_RECORD : records

  MODEL_ARTIFACT ||--o{ MODEL_VERSION : versions
  MODEL_VERSION ||--o{ MODEL_INSTANCE : runs
  MODEL_VERSION ||--o{ MODEL_CAPABILITY : declares
  MODEL_VERSION ||--o{ PROVIDER_MODEL_BINDING : bound_by
  PROVIDER_DEFINITION ||--o{ PROVIDER_CONFIGURATION : configures
  PROVIDER_CONFIGURATION ||--o{ PROVIDER_MODEL_BINDING : maps
  PROVIDER_CONFIGURATION ||--o{ PROVIDER_HEALTH_CHECK : checks
  PROVIDER_CONFIGURATION ||--o{ PROVIDER_REQUEST : logs
  CREDENTIAL_REF ||--o{ PROVIDER_CONFIGURATION : referenced_by

  AGENT_DEFINITION ||--o{ AGENT_VERSION : versions
  AGENT_VERSION ||--o{ AGENT_MODEL_BINDING : binds
  AGENT_VERSION ||--o{ AGENT_TOOL_BINDING : binds
  AGENT_VERSION ||--o{ AGENT_KNOWLEDGE_BINDING : binds
  AGENT_VERSION ||--o{ AGENT_CAPABILITY_BINDING : binds
  AGENT_VERSION ||--o{ AGENT_EXECUTION : executes

  CAPABILITY_PROFILE ||--o{ CAPABILITY_VERSION : versions
  CAPABILITY_VERSION ||--o{ CAPABILITY_DEPENDENCY : depends_on
  CAPABILITY_VERSION ||--o{ CAPABILITY_VERIFICATION : verified_by
  CAPABILITY_VERSION ||--o{ CAPABILITY_INVOCATION : invoked_as
  CAPABILITY_PROFILE ||--o{ CAPABILITY_METRIC : measured_by

  KNOWLEDGE_BASE ||--o{ KNOWLEDGE_DOCUMENT : contains
  KNOWLEDGE_DOCUMENT ||--o{ KNOWLEDGE_DOCUMENT_VERSION : versions
  KNOWLEDGE_DOCUMENT_VERSION ||--o{ KNOWLEDGE_CHUNK : chunks
  KNOWLEDGE_BASE ||--o{ KNOWLEDGE_INDEX : indexed_by
  KNOWLEDGE_INDEX ||--o{ KNOWLEDGE_RETRIEVAL : retrieved_by

  WORKFLOW_DEFINITION ||--o{ WORKFLOW_VERSION : versions
  WORKFLOW_VERSION ||--o{ WORKFLOW_RUN : runs
  WORKFLOW_RUN ||--o{ WORKFLOW_NODE_RUN : nodes
  WORKFLOW_RUN ||--o{ WORKFLOW_APPROVAL : approvals
  WORKFLOW_RUN ||--o{ WORKFLOW_EVENT : events

  EVALUATION_SUITE ||--o{ EVALUATION_CASE : cases
  EVALUATION_SUITE ||--o{ EVALUATION_RUN : runs
  EVALUATION_RUN ||--o{ EVALUATION_RESULT : results

  AGENT_EXECUTION ||--o{ TOOL_INVOCATION : invokes
  AGENT_EXECUTION ||--o{ KNOWLEDGE_RETRIEVAL : retrieves
  AGENT_EXECUTION ||--o{ PROVIDER_REQUEST : calls
  WORKFLOW_NODE_RUN ||--o{ TOOL_INVOCATION : tool_ref
  WORKFLOW_NODE_RUN ||--o{ PROVIDER_REQUEST : model_ref
  CAPABILITY_PROFILE ||--o{ TOOL_DEFINITION : exposes
```

> 上图中 `PROJECT` 的规范引用为 `canonical_project_ref`（P1 等于 `test_campaigns.campaign_id`，见 §2.1）；`CREDENTIAL_REF` 为现有 `credentials.credential_id` 引用；实体的物理表落地阶段见 `LOCAL_AI_DATABASE_DESIGN.md`。

---

## 14. 领域对象生命周期汇总

| 领域 | 对象 | 生命周期（逻辑） |
|---|---|---|
| D02 Model | ModelVersion | `REGISTERED → VALIDATING → READY/FAILED → DEPRECATED → RETIRED` |
| D02 Model | ModelInstance | `STOPPED → LOADING → READY → UNHEALTHY/STOPPED` |
| D03 Provider | ProviderConfiguration | `DRAFT → ENABLED ↔ DISABLED`（Secret 仅引用） |
| D03 Provider | ProviderRequest | `PENDING → RUNNING → SUCCEEDED/FAILED/CANCELLED/TIMEOUT` |
| D04 Agent | AgentDefinition / Version | `DRAFT → ACTIVE/PUBLISHED → DEPRECATED → ARCHIVED`；版本 `DRAFT → FROZEN → PUBLISHED` |
| D04 Agent | AgentExecution | `QUEUED → RUNNING → (WAITING_APPROVAL) → SUCCEEDED/FAILED/CANCELLED/TIMEOUT` |
| D05 Tool | 工具（复用既有） | 既有 15 态状态机（`READY` 为唯一可执行态）；不重定义 |
| D05 Tool | ToolInvocation | 复用 `tool_execution_runs` 状态；终态 SUCCEEDED/FAILED/CANCELLED/TIMEOUT |
| D06 Capability | CapabilityProfile | `UNINSTALLED → CONFIG_REQUIRED → READY → DEGRADED/UNAVAILABLE → DEPRECATED` |
| D07 Knowledge | KnowledgeBase | `CREATING → INDEXING → READY/DEGRADED/FAILED → ARCHIVED` |
| D08 Workflow | WorkflowVersion / Run | 版本 `DRAFT → FROZEN → PUBLISHED`；运行复用既有状态（含 `WAITING_APPROVAL`、SUCCEEDED/PARTIAL/FAILED/CANCELLED 等） |
| D09 Execution | 队列任务 | 复用 `task_queue` 既有状态（QUEUED/CLAIMED/RUNNING/SUCCEEDED/FAILED/DEAD/CANCELLED/…） |
| D11 Evaluation | EvaluationRun | `QUEUED → RUNNING → SUCCEEDED/FAILED/CANCELLED` |

---

## 15. 新旧实体映射（领域层）

| 旧实体/表 | 新领域对象 | 分类 | 映射规则 | 落地阶段 |
|---|---|---|---|---|
| `test_campaigns` | Project（`canonical_project_ref`） | EXTEND/MIGRATE | P1 直接以 `campaign_id` 作为规范项目引用；不改表语义、不改权限；未来独立 AI Project 用 `project_ref_aliases` 映射 | P1 定义；P2+ 如需 |
| `test_tasks` | **不映射为 AI 任务**；保留为专业研究/安全测试任务 | ISOLATE | AI 任务/AgentExecution/WorkflowRun/ProviderRequest 不得写入 `test_tasks` 或 `test_campaigns` 的旧业务字段 | P1 约束 |
| `attack_tools` | ToolDefinition + 15 态生命周期 | EXTEND | 工具唯一注册中心；P7 扩展通用工具类型/版本/依赖，不重建生命周期 | P7 |
| `tool_execution_runs` | ToolInvocation | KEEP/EXTEND | 工具调用记录直接复用；后续增加 `trace_id`/项目关联 | P7/P10 |
| `tool_state_events` / `tool_health_checks` | Tool 状态/健康事件 | KEEP | 保留；映射到统一事件类型（兼容字段） | P10 |
| `capability_catalog` | CapabilityProfile（legacy 来源） | MIGRATE | P7 迁入 `capability_profiles`，`legacy_source` 记录来源；旧表不再作为第二事实来源 | P7 |
| `workflow_*`（6 表） | Workflow Domain 现有实体 | KEEP/EXTEND | 不重写；P6 向后兼容扩展节点类型与字段 | P6 |
| `task_queue`/`workers`/`execution_nodes` | Execution Domain 队列/Worker/节点 | KEEP/EXTEND | 新增 AI 任务 kind，不改旧调度语义 | P10（按需） |
| `execution_budgets`/`*_usage`/`execution_processes`/`execution_cancel_requests`/`execution_control_events` | Execution 控制面 | KEEP/EXTEND | 复用；P10 扩展模型/Agent Token 预算 | P10 |
| `users`/`roles`/`permissions`/`role_permissions`/`user_roles`/`project_memberships` | D01 实体 | KEEP/EXTEND | 唯一 RBAC；AI 资源权限通过映射矩阵与后续权限码扩展 | P7 按需加权限码 |
| `findings` / `finding_events` | 研究结果/发现项 | EXTEND | 保留；作为专业研究输出与能力评估证据来源之一 | P9/P10 |
| `api_calls` / `audit_log` / `task_events` / `workflow_events` / `worker_events` / `execution_control_events` | D10 旧事件源 | KEEP + 兼容 | 保留并可读；通过 `legacy_event_table/legacy_event_id` 映射到统一 Envelope；P10 不做破坏性历史迁移 | P10 |
| `capability_catalog` 之外的旧专业表（`lab_*`、`range_*`、`crawl_runs`、`content_*`、`analysis_runs`、`egress_profiles`、`reports`、`evidence_records`、`credentials` 等） | 专业研究能力包 / KEEP | ISOLATE/KEEP | 保留在既有表；通过能力包与能力档案接入；不删除、不改业务语义 | P9 |
| 13 个裸 SQL（`migrations/*.sql`） | 不进入新领域 | RETIRE 候选 | 不执行、不转 Alembic；逐文件清单与建议见 ADR-014/数据库设计 §8 | P12 前经确认处置 |

---

## 16. 领域边界红线

1. **唯一能力档案**：未来任何模型/Agent/工具/知识库/工作流/专业能力都必须能映射到一个 `CapabilityProfile`；不得在页面/代码里另维护一份“能力是否可用”的静态清单。
2. **唯一工具生命周期**：不新建第二个工具状态机；新工具类型必须接入 `attack_tools`/既有 `tool_state` 机制。
3. **唯一执行控制**：AI 执行必须复用 D09（队列/Worker/预算/进程/证据）；不得为 Agent 或模型另起不经过预算/取消/审计的执行通道。
4. **唯一身份与项目**：不得新建 AI 专用用户系统/RBAC；`project_ref` 统一走 `AuthzContext`。
5. **不污染旧领域**：`test_campaigns`/`test_tasks` 不被 AI 数据占用；新领域表不删除旧字段、不修改旧表业务语义。

---

## 11. P3-A 实施追加（2026-12-26，`TASK-LOCAL-AI-P3-001`）

- **D02 模型领域落地**：`ModelArtifact`（模型制品，GLOBAL/项目私有、软删除注销）、`ModelVersion`（版本/相对 `storage_ref`/SHA-256/GGUF/`file_status`）、`ModelInstance`（`STOPPED/LOADING/READY/UNHEALTHY/FAILED/STOPPING`、`runtime_config` 白名单、`process_identity` 内部）、`ModelCapability`（仅声明/已核验）、`ModelTestRun`（`chat_completion` 测试、不存 prompt、非流式 `first_token_latency_ms=None`）。
- **统一状态**：统一模型态 `DISCOVERED/REGISTERED/VALIDATING/AVAILABLE/LOADING/LOADED/RUNNING/STOPPING/STOPPED/ERROR/UNAVAILABLE` 与实例状态通过 `derive_unified_state` 派生；`GET /instances/{ref}/status` 只读不高写库，POST health-check 才持久化；启动恢复 best-effort reconcile 活跃实例。
- **执行通道边界**：模型实例是本机受控 `llama-server` 子进程，生命周期/身份/健康/推理由模型领域服务管理并用 `model.execute`、审计、项目隔离约束；不复用/不新建第二套任务队列或 Worker；P4 Provider/Model Router、P5 Agent、P6 新 DAG 节点、P8 RAG 未实现。
- **架构文档**：`docs/architecture/LOCAL_AI_MODEL_ARCHITECTURE.md`；状态/验证见 `LOCAL_AI_P3_ACCEPTANCE.md`、`local_ai_p3_verification.json`（`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`）。