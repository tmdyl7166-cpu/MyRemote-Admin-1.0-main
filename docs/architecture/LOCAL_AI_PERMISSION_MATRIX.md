# LOCAL_AI 权限与资源授权矩阵（Permission Matrix）

- 文档编号：`ARCH-LOCAL-AI-005`
- 阶段：`TASK-LOCAL-AI-P1-001`
- 版本：1.0（2026-12-26）
- 关联：`LOCAL_AI_PLATFORM_ARCHITECTURE.md` / `LOCAL_AI_DOMAIN_MODEL.md` / `LOCAL_AI_EVENT_CONTRACT.md` / `LOCAL_AI_API_CONTRACT.md`
- 实测依据：`backend/core/authz.py`（`AuthzContext`）、`backend/core/rbac_catalog.py`（4 角色 / 51 权限码）、迁移 0024 角色权限种子、现有 RBAC/项目隔离/凭据测试。

> **P1 不新增权限码、不修改 `authz.py` / `rbac_catalog.py`、不修改数据库种子、不放宽任何既有权限。** 本文定义新 AI 资源的逻辑授权合同；新权限码是否落地在对应实现阶段（P5/P7/P8 等）评估，并先在 `rbac_catalog.py` + Alembic 数据迁移 + 测试中同步定义，禁止口头新增。

---

## 1. 现有权限体系事实（必须复用，不重建）

### 1.1 身份与项目边界

| 机制 | 现有事实 | 新平台用法 |
|---|---|---|
| `AuthzContext` | `get_authz` 依赖；`require(permission, campaign_id)`、`has`、`ensure_project`、`ensure_campaign`、`scope_query`、`campaign_ids`、`audit_denial` 等 | **唯一授权入口**；所有新领域服务/路由接收 `AuthzContext` 并调用它，不另造 `AgentAuthz`/`AIRbac` |
| 系统角色（`roles` 4 行） | `superadmin`（GLOBAL）；`redteam`、`blueteam`、`observer`（PROJECT，可通过 `project_memberships` 分配） | 保留为唯一角色体系；AI 资源权限建立在角色 + 项目成员关系 + 权限码之上 |
| 权限码（`permissions` 51 行，`rbac_catalog.py`） | 覆盖 workspace/project/task/environment/credential/range/device/info_record/evidence/report/finding/tool/execution/node/platform/developer_center/audit/user/role/permission | 既有权限码继续生效；新资源权限码仅在对应阶段按需扩展，P1 不新增 |
| 项目成员（`project_memberships`，0 行） | `campaign_id → test_campaigns.id`、`user_id`、`role_id`（仅 PROJECT 角色）、`is_active` | 项目访问范围唯一来源；AI 资源 `project_ref` 与 `canonical_project_ref = test_campaigns.campaign_id` 对齐（见 Domain Model §2.1） |
| 旧 `users.role` / `is_superuser` | `admin`/`observer`/`operator` 遗留字段；现有中间件：observer 写方法统一 403、operator 仅可写被授予的 `/api/v1/redteam` 前缀、`is_superuser` 为超管 | 保留兼容；**不作为新 AI 资源授权依据**——旧 `operator`/非 superuser `admin`/旧 `observer` 无项目成员关系时，不能访问项目 AI 资源 |
| 凭据引用 | `credentials`（只存 provider/reference，不存明文）；`credential.read` / `credential.manage` | Provider Secret 的唯一存储/引用通道；详情/日志永不回显 |

### 1.2 既有保护行为（P1/P2 不得破坏，回归测试守护）

- `observer` 所有写方法 403（后端中间件，不靠前端隐藏菜单）。
- `operator` 仅可写被授予模块前缀（当前仅 `/api/v1/redteam`），其他写操作 403。
- 项目范围查询必须通过 `scope_query`/`ensure_project`；无权项目按不存在处理（避免枚举泄漏）。
- 相关既有测试：`backend/tests/test_authz_rbac_isolation.py`、`test_authz_runner.py`、`test_project_authorization.py`、`test_project_scope_extensions.py`、`test_credentials.py`。P1 未改代码，但验收阶段复跑确认无回归。

---

## 2. 新领域授权模型（逻辑）

### 2.1 作用域（Scope）

| Scope | 定义 | 默认可见性 | 管理 |
|---|---|---|---|
| `GLOBAL` | 平台级共享定义/内置资源（如 builtin ProviderDefinition、全局模型/知识库模板） | 所有已认证有效用户可 READ（元数据；Secret 除外）；EXECUTE 仍需项目上下文与权限 | 仅 `superadmin` CREATE/UPDATE/DELETE/ADMINISTER（PUBLISH/APPROVE 视资源） |
| `PROJECT` | 归属于某个项目（`project_ref = canonical_project_ref`）的资源 | 该项目的有效成员（`project_memberships.is_active=true`）且具备所需权限码 | 项目成员中具备管理权限者 CREATE/UPDATE；DELETE/PUBLISH/ADMINISTER 需额外权限/角色 |
| `PRIVATE` | 用户私有资源（草稿、个人 Agent/知识库/配置） | 仅资源所有者（并可被显式共享） | 所有者创建/管理；不自动暴露给其他项目成员 |
| `SHARED` | 通过显式 `ProjectResourceGrant` 从来源项目/所有者共享给目标项目/用户/角色的资源 | 仅被授权对象；仍受目标项目范围检查 | 来源所有者/项目管理员创建/撤销，写审计；不得隐式共享 |

**作用域规则**：

- 项目资源默认 `PROJECT`（或 `PRIVATE` 草稿）；发布/共享后变为项目可见或 `SHARED`。
- 跨项目访问仅两种合法途径：① 资源显式为 `GLOBAL`；② 存在有效的 `ProjectResourceGrant`（含 `expires_at`、actions，经授权/审计）。禁止通过 URL 猜 ID、列表聚合泄漏或 Agent 绑定绕过。
- 子资源继承父资源的作用域/项目：`AgentVersion/ModelBinding/ToolBinding/KnowledgeBinding` ← `AgentDefinition`；`KnowledgeDocument/Chunk/Index` ← `KnowledgeBase`；`WorkflowVersion/Run/NodeRun` ← `WorkflowDefinition`；`ProviderModelBinding/HealthCheck` ← `ProviderConfiguration`。

### 2.2 角色与主体（Principal）

| 代号 | 主体 | 权限来源 | 说明 |
|---|---|---|---|
| `SA` | 超级管理员 | `superadmin` / `is_superuser` | 可管理全局资源与所有项目资源（仅限平台管理职责；新 AI 资源的日常操作仍受审批/审计，不能回显 Secret） |
| `PM` | 普通项目成员 | 有效 `project_memberships`（`redteam`/`blueteam`）+ 所需权限码（现有码或后续新增码） | **角色本身不等于全权**：是否可 CREATE/UPDATE/EXECUTE/PUBLISH/APPROVE 仍由权限码决定；无对应权限码时仅最低限度 READ（如项目成员可读所属项目资源元数据） |
| `OB` | 观察方（项目只读） | `project_memberships.role=observer` + `workspace.observer.read` 等 | READ only；所有写/EXECUTE/PUBLISH/APPROVE/ADMINISTER 一律拒绝（403；遵循既有只读中间件） |
| `OW` | 资源所有者 `owner_id` | 创建者/显式转移；同时必须是项目有效成员或 SA | 对 `PRIVATE` 资源拥有管理权；对 `PROJECT`/`GLOBAL` 资源不因 owner 自动获得发布/审批权 |
| `AG` | Agent 主体（受委派） | **调用者有效权限 ∩ AgentVersion 绑定（model/tool/knowledge/capability） ∩ 项目范围 ∩ 能力所需权限** | 只能 EXECUTE 绑定且被授权资源；不能 CREATE/UPDATE/DELETE/PUBLISH/APPROVE/ADMINISTER 平台资源；其运行写入以 `actor_type=agent` 记录并保留 `initiated_by` |
| `WK` | Worker 主体（执行器） | 仅当前已领取任务 + Worker 令牌/节点归属 + 任务所属项目 + 允许的工具/能力 | 只可读取任务必要输入并回传结果/证据；不能列出其他项目资源，不能调用未授权工具，不能改配置/权限 |

### 2.3 操作（Action）

`READ`、`CREATE`、`UPDATE`、`DELETE`、`EXECUTE`、`PUBLISH`、`APPROVE`、`ADMINISTER`。

- **READ**：查看元数据/列表/详情；永远不含 Secret 明文。
- **CREATE**：创建新资源（草稿/私有）。
- **UPDATE**：修改元数据/草稿（已发布版本不可变，修改需新版本）。
- **DELETE**：仅软删除/归档；需依赖检查；历史运行记录永不物理删除。
- **EXECUTE**：运行/调用/检索/加载/测试（消耗资源或触发外部动作）；必须同时通过项目范围 + 权限 + 资源状态（READY/ENABLED）检查。
- **PUBLISH**：发布版本（AgentVersion/WorkflowVersion/CapabilityVersion/KnowledgeIndex 等）；必须后端校验，不能仅靠前端按钮。
- **APPROVE**：审批（工作流审批节点、任务/高风险操作、共享授权）；审批人不能是被审批请求的发起人（职责分离，P7/P8 落地检查）。
- **ADMINISTER**：成员/权限/配置/生命周期管理（含删除、共享、启用/停用、轮换凭据引用）。

### 2.4 权限码复用与规划映射（P1 不新增权限码）

| 新领域动作 | 现阶段（P1）复用/规则 | 规划新增权限码（仅当实现阶段需要，先定义后落地） |
|---|---|---|
| Model / Provider READ | 已认证用户可读 GLOBAL 元数据；项目资源走 `project.read` + 项目成员 | `model.read`、`provider.read`（候选） |
| Model / Provider CREATE/UPDATE/DELETE/ADMINISTER | 仅 `superadmin`（全局）；项目级 Provider 配置需项目成员 + 项目管理员角色（后续定义） | `model.manage`、`provider.manage`（候选） |
| Provider 凭据管理 | 复用 `credential.read` / `credential.manage`（管理仅 SA 或授权管理员） | 不新增 Secret 权限；沿用 `credential.*` |
| Agent READ/CREATE/UPDATE/DELETE | 项目成员 + 具备管理权限；GLOBAL 模板仅 SA | `agent.read`、`agent.manage`（候选） |
| Agent EXECUTE / Capability EXECUTE | 现有执行入口复用 `execution.read` / `execution.run`；新入口需项目成员 + 执行权限 + 绑定校验 | `agent.execute`、`capability.execute`（候选） |
| Tool READ/调用 | 复用 `tool.read` / `tool.manage` / `execution.run`；生命周期动作走既有状态机权限与 `tool.*` | 不新增平行工具权限中心 |
| Workflow READ/CREATE/UPDATE/RUN/PUBLISH/APPROVE | 复用现有：`task.read`、`task.create`/`task.update`（建/改/冻结/发布/发起运行）、`task.approve`（审批）；不改变现有行为 | 如需拆分：`workflow.run`/`workflow.publish`/`workflow.approve`（候选；映射现有码） |
| Knowledge READ/RETRIEVE/CREATE/UPDATE/DELETE | 项目成员 READ/RETRIEVE（需知识库权限）；管理需项目管理员/SA | `knowledge.read`、`knowledge.manage`、`knowledge.query`（候选） |
| Capability READ/CREATE/UPDATE/DELETE/VERIFY | `superadmin` 建档/验证（P7）；项目成员 READ | `capability.read`、`capability.manage`、`capability.verify`（候选） |
| Evaluation READ/CREATE/RUN | 项目成员 READ；SA 或授权角色 RUN | `evaluation.read`、`evaluation.run`、`evaluation.manage`（候选） |
| Observability / 事件 READ | 复用 `developer.center.read`（管理）/项目范围过滤；审计 `audit.read` | `observability.read`（候选；需项目范围过滤） |
| 全局管理（用户/角色/权限/审计导出/平台限制） | 复用现有 `user.*`/`role.*`/`permission.*`/`audit.*`，仅 SA/管理员 | 不改变 |

> 候选权限码在对应阶段**先更新 `rbac_catalog.py`、Alembic 种子迁移、角色-权限矩阵与测试**后才生效；P1 文档出现候选名不表示数据库已有该权限。

---

## 3. 资源类型 × 作用域 × 操作 × 角色矩阵

**图例**：`SA`=超级管理员；`PM`=项目成员（需有效成员关系 + 对应权限码，非自动全权）；`OB`=项目观察方（只读）；`OW`=资源所有者（且须为项目成员/SA）；`AG`=Agent（受委派）；`WK`=Worker；`—`=禁止；`条件`见单元格说明。未列出的主体一律拒绝；所有允许动作仍需 `AuthzContext` 实际校验与审计。

### 3.1 MODEL（模型制品/版本/实例/能力/测试）

| 操作 | GLOBAL | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ | SA、PM、OB（元数据，不含文件本体路径敏感信息）/ 所有已认证用户可读 READY 元数据 | SA、有效 PM（项目内）、OB（只读元数据） | OW、SA | 被授权主体（READ 仅元数据）+ SA |
| CREATE | SA | PM（需管理权限码） | OW（项目成员） | —（共享不创建新资源） |
| UPDATE | SA | PM（管理权限）+ OW（若同项目） | OW、SA | 来源 OW/管理员可改；被共享方仅 READ/EXECUTE |
| DELETE | SA（软删，依赖检查） | PM（管理权限，软删；被运行/能力引用则拒绝） | OW（软删） | — |
| EXECUTE | SA；PM 在项目上下文且具备执行权限（模型加载/测试/推理） | 同左，需项目范围；模型实例 READY | OW（项目成员） | 被授权主体（需授权 actions 含 EXECUTE + 项目范围） |
| PUBLISH | SA | PM（管理权限）；版本发布需审计 | — | — |
| APPROVE | SA | 具备审批权且非发起人（若流程要求） | — | — |
| ADMINISTER | SA | SA（项目级管理员权限按后续定义） | OW、SA | 来源 OW/SA 可撤销共享 |

### 3.2 PROVIDER（Provider 定义/配置/模型绑定/健康/请求）

| 操作 | GLOBAL | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ | SA、PM、OB（配置详情脱敏：仅显示 `credential_ref` /掩码，不显示 Secret） | SA、有效 PM、OB（脱敏元数据） | OW、SA | 被授权主体（脱敏元数据） |
| CREATE | SA | PM（管理权限；凭据引用需 `credential.read`） | OW（项目成员） | — |
| UPDATE | SA | PM（管理权限）；更换凭据引用需对应凭据权限 | OW、SA | 来源 OW/SA |
| DELETE | SA（依赖检查：有运行/映射/历史请求则拒绝物理删除，只归档） | PM（管理权限，软删/停用优先） | OW | — |
| EXECUTE（发起 Provider 请求） | SA；PM 在项目上下文 + 执行权限 + 模型绑定可用 | 同左 | OW（项目成员） | 被授权主体 + EXECUTE + 项目范围 |
| PUBLISH | SA（Provider 可用性/模型映射发布） | PM（管理权限） | — | — |
| APPROVE | SA | 授权审批人（非发起人） | — | — |
| ADMINISTER | SA（含全局配置/健康策略） | SA（项目配置管理员） | OW、SA | 来源 OW/SA 撤销 |

**Secret 特别规则（不随任何矩阵放宽）**：Provider 配置只存 `credential_ref`；`READ/列表/详情/导出/事件/日志` 永不返回 Secret 明文/完整 token；仅 Provider 运行时在内存中通过凭据引用解析；日志与错误信息脱敏；`SA` 也不能通过详情 API 读取明文；轮换凭据走 `credential.manage` 流程与审计。

### 3.3 AGENT（Agent 定义/版本/绑定/执行/记忆）

| 操作 | GLOBAL（模板） | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ | SA、所有已认证用户（只读模板元数据） | SA、有效 PM、OB | OW、SA | 被授权主体 + SA |
| CREATE | SA | PM（具备管理权限） | OW（项目成员） | — |
| UPDATE | SA | PM（管理权限）；已发布版本不可变，需新版本 | OW、SA | 来源 OW/SA |
| DELETE | SA（归档） | PM（管理权限；软删；有历史执行则归档） | OW（归档） | — |
| EXECUTE | SA（在项目上下文运行） | PM + 执行权限 +（Agent 绑定模型/工具/知识库均可用/已授权）；执行预算检查 | OW（项目成员）+ 同左 | 被授权主体 + 同左 |
| PUBLISH | SA | PM（管理权限；发布冻结版本，需审计） | — | — |
| APPROVE | SA | 审批人（非发起人；高风险 Agent 动作） | — | — |
| ADMINISTER | SA | SA（项目管理员按后续定义） | OW、SA | 来源 OW/SA |

**Agent 专属约束**：`AG` 只能 EXECUTE 绑定且被授权的资源（模型/工具/知识库/能力），且不得超过发起者权限；不能调用未绑定工具、不能直接访问数据库/宿主机、不能修改自身绑定/权限、不能审批；Agent 发起的外部副作用走统一执行与审批。

### 3.4 TOOL（工具定义/版本/依赖/权限/调用 —— 复用 `attack_tools` + 15 态）

| 操作 | GLOBAL | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ | SA、PM、OB（工具目录元数据） | SA、有效 PM、OB | OW（项目成员）、SA | 被授权主体 |
| CREATE | SA（或具备工具管理权限者；新工具类型 P7 定义） | PM（管理权限） | OW | — |
| UPDATE | SA | PM（管理权限）；15 态迁移必须走状态机合法动作（不能直接改 `lifecycle_state`） | OW | — |
| DELETE | SA（软删/停用；不删除历史运行） | PM（管理权限，停用优先） | OW | — |
| EXECUTE（调用） | SA；PM 在项目上下文 + `execution.run`（或后续等价权限）+ 工具 `lifecycle_state=READY` + 风险审批满足 | 同左；工具调用必须重新检查调用者权限与项目范围 | OW（项目成员）+ 同左 | 被授权主体 + 同左 |
| PUBLISH（登记/启用为 READY） | SA（按生命周期动作与权限） | PM（管理权限，且工具满足健康/状态条件） | — | — |
| APPROVE（高风险工具调用/安装） | SA 或具备审批权者（非发起人） | 同左；按风险等级/策略引擎 | — | — |
| ADMINISTER | SA | SA / 授权项目管理员 | OW、SA | 来源 OW/SA |

**Tool 专属约束**：只有 `READY` 可执行；`REGISTERED/INSTALLED/CONFIG_REQUIRED/…` 调用返回明确不可执行原因（不得假成功）；工具适配器注册表唯一（现有 9 个适配器，P7 扩展 Python/Node/HTTP/MCP 等）；`AG` 调用工具必须同时满足 AgentToolBinding + 发起者权限 + 工具权限；Worker 只能执行已分配任务中的工具。

### 3.5 CAPABILITY（统一能力档案/版本/依赖/验证/调用/指标）

| 操作 | GLOBAL | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ | SA、所有已认证用户（档案/验证摘要/最近调用摘要） | SA、有效 PM、OB | OW、SA | 被授权主体 |
| CREATE | SA（P7 自动注册/内置同步） | PM（管理权限/项目能力） | OW | — |
| UPDATE | SA（含依赖/版本/Schema） | PM（管理权限） | OW、SA | 来源 OW/SA |
| DELETE | SA（软删；被 Agent/工作流/历史调用引用则拒绝） | PM（管理权限，软删/弃用 `DEPRECATED`） | OW | — |
| EXECUTE / VERIFY | SA（运行验证用例） | PM（管理权限 + 执行权限；验证得到真实测试结果） | OW（项目成员） | 被授权主体（需授权 actions 含 EXECUTE） |
| PUBLISH | SA（能力版本/档案发布） | PM（管理权限；发布需验证通过） | — | — |
| APPROVE | SA（高风险能力启用/共享） | 审批人（非发起人） | — | — |
| ADMINISTER | SA | SA（/授权项目管理员） | OW、SA | 来源 OW/SA |

**Capability 专属约束**：`CapabilityProfile` 是唯一事实来源（P7 起）；旧 `capability_catalog` 作为 legacy 来源迁移后不得并行手工维护；能力状态 `READY` 必须由 `CapabilityVerification` 真实测试结果支撑，不能仅靠手工标签；无验证记录时显示 `CONFIG_REQUIRED`/`UNVERIFIED`，不能显示“验证通过”。

### 3.6 KNOWLEDGE_BASE（知识库/文档/版本/分块/索引/检索/Embedding 绑定）

| 操作 | GLOBAL | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ（元数据/文档目录） | SA、所有已认证用户（公共知识库 READY 时） | SA、有效 PM、OB | OW、SA | 被授权主体 + SA |
| CREATE | SA | PM（管理权限） | OW（项目成员） | — |
| UPDATE（元数据/新增文档版本/重建索引） | SA | PM（管理权限）；版本/索引变更需重建记录与审计 | OW、SA | 来源 OW/SA |
| DELETE | SA（软删/归档；删除索引文件需受控，不影响 Git） | PM（管理权限，归档优先） | OW | — |
| EXECUTE（检索/RAG） | SA；PM 在项目上下文 + 检索权限 | PM（检索权限）+ 项目范围过滤 + 知识库属于该项目/被共享 | OW（项目成员） | 被授权主体 + 检索权限 + 项目范围 |
| PUBLISH（发布索引/知识库 READY） | SA | PM（管理权限；索引构建完成且验证） | — | — |
| APPROVE（跨项目共享/GLOBAL 提升） | SA（或审批人） | 审批人（非发起人）+ SA 对 GLOBAL 提升 | — | — |
| ADMINISTER | SA | SA / 授权项目管理员 | OW、SA | 来源 OW/SA |

**Knowledge 专属约束**：检索必须按项目权限过滤（同一 `AuthzContext`/项目范围），不得跨项目召回未授权文档；`AgentKnowledgeBinding` 只能绑定授权知识库；Embedding 模型绑定需 D02 模型就绪；原文档/向量索引文件在受控存储，Git 禁止提交。

### 3.7 WORKFLOW（定义/版本/运行/节点/审批 —— 复用 `workflow_*`）

| 操作 | GLOBAL（模板） | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ | SA、PM、OB（模板） | SA、有效 PM、OB（定义/版本/运行/节点详情/事件） | OW、SA | 被授权主体 |
| CREATE | SA | PM（`task.create`/`task.update` 现有码，后续按需映射） | OW（项目成员） | — |
| UPDATE | SA | PM（**仅 DRAFT 可改**；已冻结版本不可变，需新版本） | OW、SA | — |
| DELETE | SA（归档；有运行记录则保留历史，不物理删除） | PM（归档/停用，历史保留） | OW（归档） | — |
| EXECUTE（发起运行） | SA（项目上下文） | PM + `task.update` + 环境写权限（沿用现有工作流发起校验）+ 输入/项目范围校验 | OW（项目成员）+ 同左 | 被授权主体 + 同左 |
| PUBLISH（冻结/发布版本） | SA | PM + 现有 `task.create`/`task.update` 校验（冻结/发布动作）；后端校验当前状态、图合法、审计 | — | — |
| APPROVE（审批节点） | SA（非发起人） | 具备 `task.approve` 的审批人，且**不能是运行发起人**（职责分离）；驳回/通过均落 `workflow_approvals` 与审计 | — | — |
| ADMINISTER | SA | SA（/授权项目管理员） | OW、SA | 来源 OW/SA |

**Workflow 专属约束**：发布/审批不能仅靠前端按钮；`approval` 节点挂起必须由后端流转；`tool` 节点仍复用 `tool_run`（不绕过工具权限/执行控制）；新的条件/并行/子流程/Agent 节点（P6）沿用同一审批与权限校验，不新增旁路。

### 3.8 EXECUTION_ENVIRONMENT（执行环境/Worker/队列/预算/隔离环境）

| 操作 | GLOBAL | PROJECT | PRIVATE | SHARED |
|---|---|---|---|---|
| READ | SA、PM、OB（节点/执行只读元数据） | SA、有效 PM、OB（项目内执行/节点/预算状态；敏感主机细节按需脱敏） | OW、SA | 被授权主体 |
| CREATE（登记环境/节点/预算） | SA | PM（管理权限 + 现有 `node.manage`/`environment.manage` 等价权限） | OW（项目成员） | — |
| UPDATE（预算/配置/节点状态） | SA | PM（管理权限）；预算只能收紧不能突破模式硬顶（沿用现有） | OW、SA | 来源 OW/SA |
| DELETE | SA（停用/归档；有执行历史保留） | PM（停用优先，不删历史进程/控制事件） | OW | — |
| EXECUTE（领取/运行任务） | SA；Worker 主体 `WK` 仅可执行被分配任务（受项目/预算/租约/权限约束） | PM 可发起（需 `execution.run`）+ 执行预算；Worker 同上 | OW（项目成员） | 被授权主体 + 同左 |
| PUBLISH | SA（启用/发布执行节点或环境供调度） | PM（管理权限） | — | — |
| APPROVE（高风险执行/隔离环境启用） | SA 或审批人 | 审批人（非发起人） | — | — |
| ADMINISTER | SA | SA（/授权项目管理员） | OW、SA | 来源 OW/SA |

**Execution 专属约束**：Worker 不能跨项目领取任务；队列/CAS 租约/代次栅栏/取消/超时/预算继续复用现有实现；AI 执行（模型/Agent/知识库任务）必须注册为队列任务并受执行控制；隔离环境（Docker/VM/浏览器）未验证前标记 `UNAVAILABLE`/`BLOCKED`，不得声称可用。

---

## 4. 跨领域规则（必须落到实现与测试）

1. **Agent 授权公式**：`effective(agent) = permissions(initiator, project_ref) ∩ bindings(agent_version) ∩ project_scope(resource) ∩ capability_required_permissions`。任何一项不满足即拒绝并审计（`agent_type=agent`，记录 `initiated_by`）。
2. **工具调用二次检查**：即使 Agent 已有工具绑定，实际每次工具执行仍要重新检查调用者（发起者/Agent 委派）权限、项目范围、工具 `READY`、预算/审批；不允许缓存越权结果。
3. **工作流发布/审批**：后端依据 `AuthzContext` + 状态机校验；审批人 ≠ 发起人；驳回/通过写 `workflow_approvals`、审计、事件（`APPROVAL_*`）。
4. **Provider Secret**：① 存：只存 `credential_ref → credentials.credential_id`（provider 为 env/windows_credential_manager/file/external），不存明文列；② 读：任何详情/列表/导出/日志/事件均不返回 Secret 明文（含 SA 详情 API）；③ 用：仅在 Provider 运行时内存解析；④ 轮换：走 `credential.manage` + 审计 + 指纹比对；⑤ 代码默认 `SECRET_KEY` 在正式环境禁止使用（详见 P1 安全手册）。
5. **资源删除依赖检查**：
   - 禁止物理删除被历史运行/审计/证据/能力依赖/Agent 绑定引用的资源；
   - 默认软删除/归档（`DEPRECATED`/`ARCHIVED`/`is_active=false`）；
   - 硬删除仅 SA + 依赖检查 0 + 确认 + 审计（且不删历史运行记录/证据）；
   - 运行中/待审批资源禁止删除。
6. **项目访问继承**：项目资源子对象继承项目范围；列表/聚合/搜索/事件查询/知识检索都必须按可见项目过滤；跨项目共享必须有 `ProjectResourceGrant` 并在授权时审计。
7. **观察方/Operator 兼容**：`observer` 所有写/EXECUTE/PUBLISH/APPROVE/ADMINISTER 一律 403；旧 `operator` 只在既有 `/api/v1/redteam` 写前缀行为保留，不获得任何新 AI 项目资源权限（除非成为项目成员并获相应权限码）。
8. **不放宽既有权限**：任何新权限码/矩阵实现必须保持既有测试通过（403/隔离/凭据不泄漏）；若需要变更现有权限语义，必须单独立项并经用户确认。

---

## 5. 权限决定流程（后端伪代码合同）

```text
request -> get_authz (AuthzContext)                         # 现有依赖，唯一入口
  -> resolve resource.project_ref / canonical_project_ref   # 解析项目
  -> ctx.ensure_project(project_ref, required_permission)   # 现有项目范围校验；无权按不存在/403
  -> check_scope_and_role(action, resource.scope)           # 本矩阵（GLOBAL/PROJECT/PRIVATE/SHARED）
  -> if principal is Agent: check bindings + initiator ∩  # Agent 不能扩大权限
  -> if action == EXECUTE: check resource status READY/ENABLED + budget + approval
  -> if action == DELETE: check dependency graph (refs/runs/evidence/bindings)
  -> if resource is Provider Configuration: strip secret / use credential_ref only
  -> audit_write (actor, action, object, result, trace_id?) + optional event
  -> allow
```

> 伪代码为合同描述，P1 不新增实现代码；P4–P10 各阶段实现时，路由/服务必须调用现有 `AuthzContext` 而不是自写判定。`AuthzContext` 当前方法名见 `backend/core/authz.py`（`require`/`has`/`ensure_project`/`scope_query`/`campaign_ids` 等）。

---

## 6. 验收检查（P1 自动化 + 测试）

- 文档存在且包含 8 个资源类型（MODEL、PROVIDER、AGENT、TOOL、CAPABILITY、KNOWLEDGE_BASE、WORKFLOW、EXECUTION_ENVIRONMENT）、4 个作用域（GLOBAL、PROJECT、PRIVATE、SHARED）、8 个操作（READ、CREATE、UPDATE、DELETE、EXECUTE、PUBLISH、APPROVE、ADMINISTER）。
- 包含现有 RBAC 角色（superadmin、redteam、blueteam、observer）、Agent 公式、Secret 规则、删除依赖规则、审批职责分离规则、现有测试保护声明。
- 明确“P1 不新增权限码/不改 authz.py”；检查 `backend/core/authz.py`、`rbac_catalog.py`、`permissions` 种子迁移自 P0 基线未变（相对 `8831e4e` 无改动）。
- P1 完成后复跑 `test_authz_rbac_isolation.py`、`test_project_authorization.py`、`test_project_scope_extensions.py`、`test_credentials.py` 等，确认未破坏既有权限行为（P1 自身不改权限代码，应为通过；若环境导致失败如实记录）。

---

## 7. P3-A 实施追加（2026-12-26，`TASK-LOCAL-AI-P3-001`）

- **权限码新增**：`model.read`、`model.manage`、`model.execute`（复用既有 `permissions`/`role_permissions` 表与 `AuthzContext`，不建第二套 RBAC）；0036 幂等种子；当前 head **54 权限 / 112 角色权限**；`WRITE_PERMISSION_CODES` 含 `model.manage`、`model.execute`。
- **角色映射**：`superadmin` → read/manage/execute；`redteam` → read/execute；`blueteam`/`observer` → read。
- **作用域/项目隔离**：模型 GLOBAL（`project_id=NULL`，仅全局管理员可管理/登记）或项目私有（仅项目成员可见/执行）；执行 GLOBAL 模型非管理员必须在 `project_ref` 上下文并具 `model.execute`；项目私有模型实例固定归属模型项目；跨项目访问实测 404，无权限 403，observer 写操作 403/中间件；`model.manage` 管理项目模型统一项目上下文。
- **实测**：`backend/tests/test_local_ai_p3_models_api.py`（11 passed，含认证 401、observer 只读、redteam 无 manage、blueteam 无 execute、跨项目隔离、响应无 `process_identity`/绝对路径）；旧 RBAC 测试仅同步 head 计数（54/112，observer 17 权限），完整回归见 `LOCAL_AI_P3_TEST_REPORT.md`。详见 `docs/status/LOCAL_AI_P3_PERMISSION_VALIDATION.md`。