# 文档目录索引（docs/README）

本目录存放 **Local AI Development & Research Platform（本地 AI 开发与专业研究平台）** 的全部项目文档。仓库根目录仅保留入口 [`README.md`](../README.md) 作为 Markdown 入口；所有新文档按类别落位到 `docs/`，并先在本索引登记。

- 文档索引版本：2.2（2026-12-26，P1-03 重建；`TASK-LOCAL-AI-P2-001` 追加 P2 条目；`TASK-LOCAL-AI-P3-001` P3-A 追加 P3-A 条目与状态说明）
- 当前状态唯一事实来源：[`status/CURRENT_PROJECT_STATE.md`](status/CURRENT_PROJECT_STATE.md)
- 产品定位：**Local AI Development & Research Platform / 本地 AI 开发与专业研究平台**
- 状态口径：能力/页面用 `REAL_IMPLEMENTED` / `PARTIAL` / `INTERFACE_ONLY` / `DISABLED` / `BLOCKED` / `PLANNED`（P1 历史文档保留 `PREVIEW` / `UNAVAILABLE` 旧口径说明）；阶段用 `NOT_STARTED` / `IN_PROGRESS` / `BLOCKED` / `IMPLEMENTED` / `VERIFIED`（仅 P11 可用 `INTEGRATED`）。P2 统一状态为 9 态 `READY/RUNNING/STOPPED/FAILED/DEGRADED/NOT_CONFIGURED/NOT_IMPLEMENTED/PLANNED/PERMISSION_DENIED`。

---

## 0. 推荐阅读顺序

1. **所有角色先读**：根 [`README.md`](../README.md) → [`status/CURRENT_PROJECT_STATE.md`](status/CURRENT_PROJECT_STATE.md)（当前状态唯一事实来源）→ [`planning/NEXT_DEVELOPMENT_ROADMAP.md`](planning/NEXT_DEVELOPMENT_ROADMAP.md)（P0–P12 路线）→ [`planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`](planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md)（总计划/WBS/门禁）。
2. **了解产品与架构**：当前架构 [`architecture/PROJECT_ARCHITECTURE.md`](architecture/PROJECT_ARCHITECTURE.md) → 产品说明 [`architecture/PROJECT_DESCRIPTION.md`](architecture/PROJECT_DESCRIPTION.md) → 目标架构 [`architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md`](architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md) → 领域模型 [`architecture/LOCAL_AI_DOMAIN_MODEL.md`](architecture/LOCAL_AI_DOMAIN_MODEL.md)。
3. **开发新能力前必读**：数据库 [`architecture/LOCAL_AI_DATABASE_DESIGN.md`](architecture/LOCAL_AI_DATABASE_DESIGN.md)、事件 [`architecture/LOCAL_AI_EVENT_CONTRACT.md`](architecture/LOCAL_AI_EVENT_CONTRACT.md)、权限 [`architecture/LOCAL_AI_PERMISSION_MATRIX.md`](architecture/LOCAL_AI_PERMISSION_MATRIX.md)、API [`architecture/LOCAL_AI_API_CONTRACT.md`](architecture/LOCAL_AI_API_CONTRACT.md)、前端 IA [`architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`](architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md)、决策 [`status/LOCAL_AI_P1_DECISION_LOG.md`](status/LOCAL_AI_P1_DECISION_LOG.md)。
4. **追踪阶段/验收**：[`status/LOCAL_AI_EXECUTION_TRACKER.md`](status/LOCAL_AI_EXECUTION_TRACKER.md) → P0 文档 [`status/LOCAL_AI_P0_REPOSITORY_AUDIT.md`](status/LOCAL_AI_P0_REPOSITORY_AUDIT.md)（+ 能力盘点/映射/缺口/验收）→ P1 基线 [`status/LOCAL_AI_P1_BASELINE.md`](status/LOCAL_AI_P1_BASELINE.md) → P1 验收 [`status/LOCAL_AI_P1_ACCEPTANCE.md`](status/LOCAL_AI_P1_ACCEPTANCE.md) → P2 基线 [`status/LOCAL_AI_P2_BASELINE.md`](status/LOCAL_AI_P2_BASELINE.md) → P2 验收 [`status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md`](status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md) → P3 基线/环境 [`status/LOCAL_AI_P3_BASELINE.md`](status/LOCAL_AI_P3_BASELINE.md)、[`status/LOCAL_AI_P3_ENVIRONMENT_AUDIT.md`](status/LOCAL_AI_P3_ENVIRONMENT_AUDIT.md) → P3-A 验收 [`status/LOCAL_AI_P3_ACCEPTANCE.md`](status/LOCAL_AI_P3_ACCEPTANCE.md)（`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`）。
5. **安全/清理操作**：[`status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`](status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md)（方案与待确认手册；P1 未执行）。
6. **历史资料**：`reports/phases/`（9 份旧阶段报告，只读存档，数字已过期）；`_archive/`（只读）；旧路线/旧阶段状态文件保留但不再作为当前主路线/状态依据。

---

## 1. 目录结构

```text
docs/
├── README.md                    本文档（索引与阅读顺序）
├── architecture/                产品、系统架构、数据库、事件、权限、API、前端目标 IA、旧专题
├── frontend/                    当前前端旧 IA 现状兼容说明（目标 IA 在 architecture/）
├── api/                         现有 API 文档体系 01–07 + 旧快照（部分数字过期，见各文档提示）
├── status/                      当前状态、P0/P1 状态与验收、决策、台账、安全手册、历史阶段状态
│   └── evidence/                脱敏机器可读证据（P0 10 个 + P1 架构检查 + P2 审计/验证 + P3 environment/runtime_poc/verification JSON）
├── planning/                    P0–P12 路线、转型总计划、旧专业/部署规划（历史）
├── reports/phases/              旧红蓝阶段历史报告（只读存档）
├── acceptance/                  历史验收截图（旧阶段）
└── _archive/                    只读归档（旧前端设计稿；后续待确认归档的遗留文件）
```

---

## 2. 产品说明（Product）

| 文档 | 状态 | 用途/维护 |
|---|---|---|
| [`../README.md`](../README.md) | 生效（P1 重写） | 产品入口：统一产品名称/定位/核心组成/当前真实状态/架构概览/技术栈/目录/路线/文档入口 |
| [`architecture/PROJECT_DESCRIPTION.md`](architecture/PROJECT_DESCRIPTION.md) | 生效（P1 重写） | 产品定义、产品边界、核心组成、统一架构原则、非功能需求、P1 不做范围 |
| [`architecture/PROJECT_ARCHITECTURE.md`](architecture/PROJECT_ARCHITECTURE.md) | 生效（P1 重写，As-Is + To-Be 总览） | 当前真实架构（组件/基础设施/API/存储/旧专业边界）+ 目标架构映射 + 红线 |
| [`architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md`](architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md) | 生效（P1 新增，目标架构合同） | 产品定位、总体分层架构、11 领域依赖、运行时链路 I/O/失败/ID、后端目标目录、新旧映射、阶段状态 |
| [`architecture/LOCAL_AI_DOMAIN_MODEL.md`](architecture/LOCAL_AI_DOMAIN_MODEL.md) | 生效（P1 新增） | 11 领域实体职责/生命周期/依赖、`project_ref` 兼容映射、新旧实体映射、领域红线 |

> 旧“夜灵 AI 全球攻防”产品介绍已由本组文档替代；原文保留在 Git 历史，不再作为产品主定位。

---

## 3. 系统架构（System Architecture）

| 文档 | 状态 | 用途/维护 |
|---|---|---|
| [`architecture/PROJECT_ARCHITECTURE.md`](architecture/PROJECT_ARCHITECTURE.md) | 生效 | 当前系统架构总览 + 目标架构映射 |
| [`architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md`](architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md) | 生效（P1） | 目标平台总体架构、领域划分、运行时链路、模块边界、新旧关系 |
| [`architecture/LOCAL_AI_DOMAIN_MODEL.md`](architecture/LOCAL_AI_DOMAIN_MODEL.md) | 生效（P1） | 领域对象、实体关系、生命周期、跨领域依赖、旧实体映射 |
| `architecture/LOCAL_AI_BACKEND_DOMAIN_ARCHITECTURE.md` | `PLANNED`（规划文档，尚未创建） | 各领域服务/仓库/接口内部设计，将在 P3–P10 各领域实施前按需补充（不得伪装为已有）；当前领域边界以 `LOCAL_AI_PLATFORM_ARCHITECTURE.md` §7–§8 为准 |
| `architecture/LOCAL_AI_PROVIDER_ARCHITECTURE.md` | `PLANNED`（规划，P4 前补充） | Provider 适配器/路由设计（ADR-008/009 已定原则；当前未实现） |
| `architecture/LOCAL_AI_AGENT_ARCHITECTURE.md` | `PLANNED`（规划，P5 前补充） | Agent Orchestrator/规划/绑定/记忆设计（当前未实现） |
| `architecture/LOCAL_AI_KNOWLEDGE_ARCHITECTURE.md` | `PLANNED`（规划，P8 前补充） | 知识库/Embedding/向量存储设计（P8 前选型 POC + ADR；当前未实现） |
| `architecture/LOCAL_AI_OBSERVABILITY_ARCHITECTURE.md` | `PLANNED`（规划，P10 前补充） | 统一事件接入/存储/查询/评估设计（合同见 `LOCAL_AI_EVENT_CONTRACT.md`；当前未实现） |

> 说明：上表 `PLANNED` 文档仅登记为规划占位，**当前不存在对应文件**；不提供假链接。P3–P10 实现前补充并通过 ADR/评审后在本索引更新状态。

---

## 4. 数据库架构（Database Architecture）

| 文档 | 状态 | 用途/维护 |
|---|---|---|
| [`architecture/LOCAL_AI_DATABASE_DESIGN.md`](architecture/LOCAL_AI_DATABASE_DESIGN.md) | 生效（P1 新增） | 当前 69 表归属、各领域 PLANNED 表/存储类型/项目隔离/版本管理、两张 ER 图、迁移策略（P1 零迁移）、`network_evidence` 决策、13 个裸 SQL 逐文件清单、风险 |
| [`architecture/DATABASE_SCHEMA.md`](architecture/DATABASE_SCHEMA.md) | 旧版现状资料（顶部有基线提示） | 旧版逐表/列说明与迁移手册；旧 64 表等数字已过期，当前数字以 `CURRENT_PROJECT_STATE.md` + 证据 JSON 为准；待后续按真实表刷新，不作为新领域表设计依据 |
| [`status/evidence/local_ai_p0_database_inventory.json`](status/evidence/local_ai_p0_database_inventory.json) | 生效（P0 机器证据） | 69 表/67 ORM/迁移链/行数/项目隔离等只读盘点原始数据 |

---

## 5. 前端架构（Frontend Architecture）

| 文档 | 状态 | 用途/维护 |
|---|---|---|
| [`architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`](architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md) | 生效（P1 目标 IA 合同 + P2 实施结果 §7） | P1 原始 11 个一级导航设计保留为历史合同；§7 记录 P2 任务书实施的 12 个一级导航（Provider 服务中心独立为 03）、二级页面、API/权限/状态与旧→新映射 |
| [`frontend/FRONTEND_INFORMATION_ARCHITECTURE.md`](frontend/FRONTEND_INFORMATION_ARCHITECTURE.md) | 历史归档（P2 起仅 As-Is 记录） | P0/P1 时点旧“五工作区 + 观察方”IA 现状与预览边界；P2 已完成 12 导航重构，当前 IA 以 `LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` §7 与 P2 清单为准 |
| [`api/03_PAGE_API_MAPPING.md`](api/03_PAGE_API_MAPPING.md) | 旧快照（脚本生成，禁止手改） | 旧页面↔接口映射；P2 后按新前端/API 重新生成；当前页面/路由数以 `CURRENT_PROJECT_STATE.md` 为准 |
| [`api/07_API_ACCEPTANCE_AND_INTEGRATION.md`](api/07_API_ACCEPTANCE_AND_INTEGRATION.md) | 旧验收文档（部分有效） | 历史权限矩阵/联调/验收命令；当前验证以 P1 验收报告为准 |

---

## 6. 后端架构（Backend Architecture）

| 文档 | 状态 | 用途/维护 |
|---|---|---|
| [`architecture/LOCAL_AI_API_CONTRACT.md`](architecture/LOCAL_AI_API_CONTRACT.md) | 生效（P1 新增，API 合同） | 请求/响应/分页/错误码/权限/审计/trace/状态枚举/版本兼容；9 个逻辑资源入口现状 vs 规划；P3–P11 逻辑端点总表；P1 不实现假接口 |
| [`architecture/EXECUTION_CONTROL_ARCHITECTURE.md`](architecture/EXECUTION_CONTROL_ARCHITECTURE.md) | 现状专题（有效） | 0035 执行控制（预算/进程/取消/事件/超时），P1 未改 |
| [`architecture/WORKER_DISTRIBUTED_ARCHITECTURE.md`](architecture/WORKER_DISTRIBUTED_ARCHITECTURE.md) | 现状专题（有效） | Worker/执行节点分布式协议，P1 未改 |
| [`architecture/TOOL_ADAPTER_ARCHITECTURE.md`](architecture/TOOL_ADAPTER_ARCHITECTURE.md) | 现状专题（有效） | 工具适配器/统一执行/15 态生命周期，P1 未改 |
| [`api/README.md`](api/README.md) | 生效（现有 API 文档体系入口） | 01–07 体系与生成快照说明；部分旧数字/旧快照待 P2 后刷新；新 API 规范以上方 `LOCAL_AI_API_CONTRACT.md` 为准 |
| [`api/01_API_ARCHITECTURE.md`](api/01_API_ARCHITECTURE.md) | 现有（部分现状有效） | 旧 API 分层/模块前缀/认证/权限/观测体系；新领域 API 规范以 API 合同为准 |
| [`api/02_API_INTERFACE_CATALOG.md`](api/02_API_INTERFACE_CATALOG.md) | 脚本生成（旧快照，禁止手改） | 旧 168 操作/142 路径快照；当前 244 操作/206 路径以 P0 证据与 OpenAPI 为准，待重生成 |
| [`api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`](api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md) | 旧版（部分字段定义有效） | 旧表/字段/状态枚举/12 类信息字段字典；新领域表以 LOCAL_AI_DATABASE_DESIGN 为准 |
| [`api/05_BUSINESS_FLOWS_AND_SEQUENCES.md`](api/05_BUSINESS_FLOWS_AND_SEQUENCES.md) | 旧版 | 旧项目/任务/设备/载体/红蓝时序 |
| [`api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`](api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md) | 旧版 | 旧 API 状态分级/预留接口/GAP 登记（历史参考） |
| [`api/api_inventory_snapshot.json`](api/api_inventory_snapshot.json) | 旧快照 | 生成 02/03 的原始快照（历史） |

**后端分层与模块边界（P1 合同）**：路由层（`backend/api/v1/`，薄）→ 领域/服务层（`backend/domains/<domain>/` 目标 + 既有 `backend/services/` 复用）→ 集成层（`backend/integrations/` 目标）→ `backend/core/`（`config.py`、`authz.py`、`rbac_catalog.py`）→ `backend/db/`；目标结构是规划，P1 不做大规模文件移动，现状保留。详见 `LOCAL_AI_PLATFORM_ARCHITECTURE.md` §7–§8 与 `LOCAL_AI_API_CONTRACT.md`。

---

## 7. 模型与 Provider（Model & Provider，规划领域）

| 文档 | 状态 | 说明 |
|---|---|---|
| [`architecture/LOCAL_AI_MODEL_ARCHITECTURE.md`](architecture/LOCAL_AI_MODEL_ARCHITECTURE.md) | 生效（P3-A 新增，模型领域架构） | 本地 GGUF 模型制度/存储/正式 llama.cpp 适配器/生命周期/权限/前端 9 页/失败降级/状态口径（`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`）与实施落位 |
| `architecture/LOCAL_AI_PROVIDER_ARCHITECTURE.md` | `PLANNED`（P4 前补充，当前不存在） | Provider 配置/健康/模型映射/路由/请求；原则见 D03 + ADR-008 |
| [`architecture/LOCAL_AI_API_CONTRACT.md`](architecture/LOCAL_AI_API_CONTRACT.md) §7 | 生效（合同 + P3-A 实施追加） | `/api/v1/models` 已实现 23 个端点（P3-A，见 §11 追加）；`/api/v1/providers` 仍为规划；P1 不注册假接口 |

> 当前真实状态：**本地模型中心 P3-A 已实现并通过自动化逻辑验证（`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`）**：5 张模型表/0036 迁移（主库未迁移）、受控存储、正式 llama.cpp 适配器、`/api/v1/models*` 23 端点、`/models` 9 页真实 API 接入；真实 GGUF/llama-server 运行 POC `NOT_RUN`（见 `LOCAL_AI_P3_RUNTIME_POC.md`）。Provider 调用层 **NOT_EXIST / PLANNED**（P4）；P3-A 完成后停止，不进入 P4。

---

## 8. Agent（规划领域）

| 文档 | 状态 | 说明 |
|---|---|---|
| `architecture/LOCAL_AI_AGENT_ARCHITECTURE.md` | `PLANNED`（P5 前补充，当前不存在） | Agent 定义/版本/模型/工具/知识库/能力绑定、Orchestrator、记忆；原则见 `LOCAL_AI_DOMAIN_MODEL.md` D04 |
| [`architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md`](architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md) §4 | 生效（运行时合同） | Orchestrator 在运行链路中的位置、输入/输出/失败/关联 ID |
| [`architecture/LOCAL_AI_PERMISSION_MATRIX.md`](architecture/LOCAL_AI_PERMISSION_MATRIX.md) | 生效（权限合同） | Agent 权限公式（发起者权限 ∩ 绑定 ∩ 项目范围 ∩ 能力权限）、Agent 不得绕过工具注册/二次检查 |

> 当前真实状态：Agent 引擎/表/服务/API/页面 **NOT_EXIST / PLANNED**（P5 实施）。

---

## 9. DAG 工作流（Workflow）

| 文档 | 状态 | 说明 |
|---|---|---|
| [`architecture/WORKFLOW_ENGINE_ARCHITECTURE.md`](architecture/WORKFLOW_ENGINE_ARCHITECTURE.md) | 现状专题（有效） | 现有 `workflow_engine.py` 与 `workflow_*` 表：4 节点（`start`/`tool`/`approval`/`end`）、拓扑/环检测、版本冻结发布、运行/节点运行、审批、取消/超时、幂等、事件；P1 未改 |
| [`architecture/LOCAL_AI_DOMAIN_MODEL.md`](architecture/LOCAL_AI_DOMAIN_MODEL.md) D08 | 生效（P1 合同） | 未来扩展边界（条件/并行/循环/子工作流/Agent/模型节点），保留旧 4 节点行为；ADR-005 |
| [`planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`](planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md) P6 | 生效（计划） | P6 扩展范围、验收条件 |
| `architecture/LOCAL_AI_WORKFLOW_DAG_ARCHITECTURE.md` | `PLANNED`（P6 前补充，当前不存在） | 新节点/调度/可视化设计，P6 实施前创建 |

> 当前真实状态：现有 4 节点工作流引擎 `PARTIAL`（真实运行 5 条）；条件/并行/循环/子工作流/Agent/模型节点 **PLANNED**（P6）。

---

## 10. 工具与能力（Tools & Capabilities）

| 文档 | 状态 | 说明 |
|---|---|---|
| [`architecture/TOOL_ADAPTER_ARCHITECTURE.md`](architecture/TOOL_ADAPTER_ARCHITECTURE.md) | 现状专题（有效） | 工具适配器/统一工具执行/15 态生命周期/P1 保留 |
| [`architecture/LOCAL_AI_DOMAIN_MODEL.md`](architecture/LOCAL_AI_DOMAIN_MODEL.md) D05/D06 | 生效（P1 合同） | ToolDefinition 复用 `attack_tools` 扩展；统一 CapabilityProfile 为唯一能力来源；旧 `capability_catalog` 为 legacy 来源（ADR-004/006） |
| [`architecture/LOCAL_AI_DATABASE_DESIGN.md`](architecture/LOCAL_AI_DATABASE_DESIGN.md) §3.4–§3.5 | 生效（P1 设计） | `tool_versions`/`tool_dependencies`、`capability_*` PLANNED 表与迁移映射；P1 不建表 |
| [`architecture/LOCAL_AI_API_CONTRACT.md`](architecture/LOCAL_AI_API_CONTRACT.md) §7 | 生效（合同） | 现有 `/api/v1/tools*`、`/api/v1/capabilities*` 保留并扩展；现状与规划区分；P1 不注册假接口 |

> 当前真实状态：工具注册/15 态生命周期/统一执行 `REAL_IMPLEMENTED`；旧 `capability_catalog` 17 行，统一能力档案 **PLANNED**（P7）。

---

## 11. 知识库（Knowledge，规划领域）

| 文档 | 状态 | 说明 |
|---|---|---|
| `architecture/LOCAL_AI_KNOWLEDGE_ARCHITECTURE.md` | `PLANNED`（P8 前补充，当前不存在） | 知识库/文档/分块/Embedding/向量存储/检索设计（P8 选型 POC + ADR 后创建） |
| [`architecture/LOCAL_AI_DATABASE_DESIGN.md`](architecture/LOCAL_AI_DATABASE_DESIGN.md) §3.7 | 生效（P1 设计） | `knowledge_bases`/`knowledge_documents`/`knowledge_document_versions`/`knowledge_chunks`/`knowledge_indexes`/`knowledge_retrievals`/`embedding_model_bindings` PLANNED；向量/索引文件不入 Git（ADR-009） |
| [`architecture/LOCAL_AI_API_CONTRACT.md`](architecture/LOCAL_AI_API_CONTRACT.md) §7 | 生效（合同） | `/api/v1/knowledge-bases` 现状不存在，P8 规划 |

> 当前真实状态：知识库/Embedding/向量索引 **NOT_EXIST / PLANNED**（P8）。

---

## 12. 执行与监控（Execution / Observability / Evaluation）

| 文档 | 状态 | 说明 |
|---|---|---|
| [`architecture/EXECUTION_CONTROL_ARCHITECTURE.md`](architecture/EXECUTION_CONTROL_ARCHITECTURE.md) | 现状专题（有效） | 0035 执行控制（预算/进程/取消/事件/超时） |
| [`architecture/WORKER_DISTRIBUTED_ARCHITECTURE.md`](architecture/WORKER_DISTRIBUTED_ARCHITECTURE.md) | 现状专题（有效） | Worker/执行节点协议 |
| [`architecture/LOCAL_AI_EVENT_CONTRACT.md`](architecture/LOCAL_AI_EVENT_CONTRACT.md) | 生效（P1 新增，事件合同） | 22 字段 Event Envelope、21 类事件、trace/span 规则、旧 8 张事件表兼容、脱敏、`development-monitor` 定位、P1 未实现声明 |
| [`architecture/LOCAL_AI_DOMAIN_MODEL.md`](architecture/LOCAL_AI_DOMAIN_MODEL.md) D09–D11 | 生效（P1 合同） | 执行/观测/评估领域边界、实体、依赖 |
| [`architecture/LOCAL_AI_DATABASE_DESIGN.md`](architecture/LOCAL_AI_DATABASE_DESIGN.md) §3.9–§3.11 | 生效（P1 设计） | 评估表 `evaluation_*`、`observability_events`/`ai_execution_links` PLANNED；旧事件表保留 |
| `architecture/LOCAL_AI_OBSERVABILITY_ARCHITECTURE.md` | `PLANNED`（P10 前补充，当前不存在） | 统一事件接入/查询/实时前端/评估中心详细设计 |
| [`status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`](status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md) | 生效（P1 只读方案） | 卫生风险报告、`.gitignore` 规则检查、凭据轮换手册、Git 索引清理手册、待确认事项 |

> 当前真实状态：队列/Worker/执行控制 `PARTIAL`/`REAL_IMPLEMENTED`（主库空）；统一事件/trace **PLANNED**（P10 实现）；隔离执行/浏览器自动化 **UNAVAILABLE**（未验证，P10）；评估中心 **PLANNED**（P10/P11）；`development-monitor` 为开发期辅助工具（ADR-010）。

---

## 13. 阶段计划（Planning）

| 文档 | 状态 | 用途 |
|---|---|---|
| [`planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md`](planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md) | 生效（P1 新增，P2/P3-A 完成后同步状态） | P0–P12 转型总计划：原则、阶段总览、各阶段 WBS、阶段门禁、P1 验收标准、风险与假设、文档/证据规范；P0/P1/P2 `VERIFIED`、P3-A `IMPLEMENTED/LOGIC_VERIFIED/RUNTIME_NOT_TESTED`（整 P3 非 `VERIFIED`）、P4–P12 `NOT_STARTED` |
| [`planning/NEXT_DEVELOPMENT_ROADMAP.md`](planning/NEXT_DEVELOPMENT_ROADMAP.md) | 生效（P1 重写，P2/P3-A 完成后同步） | P0–P12 路线：每阶段目标/主要模块/前置依赖/交付物/验收条件/当前状态；P3-A 状态与未执行真实 POC 说明；缺口→阶段映射；下一阶段门禁 |
| [`status/LOCAL_AI_EXECUTION_TRACKER.md`](status/LOCAL_AI_EXECUTION_TRACKER.md) | 生效（P2/P3-A 更新） | 阶段总状态表（P0/P1/P2 `VERIFIED`，P3-A `IMPLEMENTED/LOGIC_VERIFIED/RUNTIME_NOT_TESTED`，P4–P12 `NOT_STARTED`）+ P1/P2 步骤台账 + **P3-A P3A-01～P3A-11 步骤台账** + 待确认事项 + 记录规则 |
| [`planning/AI_RED_TEAM_DEPLOYMENT_PLAN.md`](planning/AI_RED_TEAM_DEPLOYMENT_PLAN.md) | 历史参考（旧定位） | 旧红蓝部署计划；新部署（Windows 安装/升级/恢复）在 P12 设计，当前不代表新平台路线 |
| [`planning/项目部署核心.md`](planning/项目部署核心.md) | 历史参考（旧定位） | 旧平台定位/核心功能/扩展性说明；产品定位以 README/PROJECT_DESCRIPTION 为准 |
| [`planning/攻方最终落地能力说明.md`](planning/攻方最终落地能力说明.md) | 历史参考（旧专业能力） | 旧攻方能力体系定义（保留为 08 专业研究能力历史说明） |
| [`planning/ATTACK_DEFENSE_MODES_AND_TOOLCHAIN.md`](planning/ATTACK_DEFENSE_MODES_AND_TOOLCHAIN.md) | 历史参考（旧专业能力） | 旧攻防模式/工具链设计（只增不改历史）；不再主导产品路线 |

---

## 14. 状态与验收（Status & Acceptance）

| 文档 | 状态 | 用途/维护 |
|---|---|---|
| [`status/CURRENT_PROJECT_STATE.md`](status/CURRENT_PROJECT_STATE.md) | **生效（唯一当前状态事实来源，P3-A 更新）** | 阶段状态（P0/P1/P2 `VERIFIED`；P3-A `IMPLEMENTED`+`LOGIC_VERIFIED`+`RUNTIME_NOT_TESTED`；P4–P12 `NOT_STARTED`）、Git/DB 基线、P3 新增 API/表/权限/前端事实、主库未迁移说明、能力/模块状态、待确认事项、复核命令 |
| [`status/LOCAL_AI_P1_BASELINE.md`](status/LOCAL_AI_P1_BASELINE.md) | 生效（P1-01） | P1 执行前基线：Git/DB/P0 文件/P0 证据完整性、关键基线、P1 约束与检查口径 |
| [`status/LOCAL_AI_P1_ACCEPTANCE.md`](status/LOCAL_AI_P1_ACCEPTANCE.md) | 生效（P1 最终验收报告） | P1 执行摘要、代码/文档修改清单、架构/数据/事件/权限/API/前端设计、P0 缺口处理、未解决问题/风险/待确认、自动化检查与测试结果、P1 阶段状态（`VERIFIED`） |
| [`status/LOCAL_AI_P1_DECISION_LOG.md`](status/LOCAL_AI_P1_DECISION_LOG.md) | 生效（P1-17） | ADR-001～ADR-016：背景/证据/备选/选择/原因/影响/风险/后续阶段 |
| [`status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md`](status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md) | 生效（P1-14 只读方案；P2 未执行） | 不含明文的风险报告、`.gitignore` 检查与建议、凭据轮换手册、Git 索引/历史清理手册、本地配置迁移规划、待确认事项 |
| [`status/LOCAL_AI_P2_BASELINE.md`](status/LOCAL_AI_P2_BASELINE.md) | 生效（P2-01 / 基线） | P2 执行前基线、前端现状审计（技术栈/路由/页面/导航/权限/API/重复/旧页迁移）、11→12 导航口径对齐、不变量 |
| [`status/LOCAL_AI_P2_ROUTE_INVENTORY.md`](status/LOCAL_AI_P2_ROUTE_INVENTORY.md) | 生效（P2-02） | 12 一级/121 二级/170 页面模式/64 重定向+1 保留完整映射表；路由生成、权限门禁、动态路由 |
| [`status/LOCAL_AI_P2_PAGE_INVENTORY.md`](status/LOCAL_AI_P2_PAGE_INVENTORY.md) | 生效（P2-04） | 170 页面能力字段、状态/模块分布、新增页面/组件、状态边界与全量清单 |
| [`status/LOCAL_AI_P2_MIGRATION_REPORT.md`](status/LOCAL_AI_P2_MIGRATION_REPORT.md) | 生效（P2-05～P2-07） | 65 旧路由/各模块迁移方式、9 个研究分类明细、真实功能整合与回归、剩余迁移事项 |
| [`status/LOCAL_AI_P2_PERMISSION_VALIDATION.md`](status/LOCAL_AI_P2_PERMISSION_VALIDATION.md) | 生效（P2-08 / 权限） | 认证/页面/菜单/操作/项目作用域分层验证、159 authenticated/10 admin/1 public、管理员页/导航对照 |
| [`status/LOCAL_AI_P2_API_MAPPING.md`](status/LOCAL_AI_P2_API_MAPPING.md) | 生效（P2-08 / API） | 88 页 140 唯一真实 API、63 页 50 唯一规划 API、统一 `apiRequest` 行为、5 个新领域缺口与页面映射 |
| [`status/LOCAL_AI_P2_TEST_REPORT.md`](status/LOCAL_AI_P2_TEST_REPORT.md) | 生效（P2-09） | P2 审计 18/18 PASS、TypeScript/Build、前端全量测试、新增用例清单、浏览器实测说明与复现命令 |
| [`status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md`](status/LOCAL_AI_P2_ACCEPTANCE_REPORT.md) | 生效（P2-10 最终验收报告） | P2 逐条验收表、最终执行报告（HEAD/文件统计/导航/路由/API/测试/DB/后端/剩余问题/管理员决策）、阶段状态 `VERIFIED`、P2 停止等待 P3 授权 |
| [`status/LOCAL_AI_P3_BASELINE.md`](status/LOCAL_AI_P3_BASELINE.md) | 生效（P3-A-01 基线） | P3-A 执行前基线：Git HEAD `432bd179`、主库 SHA/0035/69 表、环境结论 `DEGRADED`、默认存储根 `~/.local-ai/models`、`runtime_poc_status=NOT_RUN` |
| [`status/LOCAL_AI_P3A_BASELINE_REPORT.md`](status/LOCAL_AI_P3A_BASELINE_REPORT.md) | 生效（P3-A-01/02 只读审计） | P3-A 执行前只读审计：已存在/缺失代码、修改/新增计划与实施校正、不可触碰模块/红线、前端项目现状 |
| [`status/LOCAL_AI_P3_ENVIRONMENT_AUDIT.md`](status/LOCAL_AI_P3_ENVIRONMENT_AUDIT.md) | 生效（P3-A-02 环境审计） | Windows 10 主机/依赖/llama.cpp/GGUF/CUDA 实测；`DEGRADED`、`NOT_RUN` 依据与边界 |
| [`status/LOCAL_AI_P3_RUNTIME_POC.md`](status/LOCAL_AI_P3_RUNTIME_POC.md) | 生效（P3-A 真实运行 POC） | 真实 GGUF/llama-server POC **`NOT_RUN`** / `RUNTIME_NOT_TESTED`；未执行原因、逻辑替代验证、后续真机 POC 步骤/完成标准 |
| [`status/LOCAL_AI_P3_DATABASE_MIGRATION.md`](status/LOCAL_AI_P3_DATABASE_MIGRATION.md) | 生效（P3A-03） | 0036 迁移 5 表/3 权限种子、隔离临时库 upgrade→downgrade→upgrade 证据、主库未迁移事实、部署备份/迁移/回滚手册 |
| [`status/LOCAL_AI_P3_MODEL_STORAGE.md`](status/LOCAL_AI_P3_MODEL_STORAGE.md) | 生效（P3A-04） | 受控存储根/路径防逃逸/GGUF/SHA-256/扫描语义/登记注销不删文件/测试证据/配置手册 |
| [`status/LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md`](status/LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md) | 生效（P3A-05） | 正式 llama.cpp 适配器/端口参数白名单/健康/推理/进程身份/错误码/Mock 仅测试/已验证逻辑项与未验证项 |
| [`status/LOCAL_AI_P3_API_MAPPING.md`](status/LOCAL_AI_P3_API_MAPPING.md) | 生效（P3A-06/P3A-08） | 23 个 `/api/v1/models*` 端点/权限/审计/失败码；`services/models.ts` 与 `/models` 9 页真实 API 映射 |
| [`status/LOCAL_AI_P3_PERMISSION_VALIDATION.md`](status/LOCAL_AI_P3_PERMISSION_VALIDATION.md) | 生效（P3A-07） | 54/112 权限矩阵、`model.read/manage/execute`、GLOBAL/项目私有隔离规则、pytest 实测断言、前端只读表现 |
| [`status/LOCAL_AI_P3_TEST_REPORT.md`](status/LOCAL_AI_P3_TEST_REPORT.md) | 生效（P3A-09/P3A-10） | 专项/全量测试命令、结果、失败修复记录、回归范围、未执行项（真实浏览器/真实推理） |
| [`status/LOCAL_AI_P3_ACCEPTANCE.md`](status/LOCAL_AI_P3_ACCEPTANCE.md) | 生效（P3A-11 最终验收报告） | P3A-01～P3A-11 逐项验收、交付文件/证据、边界核对、阶段状态 `IMPLEMENTED`+`LOGIC_VERIFIED`+`RUNTIME_NOT_TESTED`、P4 不进入 |
| [`status/evidence/`](status/evidence/) | 生效（机器证据目录） | P0 10 个 JSON + P1 架构检查 + P2 审计/验证 + P3 `local_ai_p3_environment.json`、`local_ai_p3_runtime_poc.json`、`local_ai_p3_verification.json`（脚本生成/脱敏）；P0/P1/P2 证据只读保留 |
| [`status/LOCAL_AI_P0_REPOSITORY_AUDIT.md`](status/LOCAL_AI_P0_REPOSITORY_AUDIT.md) | 生效（P0 审计基线，保留） | P0 全仓只读审计（244 操作/206 路径、68 路由/61 页面/200 调用、迁移链/69 表 vs 67 ORM、HTTP 探测、卫生/凭据风险、只读保证） |
| [`status/LOCAL_AI_P0_MODULE_INVENTORY.md`](status/LOCAL_AI_P0_MODULE_INVENTORY.md) | 生效（P0 盘点，保留） | 41 项能力按 7 类状态与代码/接口/表/测试证据 |
| [`status/LOCAL_AI_P0_MIGRATION_MATRIX.md`](status/LOCAL_AI_P0_MIGRATION_MATRIX.md) | 生效（P0 映射，保留） | 36 项新旧模块映射（KEEP/EXTEND/MIGRATE/MERGE/RETIRE/ISOLATE + 5 NEW）；分类统计不改 |
| [`status/LOCAL_AI_P0_GAP_LIST.md`](status/LOCAL_AI_P0_GAP_LIST.md) | 生效（P0 缺口，P1 + P2 已追加状态表） | 20 项缺口（P0 6/P1 10/P2 4）证据/影响/建议 + **P1 处理状态表** + **P2 处理状态表**（P2 范围闭合/待管理员确认/后续阶段） |
| [`status/LOCAL_AI_P0_ACCEPTANCE.md`](status/LOCAL_AI_P0_ACCEPTANCE.md) | 生效（P0 验收，8/8 VERIFIED） | P0 验收逐条核对、交付物/证据清单、复跑命令、状态分级与待确认事项 |
| `status/LOCAL_AI_P4_ACCEPTANCE.md` … `LOCAL_AI_P12_ACCEPTANCE.md` | `PLANNED`（未到阶段，未创建） | 后续各阶段验收报告，按阶段生成；当前不存在、不占位假完成（P3-A 已交付 `LOCAL_AI_P3_ACCEPTANCE.md`，状态非 `VERIFIED`） |
| [`status/FEATURE_ACCEPTANCE_MATRIX.md`](status/FEATURE_ACCEPTANCE_MATRIX.md)、[`status/DEVELOPMENT_GAP_ANALYSIS.md`](status/DEVELOPMENT_GAP_ANALYSIS.md)、[`status/FINAL_DECLARATION_COMPLIANCE.md`](status/FINAL_DECLARATION_COMPLIANCE.md)、[`status/FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md`](status/FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md) | 旧路线历史文档（保留） | 旧红蓝阶段/四身份/矩阵/差距；数字不再作为当前状态事实，不覆盖 `CURRENT_PROJECT_STATE.md` |
| [`status/DEVELOPER_CENTER_IMPLEMENTATION.md`](status/DEVELOPER_CENTER_IMPLEMENTATION.md)、[`status/DEV_INFRA_AUDIT.md`](status/DEV_INFRA_AUDIT.md)、[`status/FULL_REPOSITORY_AUDIT.md`](status/FULL_REPOSITORY_AUDIT.md)、[`status/DOC_CURRENT_IMPLEMENTATION_AUDIT.md`](status/DOC_CURRENT_IMPLEMENTATION_AUDIT.md)、[`status/MILESTONE_PROGRESS.md`](status/MILESTONE_PROGRESS.md)、[`status/VERSION_HISTORY.md`](status/VERSION_HISTORY.md) | 历史/专项参考（保留） | 旧 Developer Center 实施/开发基础设施审计/旧全仓审计/文档审计/里程碑/版本历史；当前状态以 `CURRENT_PROJECT_STATE.md` 为准 |
| [`status/FINAL_STATE_DOCUMENT.md`](status/FINAL_STATE_DOCUMENT.md) | 历史（只读） | 早期最终状态声明，不作为现状依据 |
| 其余 `TASK-*.md`、`doc_*.json`、`developer-center-*.json` | 历史任务报告/快照（保留） | 历史任务实施/验收记录；当前状态不引用其数字 |

---

## 15. 历史归档（Archive）

| 路径 | 内容 | 状态 |
|---|---|---|
| [`reports/phases/`](reports/phases/) | 旧 `PHASE_1_*`～`PHASE_2_*` 9 份阶段报告 | 只读存档；数字已过期，不作为当前状态依据 |
| [`_archive/frontend-legacy-20261225/`](_archive/frontend-legacy-20261225/) | 已收敛的旧前端设计稿（项目前端界面描述/红方实时内容呈现/最终效果全说明） | 只读存档 |
| [`_archive/`](_archive/) 下后续 `legacy-wallet-sql/` | 13 个钱包裸 SQL 的候选归档位置 | `PLANNED`（未创建；当前 13 文件仍在 `migrations/` 原位，P1 未移动/未删除/未执行；待用户确认，ADR-014） |
| [`acceptance/`](acceptance/) | 旧阶段验收截图 | 历史存档（不代表当前新架构页面） |
| [`工具/`](工具/) | 旧红方工具说明 | 历史专业能力资料 |
| [`../migrations/`](../migrations/) | 13 个钱包相关裸 SQL（未纳管） | 原位保留（不执行/不删除/不移动；清单见 `architecture/LOCAL_AI_DATABASE_DESIGN.md` §9） |

---

## 16. 文档维护规则

1. **唯一事实来源**：当前状态只以 `status/CURRENT_PROJECT_STATE.md`（+ 脱敏证据 JSON）为准；旧快照/旧报告数字不得当现状；目标架构以 `architecture/LOCAL_AI_*.md` 为准；路线/计划以 `planning/NEXT_DEVELOPMENT_ROADMAP.md` + `LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md` 为准；阶段进度以 `status/LOCAL_AI_EXECUTION_TRACKER.md` 为准。
2. **新增文档**：按类别落位并在本文件登记（文档名、状态、用途、维护要求）；不重复创建同用途主状态/主架构文档；不存在的规划文档只能标 `PLANNED` + 文件名（不写假链接）；已存在条目要确保链接目标真实存在。
3. **阶段同步**：每阶段完成更新：`CURRENT_PROJECT_STATE.md`、`LOCAL_AI_EXECUTION_TRACKER.md`、本索引、路线/总计划状态、`LOCAL_AI_P0_GAP_LIST.md` 缺口状态、对应领域合同/API 文档，并产出 `LOCAL_AI_P{n}_ACCEPTANCE.md` 与机器证据 JSON。
4. **P1 保留项**：P0 文档与 10 个证据 JSON 不改写；旧路线/旧阶段报告/旧资产不删除；P1 只新增/更新范围见 `LOCAL_AI_P1_BASELINE.md` 与 `LOCAL_AI_EXECUTION_TRACKER.md`。
5. **卫生纪律**：文档/证据不得写 Token/JWT/密码/API Secret/私钥明文；脱敏证据只放 `status/evidence/` 且由脚本生成的部分不手改；敏感/历史清理按 `LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md` 待用户确认后执行。

（完）