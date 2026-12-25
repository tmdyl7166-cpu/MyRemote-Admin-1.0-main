# TASK-NODE-001 实施报告：执行节点注册与心跳（execution_nodes）

> 阶段：**Phase 3 · 任务队列与执行节点 → 执行节点（第一批）**
> 时间：2026-12-25（UTC+8） · 仓库：`D:\D\MyRemote-Admin-1.0-main` · 分支 `main` · HEAD `790ffb83`
> 结论：执行节点从"`test_environments.config["execution_node"]` 里一个字符串标记"变成**有实体、有令牌、有心跳、有状态计算、有历史**的基础设施台账；在线与否由**最后一次真实心跳**决定，不是一个人工可改的 flag。全部改动**未提交**。
> 状态：`TESTED`（后端 12 专项 + 前端 5 契约 + 副本库迁移升降级 + 真实 HTTP 46/46 + 后端全量 478 passed）。`PRODUCTION_ACCEPTED` 未标（缺真实业务账号浏览器走查）。

---

## 一、审计结果（改动前的真实状态）

| 事实 | 取值 | 取证 |
|---|---|---|
| 执行节点是否有实体 | **没有**。仅有 `test_environments.config["execution_node"]` 字符串（`local-restricted` / `docker`） | `backend/services/runners/`、`test_environments` 行 |
| 节点注册 / 心跳 | **不存在**，无表、无接口、无令牌 | `models.py`、`app.openapi()` |
| 节点在线状态 | 不存在（环境连通性 ≠ 节点在线） | — |
| 并发与占用 | 无记录；执行并发由进程内 Worker 池全局裁决 | `backend/services/executor.py` |
| 节点历史 | 不存在 | — |
| 前端 `/range/nodes` | **说明页**：列出"字段设计清单 + 机制未实现"提示，无任何 API 调用 | 改前 `frontend/src/pages/RangeNodesPage.tsx` |
| 迁移 head | `0029_tool_health_checks`（51 表 / 49 权限码 / 100 授权行） | `python -m backend.db.migrate verify` |

**结论**：总任务书 §6.2 要求的"节点注册、身份验证、心跳、在线/离线、节点运行版本、可用工具、并发限制"此前**一项都没有落点**；没有这张表，Phase 3 的"任务按节点调度"与 Phase 7 的"隔离靶场执行节点"都无处挂载。

## 二、现有代码复用情况

| 复用的既有能力 | 用法 |
|---|---|
| `AuthzContext.require / ensure_project / scope_query` | `node.read` / `node.manage` 校验；列表用 `scope_query(..., include_unassigned=True)` 在 SQL 层做项目收口（平台级 `NULL` 单独放行） |
| `test_campaigns` | `project_id` 直接外键到既有项目表，**不新建项目体系** |
| `audit_service.write_audit` | 注册 / 状态变更 / 轮换令牌写 `audit_log`，与既有审计同一通道 |
| `catalog.PERMISSIONS` + 0028/0029 迁移模板 | 权限码 seed 与幂等建表、反向 downgrade 沿用同一写法 |
| `backend/core/security.create_access_token` | 真实 JWT 探针，不新建认证 |
| `PanelCard` / `StatCard` / `DataSourceTag` / `PageHeader` | 前端沿用组件体系，不新建视觉语言 |
| 既有 `test_factories`（`make_project` 等） | 专项测试复用工厂，不复制夹具 |

**没有**新建：第二套身份/项目/RBAC、第二个工具注册表、第二套执行器、第二套任务表。

## 三、真正实现的功能

1. **节点实体**：`execution_nodes`（`node_ref` = `NODE-XXXXXXXX` 唯一，21 列 + 3 索引），`node_type ∈ {local, isolated_lab, remote_agent}` 服务层白名单校验，`max_concurrency` 1–64 双重校验（Pydantic + 服务层）。
2. **令牌认证（机器身份）**：注册/轮换时生成 `nodetok_` + `secrets.token_urlsafe(32)`，**明文只在响应出现一次**；库里只存 `sha256` 与 `token_hint`（`…` + 末 6 位）；校验用 `hmac.compare_digest`。心跳走 `X-Node-Token`，**不使用任何用户 JWT**——节点无法借用他人会话，也不会因某个人离职而失效。
3. **在线与否由事实计算**：`effective_status()` 依据 `last_heartbeat_at` 与 120 秒阈值给出 `online / offline / heartbeat_timeout`，`disabled` / `draining` 优先；`heartbeat_age_seconds`、`status_reason`、`stale` 一并返回。读接口**不写库**（探针专门核对库里 `status` 仍为 `online`）。
4. **心跳只带自报字段**：`running_tasks / agent_version / os_name / arch / capability_tags / declared_tools`，**没有命令、脚本、参数透传**——即使令牌泄露，也无法通过心跳让节点执行任何东西。
5. **状态机约束**：人工只能设 `offline / draining / disabled`；`status=online` 返回 422（在线只能由心跳产生）；`disabled` 节点的令牌心跳返回 403，且**不能被心跳复活**；`draining` 心跳后仍显示 `draining`（排空不被心跳擦掉）。
6. **历史只追加**：`execution_node_events`（`NEV-` 编号）记录 `registered / heartbeat / status_changed / token_rotated`，**心跳事件只在计算状态变化时写**，避免每 30 秒一条噪音；事件 `detail` 不含任何令牌明文（探针按原文匹配核对）。
7. **项目隔离**：`project_id NULL` = 平台级节点（持 `node.read` 可见）；非空 = 项目节点，非成员**一律 404**（不泄露存在性），无任何项目角色的账号连列表都 403（`node.read` 来自项目角色，不是"登录就有"）。
8. **权限码**：新增 `node.read`（红/蓝/观察/超管）与 `node.manage`（**仅 superadmin**，平台级基础设施）；`node.manage` 纳入 `WRITE_PERMISSION_CODES`，观察方写闸门自动生效。
9. **审计**：`execution_node.register`（medium）/ `execution_node.status`（medium）/ `execution_node.rotate_token`（high），均带项目归属。
10. **前端真页面**：`/range/nodes` 整页重写——4 张统计卡（总数 / 在线 / 占用·上限 / 可接槽位）、状态筛选、30 秒自动刷新、真实列表（状态 Tag 悬停显示后端 `status_reason`、最后心跳 + 秒数、占用/上限、能力标签、版本）、注册 Modal（成功后弹"明文只显示这一次"令牌框 + 复制）、详情 Drawer（Descriptions + 节点历史表）、停用/排空/解除停用/轮换令牌确认流；403 原样 `message.error`；底部 Alert **如实写明**"任务派发、节点侧执行器、资源采集未落地"。

## 四、修改和新增文件

新增：

- `backend/alembic/versions/0030_execution_nodes.py`
- `backend/services/execution_nodes.py`
- `backend/api/v1/execution_nodes.py`
- `backend/tests/test_execution_nodes.py`（12 用例）
- `scripts/audit/probe_node001_api.py`（副本库 + uvicorn 真实 HTTP 探针）
- `frontend/src/services/executionNodes.ts`
- `frontend/src/test/executionNodes.test.tsx`（5 用例）

修改：

- `backend/db/models.py`（`ExecutionNodes` / `ExecutionNodeEvents`）
- `backend/core/rbac_catalog.py`（`node.read` / `node.manage` + 三个项目角色 + `WRITE_PERMISSION_CODES`）
- `backend/main.py`（注册路由 + `RBAC_WRITE_PREFIXES` 加 `/api/v1/execution-nodes`）
- 基线同步：`test_migrations.py`（HEAD=0030 + 两表）、`test_authz_rbac_isolation.py`（51/105/0030/observer 16 码）、`test_project_scope_extensions.py`（51/105）、`test_project_profile.py`、`test_tool_lifecycle.py`、`test_tool_health.py`（HEAD）、`test_developer_center.py`（端点 193 → 200）
- `frontend/src/pages/RangeNodesPage.tsx`（整页重写）
- `frontend/src/config/navigation.tsx`（`range-nodes` 描述改为真实台账说明）

## 五、数据库和迁移

| 项 | 内容 |
|---|---|
| 迁移 | `0030_execution_nodes`（`down_revision=0029_tool_health_checks`） |
| 新表 | `execution_nodes`（21 列，`node_ref` 唯一，索引 `status` / `last_heartbeat_at` / `project_id`）；`execution_node_events`（8 列，`event_id` 唯一，索引 `node_pk` / `created_at`，`ON DELETE CASCADE`） |
| 权限 | +2 码（51），授权 +5 行（105）：`node.read` 给 redteam/blueteam/observer，`node.manage` 只给 superadmin |
| 真实库 | 已升级（自动备份 `test_database.db.bak-20261225230939`）；**53 表**；`permissions 51 / role_permissions 105`；`project_memberships` 仍 **0 行**；`execution_nodes 0 行`（不预置假节点） |
| 升降级 | `test_migration_0030_roundtrip_on_isolated_database`：独立库 upgrade → downgrade 到 0029（两表消失、`tool_health_checks` 与 `findings` 保留）→ 再 upgrade；downgrade 同时回收两个权限码 |

## 六、API 变化

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/execution-nodes` | `node.read` | `status`（多值逗号）/ `node_type` / `project_id` / `limit`；返回 `{total, summary, items, heartbeat_timeout_seconds}`；状态筛选在应用层按计算状态过滤 |
| POST | `/api/v1/execution-nodes` | `node.manage` | 201；响应含 **一次性** `token` + `token_notice`；非法类型/并发/项目 → 422；写审计 |
| GET | `/api/v1/execution-nodes/{ref}` | `node.read` | 详情 + 最近 20 条事件；项目节点非成员 404 |
| GET | `/api/v1/execution-nodes/{ref}/events` | `node.read` | 历史（不含明文） |
| POST | `/api/v1/execution-nodes/{ref}/heartbeat` | **节点令牌** | 无 JWT；缺/错令牌统一 401（不区分节点是否存在）；停用 403；返回 `status / running_tasks / available_slots / next_heartbeat_seconds` |
| POST | `/api/v1/execution-nodes/{ref}/status` | `node.manage` | `offline` / `draining` / `disabled`；`online` → 422；写审计 |
| POST | `/api/v1/execution-nodes/{ref}/rotate-token` | `node.manage` | 旧令牌立即失效，新明文只返回一次；`risk=high` 审计 |

OpenAPI：**200 operations / 167 paths**（+7）。心跳路由在中间件写闸门之外（`RBAC_WRITE_PREFIXES` 显式排除说明写在注释里），因为它本来就不用用户身份。

## 七、前端变化

- `/range/nodes` 从说明页变为真实台账页；数据全部来自 `/api/v1/execution-nodes`。
- 统计卡（总数 / 在线 / 占用·上限 / 可接槽位）与列表同源于一次响应，不各算一套。
- 状态一律用后端 `status` + `status_reason`，**不在前端推算在线**。
- 令牌只展示一次，关闭后只能轮换；页面明确写"服务端只保存摘要"。
- 非管理员不渲染注册/停用/轮换入口（仅体验层，真实拦截在后端）。
- 失败如实展示：列表 404 → "执行节点加载失败" + 后端 message；操作 403 → 原样报错。

## 八、工具调用结果（真实）

本批次**不涉及外部工具调用**（节点是执行侧算力台账，不是工具），因此没有"工具执行"证据；这一点如实记录，不用 Mock 填补。真实 HTTP 探针覆盖的是节点自身的认证与状态语义（见 §10）。

## 九、测试命令

```powershell
# 后端专项
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests\test_execution_nodes.py -q -p no:cacheprovider
# 受影响基线
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests\test_migrations.py backend\tests\test_authz_rbac_isolation.py backend\tests\test_project_scope_extensions.py backend\tests\test_project_profile.py backend\tests\test_tool_lifecycle.py backend\tests\test_developer_center.py backend\tests\test_tool_health.py -q -p no:cacheprovider
# 后端全量
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider
# 副本库 + 真实 HTTP
.\backend\venv\Scripts\python.exe scripts\audit\probe_node001_api.py
# 前端
cd frontend; npx tsc --noEmit; npx vitest run --maxWorkers=1; npm run build
```

## 十、真实运行结果

| 检查 | 结果 |
|---|---|
| `test_execution_nodes.py` | **12 passed / 16.16s** |
| 受影响基线子集（8 文件） | 首跑 **1 failed / 153 passed**（observer 权限码断言落后），修正后 `test_authz_rbac_isolation.py` **28 passed / 77.38s** |
| 后端全量 | **478 passed / 0 failed / 704.01s** |
| 前端 `tsc --noEmit` | exit 0 |
| 前端 `vitest`（本页） | **5 passed / 37.52s** |
| 前端 `vitest`（全量） | **104 passed / 17 files / 882.44s**（上批 99 / 16 + 本页 5） |
| 前端 `npm run build` | `✓ built in 28.21s` |
| 真实 HTTP 探针 | **RESULT PASS 46/46**（uvicorn 8015，副本库迁移 0030，真实 JWT + 真实节点令牌） |
| 真实库迁移 | `0029 → 0030`，备份 `test_database.db.bak-20261225230939`，53 表 / 51 码 / 105 授权行 / `project_memberships` 0 行 |
| 生成器 | `routes=200 openapi_paths=167 operations=200 tables=53 pages=48`；`200 endpoints in 28 modules`；`48 pages, missing 0`；`tables 53 orm 51 rev 0030_execution_nodes` |

## 十一、失败项目

| 失败 | 原因 | 处置 |
|---|---|---|
| `tsc` 报 `Property 'user' does not exist on type 'AuthContextValue'` | 页面写 `const { user } = useAuth()`，而上下文只暴露 `session` | 改为 `const { session } = useAuth()` + `isAdminUser(session?.user)`，tsc exit 0 |
| 前端用例 1 失败：找不到 `421 秒前` 的 title | antd `Tooltip` 的 title 不落在 DOM 属性上，只有 hover 才渲染 | 改为断言页面上真实可见的 `12 秒前` / `421 秒前` 文本（同样证明来自后端字段） |
| 前端用例 2 失败：找不到按钮 `注册` | antd 给两字中文按钮自动插空格（`注 册`） | 用 `/^注\s*册$/` 匹配；并补齐 `fireEvent.change` 触发受控表单 |
| 探针 2 条失败 | ① `token_hint` 实为 `…` + 末 6 位（断言写成裸 6 位）；② 无项目角色账号读列表实为 **403**（`node.read` 来自项目角色），断言写了 200 | 均为**探针预期写错**，按真实语义修正；并把跨项目隔离改成"副本库造项目 B + B 方成员"的真实验证，46/46 PASS |

## 十二、未落地部分

- **任务按节点派发**：`execution_nodes` 只记录"谁能接活"，`executor.py` 仍是进程内 Worker 池，尚未按 `available_slots` / `capability_tags` 选节点。
- **节点侧执行器进程**：没有 agent 进程去拉任务、跑工具、回传结果；当前节点只能"报告自己在线"。
- **节点资源采集**：CPU / 内存 / 磁盘未采集（避免伪造数字，字段也没建）。
- **节点离线告警**：`heartbeat_timeout` 只是计算态，未推送告警（等 Phase 9 通知与 Phase 5 蓝方告警）。
- **浏览器点击级走查**：未做（缺可登录测试账号，见 §13）。

## 十三、依赖外部条件

| 条件 | 影响 | 现状 |
|---|---|---|
| 真实业务账号密码（`yeling`） | 无法用真实账号登录走查 `/range/nodes` | 阻塞；用副本库 + JWT + 节点令牌的 HTTP 探针替代 |
| 真实第二台机器/靶场主机 | 无法验证"远程节点在另一台机器上报心跳" | 阻塞；当前只验证协议与状态机（同一进程内 curl 等效） |

## 十四、文档更新

- `docs/status/TASK-NODE-001_IMPLEMENTATION_REPORT.md`（本文件，新建）
- `docs/status/CURRENT_PROJECT_STATE.md` 新增 **§0-F**
- `docs/status/FEATURE_ACCEPTANCE_MATRIX.md` 新增执行节点章节 + 更新记录
- `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`：53 表 / 0030 + 新增 **§4.3** 字段字典
- `docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`：200 / 167 与节点端点行
- `docs/planning/NEXT_DEVELOPMENT_ROADMAP.md` §3.12 总任务书批次表更新
- `docs/status/DEVELOPMENT_GAP_ANALYSIS.md` 追加"已消除的差距（NODE-001）"
- 生成器产物重跑：`api_inventory_snapshot.json`、`docs/api/02`、`docs/api/03`、`docs/architecture/DATABASE_SCHEMA.md`

## 十五、回滚与风险

- **回滚**：`alembic downgrade 0029_tool_health_checks` 只删两张节点表与两个权限码（先删 `role_permissions` 再删 `permissions`），不动 `tool_health_checks` / `findings` / 项目与环境数据；应用侧删 `include_router` 与页面即回到 0029 行为。
- **风险 1**：`status` 列是**配置状态**，API 返回的 `status` 是计算态，两者同名；已在 ORM docstring、API docstring 与前端注释三处写明，避免后来者误读。
- **风险 2**：心跳令牌当前无过期时间，只有轮换；泄露后需管理员手动轮换（已提供接口 + 高风险审计）。
- **风险 3**：`heartbeat_timeout` 依赖服务端时钟；若部署在多机且时钟漂移，需要 NTP 校时（当前单机）。
- **风险 4**：`scope_query(include_unassigned=True)` 让平台级节点对所有项目角色可见；这是刻意设计（平台算力共享），但若未来节点上挂了项目敏感信息，需要改成显式授权表。

---

## 阶段状态

| 项 | 状态 |
|---|---|
| 迁移 0030 / ORM / 服务 / API / 前端 / 专项测试 / 真实 HTTP | `TESTED` |
| 任务按节点派发 / 节点侧执行器 / 资源采集 / 离线告警 / 浏览器走查 | `NOT_IMPLEMENTED` |
| 总体 | **`TESTED`**（未达 `PRODUCTION_ACCEPTED`，缺真实账号浏览器验收与第二台真实节点） |
