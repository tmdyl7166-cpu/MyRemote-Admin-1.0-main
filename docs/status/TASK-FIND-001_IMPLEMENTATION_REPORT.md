# TASK-FIND-001 实施报告：统一发现项（findings）闭环

> 阶段：**Phase 1 · 基础安全和统一数据底座 → 统一结果/发现项**
> 时间：2026-12-25（UTC+8） · 仓库：`D:\D\MyRemote-Admin-1.0-main` · 分支 `main` · HEAD `790ffb83`
> 结论：发现项从"执行结果里的一个数组"升级为**可去重、可计数、可流转、可追溯、可隔离**的持久化业务对象；全部改动**未提交**。
> 状态：`TESTED`（后端 12 专项 + 前端 5 契约 + 副本库迁移 17/17 + 真实 HTTP 27/27）。`PRODUCTION_ACCEPTED` 未标（未在真实业务账号下走查浏览器）。

---

## 一、审计结果（改动前的真实状态）

| 事实 | 取值 | 取证 |
|---|---|---|
| 执行结果形态 | `task_executions.output["tool_result"]["findings"]` 只是 JSON 数组，随执行记录留存 | 读 `backend/services/tool_result.py`、`executor.py` |
| 是否存在 findings 表 | **不存在**（ORM 44 类，无 findings / finding_events） | `models.py` 全文 + 真实库 48 表核对 |
| 是否可跨执行去重 | 不能。同一对象重复出现会变成 N 条 JSON 条目，无法统计"复现次数" | 代码路径 |
| 是否可流转/关闭 | 不能，无状态机 | — |
| 是否可被观察方/蓝方读到 | 不能，只有任务结果页能看单次执行 | 前端页面盘点 |
| 迁移 head | `0027_tool_lifecycle_seed` | `python -m backend.db.migrate verify` |

**结论**：`findings` 是"统一结果 → 发现项 → 证据 → 报告"链路上唯一缺失的一环，不建它，后续蓝方事件关联（Phase 5）没有可对齐的实体编号。

## 二、现有代码复用情况

| 复用的既有能力 | 用法 |
|---|---|
| `AuthzContext.require / scope_query / ensure_campaign / ensure_project` | 列表在 SQL 阶段收项目范围；详情/PATCH 走 `ensure_campaign`，越权统一 404 |
| `backend/services/tool_result.py` 的 `normalize_severity` | 严重级归一化复用五档（critical/high/medium/low/info），不另立枚举 |
| `write_audit(...)` | PATCH 走既有审计（脱敏 + campaign_id） |
| `task_executions` / `test_tasks` / `test_environments` / `evidence_records` | 只存引用（id + 业务编号），不复制数据 |
| `executor.execute_task` 主流程 | 在 `output["tool_result"]` 之后追加一次 `record_findings`，**不改执行链语义**，旧 output 键全部保留 |
| 0026 迁移模板 | 幂等建表 + `sa.text` 判重 + 反向 downgrade |

**没有**新建：第二套任务表、第二套证据表、第二套 RBAC、手工创建发现项的写入口。

## 三、真正实现的功能

1. **指纹去重**：`fingerprint = sha256(project_id|tool_key|kind|subject)`，带 `UNIQUE` 约束；同一致命四元组只留一行。
2. **复现计数**：重复出现时 `occurrences += 1`、刷新 `last_seen_at`、更新 `execution_id`/`detail`、合并证据（上限 20 条），并写 `reproduced` 事件。
3. **严重级只升不降**：同一条发现项被更宽松的解析结果覆盖时不会降级（避免"扫一次就不严重了"）。
4. **自动重开**：原状态 `fixed / verified / ignored / false_positive` 的发现项再次出现 → 状态回 `open`、清 `resolved_at`、追加 `status_changed` 事件。
5. **状态机白名单**：七态 `open / triaged / accepted / fixed / verified / ignored / false_positive`，只允许 `ALLOWED_TRANSITIONS` 中的流转；非法流转抛 `InvalidTransition`（API 层 422）。
6. **事件流（只追加）**：`finding_events`（`event_id` 唯一、`finding_pk` 级联），记录 created / reproduced / status_changed / assigned 及操作者、备注、payload。
7. **通过的检查不入库**：`passed=True` 的内置检查（如"安全响应头已设置"）只进 `tool_result.metrics`，不生成发现项——避免把"正常"当"发现"。
8. **无项目不落库**：任务未关联项目时返回 `skipped_reason`，执行器把它写进输出和事件，**不静默丢弃**。
9. **四个 API**：`GET /findings`（列表+真实汇总）、`GET /findings/{ref}`（详情+历史）、`GET /findings/{ref}/events`、`PATCH /findings/{ref}`（需 `finding.manage`）。**没有 POST 创建入口**。
10. **写闸门接线**：`/api/v1/findings` 加入 `RBAC_WRITE_PREFIXES`，否则会被旧闸门以"尚未接入项目级鉴权"误拦（实测踩到并修复）。
11. **RBAC**：新增 `finding.read`（"发现项读取"）、`finding.manage`（"发现项处置"）；superadmin 49、redteam 21（+read+manage）、blueteam 15（+read）、observer 15（+read）；`finding.manage` 进 `WRITE_PERMISSION_CODES`。
12. **前端**：`/findings` 页（统计卡 / 状态与严重级筛选 / tool_key 过滤 / 详情抽屉 / 白名单处置 / 历史时间线 / 真实报错），导航挂在红方 `outcomes` 子组。

## 四、修改和新增文件

新增：

- `backend/alembic/versions/0028_findings_and_events.py`
- `backend/services/findings.py`
- `backend/api/v1/findings.py`
- `backend/tests/test_findings.py`（12 用例）
- `scripts/audit/probe_0028_migration.py`（副本库升降级探针）
- `scripts/audit/probe_find001_api.py`（真实 uvicorn 探针）
- `scripts/audit/phase0_facts.py`（只读事实采集器，Phase 0 基线用）
- `frontend/src/services/findings.ts`
- `frontend/src/pages/FindingsPage.tsx`
- `frontend/src/test/findings.test.tsx`（5 用例）

修改：

- `backend/db/models.py`（`Findings`、`FindingEvents`）
- `backend/main.py`（挂 `findings_router` + `RBAC_WRITE_PREFIXES` 加 `/api/v1/findings`）
- `backend/services/executor.py`（`record_findings` 接线 + `output["findings_persisted"]` + 事件 payload 三键）
- `backend/core/rbac_catalog.py`（2 个权限码 + 三角色分配 + WRITE 集合）
- 基线同步：`test_migrations.py`(0028)、`test_authz_rbac_isolation.py`(49/100/0028、observer 15)、`test_project_scope_extensions.py`(49/100/0028)、`test_project_profile.py`、`test_tool_lifecycle.py`、`test_developer_center.py`(191)
- 前端：`router/index.tsx`（`/findings`）、`config/navigation.tsx`（导航项）

## 五、数据库和迁移

- `0028_findings_and_events`（`down_revision = 0027_tool_lifecycle_seed`）
  - `findings`：`project_id` NOT NULL→`test_campaigns(id)`、`fingerprint` UNIQUE、`severity`、`status`（默认 `open`）、`occurrences`、`first_seen_at`/`last_seen_at`/`resolved_at`/`verified_at`、`evidence_ids` JSON、`assignee_id`、`resolution_note`、`ignored_reason`、`source`；索引：`project_id`、`(project_id,status)`、`(project_id,severity)`、`tool_key`、`task_id`、`execution_id`、`last_seen_at`。
  - `finding_events`：`finding_pk` → `findings(id)` CASCADE、`event_id` UNIQUE、`event_type`、`from_status`/`to_status`、`actor_id`/`actor_name`、`note`、`payload`。
  - 种子：`finding.read`、`finding.manage` + 角色授权行（redteam/blue/observer/superadmin）。
  - `downgrade()` 反向删表并删权限码与授权行。
- **副本库探针**：`scripts/audit/probe_0028_migration.py` → **RESULT PASS（17/17）**：upgrade→downgrade→upgrade→replay 全通；`permissions 47↔49`、`role_permissions 94↔100` 双向正确；业务行数（test_campaigns 1 / test_tasks 3 / task_executions 2 / task_events 29 / evidence_records 4 / attack_tools 34 / capability_catalog 17 / project_memberships 0 / analysis_runs 15）全程不变。
- **真实库**：已从 `0027` 升级到 `0028`（`python -m backend.db.migrate upgrade`，自动备份 `test_database.db.bak-20261225212719`）；升级后 `verify` → `at head`；48 → **50 表**；`project_memberships` 仍 **0** 行。
- 结构文档：`docs/architecture/DATABASE_SCHEMA.md` 由 `gen_database_schema_doc.py` 重新生成（`tables 50 orm 48 rev 0028_findings_and_events`）。遗留：`network_evidence` 为历史直建表（无 ORM），已记入 Phase 0 缺口。

## 六、API 变化

| 方法 | 路径 | 权限 | 项目范围 |
|---|---|---|---|
| GET | `/api/v1/findings` | `finding.read` | `scope_query` SQL 级收口；`project_id` 走 `ensure_project` |
| GET | `/api/v1/findings/{finding_ref}` | `finding.read` | `ensure_campaign`，跨项目 404 |
| GET | `/api/v1/findings/{finding_ref}/events` | `finding.read` | 同上 |
| PATCH | `/api/v1/findings/{finding_ref}` | `finding.manage` | 同上；非法流转 422；未知处理人 422 |

计数：`OpenAPI 191 operations / 160 paths / 27 modules`（上一轮 187/157/26）。

## 七、前端变化

- 新页面 `/findings`（红方 `outcomes` 子组）：真实统计（总数 / 累计复现 / 严重+高危 / 已修复待复测）、状态与严重级筛选、tool_key 过滤、详情抽屉（编号、指纹、项目/环境/目标/任务/执行、证据、说明、建议）、白名单处置（只列 `allowed_transitions`，提交走 PATCH，失败原因原样展示）、历史时间线。
- 页面显式声明"不提供手工新建发现项"，避免伪造。
- 前端页面总数 46 → **47**；`03 mapping: 47 pages, missing 0, uncalled 34, no-service pages 12`。

## 八、工具调用结果

本轮不新增工具适配器；发现项消费的是既有统一结果契约。端到端用例 `test_executor_writes_findings_persisted_output` 用真实内置 `web_security_runner` 对本地回环目标执行一次，断言：

- `output["tool_result"]` 存在；
- `output["findings_persisted"]` 结构完整（persisted / skipped_checks / errors / skipped_reason）；
- 库中 `findings` 行数与 `persisted` 严格一致，且 `project_id` 正确。

## 九、测试命令

```powershell
# 后端专项
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests\test_findings.py -q -p no:cacheprovider

# 副本库迁移探针
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\probe_0028_migration.py

# 真实 HTTP 探针（副本库 + 迁移 + uvicorn 8013）
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\probe_find001_api.py

# 前端
cd frontend; npx tsc --noEmit; npx vitest run --maxWorkers=1; npm run build
```

## 十、真实运行结果

| 项 | 结果 | 证据 |
|---|---|---|
| 后端专项 `test_findings.py` | **12 passed**（54.18s） | 本轮实跑 |
| 后端全量 | **459 passed / 0 failed / 565.55s**（重跑于基线修正后） | `pytest backend\tests -q -p no:cacheprovider` |
| 副本库迁移 | **RESULT PASS 17/17** | `probe_0028_migration.py`，workdir `C:\Users\Y\AppData\Local\Temp\probe_0028_wfv3s4lw` |
| 真实 HTTP | **RESULT PASS 27/27** | `probe_find001_api.py`，workdir `C:\Users\Y\AppData\Local\Temp\find001-probe-jbql9w22` |
| 前端 `tsc --noEmit` | exit 0 | 本轮实跑 |
| 前端 `vitest`（全量） | **16 files / 97 tests passed**（1108.84s） | 本轮实跑 |
| 前端 `build` | **built in 29.58s** | 本轮实跑 |

HTTP 探针关键断言（逐条 PASS）：未登录 401；红方只见自己项目 1 条（occurrences=2，最近执行 `EXE-FIND001-A2`）；汇总与条目自洽；详情 `created`/`reproduced` 各 1；`allowed_transitions` 与后端白名单一致；跨项目按编号 404；PATCH 合法流转变为 `triaged` 且落库；非法流转 422；未知处理人 422；观察方 PATCH 403；蓝方 PATCH 404；无成员关系用户列表 403、详情 404；超级管理员跨项目可见；`tool_key` / `severity` 过滤真实生效；`permissions 49 / role_permissions 100`；`audit_log` 记录 `finding.update`；OpenAPI 仅 3 路径 4 操作、只有 1 个写方法。

## 十一、失败项目

- 首次全量出现 1 处基线失败：`test_roles_matrix_endpoint_matches_seed` 断言 observer `permission_count == 14`，实际 15（`finding.read` 已分配）。这是**测试基线落后于迁移**，已同步为 15 并加注释说明，未放宽任何安全断言（观察方仍不得有写码）。
- `test_findings.py` 首版两处失败均为用例自身问题：① 用户 email 未加随机后缀触发 UNIQUE；② 详情里"首次发现"同时出现在描述项与事件标签，`getByText` 命中多个。均按真实语义修正，未跳过用例。

## 十二、未落地部分

- 报告中心尚未消费发现项（Phase 1 报告段 / Phase 8 一起做）。
- 蓝方事件关联（`DETECTED/NOT_DETECTED/UNKNOWN`）尚未接入发现项（Phase 5）。
- 前端**浏览器真实走查**（登录后点击、截图）未做：`yeling` 密码未提供，当前只有页面契约测试。
- 发现项指纹目前不含 `environment_id`（同一项目同一对象跨环境会合并）；是否需要按环境拆分为独立维度，待 Phase 2 工具适配器落地后按真实数据判定（已在 `findings.py` docstring 标注）。

## 十三、依赖外部条件

- 浏览器验收需一个可登录的项目成员账号（或允许使用超级管理员口令）。
- 真实工具（nmap/syft/grype）仍 NOT_FOUND，因此"外部工具产生发现项"这条链路只有适配器与契约，没有真实二进制证据（与 TASK-TOOL-001 的结论一致）。

## 十四、文档更新

- 本报告（新增）。
- `docs/status/CURRENT_PROJECT_STATE.md`：新增 §0-D 快照（0028 / 50 表 / 49 权限 / 191 操作 / 47 页面 / 459+97 测试）。
- `docs/status/FEATURE_ACCEPTANCE_MATRIX.md`：新增"统一发现项"行（`TESTED`）。
- `docs/status/FULL_REPOSITORY_AUDIT.md`：新增 Phase 0 基线章节（历史 §1–§9 标注为 2026-12-24 快照，不覆盖）。
- `docs/api/02_API_INTERFACE_CATALOG.md`、`03_PAGE_API_MAPPING.md`、`api_inventory_snapshot.json`、`docs/architecture/DATABASE_SCHEMA.md`：由生成器重新生成。
- `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`、`06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`：手工补 findings 字段字典与状态。

## 十五、回滚与风险

- 回滚：`alembic downgrade 0027_tool_lifecycle_seed`（探针已证明可降级且业务行不丢），同时回退 `main.py` 的 router 与 `RBAC_WRITE_PREFIXES` 两处、`executor.py` 的 `record_findings` 调用。真实库升级前备份：`test_database.db.bak-20261225212719`。
- 风险 1：`record_findings` 在 executor 主流程内调用，若它抛异常会影响执行结果落库。当前实现每条用 `db.begin_nested()` 且在 executor 侧包了 try，失败写入 `output["findings_persisted"]["errors"]` 与事件 `finding_errors`，**不改变任务本身的成功/失败判定**。
- 风险 2：`PATCH` 允许直接 `severity` 校正（人工降级通道）。这是有意的处置入口，但需在 Phase 8 统计里区分"机器判定"与"人工校正"，已在模型加 `source` 字段预留。
- 风险 3：`/api/v1/findings` 进入 `RBAC_WRITE_PREFIXES` 后，写操作完全依赖路由级 `finding.manage`；若将来新增 `/findings/**` 写接口而不加权限，会被中间件放行到路由。已在 `findings.py` 顶部写明"本模块不提供创建入口"作为约束。
