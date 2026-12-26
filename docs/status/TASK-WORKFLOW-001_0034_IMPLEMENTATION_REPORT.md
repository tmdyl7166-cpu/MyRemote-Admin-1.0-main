# TASK-WORKFLOW-001 实施报告：工作流引擎（迁移 0034）

> 批次：Phase 3 第四批（TASK-WORKFLOW-001）。上一批（0033）交付了工具 15 态状态机与统一执行引擎；
> 本批在同一执行底座上**只加表、只加编排层**，`tool` 节点直接复用 `tool_run`，不新建第二套执行器、不新建队列、
> 不新增权限码。所有"已通过"均以本机实测日志为准；未执行的内容在 §12 明确标 `NOT_IMPLEMENTED`。

## 一、审计结果（改动前的真实状态）

| 审计项 | 改动前事实 | 结论 |
| --- | --- | --- |
| 编排能力 | 任务（`test_tasks`）→ 执行（`task_executions`）只有单步/内置 Runner 链，没有"多步骤 + 依赖 + 审批 + 版本"的概念 | 缺一层可发布、可审计的编排，需要新建表而不是改任务表 |
| 执行底座 | `tool_run.enqueue_run()` + `wait_for_run()` 已能按工具真实执行并落证据（0033 交付，4 个内置适配器） | 工作流的工具节点应直接调用它，不允许另写执行通道 |
| 队列 / Worker | `task_queue` / `workers` 表存在但 0 行；代次栅栏只在队列写入侧生效 | 不做分布式调度，本批工作流在本机进程内推进 |
| 权限基线 | 51 权限码 / 105 role_permissions | 工作流语义可完全用既有 `task.read/create/update/approve` 表达，**不新增权限码** |
| 端点基线 | 223 operations / 188 paths / 30 modules | 新增 11 条路径（13 个 operation）后应到 236 / 199 |
| 真实库 | 已升到 `0033_tool_state_machine_runs`，58 表，`attack_tools` 38 行 | 迁移 0034 只加 6 表，不动既有表结构与数据 |

## 二、现有代码复用情况（禁止重复建设）

| 需求 | 复用对象 | 处理方式 |
| --- | --- | --- |
| 工具执行 | `backend/services/tool_run.py`（`enqueue_run` / `wait_for_run`） | 节点执行只做"入队 + 等结果 + 回写 `tool_run_ref`"，预检失败原因原样透传 |
| 鉴权 / 项目隔离 | `AuthzContext`、`scope_query`、`require()` | 11 条端点全部走同一套项目作用域，跨项目一律 404 |
| 观察方只读 | `main.py::observer_read_only_guard` + `security.get_current_admin_user` | 不新写闸门，写请求由既有闸门 403 挡住 |
| 审计 | `developer_center.security.audit.write_audit` | 新增 `workflow.create` / `workflow.publish` / `workflow.run.start` / `workflow.version.freeze` / `workflow.approval.reject` |
| 幂等 | 既有客户端幂等键约定 | 落 `workflow_runs(idempotency_key)` 唯一约束 + `idempotent_hit` 账本，不新建幂等中间件 |
| 前端框架 | antd 表/抽屉/Modal、既有页面骨架、`request` 封装 | 新页沿用同一套组件与视觉，不引入新 UI 库 |
| 文档体系 | `docs/api/01–07`、`DATABASE_SCHEMA.md`、生成器 | 全部由生成器重跑产出，不手改快照数字 |

## 三、真正实现的功能

1. **图校验**：节点 key 唯一；类型白名单 `start / tool / approval / end`；边两端必须存在；**Kahn 拓扑排序查环**；必须各有且只有一个 `start` 与 `end`；`tool` 节点必须引用 `attack_tools` 已登记 `tool_key`。`canonical_graph()` 规范化后 `graph_hash()` 对同图稳定，作为版本 `content_hash`。
2. **版本生命周期**：`DRAFT → FROZEN`（冻结时固定 `content_hash` 与 `frozen_at`，重复冻结 409）→ `publish`（`current_version` 指向冻结版）。`PATCH` 只能改 name / description / enabled，改图必须新增版本；草案或未发布版本发起运行直接 409。
3. **运行推进**：按拓扑序逐节点推进；上游非 SUCCEEDED 时本节点 SKIPPED 并写 `blocked_by`；失败策略 `block` / `skip_downstream` / `continue`；终态 SUCCEEDED / PARTIAL / FAILED，**部分失败不会被算成成功**。
4. **工具节点**：复用统一执行引擎，节点行回写 `tool_run_ref`；预检未通过时把引擎给出的真实原因写进节点 `error`。
5. **人工审批**：`approval` 节点落 `workflow_approvals`（PENDING）、节点与 run 同时挂 `WAITING_APPROVAL` 后执行线程退出；通过则恢复推进，驳回则节点 FAILED + 下游 SKIPPED + run FAILED；重复决定 409；需 `task.approve`。
6. **幂等**：`(definition_id, idempotency_key)` 唯一约束；命中返回同一 run 且 `idempotent_replay=true`，并写 `idempotent_hit` 账本。
7. **事件流**：`workflow_events` 记录 run / node / approval 全生命周期，前端运行抽屉按时间线展示。
8. **前端**：`/range/workflows` 一页承载定义表、运行表、新建（JSON 图 + 项目下拉）、定义详情抽屉（版本冻结/发布 + 最近运行）、运行详情抽屉（节点明细带 `tool_run_ref`、审批通过/驳回、事件时间线）。

## 四、修改和新增文件

新增：

- `backend/alembic/versions/0034_workflow_engine.py`（6 表 + 26 索引 + `_has_table` 幂等守卫 + 逆序 downgrade）
- `backend/services/workflow_engine.py`（图校验 / 版本 / 运行 / 审批 / 事件 / 序列化，约 1100 行）
- `backend/api/v1/workflows.py`（11 条路由 / 13 个 operation）
- `backend/tests/test_workflow_engine.py`（12 条）
- `scripts/audit/probe_workflow001_api.py`（真实 HTTP 探针）
- `frontend/src/services/workflowEngine.ts`、`frontend/src/pages/RangeWorkflowsPage.tsx`、`frontend/src/test/workflowEngine.test.tsx`
- `docs/architecture/WORKFLOW_ENGINE_ARCHITECTURE.md`、本报告

修改：

- `backend/db/models.py`（6 个 `Workflow*` 模型）
- `backend/main.py`（挂载 `workflows_router`，prefix `/api/v1`）
- `backend/tests/test_developer_center.py`（端点基线 223 → 236，注释补 0034 的 13 条）
- `backend/tests/test_tool_state_and_runs.py`（`test_migration_0033_roundtrip` 去掉写死 head，先降到 0033 再按 0033 结构断言）
- `frontend/src/router/index.tsx`（`range/workflows` 路由）、`frontend/src/config/navigation.tsx`（导航项 + `BranchesOutlined`）
- `docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`、`docs/status/DEVELOPMENT_GAP_ANALYSIS.md`、`docs/status/FEATURE_ACCEPTANCE_MATRIX.md`、`docs/status/CURRENT_PROJECT_STATE.md`
- 生成器产物：`docs/api/api_inventory_snapshot.json`、`docs/api/02_API_INTERFACE_CATALOG.md`、`docs/api/03_PAGE_API_MAPPING.md`、`docs/architecture/DATABASE_SCHEMA.md`

## 五、数据库和迁移

| 表 | 列 | 要点 |
| --- | --- | --- |
| `workflow_definitions` | 11 | `ref`（对外标识）、`project_pk`、`name`、`enabled`、`current_version` |
| `workflow_versions` | 11 | `version_no`、`graph`（JSON）、`content_hash`、`status`（DRAFT/FROZEN）、`frozen_at` |
| `workflow_runs` | 23 | `ref`、`version_pk`、`status`、`failure_policy`、`idempotency_key`、`output`、时间戳 |
| `workflow_node_runs` | 21 | `node_key`、`status`、`attempt`、`blocked_by`、`tool_run_ref`、`error`、起止时间 |
| `workflow_approvals` | 14 | `ref`、`node_key`、`status`、`decided_by`、`decision_note` |
| `workflow_events` | 11 | `run_pk`、`event_type`、`payload`、`created_at` |

- 迁移链：`0033_tool_state_machine_runs` → **`0034_workflow_engine`**（head）。
- 26 个 `ix_workflow_*` 索引；每表建表前 `_has_table()` 守卫，重复执行安全；`downgrade()` 逆序删 6 表且不动 0030–0033。
- 真实库已升级：0033 → 0034，自动备份 `test_database.db.bak-20261226113157`；`attack_tools` 38 行、`task_queue` / `tool_execution_runs` 仍 0 行（不预置假数据）。
- 核验方式：`var/tmp/verify_0034_real_db.py` 只读查询列数 / 索引 / 行数。

## 六、API 变化

| 方法 | 路径 | 权限 |
| --- | --- | --- |
| GET | `/api/v1/workflows` | `task.read` |
| POST | `/api/v1/workflows` | `task.create` |
| GET | `/api/v1/workflows/node-types` | `task.read` |
| GET | `/api/v1/workflows/runs` | `task.read` |
| GET | `/api/v1/workflows/runs/{run_ref}` | `task.read` |
| POST | `/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}` | `task.approve` |
| GET | `/api/v1/workflows/{workflow_ref}` | `task.read` |
| PATCH | `/api/v1/workflows/{workflow_ref}` | `task.update` |
| POST | `/api/v1/workflows/{workflow_ref}/versions` | `task.update` |
| GET | `/api/v1/workflows/{workflow_ref}/versions/{version_no}` | `task.read` |
| POST | `/api/v1/workflows/{workflow_ref}/versions/{version_no}/freeze` | `task.update` |
| POST | `/api/v1/workflows/{workflow_ref}/publish` | `task.update` |
| POST | `/api/v1/workflows/{workflow_ref}/runs` | `task.update` + 环境写 |

- 11 条路径 / 13 个 operation；OpenAPI 223 → **236 operations / 199 paths**。
- 路由顺序要求：`/node-types`、`/runs`、`/runs/{run_ref}`、`/runs/{run_ref}/approvals/...` 必须排在 `/{workflow_ref}` 之前，否则会被路径参数吞掉。
- 错误口径：跨项目 404、观察方写 403（detail 含「查看权限」）、未登录 401、非法图 422 且带中文原因、状态冲突 409。

## 七、前端变化

- `workflowEngine.ts`：12 个调用函数 + `RUN_STATUS_META` / `NODE_STATUS_META` / `NODE_TYPE_META` / `FAILURE_POLICY_META`。
- `RangeWorkflowsPage.tsx`：定义表（版本/状态/运行数）、最新运行表、新建弹窗（项目下拉 + JSON 图编辑器 + 校验提示）、发起运行弹窗（环境下拉 + 幂等键）、定义详情抽屉（新增版本 / 冻结 / 发布 / 最近运行）、运行详情抽屉（节点表含 `tool_run_ref` 与失败原因、待审批面板（通过 / 驳回）、事件面板）。
- 路由 `/range/workflows` + 导航项 `range-workflows`（归入 Range 分组，位于 `/range/queue` 之后）。

## 八、真实工具调用结果

探针用**真实 `host_audit` 适配器**跑通 `start → tool → end`：

- run `SUCCEEDED`，3/3 节点成功，`tool_run_ref=TRUN-07277022`，对应 `tool_execution_runs` 记录 `plugin_key=host_audit`、`platform=windows`、终态 `SUCCEEDED`。
- 证据文件与双 SHA-256 由 0033 的统一引擎负责，本批未改其逻辑。
- 反例（真实失败，不是伪造）：`block` 策略下 nmap 节点失败，节点 `error` = `工具预检未通过：工具当前状态为 REGISTERED（已登记），只有 READY 可以调用`（本机未装 nmap），run `FAILED`、`end` SKIPPED。

## 九、测试命令

```powershell
# 后端专项
cd D:\D\MyRemote-Admin-1.0-main; $env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_workflow_engine.py -q -p no:cacheprovider

# 后端全量
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider

# 真实 HTTP 探针（副本库 + uvicorn 8020）
.\backend\venv\Scripts\python.exe scripts\audit\probe_workflow001_api.py

# 前端
cd frontend; npx vitest run src/test/workflowEngine.test.tsx; npx tsc --noEmit; npx vitest run --maxWorkers=1; npm run build

# 迁移与真实库核验
cd D:\D\MyRemote-Admin-1.0-main; .\backend\venv\Scripts\python.exe -m backend.db.migrate current
.\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade
.\backend\venv\Scripts\python.exe var\tmp\verify_0034_real_db.py

# 生成器
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_docs.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_database_schema_doc.py
```

## 十、真实运行结果

| 项 | 结果 | 日志 |
| --- | --- | --- |
| 后端专项 | **12 passed**（21.96s） | `pytest backend\tests\test_workflow_engine.py` |
| 真实 HTTP 探针 | **RESULT PASS 34/34**（第二轮 `workflow001-probe-e7khnw89`；第一轮 32/34 见 §11-2） | `%TEMP%\workflow001-probe-e7khnw89\probe_report.json`（`passed=34 / total=34 / failed=0`） |
| 后端全量 | **536 passed / 0 failed / 619.96s** | `var/tmp/pytest_full_workflow001_b.log` |
| 前端契约测试 | **7 passed** | 本轮输出 |
| `tsc --noEmit` | **exit 0** | `var/tmp/tsc_workflow001.log` |
| 前端全量 | **20 files / 124 tests passed / 0 failed / 935.08s** | `var/tmp/vitest_full_workflow001_b.log` |
| 生产构建 | **exit 0 / built in 24.77s** | `var/tmp/build_workflow001.log` |
| 四项回归汇总 | PYTEST / TSC / VITEST / BUILD 全 `EXIT=0` | `var/tmp/regression_workflow001.log` |
| 真实库 | 0033 → **0034_workflow_engine**，64 表，6 张 `workflow_*` 表与 26 索引就位 | 迁移日志 + `verify_0034_real_db.py` |
| 生成器 | `routes=236 openapi_paths=199 operations=236 tables=64 pages=50`；`236 endpoints in 31 modules`；`50 pages, missing 0, uncalled 42, no-service 11`；`tables 64 orm 62 rev 0034_workflow_engine` | 三个生成器实跑输出 |

## 十一、失败项目与修正记录（都是真实缺陷或真实口径，不是放宽断言）

| # | 现象 | 定位 | 处理 |
| --- | --- | --- | --- |
| 1 | 专项里 `test_rbac_and_cross_project_isolation` 断言观察方 POST `/workflows` = 404，实际 403 | 403 来自平台既有全局写闸门（`observer_read_only_guard` / `get_current_admin_user`），在路由与 `ensure_project` 之前生效 | **改断言不改后端**：断言 403 且 detail 含「观察方」；未把平台口径降级成 404 |
| 2 | 探针首轮 32/34 | ① 观察方文案实际为「观察用户仅有查看权限…」（另一处闸门措辞）；② `dev-observer` 在真实库里对该项目没有成员关系，读也是 403 | 断言改为「写 403 且含『查看权限』、读 200」；探针在副本库补一条 observer 角色成员关系作为确定性前置；二轮 34/34 |
| 3 | 后端全量首跑 534 passed / 2 failed | `test_developer_center` 写死 223 个端点；`test_migration_0033_roundtrip` 写死 `HEAD == 0033` | 端点基线改 236 并补注释；往返测试改为迁移到 HEAD 后先 `downgrade` 到 0033 再断言 0033 结构（两个方向都真跑） |
| 4 | 前端契约测试首跑 6/7 | ① `getByText('等待审批')` 命中多个元素；② antd 两字按钮渲染为 `冻 结`；③ JSON 非法用例被表单必填校验先拦下 | 改 `getAllByText`；按钮选择改正则 `/冻\s*结/`；用例先填项目与名称、用 `mouseDown` 选项 + `getElementById('graph')` 改图 |
| 5 | 写入 `workflowEngine.ts` 时环境掉线，返回"结果未确认" | 设备 `DESKTOP-N6KDEMN` 离线约 20 分钟 | 恢复后先 `Test-Path` 核验（MISSING），确认未落盘再重写；未盲目重放其它写操作 |

## 十二、未落地部分（明确标注，不冒领）

| 项 | 状态 | 说明 |
| --- | --- | --- |
| 运行级硬取消与超时强杀 | `NOT_IMPLEMENTED` | 归 TASK-EXECUTION-004；当前 `tool` 节点只有"等待超时"，被等的工具进程按自身超时收敛，不会被强杀 |
| 三级模式参数驱动工作流预算 | `NOT_IMPLEMENTED` | 同上 |
| 条件分支 / 循环 / 并行扇出 | `NOT_IMPLEMENTED` | 当前图模型只按拓扑序串行推进（并列节点也是顺序执行） |
| 跨运行结果对比 | `NOT_IMPLEMENTED` | 运行输出已结构化落库，但没有对比视图 |
| 真实账号页面走查 | `NOT_IMPLEMENTED` | `yeling` 密码未知，`/range/workflows` 目前只有前端契约测试 + build 通过，没有真人浏览器验收 |
| PostgreSQL 实测 | `NOT_IMPLEMENTED` | 本机无实例，迁移与索引只在 SQLite 真实库上验证 |

## 十三、依赖外部条件

- 真实账号浏览器验收：需要 `yeling`（或其它可写账号）密码，以及是否允许重启用户正在跑的 `uvicorn:8000` / `vite:5173`（历次询问未获答复）。
- PostgreSQL 实测：需要用户提供实例与连接串。

## 十四、文档更新

- 新增 `docs/architecture/WORKFLOW_ENGINE_ARCHITECTURE.md`（定位与边界、6 表模型、图校验、版本生命周期、运行推进、工具节点复用、审批、幂等、接口与权限口径、审计与可观测、已知边界）。
- 新增本报告；`FEATURE_ACCEPTANCE_MATRIX.md` 增 §4.10；`CURRENT_PROJECT_STATE.md` 增 §0-J；`NEXT_DEVELOPMENT_ROADMAP.md` Phase 3 表新增 WORKFLOW-001 行并重排剩余（一）（二）（三）+ 变更记录追加一行；`DEVELOPMENT_GAP_ANALYSIS.md` 顶部差距流水追加一条。
- 快照全部由生成器重跑：`docs/api/api_inventory_snapshot.json`、`docs/api/02_API_INTERFACE_CATALOG.md`、`docs/api/03_PAGE_API_MAPPING.md`、`docs/architecture/DATABASE_SCHEMA.md`（head 0034、64 表、26 个 workflow 索引）。

## 十五、回滚与风险

- **回滚迁移**：`python -m backend.db.migrate downgrade 0033_tool_state_machine_runs`（逆序删 6 表，不动 0030–0033）；真实库回滚前建议先复制 `test_database.db`。
- **回滚代码**：删除本批新增的 4 个后端文件 + 3 个前端文件 + 本报告与架构文档；还原 `models.py` / `main.py` / 两个测试基线 / 路由与导航两处挂载即可，无跨批次依赖。
- **风险**：① 运行推进在请求线程内同步执行，长图会拉长请求时间（后续可挪到队列）；② 审批挂起后恢复推进依赖再次提交执行，若进程此时重启，run 会停在 `WAITING_APPROVAL`/中断态，需要人工重跑（未做恢复扫描）；③ 幂等键只保证"同定义 + 同 key"唯一，跨定义不冲突；④ 图规模无上限校验，超大图会拖慢校验与推进。

## 阶段状态

**TESTED**：迁移 0034 / 引擎 / 11 条端点 / 前端页面，后端 536 passed、前端 20 files / 124 tests passed、真实 HTTP 34/34、真实库已升级，全部为本机实测。
**不标** `PRODUCTION_ACCEPTED`：真实账号浏览器验收、PostgreSQL 实测、硬取消与超时仍在 EXECUTION-004，三项均未做。
