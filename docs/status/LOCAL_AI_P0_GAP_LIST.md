# LOCAL_AI P0 差距与缺口清单（Gap List）

- 任务编号：`TASK-LOCAL-AI-P0-001`
- 日期：2026-12-26
- 机器可读证据：`docs/status/evidence/local_ai_p0_gap_list.json`（20 项，均带证据/影响/建议；本文章节与 JSON 的 `severity` 完全一致）
- 关联：`LOCAL_AI_P0_REPOSITORY_AUDIT.md` / `LOCAL_AI_P0_MODULE_INVENTORY.md` / `LOCAL_AI_P0_MIGRATION_MATRIX.md`

## 0. 总览

| 严重度 | 数量 | 缺口编号 | 说明 |
|---|---:|---|---|
| `P0` | 6 | G-03、G-04、G-05、G-07、G-14、G-15 | 阻塞新平台核心定位成立或存在直接安全风险 |
| `P1` | 10 | G-01、G-02、G-06、G-08、G-09、G-10、G-11、G-12、G-13、G-19 | 影响阶段验收或架构一致性，P1–P10 必须处理 |
| `P2` | 4 | G-16、G-17、G-18、G-20 | 工程整洁/数据一致性/初始化事项，可随阶段处理 |

| 目标阶段 | 对应缺口（按阶段归档） |
|---|---|
| P1（定位/架构/文档/卫生） | G-01、G-02、G-10、G-14、G-15、G-16、G-17、G-18 |
| P2（前端重构） | G-08、G-19 |
| P3/P4（模型与 Provider） | G-03 |
| P5（Agent 引擎） | G-04 |
| P6（DAG 升级） | G-05、G-20 |
| P7（工具与能力档案） | G-06、G-08、G-20 |
| P8（知识库） | G-07 |
| P9（专业研究能力） | G-09 |
| P10（执行环境/观测/评估） | G-10、G-11、G-12、G-20 |
| P12（Windows 交付） | G-13 |

> 原则：缺口在对应阶段未闭合前，不得在文档/页面标记“阶段完成”；仅有设计文档/页面原型只能标记“设计完成”。

---

## 1. P0 级缺口（6 项：阻塞核心定位或直接安全风险）

### G-03 本地模型中心与 Provider 调用层完全缺失（P3/P4）
- **证据**：全仓 `llama.cpp|gguf|openai|ollama|embedding|faiss|chroma|qdrant|milvus|litellm|model_router` 无真实实现命中；`backend/api/v1/projects.py:350` 将 `ai_inference` 标为 `NOT_IMPLEMENTED`；`frontend/src/pages/SettingsPage.tsx` 仅 `disabled` 的“本地模型服务（llama.cpp）”占位。
- **影响**：新平台“模型能运行、能调用、有模型状态与性能记录”的核心定位无法成立。
- **建议**：P3 建模型仓库/GGUF 管理、llama.cpp 服务管理、加载/卸载、参数与上下文配置、Embedding/Reranker、性能测试；P4 建 Provider 抽象与统一调用/路由/请求日志。

### G-04 Agent 引擎与 Orchestrator 缺失（P5）
- **证据**：无 Agent 表/模型/服务/API/页面；无自然语言任务规划、记忆、工具选择、多 Agent 协作/调度代码。
- **影响**：无法实现“自然语言输入 → 自主规划 → 工具调用 → DAG 执行”。
- **建议**：P5 新建 Agent 定义/角色/能力绑定/运行状态/记忆上下文，以及 Orchestrator 规划链；复用 RBAC、任务队列、工作流、审批与工具注册中心。

### G-05 DAG 工作流引擎能力不足（P6）
- **证据**：
  - HTTP 实测 `GET /api/v1/workflows/node-types` 节点类型仅 `['approval','end','start','tool']`；
  - `backend/services/workflow_engine.py`：`NODE_TYPES=("start","tool","approval","end")`、`FAILURE_POLICIES=("block","skip_downstream","continue")`；
  - 已有真实能力：拓扑排序/环检测、版本冻结发布、`tool` 节点复用 `tool_run`、审批挂起恢复、取消/超时（0035）、幂等、事件账本；
  - 缺：条件分支、并行扇出、循环、子工作流、Agent 动态规划、节点级重试策略、局部重跑、运行结果对比。
- **影响**：无法表达“分析项目→检查依赖→分析结构→发现问题→生成修复计划→运行测试”等条件/并行流程与动态 DAG。
- **建议**：P6 在现有 `workflow_engine.py` 与 `workflow_*` 表上扩展（不另建引擎）；补节点类型、调度与可视化节点详情（模型/Agent/工具/输入/输出/耗时/资源/重试）。

### G-07 知识库与向量索引缺失（P8）
- **证据**：无知识库/分块/Embedding/向量存储/检索/RAG 代码与表；仅有 `project_source_scans` 静态扫描。
- **影响**：模型无法获得项目源码与专业知识上下文。
- **建议**：P8 建文档/代码/项目/技术标准/漏洞/爬虫规则知识库、切分与索引、检索接口、知识更新版本管理；索引与知识库文件不入 Git。

### G-14 Git 跟踪了大量 node_modules 与构建产物（P1，卫生前置）
- **证据**：`git ls-files` 共 **20,523** 个文件，其中 `development-monitor/` 19,809 个（`node_modules` 19,759、`dist/build` 149、`tsconfig.tsbuildinfo` 1）；`.gitignore` 仅忽略 `frontend/node_modules/` 与 `frontend/dist/`，未覆盖 `development-monitor/`。
- **影响**：仓库体积/克隆/审计噪声巨大，真实源码变更被淹没，且大二进制（`esbuild.exe` 9.9 MB 等）进入版本历史。
- **建议**：P1 补 `.gitignore`（`development-monitor/frontend/node_modules/`、`dist/`、`*.tsbuildinfo`、`development-monitor/.venv/` 等）；在**用户确认**后执行 `git rm -r --cached` 清理索引并提交（是否改写历史需用户选择）；不删除本地文件。

### G-15 Git 跟踪了疑似有效 JWT / 会话文件（P1，安全前置）
- **证据**（不复制密文）：
  - tracked：`p1c_token.txt`、`p2c_token.txt`、`p2d_token.txt`（内容形态均为 3 段 JWT，约 188 字符）；
  - tracked：`p1c_session.json`（JSON 含 `token`、`user`、`role` 等字段）；
  - 1 处非测试路径硬编码凭据赋值（medium）：`backend/scripts/smoke_live_api.py:34`；
  - 其余命中均为测试夹具（`development-monitor/tests/test_redaction.py`、`frontend/src/services/http.test.ts`、`services.test.ts`、`frontend/src/test/auth.test.tsx`）。
- **影响**：若令牌/密钥仍有效可被直接重放；`backend/core/config.py` 默认 `SECRET_KEY` 为开发占位值，本地开发的旧令牌更易被伪造。
- **建议**：立即轮换 `SECRET_KEY` 与相关账号密码/令牌；**用户确认后** `git rm --cached` 并评估清理 Git 历史（需要 `git filter-repo` + 强推，属不可逆写操作）；把 `smoke_live_api.py` 凭据改为环境变量；保持 `backend/.env` 不入库（当前不存在）。

---

## 2. P1 级缺口（10 项）

### G-01 产品定义与文档入口仍以红蓝攻防为主体（P1）
- **证据**：`README.md` 项目概述仍为“AI 驱动的安全测试与攻防模拟平台”；`backend/main.py` FastAPI `title="AI Red Team API"`；`frontend/src/config/navigation.tsx` 仍为五区（控制中心/红方/蓝方/工具/靶场）。
- **影响**：新平台定位、导航、权限与文档入口不统一，后续阶段容易沿用旧重心。
- **建议**：P1 重写 `README.md`、`docs/architecture/PROJECT_ARCHITECTURE.md`、`PROJECT_DESCRIPTION.md` 与 `docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md`，统一为 **Local AI Developer & Research Control Center**；旧红蓝改为“08 专业研究能力”。

### G-02 状态文档与真实代码/数据库存在版本漂移（P1）
- **证据**：
  - `docs/status/CURRENT_PROJECT_STATE.md §0-J` 记录迁移 head=`0034_workflow_engine`、64 表、236 操作 / 199 paths、50 页面；
  - 本次实测：**head=`0035_execution_control`、69 表、244 操作 / 206 唯一路径、61 页面文件 / 68 前端路由**；
  - 主库 `api_endpoints` 当前 185 行（上次启动快照），低于当前 244 操作。
- **影响**：沿用旧数字会误判系统规模、迁移状态与验收基线。
- **建议**：P1 以 `docs/status/evidence/local_ai_p0_*.json` 为准更新状态与验收矩阵；所有文档数字注明取证方式与日期；数据库下次真实启动后核对 `api_endpoints` 是否重扫到 244 操作。

### G-06 缺少统一 AI 能力档案模型（P7）
- **证据**：`capability_catalog` 17 行（available 10 / planned 7）字段为 `kind/runner_key/risk_level/input_contract/...`，没有依赖模型、依赖工具、依赖知识库、模型/能力版本、验证结果、最近调用、性能指标；`POST /api/v1/capabilities/{key}/invoke` 仅 `web_security_runner` 可直连，其余返回 blocked/not_implemented。
- **影响**：界面只能展示“功能标签”，无法证明某项能力真实可用（模型/工具/知识库/测试用例/最近执行/实际结果）。
- **建议**：P7 新增统一能力档案表/服务/API，自动汇聚模型、Agent、工具、知识库、工作流与验证/调用/性能记录；旧表作为攻防能力来源迁移（`MIGRATE`）。

### G-08 AI 开发工作台闭环缺失（P2/P7）
- **证据**：可复用基础件存在（`project_profile/scanner.py`、`execution_control.py`、`workflow_engine.py`、`evidence_service.py`）；缺 LLM 代码生成、修改计划、Diff 展示/确认、备份/应用/测试/回滚闭环及对应 API/表/页面。
- **影响**：无法安全让 AI 修改代码并可回滚。
- **建议**：P2/P7 以“计划 → Diff → 确认 → 备份 → 应用 → 测试 → 回滚”为合同，复用审批/执行控制/证据；每个动作有权限检查、审计与可追溯执行 ID。

### G-09 专业研究能力包不完整且多为 preview/声明（P9）
- **证据**：
  - 蓝方：0 张业务表、0 专用写接口，4 个页面 + 7 个 preview 导航项，页面如实显示“未接入/未回传”；
  - 测试载体中心：4 个预览页面无后端调用；
  - `info_capability_records` 0 行、无采集器；`project_profiles` / `project_source_scans` 0 行；
  - 漏洞研究/逆向工程/金融风控无独立模块代码（仅 `attack_tools` 目录条目）。
- **影响**：旧模块转为专业能力包时仍有空壳页面，不能用 UI 宣称能力已实现。
- **建议**：P9 逐项评估保留/补后端/继续 preview；导航“08 专业研究能力”按真实状态展示（可用/仅界面/未接入）。

### G-10 实时监控/事件模型不统一，缺跨模块 trace_id（P1/P10）
- **证据**：多套事件表并存——`api_calls`(2765)、`audit_log`(13)、`task_events`(29)、`workflow_events`(36)、`worker_events`(0)、`tool_state_events`(0)、`execution_control_events`(64)、`finding_events`(0)；`correlation_id` 仅 HTTP 观测/审计链路；`development-monitor` 为独立 SQLite/独立前端，未接入主后端。
- **影响**：无法在一个任务视图串联“模型请求→Agent 步骤→工具调用→DAG 节点→结果/证据”。
- **建议**：P1/P10 定义统一事件模型与 `trace_id`（贯穿 API/Worker/模型/工具/工作流）；`development-monitor` 明确为开发期辅助工具，只统一字段约定、不混用数据。

### G-11 能力评估中心缺失（P10/P11）
- **证据**：无基准测试、能力成功率、工具调用成功率、DAG 完成率、检索准确度、代码测试通过率、退化分析接口与表；只有原始运行记录可作数据源。
- **影响**：无法持续验证 AI 能力是否真实可用或退化。
- **建议**：P10/P11 在统一能力档案与统一事件上增加指标聚合、基准用例、失败案例与版本比较。

### G-12 隔离执行环境未验证（P10）
- **证据**：`backend/core/config.py` 中 `ENABLE_ISOLATED_EXECUTION` 默认 `false`；现有本地 Worker + 受监督子进程；无 Docker/VM 隔离实测；无浏览器自动化执行环境接入。
- **影响**：AI 自主执行的隔离边界不足。
- **建议**：P10 真实验证 Docker/VM 隔离、Python/Node/浏览器环境；无环境时如实 `BLOCKED`，不伪造通过。

### G-13 Windows 本地部署/升级/备份恢复脚本缺失（P12）
- **证据**：`scripts/` 只有 `start_cloud.sh`（云容器启动）与审计/探针脚本；`backend/db/migrate.py` 有迁移自动备份与 verify；无 Windows 一键安装/启动/诊断/升级/恢复脚本（`scripts/audit/run_vitest_serial.ps1` 仅为测试辅助）。
- **影响**：无法满足“Windows 本地部署交付”验收。
- **建议**：P12 补 Windows 本地部署、启动、诊断、备份、升级、恢复脚本与验收文档。

### G-19 前端 10 个无后端调用页面 / 12 个 preview 导航项 / 1 个未引用页面（P2）
- **证据**：
  - 无后端调用页面：`BlockchainWalletPage`、`CarrierHtmlPreviewPage`、`CarrierRecordsPage`、`CarrierSessionsPage`、`DefenseIntelligencePage`、`LinkSimulationPage`、`OptimizationCenterPage`、`SettingsPage`、`TestApplicationFactoryPage`、`VulnerabilityAnalysisPage`；
  - 导航 `preview: true` 12 项（载体 4 + 软件档案 1 + 蓝方 7）；
  - 未被引用的页面：`frontend/src/pages/TestApplicationFactoryPage.tsx`；
  - 34 个页面含“未实现/未接入/占位/未构建/未回传/演示数据/模拟数据/仅界面预览”等标记。
- **影响**：页面看似存在但无真实数据；新导航必须如实标注状态，不能把 preview 页包装为已完成能力。
- **建议**：P2 导航重构为 11 个 AI 控制中心区；旧 preview 页归入专业研究能力并如实标注；不伪造数据。

---

## 3. P2 级缺口（4 项）

### G-16 数据库存在无 ORM 模型的 `network_evidence` 表（P1）
- **证据**：69 实际表 vs 67 ORM 表；`network_evidence`（17 列、0 行）仅出现在 `0001_baseline_core.py`，无 ORM 类；其余表无缺表/列差异（`column_mismatches=0`）。
- **影响**：模型与实际结构出现旁路，后续迁移/清理易漏。
- **建议**：P1 确认保留（补 ORM 模型与迁移）还是归档（单独迁移 drop，需备份与用户确认）。

### G-17 根目录 13 个钱包裸 SQL 未纳入 Alembic 且表不存在于当前库（P1/P12）
- **证据**：`migrations/*.sql` 13 个文件，声明的表全部不在当前 69 表中，Alembic 链不含它们。
- **影响**：存在两套迁移来源，容易误执行/误判数据库状态。
- **建议**：用户确认后归档或正式退役；迁移入口统一 `backend/db/migrate.py`（P12 纳入部署脚本）。

### G-18 仓库根目录遗留历史文件与大量本地运行产物（P1 卫生清理）
- **证据**：
  - Git 跟踪的根目录遗留 9 个：`image.png`(389 KB)、`full_rename.py`、`rename_project.py`、`项目最终效果全说明.md`、`红方实时内容呈现系统md`、4 个 token/session 文件；
  - 磁盘未跟踪运行产物：`test_database.db` 3.98 MB + **27 个备份 58.00 MB**、**36 个根日志 0.36 MB**、`backend/venv` 85.38 MB、`frontend/node_modules` 191.48 MB、`development-monitor/.venv` 27.50 MB、`var/` 9.04 MB。
- **影响**：污染仓库入口，增加误提交与磁盘占用风险。
- **建议**：P1 把仍有价值的根文档归档进 `docs/_archive/`，其余经确认后清理；运行产物保持忽略并定期清理（P0 未删除）。

### G-20 多个已实现子系统的业务表在主库为空（需初始化策略而非造数）
- **证据**：0 行表包括 `task_queue`、`workers`、`execution_nodes`、`worker_events`、`execution_node_events`、`tool_state_events`、`tool_health_checks`、`findings`、`finding_events`、`credentials`、`project_memberships`、`project_profiles`、`project_source_scans`、`workflow_approvals`、`info_capability_records`。
- **影响**：接口真实但缺初始业务数据/配置，页面可能为空态；不能用演示数据填充冒充完成。
- **建议**：各阶段验收用真实操作产生数据并留存证据；初始化只创建必要配置/权限，不预置假记录。

---

## 4. 缺口闭合的验收钩子（P1 起）

1. 每个阶段必须在 `docs/status/` 产出对应验收记录并同步本清单状态（不得把 `IMPLEMENTED` 写成 `VERIFIED` / `INTEGRATED`）。
2. 涉及数据模型/迁移的缺口，必须给出迁移文件、回滚策略与数据库副本验证结果。
3. 涉及安全/卫生的缺口（G-14/G-15/G-16/G-17/G-18），任何删除/历史改写/索引清理必须经用户确认后执行。
4. 涉及 AI 核心能力的缺口（G-03~G-08、G-11），没有真实接口/真实数据/前端呈现/自动化测试/关键路径证明前，只能标记“设计完成”或 `IMPLEMENTED`，不能标 `VERIFIED`/`INTEGRATED`。

完整逐项 JSON 见 `docs/status/evidence/local_ai_p0_gap_list.json`。

---

## 5. P1 处理状态（2026-12-26，`TASK-LOCAL-AI-P1-001` 追加；P0 正文与证据 JSON 保持原样不改）

> 状态口径：`CLOSED_IN_P1` = 该缺口在 P1 要求范围内已通过文档/决策闭合（不代表后续阶段功能已实现）；`DECIDED_PENDING_CONFIRM` = P1 已选方案/出清单，实施或删除类操作待用户确认；`DEFERRED_TO_Pn` = 归属后续阶段，P1 只给合同/设计，未实现。P0 原始分类/严重度/阶段总数（P0 6 / P1 10 / P2 4；20 项）保持不变。

| 缺口 | P0 严重度 | P0 目标阶段 | P1 处理结果 | P1 状态 | 证据/落盘 |
|---|---|---|---|---|---|
| G-01 产品定义文档入口红蓝主导 | P1 | P1 | README、docs/README、PROJECT_ARCHITECTURE、PROJECT_DESCRIPTION、CURRENT_PROJECT_STATE、NEXT_DEVELOPMENT_ROADMAP、前端 IA 已统一为 Local AI Development & Research Platform；旧红蓝归入 08 专业研究能力（保留未删）；`backend/main.py` 标题/`package.json`/前端旧导航代码按 P1 边界留待 P2 | `CLOSED_IN_P1`（文档/定位；代码入口 P2） | README.md、docs/architecture/PROJECT_*.md、LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md、ADR-001、P2 计划 |
| G-02 状态文档与代码/DB 漂移 | P1 | P1 | `CURRENT_PROJECT_STATE.md` 按 0035_execution_control / 69 表 / 67 ORM / 244 操作 / 206 路径 / 68 路由 / 61 页面 / 62 导航 / 200 调用 重写；旧快照数字标过期；关键数字注明日期/证据/验证方法；`DATABASE_SCHEMA.md` 顶部加基线提示；`api_endpoints` 185 旧快照留待下次真实启动重扫核对 | `CLOSED_IN_P1` | CURRENT_PROJECT_STATE.md §2–§3、LOCAL_AI_P1_BASELINE.md、local_ai_p0_*.json |
| G-03 本地模型中心/Provider 缺失 | P0 | P3/P4 | P1 只定义 D02/D03 领域实体/表/API/存储/Secret 边界与阶段合同；不实现 GGUF/llama.cpp、不建空表/假接口 | `DEFERRED_TO_P3_P4` | LOCAL_AI_DOMAIN_MODEL.md、DATABASE_DESIGN §3.2–§3.3、API_CONTRACT §7、ADR-008/009 |
| G-04 Agent 引擎/Orchestrator 缺失 | P0 | P5 | P1 只定义 D04 实体/绑定/权限公式/运行时链路/API 合同；不实现 Agent/Orchestrator | `DEFERRED_TO_P5` | DOMAIN_MODEL D04、PLATFORM_ARCHITECTURE §4、PERMISSION_MATRIX、API_CONTRACT §7 |
| G-05 DAG 工作流能力不足 | P0 | P6 | 保留现有 4 节点引擎与旧行为；P1 定义 P6 扩展边界与 ADR-005（不重写、不提前改代码/表） | `DEFERRED_TO_P6` | ADR-005、PLATFORM_ARCHITECTURE、MASTER_PLAN P6、WORKFLOW_ENGINE_ARCHITECTURE.md（现状保留） |
| G-06 统一能力档案缺失 | P1 | P7 | P1 定义 `CapabilityProfile` 唯一事实来源、旧 `capability_catalog` → legacy 来源迁移映射与 ADR-006；P1 不建表/不迁移数据 | `DEFERRED_TO_P7` | ADR-006、DOMAIN_MODEL D06、DATABASE_DESIGN §3.5、API_CONTRACT §7 |
| G-07 知识库/向量索引缺失 | P0 | P8 | P1 定义 D07 实体/表/存储边界（不入 Git）/API/ADR-009；不实现知识库/Embedding/向量索引 | `DEFERRED_TO_P8` | DOMAIN_MODEL D07、DATABASE_DESIGN §3.7、API_CONTRACT §7、ADR-009 |
| G-08 AI 开发工作台闭环缺失 | P2 | P2/P7 | P1 定义导航 07（P2 壳）与 P7 闭环合同：计划→Diff→确认→备份→应用→测试→回滚，复用项目画像/审批/执行控制/证据；未实现代码 | `DEFERRED_TO_P2_P7` | FRONTEND_INFORMATION_ARCHITECTURE 07、MASTER_PLAN P7、ADR-003/011 |
| G-09 专业研究能力包不完整 | P1 | P9 | P1 确定旧专业能力包化（ADR-011）、08 区现状/目标状态与 P9 整理范围；未删除/未改旧代码；preview 保持如实 | `DEFERRED_TO_P9`（P2 先导航归位） | ADR-011、FRONTEND IA 08/旧 IA 现状、MASTER_PLAN P9 |
| G-10 统一事件模型/跨模块 trace_id 缺失 | P1 | P1/P10 | P1 交付统一 Event Envelope（22 字段）、21 类事件、trace/span 规则、旧 8 表兼容字段、脱敏规则与 ADR-007；P10 才实现事件生产/查询 | `CLOSED_IN_P1`（合同）；实现 `DEFERRED_TO_P10` | LOCAL_AI_EVENT_CONTRACT.md、ADR-007、PLATFORM_ARCHITECTURE §4 |
| G-11 能力评估中心缺失 | P1 | P10/P11 | P1 定义 D11 评估实体/表/API 合同与阶段；不建表/不实现评估 | `DEFERRED_TO_P10_P11` | DOMAIN_MODEL D11、DATABASE_DESIGN §3.11、API_CONTRACT §7、MASTER_PLAN P10/P11 |
| G-12 隔离执行环境未验证 | P1 | P10 | P1 记录 `ENABLE_ISOLATED_EXECUTION=false` 未验证事实；当前能力/页面标 `UNAVAILABLE`；P10 才做真实隔离/Python/Node/浏览器验证，禁止伪造通过 | `DEFERRED_TO_P10`（未验证状态如实登记） | CURRENT_PROJECT_STATE §5、PLATFORM_ARCHITECTURE、MASTER_PLAN P10、GAP 原文证据 |
| G-13 Windows 部署/升级/备份恢复缺失 | P1 | P12 | P1 定义 P12 范围/验收（安装/诊断/升级/备份/恢复/首次密钥向导）+ 安全手册本地配置迁移规划；未写部署脚本 | `DEFERRED_TO_P12` | MASTER_PLAN P12、ROADMAP P12、SECURITY_HYGIENE_RUNBOOK §5 |
| G-14 Git 跟踪 node_modules/构建产物 | P0 | P1（卫生） | P1 只读核对并输出风险报告、`.gitignore` 规则检查与建议规则、Git 索引清理操作手册（§3/§6）；P1 不修改 `.gitignore`、不执行 `git rm --cached`、不删本地文件；待用户确认（H-03） | `DECIDED_PENDING_CONFIRM`（未清理） | SECURITY_HYGIENE_RUNBOOK §1/§3/§6/§7、ADR-016、local_ai_p0_repo_hygiene.json |
| G-15 Git 跟踪疑似 JWT/Session/弱 SECRET_KEY/脚本硬编码凭据 | P0 | P1（安全） | P1 只读核对（未读/未输出明文）并输出风险报告、凭据轮换手册（SECRET_KEY/账号令牌/4 个 token/session 文件处置/`smoke_live_api.py` 改法）、Git 历史清理手册；P1 未轮换/未删文件/未改代码/未清历史；待用户确认（H-01/H-02/H-04/H-05） | `DECIDED_PENDING_CONFIRM`（未轮换/未清理） | SECURITY_HYGIENE_RUNBOOK §1/§4/§6/§7、ADR-008/016、ADR-016 证据 |
| G-16 `network_evidence` 无 ORM | P2 | P1 | P1 决策方案 A：P2 补 `NetworkEvidence` ORM 映射，无需新迁移（表已在 0001 创建；当前 0 行/17 列）；未改 `models.py`、未删表；若用户选择删除需另立迁移/备份/确认 | `DECIDED_PENDING_CONFIRM`（方案 A；P2 实施） | DATABASE_DESIGN §8、ADR-013、LOCAL_AI_P1_BASELINE.md |
| G-17 13 个裸 SQL 未纳管 | P2 | P1/P12 | P1 完成 13 文件逐文件清单（表/用途/风险/处置建议）写入数据库设计 §9 + ADR-014；原位保留、不执行、不删除、不移动；建议待用户确认后归档 `docs/_archive/legacy-wallet-sql/` | `DECIDED_PENDING_CONFIRM`（未归档/未执行） | DATABASE_DESIGN §9、ADR-014、SECURITY_HYGIENE_RUNBOOK §1/§7 |
| G-18 根目录遗留文件/运行产物 | P2 | P1 卫生清理 | P1 列出根目录遗留与运行产物清单（runbook §1/R-05）并给归档/清理建议；P1 未删除/未移动任何文件（根文档/备份/日志/venv/node_modules/var/evidence 全部保留）；待用户确认 | `DECIDED_PENDING_CONFIRM`（未清理） | SECURITY_HYGIENE_RUNBOOK §1/§6/§7、ADR-016、local_ai_p0_repo_hygiene.json |
| G-19 前端无后端页面/preview/未引用页 | P1 | P2 | P1 在目标 IA 中逐项标注状态与 P2 处理约束（10 无后端调用页面/12 preview/1 未引用页保持现状不删除、不包装为 READY）；P1 不改前端代码 | `DEFERRED_TO_P2` | LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md §3–§4、旧 IA 现状说明、CURRENT_PROJECT_STATE §5 |
| G-20 已实现子系统业务表主库空行 | P2 | P6/P7/P10 等 | P1 在状态/数据库设计中记录空表事实与初始化策略（用真实操作/真实配置产生数据，不预置假数据/不造演示数据）；P1 不写库不造数 | `DEFERRED_TO_PHASES`（无假数据策略已记录） | CURRENT_PROJECT_STATE §4–§5、DATABASE_DESIGN §4/§10、MASTER_PLAN §4.1 |

**P1 统计**：20 项全部登记 P1 处理状态；P1 文档/合同范围闭合的缺口：G-01（文档/定位，代码入口 P2）、G-02、G-10（合同）；方案/清单已定待用户确认：G-14、G-15、G-16、G-17、G-18；归属后续阶段：G-03、G-04、G-05、G-06、G-07、G-08、G-09、G-11、G-12、G-13、G-19、G-20。P0 原始 20 项与严重度统计不变；P1 不执行未确认的清理/轮换/删除，也不提前实现后续阶段能力。

（P1 状态表结束）

---

## 6. P2 处理状态（2026-12-26，`TASK-LOCAL-AI-P2-001` 追加；P0 正文/证据与 P1 状态表保持原样不改）

> 口径：`CLOSED_IN_P2` = 在 P2 前端信息架构范围内闭合；`PARTIAL_P2` = P2 完成本阶段部分，剩余受阶段边界/后端禁改约束；`PENDING_ADMIN` = 需管理员明确授权/确认，P2 未执行；`DEFERRED_TO_Pn` = 继续归属后续阶段（P2 只建入口/不伪造能力）。P0 原始 20 项分类与严重度统计不变。

| 缺口 | P0 严重度 | P0 目标阶段 | P2 处理结果 | P2 状态 | 证据 |
|---|---|---|---|---|---|
| G-01 产品定义文档入口红蓝主导 | P1 | P1 | P2 完成前端产品入口与信息架构：登录页/全局布局/默认标题 `Local AI Development & Research Platform`、12 一级导航、专业研究归位 09；`index.html` 标题与系统设置页可见品牌已改；`backend/main.py` 标题与 `package.json` 包名属后端/包元数据，P2 按“禁止改后端”边界未动（不影响前端入口） | `PARTIAL_P2`（前端入口已统一；后端标题未授权） | `LOCAL_AI_P2_BASELINE.md`、`LOCAL_AI_P2_MIGRATION_REPORT.md`、前端代码 |
| G-02 状态文档与代码/DB 漂移 | P1 | P1 | 更新 `CURRENT_PROJECT_STATE.md`（P2 状态/新 IA 数字/证据）、执行台账、路线/总计划/文档索引；P2 数字以审计 JSON 与测试证据为准；`docs/api/` 旧快照未重生成（非 P2 范围，继续标旧快照） | `CLOSED_IN_P2`（状态同步；API 旧快照另行刷新） | `LOCAL_AI_P2_ACCEPTANCE_REPORT.md`、`local_ai_p2_frontend_audit.json` |
| G-03 本地模型中心/Provider 缺失 | P0 | P3/P4 | P2 仅建立 `/models`、`/providers` 的 `INTERFACE_ONLY` 总览与 `PLANNED` 子页入口；无模型加载/Provider 调用引擎，AI 总览相关计数显示“尚未接入”；后端/表/API 未改 | `DEFERRED_TO_P3_P4`（入口已建，能力未实现） | `LOCAL_AI_P2_PAGE_INVENTORY.md`、`LOCAL_AI_P2_API_MAPPING.md` |
| G-04 Agent 引擎/Orchestrator 缺失 | P0 | P5 | P2 仅建立 `/agents` 的 `INTERFACE_ONLY` 总览与 `PLANNED` 子页；未实现 Agent/Orchestrator、不提供可用创建/发布/执行按钮 | `DEFERRED_TO_P5`（入口已建） | `LOCAL_AI_P2_API_MAPPING.md`、审计 `planned_with_ops=[]` |
| G-05 DAG 工作流能力不足 | P0 | P6 | P2 保留现有 4 节点引擎与旧真实页面，归入 `/workflows`；新增节点目录调用真实 `GET /workflows/node-types`，明确当前 4 类 vs 未来 `PLANNED · 尚未支持执行`；未重写 Workflow Engine | `DEFERRED_TO_P6`（导航/节点目录完成） | `LOCAL_AI_P2_MIGRATION_REPORT.md`、`p2Pages.test.tsx` |
| G-06 统一能力档案缺失 | P1 | P7 | P2 建立 `/capabilities` 中心入口，保留真实工具注册/生命周期/能力目录；能力组合/依赖/验证 5 页 `PLANNED`，未建统一能力档案后端/表 | `DEFERRED_TO_P7`（入口已建） | `LOCAL_AI_P2_ROUTE_INVENTORY.md`、`LOCAL_AI_P2_API_MAPPING.md` |
| G-07 知识库/向量索引缺失 | P0 | P8 | P2 仅建立 `/knowledge` 的 `INTERFACE_ONLY` 总览与 `PLANNED` 子页；未实现向量库/Embedding/RAG/后端表/API | `DEFERRED_TO_P8`（入口已建） | `LOCAL_AI_P2_API_MAPPING.md` |
| G-08 AI 开发工作台闭环缺失 | P2 | P2/P7 | P2 建立 `/ai-workbench` 信息架构并整合真实项目/任务/项目画像/仓库分析入口；代码生成/修改/对话/Agent 协作/对比等 9 页 `PLANNED`；未实现闭环 | `DEFERRED_TO_P7`（P2 导航/真实入口整合完成） | `LOCAL_AI_P2_MIGRATION_REPORT.md`、`p2Pages.test.tsx` |
| G-09 专业研究能力包不完整 | P1 | P9 | P2 按 9 个研究分类归位全部 55 个研究页面（44 旧页面复用/重定向，含蓝方 8 只读预览、靶场、漏洞、风控等）；未删除旧页、未改旧 API/业务；能力包整理仍 P9 | `PARTIAL_P2`（导航归位完成；能力包整理 P9） | `LOCAL_AI_P2_MIGRATION_REPORT.md` §3 |
| G-10 统一事件模型/跨模块 trace_id 缺失 | P1 | P1/P10 | P2 未实现统一事件/trace；总览“最近执行记录”复用真实 `GET /events` 既有数据，不伪造新事件模型 | `DEFERRED_TO_P10` | `AiOverviewPage.tsx`、`LOCAL_AI_P2_API_MAPPING.md` |
| G-11 能力评估中心缺失 | P1 | P10/P11 | P2 仅建立 `/evaluations` 的 `INTERFACE_ONLY` 总览与 8 个 `PLANNED` 子页；无评估执行引擎/表/API | `DEFERRED_TO_P10_P11`（入口已建） | `LOCAL_AI_P2_API_MAPPING.md` |
| G-12 隔离执行环境未验证 | P1 | P10 | P2 保持 `/execution/sandbox` 为 `PLANNED`；不声称隔离执行已验证；既有执行控制/审批/环境真实页面原样保留 | `DEFERRED_TO_P10` | `LOCAL_AI_P2_ROUTE_INVENTORY.md` |
| G-13 Windows 部署/升级/备份恢复缺失 | P1 | P12 | P2 不涉及部署脚本/安装器/备份恢复；未修改 | `DEFERRED_TO_P12` | 不变 |
| G-14 Git 跟踪 node_modules/构建产物 | P0 | P1（卫生） | P2 未执行 `git rm --cached`/`.gitignore` 修改/清理；待管理员确认 H-03 | `PENDING_ADMIN` | 审计边界、`LOCAL_AI_P2_ACCEPTANCE_REPORT.md` |
| G-15 Git 跟踪疑似凭据/弱密钥/历史 | P0 | P1（安全） | P2 未轮换 `SECRET_KEY`/账号令牌、未清 Git 历史、未改 `smoke_live_api.py`、未删除 token/session 文件；Provider 凭据页面仅脱敏只读；待管理员确认 H-01/H-02/H-04/H-05 | `PENDING_ADMIN` | 审计边界、`p2Pages.test.tsx` 凭据脱敏用例 |
| G-16 `network_evidence` 无 ORM | P2 | P1 | P1 方案 A 原计划 P2 补 ORM，但 P2 任务书 §2.3/§八 要求不擅自修改后端且业务后端零修改；P2 实测 `backend/` diff 为空，未补 `NetworkEvidence` ORM、未新增迁移、未删表。需管理员明确授权后端改动后再实施 | `PENDING_ADMIN`（P2 未实施，保持 P1 方案记录） | `LOCAL_AI_P2_BASELINE.md` §4、审计检查 13/15 |
| G-17 13 个裸 SQL 未纳管 | P2 | P1/P12 | 原位保留，未执行/未移动/未删除；待管理员确认归档到 `docs/_archive/legacy-wallet-sql/` | `PENDING_ADMIN` | 审计 `migrations_untracked=[]`、不变 |
| G-18 根目录遗留文件/运行产物 | P2 | P1 卫生清理 | P2 只新增 P2 文档/脚本/证据，不改/不删旧根目录文件/日志/备份/依赖；待管理员确认清理 | `PENDING_ADMIN` | 审计 `git status`、不变 |
| G-19 前端无后端页面/preview/未引用页 | P1 | P2 | P2 完成全量页面能力登记：170 条（169 受保护 + `/login`）；无缺失组件、无孤儿页面文件；旧 `TestApplicationFactoryPage` 登记为 INTERFACE_ONLY；`SettingsPage` 归 `/system/settings`（PARTIAL、仅真实 GET `/health`、`allowOperations=false`）；蓝方只读预览按 INTERFACE_ONLY 如实登记（7 个 BlueTeamAreaPage 仅 GET 例外）；旧文件不删除 | `CLOSED_IN_P2` | 审计检查 4/5/8/9、`LOCAL_AI_P2_PAGE_INVENTORY.md` |
| G-20 已实现子系统业务表主库空行 | P2 | P6/P7/P10 等 | P2 不写库、不预置演示数据；总览与真实页面按真实 API 显示 0/空状态/“尚未接入”；未新增表/迁移 | `DEFERRED_TO_PHASES`（无假数据策略在 P2 前端继续执行） | `p2Pages.test.tsx`、审计 DB 哈希一致 |

**P2 统计**：20 项全部追加 P2 状态；P2 范围内闭合 `CLOSED_IN_P2`：G-02、G-19；P2 部分完成 `PARTIAL_P2`：G-01（前端入口完成，后端标题未授权）、G-09（导航归位完成，整理 P9）；`PENDING_ADMIN`：G-14、G-15、G-16、G-17、G-18；继续归属后续阶段：G-03、G-04、G-05、G-06、G-07、G-08、G-10、G-11、G-12、G-13、G-20。P0 原始 20 项与严重度统计不变。

（P2 状态表结束）

---

## 7. P3-A 处理状态（2026-12-26，`TASK-LOCAL-AI-P3-001` 追加；P0 正文/证据与 P1/P2 状态表保持原样不改）

> 口径：`PARTIAL_P3A` = P3-A 完成模型中心逻辑实现并通过逻辑/安全/回归测试，但真实 llama.cpp/GGUF 运行未验证（`RUNTIME_NOT_TESTED`）；`CLOSED_IN_P3A` = 在本阶段范围内闭合；`DEFERRED_TO_P3_LATER` = 留待真实运行环境执行；`PENDING_ADMIN` = 需管理员确认，P3-A 未执行。

| 缺口 | P0 严重度 | P0 目标阶段 | P3-A 处理结果 | P3-A 状态 | 证据 |
|---|---|---|---|---|---|
| G-03 本地模型中心/Provider 缺失 | P0 | P3/P4 | 模型部分：完成 5 表 ORM/0036 迁移（主库未迁移）、受控存储、正式 `LlamaCppRuntimeAdapter`、生命周期服务、23 个 `/api/v1/models*` 端点、`/models` 9 页真实 API 接入（`PARTIAL`）；真实 GGUF 加载/推理 POC `NOT_RUN`（Windows 无 llama.cpp/GGUF/GPU + 边界禁止真实推理），`RUNTIME_NOT_TESTED`。Provider 部分未实现，保持 P4 | `PARTIAL_P3A`（模型逻辑实现；真实运行未验证；Provider deferred P4） | `LOCAL_AI_P3_ACCEPTANCE.md`、`LOCAL_AI_P3_RUNTIME_POC.md`、`local_ai_p3_verification.json`、`local_ai_p3_runtime_poc.json` |
| G-02 状态文档与代码/DB 漂移 | P1 | P1 | 更新 `CURRENT_PROJECT_STATE.md`、执行台账、路线/总计划、docs/README、P3 8 份文档 + 模型架构文档 + 3 份 P3 证据 JSON；主库未迁移 0036 事实在文档/证据中明示；P3 数字以 `local_ai_p3_verification.json` 实测为准 | `CLOSED_IN_P3A`（状态同步；旧 `docs/api/` 快照未重生成） | `LOCAL_AI_P3_ACCEPTANCE.md`、`local_ai_p3_verification.json` |
| G-14 Git 跟踪 node_modules/构建产物 | P0 | P1（卫生） | 仅在 `.gitignore` 追加 `*.gguf`/`*.gguf.*`/`*.ggml`/`*.bin.gguf`（模型权重防误入）；未执行 `git rm --cached`/历史清理/旧 index 清理；提交前核查不含 node_modules/dist/db/log/venv | `PARTIAL_P3A`（仅模型权重忽略规则；历史卫生仍 `PENDING_ADMIN`） | `.gitignore`、`LOCAL_AI_P3_ACCEPTANCE.md` §Git 提交检查 |
| G-15 Git 跟踪疑似凭据/弱密钥/历史 | P0 | P1（安全） | P3-A 未轮换 `SECRET_KEY`/账号令牌、未清 Git 历史、未改 `smoke_live_api.py`、未删除 token/session 文件；模型凭证未新增任何 Secret 存储（P3 无 Provider Secret） | `PENDING_ADMIN` | `LOCAL_AI_P3_ACCEPTANCE.md` |
| G-16 `network_evidence` 无 ORM | P2 | P1 | 未补 ORM、未删表、未改表；0036 迁移测试断言 `network_evidence` 保持存在且 0 行 | `PENDING_ADMIN`（未改） | `test_local_ai_p3_migrations.py` |
| G-17 13 个裸 SQL 未纳管 | P2 | P1/P12 | 原位保留，未执行/移动/删除 | `PENDING_ADMIN`（未改） | 不变 |
| G-18 根目录遗留文件/运行产物 | P2 | P1 卫生清理 | 未清理旧日志/DB 备份/依赖/遗留文件；P3 仅新增明确文件；`*.db`/`*.log` 等忽略不提交 | `PENDING_ADMIN`（未改） | `LOCAL_AI_P3_ACCEPTANCE.md` |
| G-20 已实现子系统业务表主库空行 | P2 | P6/P7/P10 等 | 主库未迁移/未写入模型表；P3 测试全部使用临时库/临时存储目录与合成数据，不造真实模型/测试记录 | `DEFERRED_TO_PHASES`（无假数据继续执行） | `local_ai_p3_verification.json`（主库 SHA 不变） |

**P3-A 统计**：仅更新与本阶段直接相关的缺口状态：G-03 `PARTIAL_P3A`（模型部分逻辑完成、真实运行未验证、Provider P4）、G-02 `CLOSED_IN_P3A`、G-14 `PARTIAL_P3A`（仅 `*.gguf` 忽略）；G-15/G-16/G-17/G-18 保持 `PENDING_ADMIN`；G-20 保持 `DEFERRED_TO_PHASES`；其余缺口状态不变。P0 原始 20 项与严重度统计、P1/P2 状态表不变。

（P3-A 状态表结束）