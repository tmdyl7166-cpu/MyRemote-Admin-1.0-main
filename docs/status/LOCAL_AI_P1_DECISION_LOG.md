# LOCAL_AI P1 架构决策记录（Decision Log）

- 文档编号：`STATUS-LOCAL-AI-ADR`
- 阶段：`TASK-LOCAL-AI-P1-001`
- 日期：2026-12-26
- 范围：P1 架构/产品定位决策；所有 ADR 对应 P2–P12 的实施约束。决策若需变更，必须新增 ADR 并在“状态”注明被替代关系，不静默改写。
- 证据基线：`backend/db/models.py`、`backend/core/authz.py`、`backend/core/rbac_catalog.py`、`backend/services/*`、`docs/status/evidence/local_ai_p0_*.json`、`LOCAL_AI_P1_BASELINE.md`。

| ADR | 主题 | 状态 | 主要落地阶段 |
|---|---|---|---|
| ADR-001 | 平台统一产品定位 | 已采纳 | P1 文档 / P2 导航 |
| ADR-002 | 保留现有 RBAC 和项目权限体系 | 已采纳 | 全程 |
| ADR-003 | AI 领域使用独立数据模型，不混用 test_tasks | 已采纳 | P3–P10 |
| ADR-004 | 保留现有 Tool Lifecycle | 已采纳 | P7 |
| ADR-005 | 保留现有 DAG 引擎并逐步扩展 | 已采纳 | P6 |
| ADR-006 | 统一 Capability Profile | 已采纳 | P7 |
| ADR-007 | 统一 Event Envelope 和 trace_id | 已采纳 | P10（合同 P1） |
| ADR-008 | Provider Secret 的安全存储 | 已采纳 | P4 |
| ADR-009 | Knowledge 数据和模型文件独立存储 | 已采纳 | P3、P8 |
| ADR-010 | development-monitor 的独立辅助定位 | 已采纳 | P10 |
| ADR-011 | 旧专业研究能力包化 | 已采纳 | P9（P2 先归位导航） |
| ADR-012 | 数据库迁移兼容和回滚策略（P1 零迁移） | 已采纳 | 全程 |
| ADR-013 | network_evidence 处置：P2 补 ORM 映射 | 已采纳（待用户确认删除选项） | P2 |
| ADR-014 | 13 个根目录裸 SQL 原位保留、不执行、候选归档 | 已采纳（待用户确认归档） | P2/后续 |
| ADR-015 | 项目标识兼容：legacy_project_ref → canonical_project_ref | 已采纳 | P3 前复核、P3 建立新域外键 |
| ADR-016 | P1 安全与仓库卫生：只出方案、不做不可逆清理 | 已采纳 | P1 只读；清理需用户确认 |

---

## ADR-001：平台统一产品定位

- **背景**：README、PROJECT_ARCHITECTURE、PROJECT_DESCRIPTION、前端导航和 `backend/main.py` 仍以“夜灵 AI 全球攻防 / AI Red Team”为主定位（P0 缺口 G-01）；实际代码已包含项目画像、Developer Center、统一工具执行/15 态生命周期、任务队列/Worker、工作流引擎（4 节点）、执行控制（0035）等平台化基础件。
- **当前证据**：`README.md`（本次重写前旧定位）、`backend/main.py`（`title="AI Red Team API"`，P1 不改）、`frontend/package.json`（`ai-red-team-admin-web`，P1 不改）、`frontend/src/config/navigation.tsx`（旧五工作区）；P0 证据 `local_ai_p0_migration_matrix.json` / `local_ai_p0_gap_list.json` G-01。
- **备选方案**：A. 继续红蓝攻防主定位，仅增补 AI 模块；B. 直接另建全新仓库/平行平台；C. 在现有仓库内将产品统一定位为 **Local AI Development & Research Platform / 本地 AI 开发与专业研究平台**，红蓝等旧业务降为专业研究能力包，复用现有平台基础设施。
- **选择方案**：C。
- **原因**：P0 映射显示 36 项中 20 项为 KEEP/EXTEND 可复用基础设施，4 项 ISOLATE 旧专业业务；新建平行平台会造成重复认证/权限/队列/工具/执行；继续红蓝主定位无法承接本地模型/Agent/知识库/评估。
- **影响范围**：README、docs/README、产品/架构文档、前端导航（P2）、API 文档标题（P2+ 改 `backend/main.py` 标题需单列任务，P1 不做）；所有后续阶段以新定位为准。
- **风险**：旧页面/文档/链接中的“AI Red Team/夜灵”命名短期并存；P2 必须补导航映射与兼容重定向，避免用户迷失；不得删除旧专业功能。
- **后续实施阶段**：P1 文档完成；P2 代码/导航/标题改造；P9 专业能力包整理。

## ADR-002：保留现有 RBAC 和项目权限体系

- **背景**：现有权限底座包含 4 个角色（`superadmin`/`redteam`/`blueteam`/`observer`）、51 个权限码、`users`/`roles`/`permissions`/`role_permissions`/`user_roles`/`project_memberships`，以及 `backend/core/authz.py` 的 `AuthzContext`（`require`/`has`/`ensure_project`/`ensure_campaign`/`scope_query`/`ensure_task_access` 等）；`project_memberships.campaign_id → test_campaigns.id`，项目隔离与观察方只读中间件已有真实测试。
- **当前证据**：`backend/core/authz.py`、`backend/core/rbac_catalog.py`、P0 数据库盘点（roles 4/permissions 51/role_permissions 105/user_roles 2/project_memberships 0）、P0 模块盘点（用户认证与权限、项目隔离为 EXTEND 复用项）；`LOCAL_AI_PERMISSION_MATRIX.md` §1。
- **备选方案**：A. 新建 AI 专用 RBAC 表与鉴权服务；B. 扩展现有 `AuthzContext`/权限码体系，增加资源作用域与 AI 资源逻辑映射；P1 不新增权限码。
- **选择方案**：B。
- **原因**：避免双套权限竞争与权限漂移；已有观察方只读与项目隔离测试必须继续有效；新资源的权限可先用现有码映射/候选码，P3 起按阶段评审后落地。
- **影响范围**：新领域 API 必须经 `AuthzContext`；P3–P10 资源授权遵循 `LOCAL_AI_PERMISSION_MATRIX.md`；不修改 `authz.py`/`rbac_catalog.py`/权限种子（P1 检查）。
- **风险**：51 个既有码未覆盖模型/Provider/Agent/知识库等资源，需要 P3 前先做权限码评审与迁移测试；项目成员表当前 0 行，未授权用户对项目数据不可见属预期，P2 需确保管理界面能配置成员。
- **后续实施阶段**：P1 文档；各领域阶段（P3–P10）分别扩展；P11 全平台回归。

## ADR-003：AI 领域使用独立数据模型，不混用 `test_tasks`

- **背景**：旧 `test_campaigns`/`test_tasks`/`attack_tools` 承担红蓝测试业务；P0 明确不能把 AI 项目、Agent、模型、知识库、AI 执行记录塞入旧业务表。
- **当前证据**：P0 `LOCAL_AI_P0_MIGRATION_MATRIX.md`/JSON（AI 核心 5 项为 NEW：本地模型中心、Provider 调用层、Agent 引擎、知识库/向量索引、能力评估中心）；`backend/db/models.py` 中 `test_tasks` 语义为测试任务（P0 映射）；P0 数据库 69 表/67 ORM。
- **备选方案**：A. 复用 `test_tasks` 增加 kind 字段存 AI 任务；B. AI 领域独立实体与表，统一以 `project_ref` 隔离并通过关联/兼容适配层复用旧基础设施（`task_queue`/`workers`/`execution_*`/`tool_execution_runs`/`workflow_*`/证据）。
- **选择方案**：B。
- **原因**：保持旧业务语义与测试不回归；新领域独立演进；执行、工具、工作流已有通用基础设施可复用，不需要重复建任务执行引擎。
- **影响范围**：`LOCAL_AI_DATABASE_DESIGN.md` 的 PLANNED 表清单；`task_queue` 等执行表增加关联方式（P10 `ai_execution_links` 可选）；`test_tasks` 保持旧用途。
- **风险**：新领域表在 P3–P10 才真正创建，P1 只设计；若阶段设计改变需通过 ADR；注意 `project_ref` 的隔离一致性（见 ADR-015）。
- **后续实施阶段**：P3（模型）、P4（Provider）、P5（Agent）、P7（能力档案/工具扩展）、P8（知识库）、P10（评估/执行关联）。

## ADR-004：保留现有 Tool Lifecycle

- **背景**：现有工具体系有 15 态状态机（`backend/services/tool_state.py`）、生命周期服务（`tool_lifecycle.py`）、统一执行（`tool_run.py`）、9 个工具适配器、健康检查、工具调用运行表；`attack_tools` 已有 39 条工具数据。
- **当前证据**：P0 模块盘点（工具生命周期/统一工具执行/工具适配器均为 REAL_IMPLEMENTED/EXTEND 或 KEEP）、P0 数据库 `attack_tools` 39 行/`tool_execution_runs` 7 行、`backend/services/tool_state.py`。
- **备选方案**：A. 为通用 AI 工具重建第二套生命周期/工具表；B. 保留 `attack_tools` 作为 ToolDefinition 承载与 15 态生命周期，P7 扩展工具类型（Python/Node/HTTP/MCP/内置/专业研究）与版本/依赖模型，统一走 `tool_run`。
- **选择方案**：B。
- **原因**：15 态状态机、统一执行、Adapter、健康检查已实现并有测试；重建会形成两套注册与执行入口，违反“无竞争注册中心”。
- **影响范围**：P7 扩展 `attack_tools` 同表或新增 `tool_versions`/`tool_dependencies`；`ToolInvocation` 复用 `tool_execution_runs`；`ToolPermission` 派生自主权限体系；`tool_state.py`/`tool_lifecycle.py`/`tool_run.py` P1 不改。
- **风险**：`attack_tools` 命名带旧业务语义，文档与 API 对外统一称 ToolDefinition，需 P7 增加清晰映射/字段并保持旧兼容；禁止改名或重建表。
- **后续实施阶段**：P1 合同；P7 实施；P11 回归。

## ADR-005：保留现有 DAG 引擎并逐步扩展

- **背景**：平台已有工作流引擎（`backend/services/workflow_engine.py`）和 `workflow_*` 表，当前只支持 `start`/`tool`/`approval`/`end` 四类节点，已有冻结/发布/运行/审批/预算/取消/事件/幂等。
- **当前证据**：P0 模块盘点（工作流引擎 REAL_IMPLEMENTED，能力边界注明 4 节点）；P0 数据库 `workflow_runs` 5 行；后端现有 `/api/v1/workflows` 13 操作；`docs/architecture/WORKFLOW_ENGINE_ARCHITECTURE.md`。
- **备选方案**：A. P1/P6 重写新 DAG 执行器；B. 保留现有执行语义与 API，P6 在既有引擎/表上扩展条件、并行、循环、子工作流、Agent、模型等节点并保持旧 4 节点行为不变。
- **选择方案**：B。
- **原因**：现有引擎已有真实测试与运行数据；P1 禁止重写；扩展比替换风险低。
- **影响范围**：P6 修改 `workflow_engine.py` 及前端编辑器（新阶段）；P1 不改任何工作流代码/表结构。
- **风险**：新增节点可能影响幂等、审批、取消、预算语义，需 P6 回归现有测试；新节点能力未实现前不得在前端标 READY。
- **后续实施阶段**：P6（执行器扩展）/P7（Agent/能力节点联动）/P10（观测）。

## ADR-006：统一 Capability Profile

- **背景**：现有 `capability_catalog`（17 行）及 `/api/v1/capabilities` 4 个端点服务于旧攻方能力；未来需要统一管理模型、Agent、工具、知识库、工作流、专业研究能力，但两套并行会不一致。
- **当前证据**：P0 数据库 `capability_catalog` 17 行；P0 迁移矩阵将现有能力目录标为 EXTEND 并含 MIGRATE 3 项（旧能力目录转为统一档案的 legacy 来源）；P0 模块盘点。
- **备选方案**：A. 新建能力中心，与旧 `capability_catalog` 并行；B. 以 `CapabilityProfile` 为唯一事实来源，P7 把 `capability_catalog` 迁移为 `legacy_source`（只读保留），旧 API 兼容适配。
- **选择方案**：B。
- **原因**：单一能力来源是架构硬约束；旧接口与旧数据保留兼容，迁移可回滚。
- **影响范围**：P7 新增 `capability_profiles`/`capability_versions`/`capability_dependencies`/`capability_verifications`/`capability_invocations`/`capability_metrics`；`capability_catalog` 不删；旧 `/api/v1/capabilities` 保持兼容并扩展。
- **风险**：迁移映射需覆盖 17 条旧记录和旧攻方能力；P1 不创建表，P7 才能验证；double-write 过渡期需明确事实来源优先级。
- **后续实施阶段**：P7。

## ADR-007：统一 Event Envelope 和 `trace_id`

- **背景**：当前事件分散在 `api_calls`、`audit_log`、`task_events`、`workflow_events`、`worker_events`、`execution_control_events`、`tool_state_events`、`finding_events` 等表，缺少跨模块统一 `trace_id`；`development-monitor` 有独立事件模型。
- **当前证据**：P0 数据库盘点（8 类事件表）、`backend/services/execution_control.py`（execution_control_events）、`backend/services/workflow_engine.py`（workflow_events）、`backend/services/tool_state.py`（tool_state_events）；P0 缺口 G-10。
- **备选方案**：A. P1 立即迁移所有旧事件表；B. P1 定义统一 Envelope + trace/span 规则 + 兼容字段，旧表全部保留，P10 再实现统一事件接入/查询与实时观测。
- **选择方案**：B。
- **原因**：旧表仍被现有功能使用，迁移风险高；P1 是合同阶段；兼容字段允许回溯旧记录且不丢历史。
- **影响范围**：`LOCAL_AI_EVENT_CONTRACT.md`；P10 实现 `observability_events`（PLANNED），旧表不删；`development-monitor` 只参考字段不合并 SQLite。
- **风险**：P10 前事件仍是分散的，跨模块 trace 只在新建领域/未来执行中逐步接入；需 P10 回归测试脱敏与关联完整性。
- **后续实施阶段**：P1 合同；P10 实现与验收；P11 全平台集成。

## ADR-008：Provider Secret 的安全存储

- **背景**：模型 Provider 配置常需 API Key/Token；现有 `credentials` 表（0 行）与凭据管理能力存在；`backend/core/config.py` 默认 `SECRET_KEY` 为开发占位值（P0 卫生风险 G-14），`smoke_live_api.py` 存在需检查的硬编码凭据赋值。
- **当前证据**：`backend/core/config.py`（`SECRET_KEY` 默认值、`is_weak_secret_key()`）、P0 数据库 `credentials` 0 行、P0 仓库卫生证据（JWT token 文件/session 文件被 Git 跟踪）；`LOCAL_AI_PERMISSION_MATRIX.md` §5。
- **备选方案**：A. Provider 配置表直接存明文 API Key；B. 配置表只存 `credential_ref` 引用，Secret 仅受控加密存储/运行时注入，API/事件/审计不回显。
- **选择方案**：B。
- **原因**：避免明文进业务表/日志/响应/仓库；复用现有凭据引用能力；符合项目“不采集、不展示凭据”原则。
- **影响范围**：P4 `provider_configurations` 字段设计只允许 `credential_ref`；API 合同 §2/§5 拒绝明文 secret 字段；P1 不改 `config.py`、不轮换密钥、不读 token 文件。
- **风险**：现有 `SECRET_KEY` 弱默认值若不轮换，凭据加密保护强度有限；密钥轮换与 JWT 令牌失效影响需用户授权后按操作手册执行（见 `LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`）；P4 实现时必须验证“响应/日志/审计/错误零明文”。
- **后续实施阶段**：P4；密钥轮换独立待确认事项（见 runbook）。

## ADR-009：Knowledge 数据和模型文件独立存储

- **背景**：本地模型文件（GGUF）、知识库文档原文、切分块、Embedding/向量索引体积大、可重建、与关系元数据生命周期不同；仓库已存在 node_modules/dist/JWT 文件被 Git 跟踪的卫生问题，模型/索引绝不能进 Git。
- **当前证据**：P0 仓库卫生（跟踪 19,759 个 node_modules 文件、149 个 dist 文件、3 个 JWT 文件、1 个 session 文件）；`.gitignore` 规则检查；平台定位要求本地模型与知识库管理；数据库 69 表为关系型元数据。
- **备选方案**：A. 模型文件/索引全部入库或放入 Git；B. 关系型数据库存元数据/版本/配置，模型文件存受控本地目录（存储路径+校验和+哈希，不入 Git），知识原文按文档存储策略管理、向量与索引文件独立目录可重建。
- **选择方案**：B。
- **原因**：数据边界清晰、可迁移、可备份、可重建；Git 仅代码/配置/文档。
- **影响范围**：P3 `model_artifacts` 存存储引用与哈希、不入大文件；P8 知识库表存元数据/版本，向量索引与 `knowledge_indexes` 分存；`.gitignore` 需在 P3/P8 前增加对应目录规则（需实现时验证）。
- **风险**：本地路径迁移/备份/多环境一致性问题；存储引用可在 DB 中记录相对逻辑路径+存储后端类型；P3/P8 需真实加载/索引测试，不得用假路径。
- **后续实施阶段**：P3（模型存储）、P8（知识/向量存储）。

## ADR-010：`development-monitor` 的独立辅助定位

- **背景**：`development-monitor` 是独立 FastAPI + WebSocket + SQLite + 本地采集 Agent + React 看板项目，默认 `127.0.0.1:8787`；P0 已证明它不属于主平台当前实际运行的 AI 监控后端。
- **当前证据**：`development-monitor/README.md`、P0 仓库盘点（独立项目/19,759 个 node_modules 跟踪文件/149 dist 文件）；主平台已有 `api_calls`/`audit_log`/`execution_control_events` 等观测基础但无完整 AI 观测。
- **备选方案**：A. 将 development-monitor 改造为正式统一 AI 监控并把它 SQLite 合并进主库；B. 保持其开发期辅助工具定位，不合并 SQLite、不重复任务队列/模型注册中心，仅参考其实时事件展示技术；P10 由主平台 Observability API 提供运行数据。
- **选择方案**：B。
- **原因**：避免两套监控/两套事实来源与 SQLite 分裂；开发期实时事件可复用 UI 思路但数据合同统一按 `LOCAL_AI_EVENT_CONTRACT.md`。
- **影响范围**：不修改 `development-monitor` 代码/数据；P10 实现主平台 Observability API 与前端运行视图；其依赖文件清理需用户确认（G-14 卫生风险）。
- **风险**：开发期与产品观测并存导致口径误用，需 README/文档明确标注“非产品/辅助工具”；开发期产生的数据不作为验收证据。
- **后续实施阶段**：P1 定位；P10 平台观测实现。

## ADR-011：旧专业研究能力包化

- **背景**：旧有红蓝对抗、远程靶场、目标分析、设备测试、内容匹配、爬虫、出口、测试载体、漏洞/逆向、金融风控与钱包分析等业务功能；P0 映射中 4 项归 ISOLATE（红蓝对抗、靶场、目标分析、设备测试）另有内容匹配等。用户要求不删除旧功能，而是变成可按需配置/安装/调用/评估的专业研究能力。
- **当前证据**：P0 `local_ai_p0_migration_matrix.json`（ISOLATE 12 项）、`local_ai_p0_module_inventory.json`（蓝方 8 区域为窗口层、载体 4 页为预览、钱包页面无后端、13 个裸 SQL 未纳管）；当前前端 68 路由/61 页面/62 导航项（12 preview）。
- **备选方案**：A. 删除旧专业模块；B. 保留旧代码/页面/API/数据，在目标架构中把其归入“专业研究能力”包，P2 先导航归位，P9 再评估补齐/保持 preview/候选退役（退役需用户确认）。
- **选择方案**：B。
- **原因**：用户明确不删除旧功能；部分旧业务已有真实数据/接口/测试；P1 不应破坏现有能力。
- **影响范围**：P2 导航重构把旧五区按映射归位，不删除路由；P9 做专业能力包整理；P1 不改旧业务代码/表；钱包 13 个 SQL 不执行不删除（ADR-014）。
- **风险**：旧专业功能可能是“窗口/预览/无后端”；必须保持状态真实（PREVIEW/INTERFACE_ONLY/UNAVAILABLE），不能因归位包装为 READY；旧入口迁移需兼容重定向。
- **后续实施阶段**：P2 导航归位；P9 专业研究能力包。

## ADR-012：数据库迁移兼容和回滚策略（P1 零迁移）

- **背景**：当前 Alembic head `0035_execution_control`，实际 69 表、ORM 67 表；主库 SHA-256 `6F9F1612…E1B3`；P0 已确认 `network_evidence` 无 ORM、13 个裸 SQL 未纳管。P1 为架构定义阶段，不应提前建空表，也不得破坏旧库。
- **当前证据**：`LOCAL_AI_P1_BASELINE.md`、`local_ai_p0_database_inventory.json`、`backend/alembic/versions/0035_execution_control.py`、`backend/db/models.py`；`LOCAL_AI_DATABASE_DESIGN.md` §7–§9。
- **备选方案**：A. P1 预建 P3–P10 所有新领域空表；B. P1 零迁移，只产出数据库设计；后续每个阶段在真实功能开发时按需创建少量表，副本验证 upgrade/downgrade/upgrade 往返并记录备份回滚。
- **选择方案**：B。
- **原因**：避免空表/假架构完成；遵守“P3–P8 在对应功能真正开发时再创建领域表”；降低旧库风险；P1 不动业务代码/数据库。
- **影响范围**：P1 无新迁移、无 `models.py` 修改、主库 SHA-256 不变；后续每阶段迁移需需求依据、只增不破、不删旧表/字段、副本往返测试、ORM 同步、备份回滚、测试。
- **风险**：后续领域表设计与 P1 文档可能局部偏差，必须按变更流程更新设计文档并写 ADR；迁移 `downgrade` 在生产不自动执行，仅副本演练。
- **后续实施阶段**：P3–P10 按需迁移（P2 仅处理 `network_evidence` ORM 映射，无迁移，见 ADR-013）；P12 Windows 安装/升级/恢复。

## ADR-013：`network_evidence` 处置决策（方案 A：P2 补 ORM 映射）

- **背景**：P0 缺口 G-16：实际表 `network_evidence`（17 列、0 行）仅由 `0001_baseline_core.py:140` 创建，当前无 ORM 模型、无代码引用，实际表 69 vs ORM 67 的差额来源之一。
- **当前证据**：`backend/db/models.py`（无 `NetworkEvidence`）、`backend/alembic/versions/0001_baseline_core.py:140`、只读查询（0 行/17 列）、P0 数据库证据。另一差额表需在 P2 复核（见数据库设计 §1）。
- **备选方案**：A. P2 补 `NetworkEvidence` ORM 映射（不新增迁移，因为表已在 0001 创建）；B. 新增迁移删除该表；C. 保持无 ORM、登记排除清单。P1 不自行删除/修改。
- **选择方案**：A（用户可另行确认 B/C）。
- **原因**：表已存在且 0 行、无代码引用；补 ORM 可消除“表/ORM 不一致”而不改数据库；符合只增不破与零迁移；删除不可逆且无当前收益。
- **影响范围**：P2 修改 `backend/db/models.py` 增加映射（需先复核 0 行与依赖）；P1 不改 `models.py`、不删表、不建迁移；该表当前保留为历史/未使用实体（文档标注）。
- **风险**：若该表实际是历史废弃产物，补 ORM 也可能保留无用表；若用户确认删除需另立迁移、备份、副本往返验证与回滚方案；P2 映射时需检查 `metadata.create_all`/测试夹具是否受影响。
- **后续实施阶段**：P2（仅 ORM 映射或经用户确认后的替代方案）；P11 全平台回归。

## ADR-014：13 个根目录裸 SQL 的处理（原位保留、不执行、候选归档）

- **背景**：P0 缺口 G-17：根目录 `migrations/001_wallet_test_accounts.sql` 至 `013_wallet_allowance_snapshots.sql` 共 13 个钱包相关裸 SQL，均不在 Alembic 链、对应表在运行库不存在、无代码引用（P0 已逐文件扫描）。P1 禁止执行/擅自删除。
- **当前证据**：`migrations/` 13 个文件；P0 数据库证据/模块盘点；`LOCAL_AI_DATABASE_DESIGN.md` §9 逐文件清单；`LOCAL_AI_P0_GAP_LIST.md` G-17。
- **备选方案**：A. 放弃/删除；B. 原位保留、不执行，写逐文件清单与处置建议，待用户确认后移入 `docs/_archive/legacy-wallet-sql/`；C. 尝试迁入 Alembic 建表。
- **选择方案**：B（P1 不移动/不删除、不执行；归档需用户确认）。
- **原因**：不明确是否仍有历史价值；未经确认的删除/移动/建表违反 P1 约束；钱包相关表不在实际运行库，无当前功能依赖。
- **影响范围**：P1 仅文档盘点；P2/后续若用户确认归档，仅移动文件并更新引用，不执行 SQL、不建表；任何迁入 Alembic 或删除需另立任务与 ADR。
- **风险**：长期遗留文件造成 Git 仓库噪音；若未来钱包能力包需要这些表，必须重新审计 SQL 安全性/表结构并走正式迁移，不可直接执行。
- **后续实施阶段**：P2 待用户确认归档；P9 专业研究能力包评估。

## ADR-015：项目标识兼容（legacy_project_ref → canonical_project_ref）

- **背景**：`project_memberships.campaign_id → test_campaigns.id`，项目权限与隔离基于 `AuthzContext.ensure_project/ensure_campaign`；未来 AI 项目可能需要独立项目实体，但 P1 不新建项目系统，也不假设 `campaign_id` 永远等于所有 AI `project_id`。
- **当前证据**：`backend/core/authz.py`（`ensure_project`/`ensure_campaign`/`campaign_ids`/`scope_query`）、`backend/db/models.py`（`ProjectMembership.campaign_id`）、P0 数据库 `test_campaigns` 9 行/`project_memberships` 0 行、`LOCAL_AI_DOMAIN_MODEL.md` §2 映射规则。
- **备选方案**：A. 直接规定 `campaign_id` 等于未来所有 AI `project_id` 并硬编码；B. 定义 `legacy_project_ref → canonical_project_ref` 兼容映射：P1/P2 初始 `canonical_project_ref = test_campaigns.campaign_id`，新 AI 项目域 P5/P7 前如需要独立实体，通过 `project_ref_aliases` 显式映射，不改变旧权限行为。
- **选择方案**：B。
- **原因**：不破坏既有 `AuthzContext` 与旧项目隔离；给未来独立 AI 项目留出演进路径且避免隐式假设；新领域表统一带 `project_ref`。
- **影响范围**：新领域表（model/agent/knowledge/workflow 等）统一 project 字段；P2/P3 新域外键若引用项目需明确通过映射解析并校验成员关系；旧 `test_campaigns`/`project_memberships` 不改。
- **风险**：若未来独立 AI 项目与旧 `campaign_id` 混用，别名表解析错误可能导致越权/数据错归属；P5/P7 实现别名解析时必须有唯一约束与跨项目隔离测试；P1 不建表。
- **后续实施阶段**：P1 设计；P3 前复核；P5/P7 若建独立项目实体再落 `project_ref_aliases`。

## ADR-016：P1 安全与仓库卫生边界（只出方案，不做不可逆清理）

- **背景**：P0 卫生发现 G-14/G-15：Git 跟踪 19,759 个 `development-monitor/frontend/node_modules` 文件、149 个 dist 文件、3 个 JWT token 文件、1 个 session 文件；`backend/core/config.py` 默认弱 `SECRET_KEY`；`backend/scripts/smoke_live_api.py` 存在需检查的硬编码凭据赋值。P1 任务书明确禁止读取/输出 JWT 明文、删除 token/session、重置账号密码、轮换 SECRET_KEY、运行 `git filter-repo`/强推、`git rm --cached` 清理 19,908 文件、删除 node_modules/dist。
- **当前证据**：P0 仓库卫生证据 `local_ai_p0_repo_hygiene.json`、`LOCAL_AI_P0_GAP_LIST.md` G-14/G-15、`.gitignore`、`backend/core/config.py`；`LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`。
- **备选方案**：A. P1 内直接清理/轮换；B. P1 仅只读核对与不含明文的风险报告、清理方案、凭据轮换手册、Git 索引清理手册，列为独立待确认事项，用户确认后另行执行。
- **选择方案**：B。
- **原因**：严格遵守 P1 禁止事项与不可逆操作边界；避免在未确认影响的情况下破坏用户账号/令牌/仓库历史；`SECRET_KEY` 轮换影响现有 JWT 有效性。
- **影响范围**：P1 不改 `.gitignore`？允许“更新清理方案/检查 .gitignore 规则”，不删文件；P1 不运行任何清理命令；后续清理/轮换/历史改写按 runbook 逐项确认。
- **风险**：若长期不清理，Secret 仍存历史、弱默认 SECRET_KEY 有风险；runbook 需给出优先级（先轮换运维凭据/配置密钥，再规划历史清理）；P4 Provider Secret 实现前必须确保生产密钥已替换。
- **后续实施阶段**：P1 仅文档；清理/轮换为独立待确认任务（无固定阶段，建议 P2/P12 前）。

（完）