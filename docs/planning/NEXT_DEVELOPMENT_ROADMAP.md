# 开发实施路线 · Local AI Development & Research Platform（P0–P12）

- 文档编号：`PLAN-LOCAL-AI-ROADMAP`
- 版本：5.1（2026-12-26，P1-03 产出；P2 完成后同步 P2 状态与 12 导航口径）
- 产品：**Local AI Development & Research Platform / 本地 AI 开发与专业研究平台**
- 状态：P0 `VERIFIED`（8/8）；P1 `VERIFIED`（2026-12-26，A–H 验收通过，见 `LOCAL_AI_P1_ACCEPTANCE.md`）；**P2 `VERIFIED`（2026-12-26，`TASK-LOCAL-AI-P2-001`，见 `LOCAL_AI_P2_ACCEPTANCE_REPORT.md`）；P3–P12 `NOT_STARTED`**。
- 配套：`docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`（每阶段 WBS/风险/门禁）、`docs/status/LOCAL_AI_EXECUTION_TRACKER.md`（执行台账）、`docs/status/CURRENT_PROJECT_STATE.md`（唯一状态事实来源）、`docs/status/LOCAL_AI_P0_GAP_LIST.md`（缺口与 P1/P2 处理状态）、`docs/status/LOCAL_AI_P1_DECISION_LOG.md`（ADR）、`docs/status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md`（P2 验收）。
- **路线变更说明**：旧版“夜灵 AI 全球攻防 v4.x · S1–S21 + A1–A11”路线不再作为平台主开发路线，已由本 P0–P12 路线替代（旧路线原文保留在 Git 历史与 `docs/reports/phases/` 历史报告中，仅作历史依据）。旧红蓝、靶场、目标分析、设备测试、爬虫、内容匹配、出口、载体、漏洞/风控等功能保留为专业研究能力包，归入 P9 整理、P2 先做导航归位。

---

## 1. 总原则（继承 P0/P1 约束）

1. **真实落地**：没有真实表/接口/页面/测试/关键路径证据，不得写 `VERIFIED`；设计完成只能标“设计完成”或 `IMPLEMENTED`；单元测试通过不等于整体完成。
2. **阶段顺序**：严格 P0→P1→…→P12；上一阶段验收通过 + 用户确认后才进入下一阶段；不自动跨阶段。
3. **保护旧系统**：不删除旧模块/旧表/旧文件；不重建认证/RBAC/工具生命周期/工作流引擎；AI 数据不写入 `test_tasks`/`test_campaigns`（工具定义按 ADR-004 在 `attack_tools` 上扩展）；旧 API 兼容。
4. **安全与隔离**：Provider Secret 只以 `credential_ref` 引用；App/日志/事件/审计零明文凭据；密钥/账号轮换、Git 清理、删文件/删表/不可逆数据库操作必须用户单独确认；模型/知识/向量文件不入 Git。
5. **状态诚实**：页面/文档状态统一 `REAL_IMPLEMENTED` / `PARTIAL` / `INTERFACE_ONLY` / `PREVIEW` / `PLANNED` / `UNAVAILABLE`；未实现能力绝不标 READY；不用模拟数据证明完成。
6. **文档/证据同步**：每阶段产出 `docs/status/LOCAL_AI_P{n}_ACCEPTANCE.md` 与机器证据，更新 `CURRENT_PROJECT_STATE.md`、`LOCAL_AI_EXECUTION_TRACKER.md`、`LOCAL_AI_P0_GAP_LIST.md`、`docs/README.md`、本路线与总计划。

---

## 2. 阶段路线（每阶段：目标 / 主要模块 / 前置依赖 / 交付物 / 验收条件 / 当前状态）

### P0 — 全仓只读审计与基线（`TASK-LOCAL-AI-P0-001`）

- **目标**：只读盘点仓库真实基线、能力、映射与缺口，为转型提供可信事实。
- **主要模块**：全仓库（后端/前端/数据库/测试/Git 卫生/文档），不改业务代码。
- **前置依赖**：无。
- **交付物**：`LOCAL_AI_P0_REPOSITORY_AUDIT.md`、`LOCAL_AI_P0_MODULE_INVENTORY.md`、`LOCAL_AI_P0_MIGRATION_MATRIX.md`、`LOCAL_AI_P0_GAP_LIST.md`、`LOCAL_AI_P0_ACCEPTANCE.md`；10 个 `docs/status/evidence/local_ai_p0_*.json`；`scripts/audit/local_ai_p0_*.py`；已提交 `8831e4e`。
- **验收条件**：8/8 验收通过（已达成）；实际 244 操作/206 路径、69 表/67 ORM、68 路由/61 页面、41 能力/36 映射/20 缺口有证据。
- **当前状态**：`VERIFIED`（2026-12-26，8/8）。

### P1 — 产品定位与整体架构重构（`TASK-LOCAL-AI-P1-001`，本阶段）

- **目标**：把平台统一为 Local AI Development & Research Platform，并形成可直接指导 P2–P12 的架构合同（产品/领域/数据/事件/权限/API/前端 IA）、状态/决策/路线/缺口处理与自动化架构检查；不改业务代码、零迁移、不删旧模块、不做不可逆清理。
- **主要模块**：文档体系（README、docs/README、PROJECT_ARCHITECTURE、PROJECT_DESCRIPTION、NEXT_DEVELOPMENT_ROADMAP、CURRENT_PROJECT_STATE、FRONTEND IA）、7 份 `LOCAL_AI_*` 架构合同、状态/决策/总计划/台账/安全手册、`scripts/audit/local_ai_p1_architecture_check.py`。
- **前置依赖**：P0。
- **交付物**：见 `LOCAL_AI_EXECUTION_TRACKER.md` §2 与 `LOCAL_AI_P1_ACCEPTANCE.md`（基线、7 份架构合同、ADR-001～016、总计划、路线、状态、P1 检查脚本/JSON、回归验证、P1 验收报告）。
- **验收条件**：用户任务书 A–H 全部满足；P0 文件/36 映射完整；P0 缺口状态同步；P1 自动检查 PASS；文档索引无失效链接；后端核心测试/前端 tsc+build 不回归；主库 SHA-256 与迁移 head 不变；无未批准删除/DB 变更；P2–P12 保持 `NOT_STARTED`。
- **当前状态**：`VERIFIED`（2026-12-26）：P1 架构一致性检查 24/24 PASS；后端 pytest 556 passed；前端 `npx tsc --noEmit` + `npm run build` 通过；主库 SHA-256 `6F9F1612…E1B3` 与 69 表/`0035_execution_control` 不变；业务代码 diff 为空；P2–P12 保持 `NOT_STARTED`。P1 完成后停止并等待用户确认进入 P2。

### P2 — 产品入口统一与前端 IA 重构（`TASK-LOCAL-AI-P2-001`，已完成）

- **目标**：按 P2 任务书将旧红蓝前端重构为 Local AI Development & Research Platform 的产品入口与信息架构：12 个一级模块、统一导航/布局/状态体系、页面能力注册表、旧路由兼容与旧专业研究模块归位；不修改业务后端、不新增 DB 迁移、不删除旧功能、不提前进入 P3。
- **主要模块**：`frontend/src/config/{navigationData,navigation,pageCapabilities,legacyRoutes,researchCategories,status,identities}.*`、`frontend/src/router/index.tsx`、`frontend/src/layouts/AdminLayout.tsx`、`frontend/src/contexts/{ThemeContext,ProjectContext}.tsx`、`frontend/src/components/{PlannedModulePage,UnifiedStatusTag,PageStates}.tsx`、新增/重构页面、`frontend/src/index.css`、`frontend/src/services/{http,credentials}.*`、`frontend/index.html`、`frontend/package.json`（仅 `test:ci` 并发参数）。
- **前置依赖**：P1 验收 + 用户 P2 授权；卫生/Git 清理/后端 ORM 仍需管理员单独确认（P2 未执行）。
- **交付物（实际落盘）**：12 一级/121 二级导航配置、170 条页面能力注册表、64 条旧路由重定向 + 1 条原位保留、13 个新页面与 3 个共享组件、统一状态映射、P2 前端测试（4 个新测试文件 + `http.test.ts` 扩展）、`scripts/audit/local_ai_p2_frontend_audit.py`、`docs/status/evidence/local_ai_p2_frontend_audit.json`（18/18 PASS）、`local_ai_p2_verification.json`、8 份 P2 文档（`LOCAL_AI_P2_BASELINE.md`、`ROUTE_INVENTORY.md`、`PAGE_INVENTORY.md`、`MIGRATION_REPORT.md`、`PERMISSION_VALIDATION.md`、`API_MAPPING.md`、`TEST_REPORT.md`、`ACCEPTANCE_REPORT.md`）、状态/索引/路线/台账/缺口同步。
- **验收条件**：12 一级入口、二级归属、页面全登记、真实功能不丢失、旧 65 路由兼容、沿用 RBAC/项目权限、真实 API 映射与缺口明确、状态区分清楚、全局布局/视觉一致、TypeScript/Build/测试通过、旧功能回归通过、DB/后端无变更、P3–P12 保持 `NOT_STARTED`。
- **当前状态**：`VERIFIED`（2026-12-26）：审计 18/18 PASS；`tsc --noEmit` exit 0、`npm run build` exit 0；前端全量测试通过（具体以 `LOCAL_AI_P2_TEST_REPORT.md` 为准）；主库 SHA-256 不变、后端目录 diff 为空；P2 完成后停止，等待用户明确授权 P3。**未执行项**：真实浏览器登录实测（无授权临时后端/DB 副本，详见 P2 测试报告）、P1 安全卫生 H-01～H-07、`network_evidence` ORM 映射（保留待管理员确认）。
- **口径说明**：P1 的 11 导航目标合同保留；P2 任务书将 Provider 服务中心独立为一级模块 03，最终实施 12 个一级导航（映射见 `LOCAL_AI_P2_BASELINE.md` §3 与 `LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` §7）。

### P3 — 本地模型中心与模型运行时

- **目标**：真实管理本地 GGUF 模型与 llama.cpp 服务实例（加载/卸载/健康/测试），闭合 G-03 模型部分。
- **主要模块**：`backend/domains/models/`（规划）、ModelRuntime 集成（`backend/integrations/model_runtimes/` 或既有 services 扩展按实现评审）、模型表（`model_artifacts`/`model_versions`/`model_instances`/`model_capabilities`/`model_test_runs`）、模型 API `/api/v1/models*`、前端导航 02 本地模型中心页面。
- **前置依赖**：P2；真实环境核实（llama.cpp/GGUF/硬件/存储目录）；权限码评审（复用现有或新增按 ADR-002 流程）。
- **交付物**：模型领域表迁移（仅按需、单 revision、副本往返验证）、模型服务/API/页面、真实模型加载与推理测试记录/证据、权限/项目隔离/脱敏测试、模型存储路径规范（不入 Git）、`LOCAL_AI_P3_ACCEPTANCE.md`。
- **验收条件**：真机加载真实 GGUF 文件→实例健康→推理测试→卸载；缺失文件/加载失败/不可用如实错误码；模型文件不入 Git；无假模型/假状态；权限/项目隔离测试；旧测试不回归；迁移有备份/回滚/副本 upgrade/downgrade/upgrade 证据。
- **P3-A 实际交付（2026-12-26，`TASK-LOCAL-AI-P3-001`）**：`backend/db/models.py` 5 个模型 ORM（ORM 72 表）+ `0036_local_ai_models` 迁移（5 表 + `model.read/manage/execute` 种子；隔离临时库 upgrade→downgrade→upgrade 通过；主库保持 0035/69 表未迁移）；`backend/domains/models/{constants,storage,service}.py` 受控存储（默认 `~/.local-ai/models`，拒绝仓库内/穿越/符号链接逃逸/GGUF/SHA-256）与生命周期服务；`backend/domains/model_runtimes/` 正式 `LlamaCppRuntimeAdapter`（真实实现，未配置/缺失依赖如实报 `NOT_CONFIGURED`/`UNAVAILABLE`；Mock 仅测试注入）；`backend/api/v1/models.py` 23 个 `/api/v1/models*` 端点（OpenAPI 224 paths / 267 operations）；`frontend/src/services/models.ts` + `ModelsShared.tsx` + 9 个 `Models*.tsx` 页面全部真实 API 接入（9 页 `PARTIAL`）；专项+全量回归测试与 P3 文档/证据。
- **当前状态**：**`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（P3-A 完成；整 P3 不是 `VERIFIED`）**。未执行/未验证：真实 GGUF 模型加载与真实 llama-server 推理（`runtime_poc_status=NOT_RUN`，当前 Windows 10 虚拟机无 llama.cpp/GGUF/GPU 且任务边界禁止 Windows 阶段真实推理）、真实浏览器连真实后端登录验收；真实 POC 步骤/完成标准见 `docs/status/LOCAL_AI_P3_RUNTIME_POC.md`；P3-A 完成后停止，不进入 P4。

### P4 — 统一模型 Provider 与模型路由

- **目标**：建立统一 Provider 注册/配置/健康/模型映射/调用日志与 Model Router，闭合 G-03 Provider 部分。
- **主要模块**：`backend/domains/providers/`（规划）、Provider 适配器（本地 llama.cpp/OpenAI-compatible/实际支持的后端）、`provider_definitions`/`provider_configurations`/`provider_model_bindings`/`provider_health_checks`/`provider_requests`、Provider API `/api/v1/providers*`、前端模型路由/Provider 配置（导航 02）。
- **前置依赖**：P3（本地模型实例与模型实体）；凭据 `credentials` 现有能力；安全前置：`SECRET_KEY` 不得为默认弱值（按 runbook 请用户确认轮换）。
- **交付物**：Provider 迁移/服务/API/页面、统一调用层（供 P5/P6/P8/P10 复用）、真实健康检查/调用/失败/超时/重试/请求日志、Secret 脱敏断言测试、`LOCAL_AI_P4_ACCEPTANCE.md`。
- **验收条件**：真实 Provider 配置与健康检查；统一调用成功/失败/超时/重试；配置/响应/日志/审计/错误零 Secret 明文（只存/传 `credential_ref`）；权限/项目隔离/观察方拒绝；请求日志带 `trace_id`；旧测试不回归。
- **当前状态**：`NOT_STARTED`。

### P5 — Agent 引擎与 Orchestrator

- **目标**：从零实现 Agent 定义/版本/能力绑定/运行/记忆、任务规划与工具选择，闭合 G-04。
- **主要模块**：`backend/domains/agents/`、Orchestrator（任务理解→计划→步骤→结果）、Agent 表（`agent_definitions`/`agent_versions`/`agent_model_bindings`/`agent_tool_bindings`/`agent_knowledge_bindings`/`agent_capability_bindings`/`agent_executions`/`agent_memory_records`）、Agent API `/api/v1/agents*` / `/api/v1/agent-executions*`、前端 Agent 中心（导航 03）。
- **前置依赖**：P3/P4（真实模型调用）；既有工具注册中心/`tool_run`/执行控制/审批/任务队列；P2 导航壳。知识库绑定接口先按合同保留，P8 前真实检索不可用须明确报错（不得假检索）。
- **交付物**：Agent 领域迁移/服务/Orchestrator/API/页面；绑定与权限公式校验（发起者权限 ∩ 绑定 ∩ 项目范围 ∩ 能力权限）；执行预算/取消/审批；真实自然语言任务执行证据；`LOCAL_AI_P5_ACCEPTANCE.md`。
- **验收条件**：真实模型下完成“自然语言任务→规划→绑定工具调用→结果/证据”；Agent 不能绕过工具注册中心/权限/预算；未绑定或未授权工具/跨项目/观察方写均拒绝；记忆不泄漏敏感值；预算/取消/超时/失败可追溯；旧测试不回归。
- **当前状态**：`NOT_STARTED`。

### P6 — DAG 工作流中心升级

- **目标**：在现有 `workflow_engine.py` 和 `workflow_*` 上扩展条件/并行/循环/子工作流/Agent/模型等节点与可视化能力，闭合 G-05（ADR-005：不重写第二引擎）。
- **主要模块**：`backend/services/workflow_engine.py`（扩展）、工作流表必要扩展/新节点数据、既有 `/api/v1/workflows*` 兼容扩展、前端导航 04 DAG 工作台（模板库、可视化编辑器、版本/发布/审批、运行监控节点详情、对比/局部重跑）。
- **前置依赖**：P4（模型节点）、P5（Agent 节点）、P3；既有 4 节点行为/测试；P2 导航。
- **交付物**：扩展后的引擎/服务/API/前端 DAG 编辑器与运行监控、旧 4 节点回归结果、新节点真实执行证据（条件/并行/循环上限/子工作流/Agent/模型/工具/审批/取消/超时/预算/幂等）、`LOCAL_AI_P6_ACCEPTANCE.md`。
- **验收条件**：旧 `start/tool/approval/end` 行为和旧测试全部不回归；新节点真实执行（非 mock）；循环有上限/可取消；审批/预算/幂等/超时正确；可视化图校验/运行详情显示真实 `run_id`/节点状态/错误；前端 tsc/build；后端全量测试通过。
- **当前状态**：`NOT_STARTED`。

### P7 — 工具与能力中心统一 + AI 开发工作台闭环

- **目标**：统一能力档案（闭合 G-06）、扩展工具类型与版本/依赖（ADR-004），并落地 AI 开发工作台“计划→Diff→确认→备份→应用→测试→回滚”真实闭环（闭合 G-08 主体）。
- **主要模块**：`attack_tools` 扩展 + `tool_versions`/`tool_dependencies`；`capability_profiles`/`capability_versions`/`capability_dependencies`/`capability_verifications`/`capability_invocations`/`capability_metrics`（`capability_catalog` 保留为 legacy 来源）；工具/能力服务与既有 `/api/v1/tools*`、`/api/v1/capabilities*` 兼容扩展；AI 开发工作台（开发任务/计划/Diff/确认/备份/应用/测试/结果/回滚）；前端导航 05/07。
- **前置依赖**：P3/P4/P5/P6（被档案汇聚的模型/Provider/Agent/工作流真实存在）；现有 15 态生命周期/`tool_run`/项目画像/审批/证据/执行控制；P2 导航。完整知识检索增强可待 P8。
- **交付物**：工具扩展/能力档案迁移与服务/API/页面、`capability_catalog` legacy 映射与兼容测试、真实工具/能力验证与指标、AI 开发工作台闭环服务/API/页面与可追溯 `run_id`/证据、真实示例开发任务（计划→Diff→确认→应用→测试→回滚）记录、`LOCAL_AI_P7_ACCEPTANCE.md`。
- **验收条件**：旧 15 态/`tool_run`/旧能力端点与测试不回归；工具/能力档案唯一事实来源，无并行政权；新工具类型（Python/Node/HTTP/MCP/内置/专业研究）真实注册/调用/依赖检测/健康；工具执行重新校验调用者权限；工作台真实改代码先计划+Diff、人工确认、备份、测试、可回滚、全程审计；`LOCAL_AI_P7_ACCEPTANCE.md` 有证据；旧测试/前端检查通过。
- **当前状态**：`NOT_STARTED`。

### P8 — 知识库与向量索引

- **目标**：从零实现知识库/文档/代码索引/分块/Embedding/向量索引/检索（闭合 G-07）。
- **主要模块**：`backend/domains/knowledge/`、向量存储集成（选型需 POC + ADR）、`knowledge_bases`/`knowledge_documents`/`knowledge_document_versions`/`knowledge_chunks`/`knowledge_indexes`/`knowledge_retrievals`/`embedding_model_bindings`、Knowledge API `/api/v1/knowledge-bases*`、前端导航 06 知识库中心；与 P5 Agent/工作台检索绑定对接。
- **前置依赖**：P3（本地模型/Embedding 能力）、P4（Embedding Provider）、P7（能力档案与工作台）、既有 `project_profile` 静态扫描作代码/项目知识输入、P2 导航。
- **交付物**：知识库迁移/服务/索引/检索 API/页面、Embedding 模型绑定与真实向量索引/检索证据、文档/代码/项目/标准/研究/漏洞/爬虫规则知识库分类、项目隔离与权限测试、索引重建/版本/回滚、`LOCAL_AI_P8_ACCEPTANCE.md`。
- **验收条件**：真实文档导入/分块/Embedding/检索并带来源/分数/引用；代码/项目知识库可复用项目扫描输入；检索严格按项目权限过滤（跨项目拒绝）；索引/向量文件不入 Git；Embedding 不可用/空库/超大文件/失败重建有明确状态与错误；旧测试不回归。
- **当前状态**：`NOT_STARTED`。

### P9 — 专业研究能力包整理

- **目标**：把旧红蓝/靶场/目标分析/设备测试/爬虫/内容匹配/出口/测试载体/漏洞/逆向/风控/钱包等整理为专业研究能力包，状态真实、可配置/调用/评估（ADR-011；改善 G-09）。
- **主要模块**：既有 `backend/redteam/`、`backend/range/`、`backend/services/*`、旧专业表；统一能力档案（P7）中的专业能力 Profile；前端导航 08 专业研究能力页面；能力包清单/依赖/验证接入 P10 评估。
- **前置依赖**：P2（导航归位）、P7（能力档案）；P10 评估（评估接入可随 P10 完成）。
- **交付物**：逐项能力包清单（对应 P0 41 项能力/36 项映射）、每项真实状态与证据、补齐可真实落地的缺口或保留 preview/不可用、专业能力接入统一档案与评估、旧路由/旧测试回归结果、`LOCAL_AI_P9_ACCEPTANCE.md`。
- **验收条件**：不删除任何旧功能；每项状态为真实 `REAL_IMPLEMENTED`/`PARTIAL`/`PREVIEW`/`INTERFACE_ONLY`/`UNAVAILABLE` 且有证据；preview 不包装为 READY；蓝方 0 表如实；载体中心不生成真实文件/链接（除非用户另行确认新定位）；不执行 13 个钱包裸 SQL；专业能力可被档案登记/真实可用者调用/评估；旧测试不回归。
- **当前状态**：`NOT_STARTED`。

### P10 — 执行环境、可观测性与能力评估

- **目标**：补齐统一事件/追踪、隔离执行与浏览器/Python/Node 环境真实验证、能力评估中心（闭合 G-10/G-11/G-12，处理 G-20 真实数据初始化策略）。
- **主要模块**：统一事件/观测（`observability_events`/Event Envelope/trace 全链路、Observability API/前端导航 01/09 视图）；执行环境（Docker/VM 隔离、Python/Node、浏览器自动化、Worker 运行监控、AI 执行关联 `ai_execution_links` 如需）；评估中心（`evaluation_suites`/`evaluation_cases`/`evaluation_runs`/`evaluation_results`、评估 API `/api/v1/evaluations*`、前端导航 10）；`development-monitor` 不合并、只参考字段。
- **前置依赖**：P3–P9（被观测/被评估的模型、Provider、Agent、工具/能力、知识库、工作流、专业能力真实存在）；P2 导航。
- **交付物**：统一事件生产接入与查询 API/前端时间线、脱敏与 trace 关联测试；隔离/环境真实探测记录（无环境标记 UNAVAILABLE/BLOCKED）；评估套件/用例/运行/结果与真实评估报告、退化/失败案例；`LOCAL_AI_P10_ACCEPTANCE.md`。
- **验收条件**：同一任务跨模块同一 `trace_id` 可串起 Provider→Agent→Tool/Workflow→Worker→Evidence→Result，`span_id`/`parent_span_id` 正确；事件/日志/响应无密码/Token/Secret；旧 8 张事件表保留兼容；执行环境真实探测（Docker/VM/浏览器不可用如实标注，不伪造通过）；评估中心真实跑模型/Agent/工具/工作流/知识库任务并留证据；旧测试/前端检查通过。
- **当前状态**：`NOT_STARTED`。

### P11 — 全平台集成验收

- **目标**：在真实环境做端到端全平台验收，不新增主要功能（除阻塞修复），形成可复跑交付证据。
- **主要模块**：全平台（模型→Provider→Agent/工作流→工具/知识库→Worker→证据→观测/评估→前端）；所有旧专业功能回归；数据库迁移链/备份恢复；权限/安全/性能；文档/证据/目录一致性。
- **前置依赖**：P10 全部验收通过。
- **交付物**：`LOCAL_AI_P11_ACCEPTANCE.md`、端到端验收脚本/证据 JSON、全量测试/构建结果、性能/安全/备份恢复演练记录、文档一致性检查结果；必要时状态可标 `INTEGRATED`（仅本阶段使用）。
- **验收条件**：关键端到端路径真机/真实数据跑通（每个环节真实可追溯，无 mock）；全量后端/前端测试与构建通过；旧红蓝/靶场等功能不回归；无未关闭 P0/P1 缺陷或明确阻塞说明；安全（无凭据泄漏/Secret 不回显/权限隔离）/备份恢复实测通过；用户可按手册复跑。
- **当前状态**：`NOT_STARTED`。

### P12 — Windows 本地部署、升级与恢复

- **目标**：完成 Windows 本地安装、启动、诊断、升级、备份、恢复与最终交付（闭合 G-13）。
- **主要模块**：Windows 安装/启动/停止/诊断脚本、环境检测（Python/Node/模型/存储/端口）、数据库备份/恢复与迁移升级/回滚（基于 `backend/db/migrate.py` 扩展并保留 verify）、首次配置向导（生成随机 `SECRET_KEY` 写入本地 `.env`，不使用默认占位密钥）、用户操作/故障排查文档。
- **前置依赖**：P11。
- **交付物**：Windows 部署/升级/恢复脚本与打包、部署操作手册、全新环境实测记录、升级/回滚/恢复演练证据、`LOCAL_AI_P12_ACCEPTANCE.md`。
- **验收条件**：在全新/隔离 Windows 环境按文档安装→启动→登录→真实模型/基础功能验证→备份→升级→恢复→回滚全部实测通过；不依赖开发机绝对路径；日志/诊断不含密钥；旧数据不丢；脚本可复跑；最终交付报告齐全。
- **当前状态**：`NOT_STARTED`。

---

## 3. 阶段与 P0 缺口映射（对应 `LOCAL_AI_P0_GAP_LIST.md`）

| 缺口 | 严重度（P0 分类） | 目标阶段 | 说明 |
|---|---|---|---|
| G-01 产品定义文档入口红蓝主导 | P1 级 | P1（文档）、P2（代码/导航/标题） | P1 文档重写完成；`backend/main.py` title/`package.json`/前端导航在 P2 改 |
| G-02 状态文档与代码/DB 漂移 | P1 级 | P1 | `CURRENT_PROJECT_STATE.md` 以 0035/69/244/68 真实基线重写并保留取证方式 |
| G-03 模型中心/Provider 缺失 | P0 级 | P3/P4 | P1 只做设计/合同 |
| G-04 Agent 引擎缺失 | P0 级 | P5 | 同上 |
| G-05 DAG 能力不足 | P0 级 | P6 | 保留旧 4 节点，扩展不重写 |
| G-06 统一能力档案缺失 | P1 级 | P7 | `capability_catalog` → legacy 来源 |
| G-07 知识库/向量索引缺失 | P0 级 | P8 | P1 只做设计/合同 |
| G-08 AI 开发工作台闭环缺失 | P2 级 | P2 导航 / P7 闭环 | 复用 project_profile/执行控制/审批/证据 |
| G-09 专业研究能力包不完整 | P1 级 | P9（P2 先归位） | 保留旧功能，状态如实 |
| G-10 统一事件/跨模块 trace_id 缺失 | P1 级 | P1 合同 / P10 实现 | 旧事件表不删、兼容字段 |
| G-11 能力评估中心缺失 | P1 级 | P10/P11 | 真实评估跑通后验收 |
| G-12 隔离执行环境未验证 | P1 级 | P10 | 无环境如实标记，不伪造 |
| G-13 Windows 部署/升级/恢复缺失 | P1 级 | P12 | P12 脚本/实测 |
| G-14 Git 跟踪 node_modules/构建产物 | P0 级（卫生） | P1 方案 / P2 待确认执行 | 只读方案在 runbook；未清理（ADR-016） |
| G-15 Git 跟踪疑似 JWT/Session、弱 SECRET_KEY、脚本硬编码凭据 | P0 级（安全） | P1 方案 / 独立待确认执行 | runbook 含轮换/清理手册；P1 未执行/未输出明文 |
| G-16 `network_evidence` 无 ORM | P2 级 | P1 决策（方案 A）/ P2 映射 | P2 补 `NetworkEvidence` ORM，无新迁移；待用户确认 |
| G-17 13 个裸 SQL 未纳管 | P2 级 | P1 清单/方案 / 待确认归档 | 原位保留、不执行、不删除；候选归档 `docs/_archive/legacy-wallet-sql/` |
| G-18 根目录遗留文件/运行产物 | P2 级 | P1 方案 / 待确认归档清理 | runbook 列出；P1 未删未移动 |
| G-19 前端无后端页面/preview/未引用页 | P1 级 | P2 | 11 导航重构时如实标注；不删旧页面 |
| G-20 多业务表主库空行 | P2 级 | 各阶段（P6/P7/P10 等） | 用真实操作产生数据，不预置假记录 |

> P1 详细处理状态见 `docs/status/LOCAL_AI_P0_GAP_LIST.md` 的 P1 状态表；P0 JSON 证据保持原样不改。

---

## 4. 进入下一阶段的条件（门禁）

1. 当前阶段 `LOCAL_AI_P{n}_ACCEPTANCE.md` 状态为 `VERIFIED`，验收项有可复跑命令/证据，未通过项有明确 BLOCKED 说明与用户确认。
2. 该阶段产生的迁移/文档/证据已落盘，状态文档、台账、缺口清单、`docs/README.md` 已同步。
3. 用户明确回复批准进入下一阶段（P1 结束后必须停止，**不得自动进入 P2**）。
4. **P3-A 补充门禁（2026-12-26）**：P3-A 当前仅为 `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（真实 GGUF/llama-server POC `NOT_RUN`），**不是 `VERIFIED`**；即使 P3-A 代码/文档/回归完成，也**不得自动进入 P4**；需管理员在具备真实 llama.cpp 环境按 `LOCAL_AI_P3_RUNTIME_POC.md` 完成真实运行 POC 并明确授权后再决定下一步。

（完）