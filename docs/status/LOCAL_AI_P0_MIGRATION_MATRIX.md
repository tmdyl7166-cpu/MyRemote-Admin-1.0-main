# LOCAL_AI P0 新旧模块映射矩阵（Migration Matrix）

- 任务编号：`TASK-LOCAL-AI-P0-001`
- 日期：2026-12-26
- 机器可读证据：`docs/status/evidence/local_ai_p0_migration_matrix.json`（36 行，全部旧模块分类均在六类枚举内）
- 关联：`LOCAL_AI_P0_MODULE_INVENTORY.md`（41 项能力状态） / `LOCAL_AI_P0_GAP_LIST.md`

## 1. 分类定义与统计

| 分类 | 含义 | 数量 |
|---|---|---:|
| `KEEP` | 直接保留并继续作为新平台底座 | 4 |
| `EXTEND` | 在现有真实实现上扩展为新平台核心能力 | 16 |
| `MIGRATE` | 迁移到新领域模型/新入口，旧实现不直接承载新概念 | 3 |
| `MERGE` | 与重复模块合并 | **0** |
| `RETIRE` | 迁移/确认完成后退役（P0 不删除） | 1 |
| `ISOLATE` | 保留为独立专业能力包，不再主导航/首页/权限模型 | 12 |
| **旧模块合计** | | **36** |

- **MERGE = 0 的说明**：本轮没有“两个已存在且重复、可立即合并”的模块。潜在重复点 `capability_catalog` 与 `attack_tools` / 15 态生命周期的合并评估放到 P7 建设统一能力档案时进行，因此 `capability_catalog` 暂记 `MIGRATE`，不虚构合并项。
- **NEW（5 项，不计入上表）**：当前不存在、需从零建设的 AI 核心能力——本地模型中心、AI Provider 调用层、Agent 引擎、知识库与向量索引、能力评估中心。它们列在 `LOCAL_AI_P0_GAP_LIST.md` 与 `local_ai_p0_module_inventory.json` 中，`action=NEW`。
- **P0 不删除任何旧模块**：所有 `ISOLATE` / `RETIRE` 仅代表 P1 之后的迁移方向；本阶段未改代码、未删表、未改数据库。

---

## 2. 旧模块 → 新平台映射表（36 行）

| # | 旧模块 | 分类 | 目标平台区域 | 阶段 | 依据摘要 |
|---|---|---|---|---|---|
| 1 | 审批流程 / 策略引擎 / 攻防模式 | **KEEP** | 安全治理与审批（保留） | P5/P7 | 策略评估、任务审批、工作流审批、攻防模式与平台限制（维护只读）均已落地并有多组测试 |
| 2 | 凭据管理 | **KEEP** | 11 系统管理中心 / Provider 密钥 | P4/P7 | 凭据登记、启停、轮换、可用性接口与测试存在 |
| 3 | 证据中心与哈希校验 | **KEEP** | 09/10 证据与可追溯 | P10 | 证据落盘、双 SHA-256、完整性验证与下载接口存在 |
| 4 | 前端外壳（布局 / 路由守卫 / AntD 组件 / HTTP 封装） | **KEEP** | 前端外壳（复用） | P2 | AdminLayout、AuthContext、apiRequest 封装、通用组件与 61 个页面文件存在 |
| 5 | AI 开发工作台（自然语言开发 / 代码生成 / Diff / 测试 / 回滚） | **EXTEND** | 07 AI 开发工作台 | P2/P7 | 仅有可复用的基础件：项目静态扫描、工具执行、执行控制/预算、证据、工作流与审批 |
| 6 | 用户认证 / RBAC / 项目成员与隔离 | **EXTEND** | API Gateway / Auth / RBAC + Agent 权限 | P1/P5 | JWT 登录、角色-权限码、项目成员关系、AuthzContext.require 与写闸门均已落地并有 403/隔离测试 |
| 7 | Developer Center（API 注册 / 调用观测 / 审计） | **EXTEND** | 01 AI 系统总览 + Observability | P2/P10 | FastAPI 路由快照、api_calls 观测、audit_log、模块统计与 403 守卫均已实现 |
| 8 | 统一发现项（Findings / FindingEvents） | **EXTEND** | 10 能力评估中心 / 研究结果 | P10/P11 | 发现项模型、服务、处置/事件接口与测试已落地 |
| 9 | 执行与实验环境（本地运行环境 / 隔离测试 / 浏览器自动化） | **EXTEND** | 09 执行与实验环境 | P10 | 本机 Worker、受监督子进程与取消/超时已落地 |
| 10 | 项目管理与项目范围授权 | **EXTEND** | 多项目统一调度与隔离 | P1 | 项目 CRUD、项目授权/撤销、项目作用域筛选已落地 |
| 11 | 项目扫描 / 项目画像 / 源码静态识别（PI-001） | **EXTEND** | 项目知识库 / AI 开发工作台输入 | P8/P7 | 只读 Git/目录扫描、12 类技术栈识别、依赖/入口/模块/风险静态扫描与证据留存已实现 |
| 12 | 报告中心 | **EXTEND** | 10 能力评估中心 / 成果输出 | P10/P11 | 报告生成、完整性自检、Markdown/HTML 下载已实现 |
| 13 | 任务队列 / Worker / 执行节点 / 外部 worker-agent | **EXTEND** | 09 执行与实验环境 / Worker 基础设施 | P10 | 持久化队列（CAS 领取、租约、代次栅栏、能力匹配、死信、取消/重试）、Worker 令牌协议、执行节点台账与独立 worker-agent 部署包已实现 |
| 14 | 工具适配器（HTTP / DNS / TLS / 本机审计 / 外部 CLI） | **EXTEND** | 05 工具与能力中心 / 专业能力执行接口 | P7/P9 | 注册 9 个适配器（内置 Python 5 个 + 外部 CLI/服务 4 个） |
| 15 | 统一工具执行引擎 + 执行控制（预算/进程/取消/超时） | **EXTEND** | 09 执行与实验环境 + Execution Runtime | P10 | 统一 tool_run 引擎（预检→执行→契约校验→证据双 SHA-256→终态）与 0035 三级预算/进程/取消/超时已落地 |
| 16 | 工具生命周期（15 态状态机 + 健康检查） | **EXTEND** | 05 工具与能力中心 | P7 | 15 态状态机、仅 READY 可执行、非法迁移写账本、健康检查与历史均实现 |
| 17 | 工具注册中心（Tool Registry） | **EXTEND** | 05 工具与能力中心 | P7 | attack_tools 台账 39 行（INSTALLED 4 / READY 1 / REGISTERED 34），台账/探测/导入审查接口真实存在 |
| 18 | 统一事件与链路追踪（跨 API/Worker/工作流/工具/模型） | **EXTEND** | 01 AI 系统总览 / Observability & Evaluation | P1/P10 | 多套事件表已有数据，correlation_id 仅在 HTTP/审计链路；缺跨模块 trace_id |
| 19 | Windows 本地部署 / 备份 / 升级 / 恢复 | **EXTEND** | 12 Windows 本地部署交付 | P12 | 有 Alembic 迁移自动备份与 verify、start_cloud.sh、worker-agent Dockerfile；无 Windows 一键安装/恢复脚本 |
| 20 | DAG 工作流引擎（Workflow Engine） | **EXTEND** | 04 DAG 工作流中心（DAG Engine） | P6 | 图校验/拓扑/版本冻结发布/tool 节点/审批挂起恢复/取消超时/幂等/事件真实可用；节点类型仅 4 类，缺条件/并行/动态规划 |
| 21 | 现有能力目录与统一调用（攻方能力） | **MIGRATE** | 05 工具与能力中心（统一能力档案） | P7 | capability_catalog 17 行攻防能力字段，缺 AI 能力档案所需的模型/工具/知识库/验证/性能/版本字段 |
| 22 | 前端导航信息架构（红/蓝/工具/靶场/观察方五区） | **MIGRATE** | 02–11 新导航（替换） | P2 | 5 工作区 + 62 导航项（12 个 preview），需替换为 LOCAL AI CONTROL CENTER 11 区 |
| 23 | 旧红蓝任务领域模型（test_campaigns / test_tasks / attack_tools 等） | **MIGRATE** | 专业研究能力包旧域模型（AI 新领域另建表） | P1/P5 | 旧域表仍被任务/执行器/工具真实使用（test_campaigns 9、test_tasks 3、attack_tools 39…），不能直接塞入 AI 数据 |
| 24 | 蓝方防御工作台 | **ISOLATE** | 08 专业研究能力（当前仅声明） | P9 | 4 个页面 + 12 个 preview 中的 7 项；0 张蓝方表、0 专用写接口 |
| 25 | 测试载体生成中心 | **ISOLATE** | 08 专业研究能力（保留预览） | P9 | 4 个预览页面，无后端表/接口/调用 |
| 26 | 内容匹配（图片/名称相似） | **ISOLATE** | 08 专业研究能力（能力包） | P9 | 任务与命中记录已实现（content_jobs 3 / content_matches 10） |
| 27 | 爬虫与网页研究 | **ISOLATE** | 08 专业研究能力（能力包） | P9 | 爬取/提取/策略/robots/运行记录与解读已实现并测试（crawl_runs 6） |
| 28 | development-monitor 独立开发监控子项目 | **ISOLATE** | 开发辅助工具（非产品运行监控） | P10（仅事件字段约定） | 独立 FastAPI+WS+SQLite+React 子项目，主后端/前端未引用，数据不进主库 |
| 29 | 出口与证书配置 | **ISOLATE** | 08 专业研究能力（环境配置） | P9 | 出口配置/激活/停用/测试接口已实现（egress_profiles 2） |
| 30 | 远程靶场目标 / 检查 / 授权 | **ISOLATE** | 08/09 专业研究能力与环境 | P9 | 靶场目标/检查/授权与概览已实现（range_targets 3 / range_checks 2） |
| 31 | 红方活动台账 | **ISOLATE** | 08 专业研究能力 | P9 | 活动台账服务、接口与测试存在 |
| 32 | 红方设备测试中心（同意优先） | **ISOLATE** | 08 专业研究能力（红蓝对抗与防御验证） | P9 | 设备登记、显式授权、合成样本任务、事件与证据链已实现 |
| 33 | 红方信息获取能力目录与记录 | **ISOLATE** | 08 专业研究能力 | P9 | 12 类目录与记录结构已实现；info_capability_records 0 行、无采集器 |
| 34 | 目标分析与执行方案（规则驱动） | **ISOLATE** | 08 专业研究能力（能力包） | P9 | 规则驱动方案/执行/解读已实现（analysis_runs 15），不是 LLM 代码分析 |
| 35 | UDA-Manager 外部关联项目 | **ISOLATE** | 外部项目（不参与主构建） | 不纳入 | 主后端无 import、主前端仅状态页文本提及，无集成代码 |
| 36 | 仓库根目录 13 个钱包裸 SQL（未纳管 Alembic） | **RETIRE** | 历史遗留（候选退役） | P1/P12 | 13 个 SQL 声明表均不在 Alembic 链与当前 69 表中；需用户确认后再归档/退役 |

> 每一行的完整 `affected_files` / `affected_tables` / `affected_api` / `gap_to_target` 见 `docs/status/evidence/local_ai_p0_migration_matrix.json`。

---

## 3. 无空白的覆盖说明

- **旧后端路由域全覆盖**：审计到的 30 个 API v1 路由文件（244 操作）均归入上表某个模块的 `evidence.api` 或能力盘点条目；不存在未被分类的旧业务域。
- **旧前端页面/导航全覆盖**：61 个页面中 51 个绑定后端归入对应模块；10 个无后端调用页面归入 `carrier_center` / `blueteam` / `frontend_shell_components` 或缺口 `G-19`（不遗漏、不伪装为已完成）。
- **旧顶层目录全覆盖**：`backend/`、`frontend/`、`worker-agent/`、`scripts/`、`development-monitor/`、`UDA-Manager/`、`migrations/`、`docs/` 均已进入审计；`migrations/` 13 个裸 SQL 单独列 `RETIRE` 候选。
- **新领域 5 项从零建设**：不强行映射到旧模块，避免“把 AI 数据塞旧表”；它们在 `LOCAL_AI_P0_GAP_LIST.md` 的 G-03 / G-04 / G-07 / G-11 及能力盘点 `NOT_EXIST` 条目中。

## 4. 关键边界（P1 起必须遵守）

1. **不新建独立 AI 仓库**：模型、Agent、知识库、DAG、能力档案全部在当前仓库内扩展。
2. **不把 AI 任务写进 `test_tasks`**：`test_campaigns/test_tasks/attack_tools` 保留给专业研究能力包；AI 领域另建模型并建立新旧映射（P1）。
3. **DAG 在既有引擎扩展**：新节点类型/条件/并行/子工作流/重试必须在 `backend/services/workflow_engine.py` 与 `workflow_*` 表上演进，不另建不兼容引擎。
4. **能力档案统一模型**：旧 `capability_catalog` 迁移为统一能力档案的一部分；模型、工具、知识库、Agent、工作流自动进入注册中心，不再手工为每个新功能写监控页。
5. **旧红蓝不再主导航/权限/首页**：`ISOLATE` 项归入“08 专业研究能力”能力包；蓝方/载体仅 preview 的现状保持如实标注。
6. **不可逆操作需确认**：`RETIRE`（13 个裸 SQL）、Git 历史凭据清除、`node_modules` 从索引清理均须用户确认后执行，P0 只给方案不动手。