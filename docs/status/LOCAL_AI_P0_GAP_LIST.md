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