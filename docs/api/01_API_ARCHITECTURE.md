# 01 · API 总体架构说明

> 适用版本：`0024_auth_rbac_project_scope`，46 张表，173 个已注册操作 / 145 条 OpenAPI 路径（以 `scripts/audit/gen_api_inventory.py` 的实测输出为准，快照见 `api_inventory_snapshot.json`）。
> 本文只描述**已经在代码里存在**的机制；属于设计预留的内容一律写在 `06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`。

## 1. 分层与目录

```text
browser (React + Ant Design, Vite)
   │  fetch + Authorization: Bearer <JWT>
   ▼
frontend/src/services/*.ts        唯一请求出口：路径、方法、类型
   │  /api/v1/...
   ▼
backend/main.py                   应用装配 + 全局中间件（CORS / 只读闸门 / 启动快照）
   │
   ├─ backend/api/v1/*.py         24 个路由模块 → 168 个操作
   ├─ backend/services/*.py       业务服务（执行、策略、证据、报告、校验）
   ├─ backend/range/*.py          靶场登记与四阶段连通检查
   ├─ backend/redteam/*.py        设备测试中心（同意优先）、信息获取能力目录
   └─ backend/developer_center/   接口快照、调用观测、模块矩阵
   ▼
SQLite（开发/验收库 test_database.db）→ Alembic 0023
```

| 层 | 位置 | 职责 | 不允许做的事 |
| --- | --- | --- | --- |
| 路由层 | `backend/api/v1/*.py` | 参数校验、鉴权依赖、调用服务、返回 Schema | 不写内联 SQL 业务逻辑、不直接拼 SQL 字符串 |
| 服务层 | `backend/services/`、`backend/range/`、`backend/redteam/` | 业务规则、状态机、证据与报告生成 | 不读 HTTP 请求对象 |
| 数据层 | `backend/db/models.py` + `backend/alembic/versions/*` | 表结构与迁移 | 不在运行时 `create_all`（启动时只做版本校验） |
| 前端服务层 | `frontend/src/services/*.ts` | 每个函数对应一条接口，集中处理错误 | 不在页面里散写 `fetch` |

## 2. 路由模块清单（真实注册）

`backend/main.py` 里逐个 `include_router(..., prefix="/api/v1")`，其中 4 个模块自带二级前缀：

| 模块文件 | 前缀 | 接口数 | 说明 |
| --- | --- | --- | --- |
| `auth.py` | `/api/v1/auth` | 4 | 登录、当前用户、改密、登出 |
| `admin.py` | `/api/v1/admin` | 9 | 控制台聚合、用户、限制中心 |
| `projects.py` | `/api/v1/projects` | 8 | 项目（campaign）CRUD 与授权范围 |
| `tasks.py` | `/api/v1/tasks` | 21 | 任务、步骤、执行、审批 |
| `environments.py` | `/api/v1/environments` | 14 | 环境、目标、连通检查 |
| `scenarios.py` | `/api/v1/scenarios` | 5 | 攻防场景 |
| `tools.py` / `tool_intake.py` | `/api/v1/tools` | 9 | 工具登记、导入、体检、审核 |
| `capabilities.py` | `/api/v1/capabilities` | 4 | 能力目录、盘点、调用 |
| `attack_tools.py` | `/api/v1/attack-tools` | 3 | 工具台账与真实探测 |
| `analysis.py` | `/api/v1/analysis` | 6 | 目标分析运行 |
| `crawler.py` | `/api/v1/crawler` | 6 | 采集任务 |
| `content_match.py` | `/api/v1/content` | 6 | 图片相似 / 名称匹配 |
| `egress.py` | `/api/v1/egress` | 8 | 出口配置、IP 探测、证书 |
| `credentials.py` | `/api/v1/credentials` | 7 | 凭据引用（不存明文） |
| `evidence.py` | `/api/v1/evidence` | 4 | 证据元数据、校验、下载 |
| `reports.py` | `/api/v1/reports` | 3 | 报告生成与读取 |
| `events.py` | `/api/v1/events` | 2 | 事件流 |
| `operation_modes.py` | `/api/v1/operation-modes` | 3 | L1/L2/L3 模式与策略版本 |
| `redteam.py` | `/api/v1/redteam` | 19 | 设备测试中心、活动台账、信息获取记录 |
| `redteam_info.py` | `/api/v1/redteam/info` | 3 | 12 类信息能力目录 / 详情 / 记录 |
| `range.py` | `/api/v1/range` | 10 | 靶场总览、目标、检查、授权判定、观察方摘要 |
| `platform.py` | `/api/v1/platform` | 4 | 平台模块结构（59 模块 + API 矩阵） |
| `developer_center.py` | `/api/v1/developer-center` | 7 | 接口快照、调用记录、模块状态、审计 |
| 健康 | `/health`、`/api/v1/health`、`/api/v1/status` | 3 | 存活 / 数据库 / 版本 |

完整逐条清单见 `02_API_INTERFACE_CATALOG.md`（编号 API-001 起）。

## 3. 统一规范

- **前缀**：所有业务接口都在 `/api/v1` 下；没有 `/api/v2`，没有灰度前缀。
- **方法语义**：`GET` 只读（含现场判定这类"只计算不写库"的接口，响应里会显式写 `writes_performed=false`）；`POST` 创建或触发；`PATCH` 局部更新；`PUT` 全量替换；`DELETE` 删除。
- **响应**：绝大多数写接口返回被创建/更新后的对象；列表接口返回 `{items, total}` 或裸数组（以 `02` 目录中每条接口的实际响应为准，前端 `services/*.ts` 的类型定义与之一致）。
- **错误**：`{"detail": "<中文说明>"}`；401 未认证、403 权限或只读闸门、404 对象不存在、422 参数校验失败、409 状态冲突。
- **时间**：ISO 8601 本地时区字符串（后端 `datetime.now()` 落库），前端统一截断到秒展示。
- **ID**：UUID 主键 + 业务前缀编号（`RNG-`、`RT-`、`EV-`、`CHK-`、`API-` 等），业务编号可读、UUID 稳定。

## 4. 认证与权限（真实实现，0024 / TASK-AUTH-001 之后）

### 4.1 四身份 = 全局身份 + 项目角色

| 身份 | 作用域 | 授权方式 | 数据库载体 |
| --- | --- | --- | --- |
| `superadmin` | `GLOBAL` | `users.is_superuser=1`，迁移 0024 自动映射 `user_roles(superadmin)` | `roles.scope='GLOBAL'` |
| `redteam` | `PROJECT` | 管理员在**某个项目**上分配红方角色 | `project_memberships` |
| `blueteam` | `PROJECT` | 管理员在**某个项目**上分配蓝方角色 | `project_memberships` |
| `observer` | `PROJECT` | 管理员在**某个项目**上分配观察方角色（只读） | `project_memberships` |

- 角色 ≠ 权限 ≠ 项目成员 ≠ 授权范围：一个用户可以在项目 A 是 `redteam`、项目 B 是 `blueteam`，由 `project_memberships` 逐条记录。
- 角色 → 权限是数据库关系 `role_permissions`（种子来自 `backend/core/rbac_catalog.py`，唯一事实源，44 个权限码）。
- 超级管理员**不能**通过项目成员分配获得，`POST /admin/members` 对 `superadmin` 直接 422。

### 4.2 鉴权链路（三层，缺一层都算没做）

| 层 | 位置 | 行为 |
| --- | --- | --- |
| ① 写闸门（中间件） | `backend/main.py::observer_read_only_guard` | 维护模式 → 超管/旧 admin 放行 → 有 RBAC 身份但**一个写权限码都没有**（纯观察方）时，全站非白名单写操作 403 并写 `authz.denied` 审计 → 有写权限且命中已接入前缀交路由判定 → 其余默认拒绝 |
| ② 路由权限码 | `backend/core/authz.py::AuthzContext.require(code, campaign_id=None)` | 同时校验：用户存在/启用 → 全局角色或项目成员（`is_active`）→ 角色挂该权限码 → 项目成员关系有效；不满足抛 403（无项目上下文）或 404（有项目上下文） |
| ③ 对象级归属 | `ensure_task_access / ensure_environment_access / ensure_report_access / ensure_evidence_access / ensure_range_target_access / ensure_device_access / ensure_credential_access` | 由对象**自己**的 `campaign_id / project_id / task_id / environment_id` 反查所属项目，再比成员关系；**不接受客户端传的 project_id 作为归属依据**；失败统一 `404 {"detail":"对象不存在或无权访问"}` 并写审计 |

### 4.3 查询隔离（SQL 阶段，不是 Python 过滤）

- `AuthzContext.campaign_ids`：超管 → `None`（全局）；普通身份 → 本人有效成员关系的 `campaign_id` 集合（空集合 = 什么都看不到）。
- 列表/统计/分页/搜索一律 `ctx.scope_query(...)` 或 `Model.campaign_id.in_(campaign_ids)`，`total` 与 `items` 用同一条件。
- 传别人的 `project_id / campaign_id` 不会扩大范围（条件叠加，不是覆盖）。
- 未归属项目的数据（`project_id IS NULL`）**默认只对全局管理员可见**，不因"没有项目"而对普通用户开放。
- 平台静态目录（`/platform/modules`、能力目录、API 目录）保持登录可读，但行数统计仅全局管理员可见（`rows` 置 `null` + `rows_hidden_reason`）。

### 4.4 旧字段兼容（不删列，先共存）

| 旧字段/函数 | 兼容口径 |
| --- | --- |
| `users.is_superuser` | 映射为全局 `superadmin`（迁移 0024 幂等写入 `user_roles`），鉴权仍认该字段 |
| `users.role='admin'`（非 superuser） | 保留原有全局管理范围（`LEGACY_ADMIN_PERMISSIONS`，不含 `user.manage` / `role.*` / `permission.manage` / `project.create` / `project.manage_members`），不获得任何项目的红/蓝身份 |
| `users.permissions`（模块清单） | **不再作为授权来源**：只影响旧 `operator` 的写前缀判断，不产生 RBAC 权限、不产生项目成员关系（`test_redteam_lab` 已固化该行为） |
| `users.role='operator'/'observer'` | 不自动获得任何项目访问权；需管理员显式分配项目角色后才可读/写 |
| `get_current_admin_user` / `is_admin_user` | 保留给既有 admin 接口；新接口一律用 `AuthzContext` |

> 已修复的历史风险（原文记录在 `06` GAP-01）：`/platform/*`、`/redteam/activity-ledger`、`/range/*`、`/redteam/info/*` 曾经只做登录过滤，任何登录用户都能读到全部项目与目标；现在全部按项目成员关系在 SQL 阶段过滤，详情统一 404。

## 5. 观测与自描述

| 能力 | 实现 | 数据 |
| --- | --- | --- |
| OpenAPI | FastAPI 自动生成 `/openapi.json` | 145 路径 / 173 操作（0024 后） |
| 启动快照 | 启动时把当前路由写入 `api_endpoints` 表 | 173 行，含方法、路径、模块、首次/最近发现时间 |
| 调用观测 | `api_calls` 表记录真实请求 | 现库 1832 行 |
| 模块矩阵 | `/api/v1/platform/modules`、`/api/v1/developer-center/modules` | 59 个平台模块，标注已实现/仅预留 |
| 审计 | `audit_log` | 权限变更、成员分配、越权拒绝（`authz.denied`）、靶场操作、审批等关键写操作 |

`docs/status/DEVELOPER_CENTER_IMPLEMENTATION.md` 是这套观测体系的唯一实施文档。

## 6. 与文档体系的关系

| 文档 | 回答的问题 |
| --- | --- |
| `01_API_ARCHITECTURE.md`（本文） | 接口怎么分层、怎么鉴权、怎么观测 |
| `02_API_INTERFACE_CATALOG.md` | 现在到底有哪些接口（代码生成，禁止手改） |
| `03_PAGE_API_MAPPING.md` | 每个页面调了哪些接口（代码生成，禁止手改） |
| `04_DATA_MODEL_AND_FIELD_DICTIONARY.md` | 数据对象、表、字段、枚举 |
| `05_BUSINESS_FLOWS_AND_SEQUENCES.md` | 项目 / 授权 / 测试 / 载体 / 证据 / 报告怎么串起来 |
| `06_API_IMPLEMENTATION_STATUS_AND_GAPS.md` | 哪些只是预留、哪些有缺陷 |
| `07_API_ACCEPTANCE_AND_INTEGRATION.md` | 怎么证明接口真的可用 |

## 7. 变更纪律

1. 改接口 → 改 `backend/api/v1/*.py` → 重跑 `scripts/audit/gen_api_inventory.py` 与 `scripts/audit/gen_api_docs.py` → 重跑 `02`、`03`。
2. 改字段 → 必须同步 Alembic 迁移、重跑 `scripts/audit/gen_database_schema_doc.py` 更新 `DATABASE_SCHEMA.md`、前端 `types/api.ts` 与 `04`。
3. 新增预留接口 → 只能登记在 `06`，**不得**先写进 `02`（`02` 是代码事实，不是设计意图）。
4. 任何"示例 JSON"必须标 `示例`，不得使用真实账号、真实目标地址或真实凭据。
