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
| P2 | 产品入口统一与前端 IA 重构 | `NOT_STARTED` | — | 尚未开始；等待用户确认 P1 验收后进入 |
| P3 | 本地模型中心与模型运行时 | `NOT_STARTED` | — | 尚未开始 |
| P4 | 统一模型 Provider 与模型路由 | `NOT_STARTED` | — | 尚未开始 |
| P5 | Agent 引擎与 Orchestrator | `NOT_STARTED` | — | 尚未开始 |
| P6 | DAG 工作流中心升级 | `NOT_STARTED` | — | 尚未开始 |
| P7 | 工具与能力中心统一 + AI 开发工作台闭环 | `NOT_STARTED` | — | 尚未开始 |
| P8 | 知识库与向量索引 | `NOT_STARTED` | — | 尚未开始 |
| P9 | 专业研究能力包整理 | `NOT_STARTED` | — | 尚未开始 |
| P10 | 执行环境、可观测性与能力评估 | `NOT_STARTED` | — | 尚未开始 |
| P11 | 全平台集成验收 | `NOT_STARTED` | — | 尚未开始 |
| P12 | Windows 本地部署、升级与恢复 | `NOT_STARTED` | — | 尚未开始 |

> 阶段状态不得越级：P2–P12 均为 `NOT_STARTED`；本地模型加载/Provider/Agent/DAG 新节点/知识库/评估/隔离环境/Windows 安装均未在 P1 实现，也未被标记为已实现。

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

## 3. P1 待用户确认事项（§待确认，不阻塞 P1 验收）

- 凭据轮换（`SECRET_KEY`、相关账号/令牌）、Git 索引/历史清理、`smoke_live_api.py` 凭据改写：见 `LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md` §7 H-01～H-06；P1 未执行任何一项。
- `network_evidence` 方案 A（P2 补 ORM，无迁移）请确认；如需改为删除表需另立迁移/备份/回滚。
- 13 个裸 SQL 是否归档到 `docs/_archive/legacy-wallet-sql/`；根目录遗留文件归档/清理；均待确认。
- P1 验收通过后是否批准进入 P2。

## 4. 后续阶段记录规则（从 P2 起）

- 每阶段开始前：重读 `CURRENT_PROJECT_STATE.md`、本 tracker、master plan、对应领域架构合同；若上下文压缩/跨环境，先读真实文件与工具 schema，不凭记忆。
- 每阶段完成后：新增 `LOCAL_AI_P{n}_BASELINE.md`（开始）与 `LOCAL_AI_P{n}_ACCEPTANCE.md`（结束），更新阶段状态表与本文件、master plan、路线、缺口清单、`docs/README.md`，保留旧证据，运行该阶段检查脚本并落 JSON 证据；停下等待用户确认下一阶段。
- 状态防呆：未达到 `VERIFIED` 条件只能写 `IMPLEMENTED`；环境不满足写 `BLOCKED` 并说明原因；禁止把 `PLANNED`/`PREVIEW`/`INTERFACE_ONLY` 写成 `VERIFIED`/READY。

（完）