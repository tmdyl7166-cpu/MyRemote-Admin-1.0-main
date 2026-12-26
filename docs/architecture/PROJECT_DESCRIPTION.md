# PROJECT_DESCRIPTION · Local AI Development & Research Platform

- 文档编号：`ARCH-LOCAL-AI-PRODUCT`
- 版本：1.0（2026-12-26，`TASK-LOCAL-AI-P1-001` P1-02 产出）
- 产品名称：**Local AI Development & Research Platform**（中文：**本地 AI 开发与专业研究平台**；控制台：`LOCAL AI CONTROL CENTER`）
- 关联：`README.md`、`PROJECT_ARCHITECTURE.md`、`LOCAL_AI_PLATFORM_ARCHITECTURE.md`、`LOCAL_AI_DOMAIN_MODEL.md`、`LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`、`docs/status/CURRENT_PROJECT_STATE.md`。

## 1. 产品定义

这是一个运行于用户本地环境的 **AI 模型管理、智能体开发、工具调用、知识库管理、DAG 工作流编排、专业能力开发和执行监控平台**。

平台通过统一的模型调用层、Agent 引擎、工具注册中心、知识库、工作流引擎和执行系统，将不同的 AI 模型、工具及专业能力组织成可配置、可组合、可验证的任务系统。

**它不是**：单纯的 AI 聊天应用；只显示任务状态的管理面板；单一红蓝攻防管理后台；第二套分散的工具/任务/监控系统。

**它必须能够**：真正管理模型、创建 Agent、调用工具、检索知识、执行工作流、追踪结果和验证能力（上述核心 AI 能力在 P3–P10 分阶段真实落地；P1 只确定架构合同，**尚未实现**，不得在文档/页面标为 READY）。

## 2. 产品定位与边界

- **平台自身职责**：管理、编排、执行和验证 AI 能力；提供统一身份/项目/权限、执行控制、审计与事件追踪。
- **专业功能接入方式**：具体专业功能通过能力包接入；不把某个单一业务领域写死在核心架构中。
- **旧专业业务的定位**：红蓝对抗、靶场、目标分析、设备测试、爬虫、内容匹配、出口、测试载体、漏洞研究/逆向工程、金融风控与钱包分析等保留为**专业研究能力包**（可配置、可安装、可调用、可评估），不再是平台主产品定位，也不再主导首页、导航与领域模型（导航归位在 P2；P1 不删除任何旧功能/旧页面/旧表）。
- **安全边界**（延续项目既有准则）：安全测试相关能力仅限明确授权的隔离测试环境或合成数据；不采集、不展示密码、Token、私钥；不开发真实凭据窃取、隐蔽持久化或规避防御的能力。

## 3. 核心组成（目标架构，P3–P10 分阶段实现）

| 组成 | 职责 | 目标领域 | 当前状态（P1 记录） | 实施阶段 |
|---|---|---|---|---|
| Model Management（本地模型管理） | GGUF/模型制品登记、版本、服务实例（llama.cpp）、加载/卸载、参数/上下文、健康与测试 | D02 Model | `NOT_EXIST` / `PLANNED` | P3 |
| AI Provider（统一模型调用） | Provider 注册/配置/健康/模型映射/请求日志/路由、统一调用层、Embedding/Reranker 绑定 | D03 Provider | `NOT_EXIST` / `PLANNED` | P4 |
| Agent Management（智能体管理） | Agent 定义/版本/角色/能力绑定/运行/记忆/规划、Orchestrator、协作与调度 | D04 Agent | `NOT_EXIST` / `PLANNED` | P5 |
| Tool Registry（工具注册和调用） | 统一工具类型（Python/Node/HTTP/MCP/内置/专业工具）、版本/依赖/健康/参数；复用既有 15 态生命周期与 `tool_run` | D05 Tool | 既有工具生命周期/统一执行真实；通用 AI 工具类型 `PLANNED` | 既有 / P7 |
| Capability Registry（统一能力管理） | 统一 Profile（模型/Agent/工具/知识库/工作流/专业研究）、版本/依赖/验证/调用/指标；旧 `capability_catalog` 迁移为 legacy 来源 | D06 Capability | 仅旧攻方能力目录（17 行）；统一档案 `PLANNED` | P7 |
| Knowledge Engine（知识库和索引） | 知识库、文档版本、分块、Embedding、向量索引、检索/重排、代码/项目/标准/研究/漏洞/爬虫规则知识库 | D07 Knowledge | `NOT_EXIST` / `PLANNED` | P8 |
| Workflow Engine（DAG 工作流） | 复用现有引擎与 `workflow_*`；P6 扩展条件、并行、循环、子工作流、Agent/模型节点、可视化编辑、重试/局部重跑/对比 | D08 Workflow | 既有 4 节点真实；扩展 `PLANNED` | P6 |
| Execution Runtime（任务执行和 Worker） | 任务队列/Worker/执行节点/执行控制；真实隔离（Docker/VM）与 Python/Node/浏览器执行环境；预算/取消/超时 | D09 Execution | 队列/Worker/执行控制真实（主库空）；隔离/浏览器 `PLANNED`/未验证 | P10（基础既有） |
| Observability（运行观测和事件追踪） | 统一 Event Envelope、`trace_id`/`span_id`/`parent_span_id`、事件接入、脱敏、查询与前端实时展示；`development-monitor` 仅开发期辅助工具 | D10 Observability | 分散事件表/Developer Center 真实；统一事件 `PLANNED` | P10 |
| Evaluation（能力评估） | 模型基准、Agent/工具/工作流成功率、知识检索准确度、代码测试通过率、失败案例/退化分析 | D11 Evaluation | `NOT_EXIST` / `PLANNED` | P10/P11 |
| 专业研究能力包 | 旧红蓝/靶场/目标分析/设备/内容匹配/爬虫/出口/载体/漏洞/风控等能力包化 | 专业研究域（ISOLATE） | 部分真实/部分 `PREVIEW`/`INTERFACE_ONLY`/`UNAVAILABLE` | P2 导航归位 / P9 整理 |

## 4. 统一架构原则

1. **单一身份与权限**：复用 Users/Roles/Permissions/RolePermissions/UserRoles/ProjectMemberships/AuthzContext；不重建第二套认证/RBAC；新 AI 资源按 `LOCAL_AI_PERMISSION_MATRIX.md` 映射到现有体系（P1 不新增权限码）。
2. **统一项目隔离**：新领域表统一 `project_ref`；`legacy_project_ref → canonical_project_ref` 兼容映射（P1/P2 初始为 `test_campaigns.campaign_id`，未来独立 AI 项目通过 `project_ref_aliases` 显式映射，见 ADR-015）；不假设旧 `campaign_id` 等于所有未来 `project_id`。
3. **数据模型独立**：AI 项目、Agent、模型、知识库和 AI 执行记录不得塞入 `test_campaigns`/`test_tasks`/`attack_tools` 旧业务表；新领域独立表/关联/适配层复用旧基础设施（ADR-003）；工具定义按 ADR-004 复用 `attack_tools` 扩展。
4. **复用核心基础设施**：保留 15 态 Tool Lifecycle、`tool_run`、`execution_control`、DAG 引擎、`task_queue`/`worker_runtime`、Developer Center、项目画像等（ADR-004/005）。
5. **统一入口与合同**：新 API 使用 `/api/v1/`（见 `LOCAL_AI_API_CONTRACT.md`）；统一响应/分页/错误码/权限/审计/`trace_id`；旧 API 保持兼容；不为未实现功能创建假数据接口。
6. **统一事件与追踪**：同一用户任务贯穿同一 `trace_id`；独立步骤使用 `span_id`/`parent_span_id`；事件不保存密码/Token/私钥/API Secret/未脱敏认证头/不必要敏感原文（`LOCAL_AI_EVENT_CONTRACT.md`）。
7. **安全存储**：Provider Secret 仅通过 `credential_ref` 引用，不明文入库/日志/响应/审计；模型文件、知识原文/向量索引与 Git 仓库分离（`LOCAL_AI_DATABASE_DESIGN.md`、ADR-008/009）。
8. **本地优先**：可直接在 Windows 本地环境部署；开发/生产密钥隔离，正式运行禁止默认占位 `SECRET_KEY`；密钥从环境变量或受控配置读取，日志不回显密钥。
9. **真实状态与阶段边界**：页面/文档状态只用 `REAL_IMPLEMENTED`/`PARTIAL`/`INTERFACE_ONLY`/`PREVIEW`/`PLANNED`/`UNAVAILABLE`；未实现不标 READY；P1 不提前实现 P3–P12。

## 5. 运行时目标链路

用户请求 → API Gateway → 身份认证与项目权限校验 → AI Orchestrator → 任务理解与计划生成 → Model Router → Agent / Workflow Scheduler → Capability Registry → Tool / Knowledge / Model → Task Queue → Worker → Result Validation → Evidence / Result Storage → Observability → 前端实时展示。

- 模型不直接拥有宿主机执行权限；Agent 不能绕过工具注册中心调用工具；Worker 受执行预算和权限限制；知识库检索遵守项目权限；代码修改必须先生成计划和 Diff，需人工确认的操作经过审批；所有执行结果可追溯（详见 `LOCAL_AI_PLATFORM_ARCHITECTURE.md` §4）。

## 6. 用户与权限（现状）

- 现有 4 个全局/项目角色：`superadmin`（全局）、`redteam`/`blueteam`/`observer`（项目角色）；51 个权限码；`users.role` 旧字段（`admin`/`observer`/`operator`）+ `is_superuser`；观察方后端强制只读。
- 项目成员关系 `project_memberships.campaign_id → test_campaigns.id`；当前主库 0 行（未授权用户对项目数据不可见属预期；P2 管理界面将支持配置真实成员）。
- 目标 AI 资源授权逻辑作用域 `GLOBAL`/`PROJECT`/`PRIVATE`/`SHARED`、8 类资源类型、8 类操作与 Agent 权限公式见 `LOCAL_AI_PERMISSION_MATRIX.md`；P1 不新增权限码/不改 `authz.py`/`rbac_catalog.py`/权限种子。

## 7. 当前真实状态摘要（2026-12-26）

- 基线：`main` @ `8831e4e`；Alembic head `0035_execution_control`；实际 69 表/ORM 67；后端 244 操作/206 路径；前端 68 路由/61 页面/62 导航（12 preview）/200 调用；后端测试 48 文件/508 test 函数（静态）；前端 20 测试文件/121 用例（静态）。
- P0：`VERIFIED`（8/8），5 份审计文档、10 个证据 JSON、3 个只读脚本，提交 `8831e4e`。
- P1：`VERIFIED`（2026-12-26，A–H 验收通过；P1 架构检查 24/24 PASS，后端 pytest 556 passed，前端 `tsc`/`build` 通过，主库 SHA-256/表数/迁移 head 不变；见 `LOCAL_AI_P1_ACCEPTANCE.md`）。
- P2–P12：`NOT_STARTED`。
- 详细事实、数字取证方法与证据文件见 `docs/status/CURRENT_PROJECT_STATE.md`；P0 缺口处理状态见 `docs/status/LOCAL_AI_P0_GAP_LIST.md`（含 P1 状态表）。

## 8. 非功能需求（目标）

| 类别 | 要求 | 落地/验证阶段 |
|---|---|---|
| 安全 | 认证/权限/项目隔离；Provider Secret 不回显；日志/事件脱敏；正式环境禁止弱 `SECRET_KEY`；不输出 Token/JWT | P1 合同；P2 密钥卫生（待确认）；P4/P10 测试 |
| 审计与可追溯 | 写操作写 `audit_log`；执行/事件带 `trace_id`、`run_id`、`node_run_id`、`task_id`、`worker_id` 等关联 ID | P10（合同 P1） |
| 数据一致性 | 数据库迁移只增不破、副本 upgrade/downgrade 往返、备份/回滚、ORM 同步；不预置假数据 | 各迁移阶段（P3+） |
| 可扩展 | 领域解耦、Provider/模型/工具/知识库可独立演进；新 API 版本兼容；旧端点保留 | P2–P12 |
| 性能与资源 | 本地模型/推理/索引资源可控；任务队列/预算/取消/超时；大模型/索引文件不入 Git | P3/P8/P10/P11 |
| 可部署性 | Windows 本地安装/启动/诊断/升级/备份/恢复，不依赖开发机绝对路径 | P12 |
| 可维护性 | 单一事实文档、ADR、执行台账、阶段验收报告、机器证据 JSON、可复跑检查脚本 | P1 起全程 |

## 9. 明确不在 P1 范围

本地 GGUF 模型加载/llama.cpp 服务（P3）、统一 Provider/路由（P4）、Agent/Orchestrator（P5）、DAG 新执行能力（P6）、统一能力档案/自动注册与开发工作台闭环（P7）、知识库/Embedding/向量索引（P8）、专业能力包整理（P9）、隔离执行/统一事件/评估中心（P10）、全平台集成验收（P11）、Windows 安装/升级/恢复（P12）、前端导航/页面重构（P2）、任何业务代码修改/数据库迁移/旧模块删除/不可逆清理（P1 禁止）。

---

*本文档替代旧“AI Red Team 项目整体说明”；旧红蓝业务的产品说明已转入专业研究能力定义与历史文档，不作为平台主定位。*