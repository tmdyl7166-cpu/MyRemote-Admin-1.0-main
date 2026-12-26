# LOCAL_AI 阶段执行台账（Execution Tracker）

- 文档编号：`STATUS-LOCAL-AI-EXECUTION-TRACKER`
- 最近更新：2026-12-26
- 维护规则：每阶段完成后更新本文件；状态只用 `NOT_STARTED` / `IN_PROGRESS` / `BLOCKED` / `IMPLEMENTED` / `VERIFIED`（P11 可用 `INTEGRATED`）；不得把文档完成当作阶段 `VERIFIED`；不得预先把后续阶段标为完成。
- 配套：`docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`、`docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`、`docs/status/CURRENT_PROJECT_STATE.md`、`docs/status/LOCAL_AI_P1_BASELINE.md`。

## 1. 阶段总状态

| 阶段 | 任务 | 状态 | 日期 | 主要证据/交付 |
|---|---|---|---|---|
| P0 | `TASK-LOCAL-AI-P0-001` 全仓只读审计与基线 | `VERIFIED` | 2026-12-26 | 5 份 P0 文档、10 个 `local_ai_p0_*.json`、3 个审计脚本；8/8 验收（`LOCAL_AI_P0_ACCEPTANCE.md`）；交付提交 `8831e4e` |
| P1 | `TASK-LOCAL-AI-P1-001` 产品定位与整体架构重构 | `VERIFIED`（2026-12-26，A–H 验收通过） | 2026-12-26 | 基线、7 份架构合同、决策日志、总计划、路线、状态、前端 IA、安全手册、P1 检查脚本与 24/24 PASS 证据、验收报告；后端 pytest 556 passed、前端 tsc/build 通过、主库 SHA-256/69 表/`0035_execution_control` 不变（见 §2 与 `LOCAL_AI_P1_ACCEPTANCE.md`） |
| P2 | `TASK-LOCAL-AI-P2-001` 产品入口与前端信息架构重构 | `VERIFIED`（2026-12-26，P2-01～P2-10 验收通过） | 2026-12-26 | 12 一级/121 二级导航；170 页面能力（REAL 51/PARTIAL 37/INTERFACE_ONLY 25/PLANNED 57）；64 旧路由重定向 + 1 原位保留（覆盖 65 旧受保护路由）；9 研究分类/74 页面文件；审计 18/18 PASS；tsc/build/前端全量测试通过；8 份 P2 文档 + 2 份 JSON 证据（`LOCAL_AI_P2_ACCEPTANCE_REPORT.md`） |
| P3 | 本地模型中心与模型运行时（`TASK-LOCAL-AI-P3-001`，**P3-A 阶段**） | `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（2026-12-26，**非 `VERIFIED`**） | 2026-12-26 | P3A-01～P3A-11 完成：基线与环境审计（`DEGRADED`）、5 表 ORM/0036 迁移（副本往返回归通过；主库未迁移）、受控存储、正式 `LlamaCppRuntimeAdapter`、生命周期服务、`/api/v1/models*` 23 端点、`/models` 9 页真实 API 接入、专项+全量回归测试、8 份 P3-A 文档 + `LOCAL_AI_MODEL_ARCHITECTURE.md` + 3 份 P3 证据 JSON；真实 GGUF/llama-server POC `NOT_RUN` / `RUNTIME_NOT_TESTED`；P3-A 完成后停止，不进入 P4 |
| P4 | 统一模型 Provider 与模型路由 | `NOT_STARTED` | — | 尚未开始 |
| P5 | Agent 引擎与 Orchestrator | `NOT_STARTED` | — | 尚未开始 |
| P6 | DAG 工作流中心升级 | `NOT_STARTED` | — | 尚未开始 |
| P7 | 工具与能力中心统一 + AI 开发工作台闭环 | `NOT_STARTED` | — | 尚未开始 |
| P8 | 知识库与向量索引 | `NOT_STARTED` | — | 尚未开始 |
| P9 | 专业研究能力包整理 | `NOT_STARTED` | — | 尚未开始 |
| P10 | 执行环境、可观测性与能力评估 | `NOT_STARTED` | — | 尚未开始 |
| P11 | 全平台集成验收 | `NOT_STARTED` | — | 尚未开始 |
| P12 | Windows 本地部署、升级与恢复 | `NOT_STARTED` | — | 尚未开始 |

> 阶段状态不得越级：P0/P1/P2 已 `VERIFIED`；P3-A 为 `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（**整 P3 不是 `VERIFIED`**，真实运行时 POC `NOT_RUN`）；P4–P12 均为 `NOT_STARTED`；本地模型真实 GGUF 加载/推理、Provider/Agent/DAG 新节点/知识库/评估/隔离环境/Windows 安装均未验证，也未被标记为已实现/已验证。P3-A 完成后停止，不自动进入 P4。

## 2. P1 执行步骤台账（P1-01 → P1-18 + 验收）

| 步骤 | 内容 | 状态 | 交付物（实际落盘） | 备注 |
|---|---|---|---|---|
| P1-01 | 执行前基线核对 | 已完成 | `docs/status/LOCAL_AI_P1_BASELINE.md` | Git HEAD `8831e4e`、main clean、`0035_execution_control`、69 表/67 ORM、244 操作/206 路径、68 路由/61 页面/62 导航/200 调用、主库 SHA-256 `6F9F1612…E1B3`；P0 证据文件 10 个完整 |
| P1-02 | 统一产品名称与产品定义 | 已完成 | `README.md`、`docs/architecture/PROJECT_DESCRIPTION.md`、`LOCAL_AI_PLATFORM_ARCHITECTURE.md`、ADR-001 | 统一为 `Local AI Development & Research Platform / 本地 AI 开发与专业研究平台`；红蓝等归入专业研究能力 |
| P1-03 | 重构产品文档/文档入口 | 已完成 | `README.md`、`docs/README.md`、`docs/architecture/PROJECT_ARCHITECTURE.md`、`PROJECT_DESCRIPTION.md`、`docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`、`docs/status/CURRENT_PROJECT_STATE.md`、`docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md` | 旧红蓝功能说明移到专业研究能力/历史归档说明，未删除代码或旧文档 |
| P1-04 | 定义 11 个领域边界 | 已完成 | `docs/architecture/LOCAL_AI_DOMAIN_MODEL.md`、`LOCAL_AI_PLATFORM_ARCHITECTURE.md`、`LOCAL_AI_PERMISSION_MATRIX.md` | D01–D11 职责/实体/生命周期/依赖/新旧实体映射；Identity & Project 复用现有 Users/Roles/Permissions/ProjectMemberships/AuthzContext；项目标识映射见 ADR-015 |
| P1-05 | 落实 P0 Migration Matrix | 已完成 | `docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md` §6、`LOCAL_AI_DOMAIN_MODEL.md`、`LOCAL_AI_DATABASE_DESIGN.md`、`LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` | 保留 36 项与分类统计（KEEP4/EXTEND16/MIGRATE3/ISOLATE12/RETIRE1/MERGE0，NEW5）；13 个裸 SQL 不删除不执行；13 项 RETIRE 候选待确认 |
| P1-06 | 统一事件模型与追踪合同 | 已完成 | `docs/architecture/LOCAL_AI_EVENT_CONTRACT.md` | 22 字段 Envelope、21 类事件、trace/span 规则、8 张旧事件表兼容、脱敏、development-monitor 定位（ADR-007/010） |
| P1-07 | AI 资源授权体系 | 已完成 | `docs/architecture/LOCAL_AI_PERMISSION_MATRIX.md`、ADR-002 | 现有 4 角色/51 权限码不变；定义 GLOBAL/PROJECT/PRIVATE/SHARED、8 操作、8 资源类型、Agent 权限公式、Secret/审批/删除规则；P1 不新增权限码 |
| P1-08 | 逻辑数据模型与数据库设计 | 已完成 | `docs/architecture/LOCAL_AI_DATABASE_DESIGN.md`、ADR-012/013/014/015 | 69 表归属、PLANNED 表/存储类型、两张 ER 图、项目隔离、迁移策略（P1 零迁移）、network_evidence 方案 A、13 SQL 逐文件清单 |
| P1-09 | 后端模块边界 | 已完成 | `docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md` §7–§8、`LOCAL_AI_API_CONTRACT.md` §1 | 目标目录 `api/v1/`+`domains/`+`services/`+`integrations/` 为规划；P1 不移动现有文件，旧 API 路由兼容 |
| P1-10 | 统一 API 合同 | 已完成 | `docs/architecture/LOCAL_AI_API_CONTRACT.md` | 请求/响应/分页/错误码/权限/审计/trace/状态枚举/版本兼容；逐项标注已有 vs PLANNED（`/models`/`/providers`/`/agents`/`/knowledge-bases`/`/evaluations` 不存在、`/tools`/`/capabilities`/`/workflows` 已存在并扩展、`/executions` 现状说明）；P1 不注册假接口 |
| P1-11 | 前端信息架构 | 已完成 | `docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`、`docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md` | 11 个一级导航及二级页面/API 依赖/领域/权限/状态/阶段；页面状态 6 值；旧五区→新导航映射；P1 不改前端代码 |
| P1-12 | 运行时架构 | 已完成 | `docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md` §4、`LOCAL_AI_EVENT_CONTRACT.md` §4 | 用户请求→API Gateway→身份认证/项目权限→AI Orchestrator→任务理解/计划→Model Router→Agent/Workflow Scheduler→Capability Registry→Tool/Knowledge/Model→Task Queue→Worker→Result Validation→Evidence/Result→Observability→前端；逐环节 I/O/失败/关联 ID；P1 不实现 Orchestrator |
| P1-13 | 修复 P0 文档漂移/缺口处理方案 | 已完成 | README/PROJECT_ARCHITECTURE/PROJECT_DESCRIPTION/NEXT_DEVELOPMENT_ROADMAP/CURRENT_PROJECT_STATE 重写；`LOCAL_AI_DATABASE_DESIGN.md` §8–§9；`LOCAL_AI_P0_GAP_LIST.md` 加 P1 状态；ADR-013/014 | G-01/G-02/G-10 文档合同完成；G-16 方案 A（P2 补 ORM）已决策未实施；G-17 13 SQL 清单+归档建议（未执行）；G-18 根遗留清单+归档建议（未删除；见 runbook） |
| P1-14 | 安全与仓库卫生边界 | 已完成（仅只读方案） | `docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`、ADR-008/016、`LOCAL_AI_DATABASE_DESIGN.md` | 不含明文风险报告、`.gitignore` 规则检查、凭据轮换手册、Git 索引清理手册、本地配置迁移规划；未读/未打印 token 明文；未执行清理/轮换/历史改写/文件删除 |
| P1-15 | development-monitor 定位 | 已完成 | `LOCAL_AI_PLATFORM_ARCHITECTURE.md` §9、`LOCAL_AI_EVENT_CONTRACT.md` §9、ADR-010 | 明确为开发期辅助工具，不合并 SQLite、不重复队列/模型注册中心、不改造为第二套正式监控；P10 由主平台 Observability API 供数 |
| P1-16 | 架构/状态/计划文档交付 | 已完成 | 7 份 `docs/architecture/LOCAL_AI_*.md`、`docs/status/LOCAL_AI_P1_BASELINE.md`、`LOCAL_AI_P1_ACCEPTANCE.md`、`LOCAL_AI_P1_DECISION_LOG.md`、`docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`、`LOCAL_AI_EXECUTION_TRACKER.md`、`docs/README.md` | 文档索引登记、无失效链接由 P1 检查验证通过；不重复创建主状态文件（更新 `CURRENT_PROJECT_STATE.md` 为唯一状态事实来源） |
| P1-17 | 架构决策记录 ADR | 已完成 | `docs/status/LOCAL_AI_P1_DECISION_LOG.md` | ADR-001～ADR-016，含背景/证据/备选/选择/原因/影响/风险/后续阶段 |
| P1-18 | P1 自动化架构一致性检查 | 已完成（PASS） | `scripts/audit/local_ai_p1_architecture_check.py`、`docs/status/evidence/local_ai_p1_architecture_check.json` | 复用 P0 证据（不 import P0 顶层执行脚本）；只读、可重复、输出 PASS/FAIL+文件路径/原因；不写 DB/不改业务代码/不输出密钥；24 项检查 24 PASS / 0 FAIL，连续两次运行除 `generated_at` 外结构一致 |
| P1 验收 | 回归测试与验收报告 | 已完成（`VERIFIED`） | `docs/status/LOCAL_AI_P1_ACCEPTANCE.md` | 后端全量 `pytest backend/tests -q`：556 passed（30 warnings，642.92s）；前端 `npx tsc --noEmit` exit 0、`npm run build` exit 0；DB 主库 SHA-256 `6F9F1612…E1B3`、69 表、`0035_execution_control` 不变；`git status --short` 24 项全部为 P1 文档/脚本/证据，业务目录 diff 为空；A–H 逐项通过；P2–P12 保持 `NOT_STARTED`，停止等待用户确认进入 P2 |

## 4. P2 执行步骤台账（P2-01 → P2-10 + 验收）

| 步骤 | 内容 | 状态 | 交付物（实际落盘） | 备注 |
|---|---|---|---|---|
| P2-01 | 前端代码现状审计 | 已完成 | `docs/status/LOCAL_AI_P2_BASELINE.md`、`LOCAL_AI_P2_ROUTE_INVENTORY.md`、`LOCAL_AI_P2_PAGE_INVENTORY.md` | 技术栈/旧路由 68/页面 61/导航 62/200 调用；对照 P0 65 旧受保护路由（不覆盖 P0 证据）；11→12 导航口径说明 |
| P2-02 | 建立新的产品导航 | 已完成 | `frontend/src/config/navigationData.ts`、`navigation.tsx`、`AdminLayout.tsx`、`LOCAL_AI_P2_ROUTE_INVENTORY.md` | 12 一级 / 121 二级 / 图标 / 路由 / 权限 / 页面状态 / 面包屑 / 页面标题；统一配置派生 |
| P2-03 | 重构全局布局 | 已完成 | `AdminLayout.tsx`、`contexts/ThemeContext.tsx`、`contexts/ProjectContext.tsx`、`index.css`、`App.tsx` | 左侧可折叠导航、顶部模块/页面标题/项目选择/全局搜索/任务状态/系统状态/通知/用户菜单；右侧面板默认关闭、按需显示；默认深色+浅色兼容；移动端 Drawer |
| P2-04 | 页面能力注册表 | 已完成 | `config/pageCapabilities.ts`、`config/status.ts`、`components/{PlannedModulePage,UnifiedStatusTag,PageStates}.tsx`、`LOCAL_AI_P2_PAGE_INVENTORY.md` | 170 条能力（169 受保护 + `/login`）；6 功能态 + 9 统一态；权限/API/依赖/数据来源/空状态/操作边界；57 PLANNED 全部 `allowOperations=false`、`backendApis=[]` |
| P2-05 | 整合已有真实功能 | 已完成 | `pages/AiOverviewPage.tsx`、`AiWorkbenchHomePage.tsx`、`CapabilitiesOverviewPage.tsx`、`CredentialsPage.tsx`、`ExecutionOverviewPage.tsx`、`ExecutionControlPage.tsx`、`ExecutionResultsPage.tsx`、`RepositoryAnalysisPage.tsx`、`SystemCenterPage.tsx`、`SystemHealthPage.tsx`、`WorkflowNodeCatalogPage.tsx` 等，复用 Developer Center/Workflows/Tool Registry/Queue/Worker/Execution Control/Evidence/Reports 等原组件 | 不删除旧页、不用静态页替换真实功能；64 重定向中 63 条原组件复用；`docs/status/LOCAL_AI_P2_MIGRATION_REPORT.md` |
| P2-06 | 建立未来功能入口 | 已完成 | `/models`、`/providers`、`/agents`、`/knowledge`、`/evaluations` 总览 `PlannedModulePage`（`INTERFACE_ONLY`）+ 子页 `PLANNED`；`/ai-overview/resources` INTERFACE_ONLY | 统一视觉/导航/结构；显示真实状态与缺口 API；不伪造模型/Provider/Agent/知识库/评估运行数据；无可用假操作 |
| P2-07 | 迁移专业研究模块 | 已完成 | `config/researchCategories.ts`、`pages/ResearchCenterPage.tsx`、`ResearchCategoryPage.tsx`、44 个旧研究页面路由归位 | 9 分类（红蓝 23 页/网络 6/漏洞 3/逆向 1/自动化 3/数据分析 1/金融风控 2/网络系统 14/自定义 1）；旧页/旧 API 全保留；安全约束/权限不变；`LOCAL_AI_P2_MIGRATION_REPORT.md` §3 |
| P2-08 | 统一交互和视觉 | 已完成 | `index.css`、`PageStates.tsx`、`UnifiedStatusTag.tsx`、`PlannedModulePage.tsx`、`AdminLayout.tsx`、`CredentialsPage.tsx` | 统一卡片/表格/表单/弹窗/空/加载/错误/状态标签/搜索/分页/响应式；凭据只读脱敏；`docs/status/LOCAL_AI_P2_PERMISSION_VALIDATION.md`、`LOCAL_AI_P2_API_MAPPING.md` |
| P2-09 | 全局回归测试 | 已完成 | `frontend/src/test/p2TestUtils.tsx`、`p2Architecture.test.tsx`、`p2Routing.test.tsx`、`p2Pages.test.tsx`、`services/http.test.ts`、`range.test.tsx`、`frontend/package.json`（test:ci `--maxWorkers=2`） | 12 导航/路由加载/二级有效/能力登记/旧路由兼容/未登录拦截/非管理员拒绝/项目作用域/401-403-404-500/无假数据/PLANNED 无操作/旧功能可用；TS/Build/全量测试结果见 `LOCAL_AI_P2_TEST_REPORT.md` 与 `local_ai_p2_verification.json` |
| P2-10 | P2 最终验收 | 已完成（`VERIFIED`） | `scripts/audit/local_ai_p2_frontend_audit.py`、`docs/status/evidence/local_ai_p2_frontend_audit.json`（18/18 PASS）、`local_ai_p2_verification.json`、`docs/status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md` | 逐条验收证据、剩余问题与管理员决策事项；P3–P12 保持 `NOT_STARTED`；DB/后端无变化 |

## 4A. P3-A 执行步骤台账（P3A-01 → P3A-11，2026-12-26）

| 步骤 | 内容 | 状态 | 交付物（实际落盘） | 备注 |
|---|---|---|---|---|
| P3A-01 | P3 基线核对与只读审计 | 已完成 | `docs/status/LOCAL_AI_P3_BASELINE.md`、`LOCAL_AI_P3A_BASELINE_REPORT.md`、`LOCAL_AI_P3_ENVIRONMENT_AUDIT.md`、`scripts/audit/local_ai_p3_environment_probe.py`、`docs/status/evidence/local_ai_p3_environment.json` | 基线 HEAD `432bd179`；主库 SHA `6f9f1612…e1b3`、0035/69 表/67 ORM；无 llama-server/GGUF/GPU；`DEGRADED`/`NOT_RUN` |
| P3A-02 | 环境审计与真实运行可行性判定 | 已完成 | `LOCAL_AI_P3_ENVIRONMENT_AUDIT.md`、`local_ai_p3_environment.json`（`p3a_decision`） | 不自动下载模型/llama.cpp；不在 Windows 阶段执行真实推理；真实运行时由 Fake/Mock + 正式适配器契约验证，标记 `RUNTIME_NOT_TESTED` |
| P3A-03 | 模型领域 ORM 与 0036 迁移 | 已完成 | `backend/db/models.py`（5 个模型 ORM，ORM 72 表）、`backend/alembic/versions/0036_local_ai_models.py`、`backend/tests/test_local_ai_p3_migrations.py`、`LOCAL_AI_P3_DATABASE_MIGRATION.md` | 隔离临时库 `upgrade→downgrade→upgrade` 通过（1 passed）；54/112 权限；**主库未迁移** |
| P3A-04 | 模型受控存储服务 | 已完成 | `backend/domains/models/constants.py`、`storage.py`、`backend/core/config.py`（`MODEL_STORAGE_ROOT=~/.local-ai/models` 等）、`.gitignore`（`*.gguf` 等）、`LOCAL_AI_P3_MODEL_STORAGE.md` | 路径穿越/盘符/符号链接/仓库内根拒绝；GGUF 魔数/版本/SHA-256/大小上限/扫描；不返回绝对路径 |
| P3A-05 | 正式 llama.cpp 运行时适配器与进程管理 | 已完成 | `backend/domains/model_runtimes/`（`registry.py`、`adapters/llama_cpp_adapter.py`、`adapters/mock_adapter.py`、`interfaces/`、`process/`、`schemas/`）、`backend/tests/test_local_ai_p3_runtime.py`、`LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md`、`LOCAL_AI_P3_RUNTIME_POC.md` | 正式适配器非占位；缺依赖报 `NOT_CONFIGURED`/`UNAVAILABLE`；Mock 仅测试注入；真实 POC `NOT_RUN` |
| P3A-06 | 模型生命周期服务与后端 API | 已完成 | `backend/domains/models/service.py`、`backend/api/v1/models.py`（23 端点）、`backend/main.py`、`backend/core/rbac_catalog.py`、`backend/tests/test_local_ai_p3_models_api.py`、`LOCAL_AI_P3_API_MAPPING.md` | 扫描/登记/详情/PATCH/注销、实例创建/加载/健康/停止、测试记录/能力核验、总览/运行时状态、启动恢复；审计+脱敏；OpenAPI 224 paths / 267 operations |
| P3A-07 | 权限与项目隔离验证 | 已完成 | `backend/core/rbac_catalog.py`、`backend/tests/test_local_ai_p3_models_api.py`、4 个旧测试当前 head 计数断言更新、`LOCAL_AI_P3_PERMISSION_VALIDATION.md` | 54 权限 / 112 角色权限；`model.read/manage/execute`；observer 只读；GLOBAL/项目私有隔离；API pytest 11 passed |
| P3A-08 | 前端 `/models` 9 页真实 API 接入 | 已完成 | `frontend/src/services/models.ts`、`components/models/ModelsShared.tsx`、9 个 `pages/Models*.tsx`、`config/navigationData.ts`、`config/pageCapabilities.ts`、`index.css`、`test/p3Models.test.tsx`、P2 测试适配、`LOCAL_AI_P3_API_MAPPING.md` | 9 页 `PARTIAL` 真实组件、`backendApis` 全部 `/api/v1/models*`、`plannedApis=[]`；p3Models 14 passed；`tsc`/`build` 通过 |
| P3A-09 | 自动化测试（P3 专项 + 回归） | 已完成（见测试报告） | `test_local_ai_p3_runtime.py`（17 passed,1 skipped）、`test_local_ai_p3_models_api.py`（11 passed）、`test_local_ai_p3_migrations.py`（1 passed）、`p3Models.test.tsx`（14 passed）、`LOCAL_AI_P3_TEST_REPORT.md` | 真实运行/真实浏览器未执行；结果以 `local_ai_p3_verification.json` 与测试报告实测为准 |
| P3A-10 | 全项目回归测试 | 已完成（见测试报告） | 后端全量 pytest、前端 `npm run test:ci`、`tsc`、`build` 结果记录于 `LOCAL_AI_P3_TEST_REPORT.md` 与 `local_ai_p3_verification.json` | 不掩盖失败；真实失败按根因修复/记录；旧功能不回退 |
| P3A-11 | 文档同步、验证证据与 Git 提交推送 | 已完成 | P3 8 份文档 + `LOCAL_AI_MODEL_ARCHITECTURE.md` + 2 份 P3 证据 JSON + `scripts/audit/local_ai_p3_verification.py` + 文档索引/状态/计划/合同/缺口更新 + `.gitignore`；提交并推送 GitHub `main` | 只 `git add` 明确 P3 文件；不含权重/DB/日志/密钥/venv/dist；不修改 P0/P1/P2 历史证据/报告；提交 hash 与推送结果见 `LOCAL_AI_P3_ACCEPTANCE.md` |

> P3-A 状态口径：`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`；**不写 `VERIFIED`**；P4–P12 保持 `NOT_STARTED`。主库保持 `0035_execution_control`/69 表/SHA-256 不变（部署前备份迁移 0036）。

## 5. P1 待用户确认事项（§待确认，不阻塞 P1 验收）

- 凭据轮换（`SECRET_KEY`、相关账号/令牌）、Git 索引/历史清理、`smoke_live_api.py` 凭据改写：见 `LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md` §7 H-01～H-06；P1 未执行任何一项。
- `network_evidence` 方案 A（P2 补 ORM，无迁移）请确认；如需改为删除表需另立迁移/备份/回滚。
- 13 个裸 SQL 是否归档到 `docs/_archive/legacy-wallet-sql/`；根目录遗留文件归档/清理；均待确认。
- P1 验收通过后是否批准进入 P2。

## 6. 后续阶段记录规则（从 P2 起）

- 每阶段开始前：重读 `CURRENT_PROJECT_STATE.md`、本 tracker、master plan、对应领域架构合同；若上下文压缩/跨环境，先读真实文件与工具 schema，不凭记忆。
- 每阶段完成后：新增 `LOCAL_AI_P{n}_BASELINE.md`（开始）与 `LOCAL_AI_P{n}_ACCEPTANCE.md`（结束），更新阶段状态表与本文件、master plan、路线、缺口清单、`docs/README.md`，保留旧证据，运行该阶段检查脚本并落 JSON 证据；停下等待用户确认下一阶段。
- 状态防呆：未达到 `VERIFIED` 条件只能写 `IMPLEMENTED`；环境不满足写 `BLOCKED` 并说明原因；禁止把 `PLANNED`/`PREVIEW`/`INTERFACE_ONLY` 写成 `VERIFIED`/READY。

（完）