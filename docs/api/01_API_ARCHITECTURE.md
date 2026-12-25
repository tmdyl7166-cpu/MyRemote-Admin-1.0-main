# 01 · API 总体架构说明

> 适用版本：`0023_info_capability`，44 张表，168 个已注册操作 / 142 条 OpenAPI 路径（以 `tmp_gen_api_docs.py` 的实测输出为准，快照见 `api_inventory_snapshot.json`）。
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

## 4. 认证与权限（真实实现）

| 机制 | 位置 | 行为 |
| --- | --- | --- |
| JWT Bearer | `backend/core/security.py` | `OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)`；`sub` 为用户 UUID；过期返回 401「令牌已过期」 |
| 当前用户依赖 | `get_current_user` | 校验签名、过期、用户存在、`is_active` |
| 管理员依赖 | `get_current_admin_user` | `is_superuser=True` 或 `role=admin` |
| 超级管理员依赖 | `get_current_active_superuser` | 仅 `is_superuser` |
| 写操作统一闸门 | `backend/main.py::observer_read_only_guard`（HTTP 中间件） | 对 `/api/v1` 下 POST/PUT/PATCH/DELETE 依次判：① 只读维护模式 `maintenance.read_only`（豁免登录/改密/解除限制）；② 观察用户除登录改密外一律 403；③ 普通测试用户（operator）只能在被授予模块的前缀内写 |

> 权限边界必须记住：**前端隐藏菜单不是权限**。所有判定都在后端；`/platform/*`、`/redteam/activity-ledger`、`/range/*`、`/redteam/info/*` 目前只做登录过滤，**没有对象级隔离**（任何登录用户都能读到全部项目/目标），这一点在 `06` 的差距清单里单列。

## 5. 观测与自描述

| 能力 | 实现 | 数据 |
| --- | --- | --- |
| OpenAPI | FastAPI 自动生成 `/openapi.json` | 142 路径 / 168 操作 |
| 启动快照 | 启动时把当前路由写入 `api_endpoints` 表 | 168 行，含方法、路径、模块、首次/最近发现时间 |
| 调用观测 | `api_calls` 表记录真实请求 | 现库 1459 行 |
| 模块矩阵 | `/api/v1/platform/modules`、`/api/v1/developer-center/modules` | 59 个平台模块，标注已实现/仅预留 |
| 审计 | `audit_log` | 权限变更、靶场操作、审批等关键写操作 |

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

1. 改接口 → 改 `backend/api/v1/*.py` → 重跑 `tmp_gen_api_docs.py` 与 `tmp_gen_api_docs_md.py` → 重跑 `02`、`03`。
2. 改字段 → 必须同步 Alembic 迁移、`DATABASE_SCHEMA.md`、前端 `types/api.ts` 与 `04`。
3. 新增预留接口 → 只能登记在 `06`，**不得**先写进 `02`（`02` 是代码事实，不是设计意图）。
4. 任何"示例 JSON"必须标 `示例`，不得使用真实账号、真实目标地址或真实凭据。
