# TASK-AUTH-002 实施报告：五组模块项目隔离 + Developer & Operations Control Center 权限联动 + 前端成员管理

> 时点：2026-12-25（UTC+8） · 仓库 `D:\D\MyRemote-Admin-1.0-main` · 分支 `main` · HEAD `8bdac5b5 更新TASK-AUTH-001`
> 状态口径：`CODE_ONLY` / `CONFIGURED` / `TESTED` / `PRODUCTION_ACCEPTED`（定义见 `FEATURE_ACCEPTANCE_MATRIX.md` §5）。**本轮所有条目最高到 `TESTED`，没有一条标 `PRODUCTION_ACCEPTED`**。
> 全部改动**未 commit、未 push**；真实库只做升级（有备份），未重置、未删数据、未改真实用户的项目归属。

---

## 1. 执行前检查（真实取证）

| 检查项 | 结果 | 取证 |
|---|---|---|
| Git 分支 / HEAD | `main` / `8bdac5b5 更新TASK-AUTH-001` | `git rev-parse --abbrev-ref HEAD`、`git log -1 --oneline` |
| 工作区 | 本轮开始前已清空（TASK-AUTH-001 已由用户提交）；本轮改动 29 个已跟踪文件 + 8 个新文件全部未提交 | `git status --short` |
| 0024 迁移与真实库 | 基线 `0024_auth_rbac_project_scope`（46 表 / permissions 44 / role_permissions 88 / project_memberships 0 行） | 上一批已核验；本轮升级前再跑 `migrate current` |
| `rbac_catalog.py` / `authz.py` / `AuthzContext` | 唯一事实源：`PERMISSIONS` 44 码 + 4 角色元组；`AuthzContext` 提供 `scope_query/campaign_ids/require/is_global_admin` | 直接读代码 |
| 五组模块现状 | `/analysis` `/crawler` `/content` `/egress` `/laboratories` 的表**没有** `project_id`，只有 `created_by`；实验室可经 `environment_id → test_environments.project_id` 间接归属 | `PRAGMA table_info` / 读 ORM |
| 历史数据行数 | analysis_runs 14 / crawl_runs 5 / content_jobs 3 / egress_profiles 2 / laboratories 1 / audit_log 11 | 副本库 `SELECT count(*)` |
| Developer Center | 7 个端点全部 `get_current_admin_user`（旧 admin 口径），计数一律全局 | 读 `backend/api/v1/developer_center.py` |
| 成员管理 API | `GET /admin/roles`、`GET/POST /admin/members`、`PATCH/DELETE /admin/members/{id}` 已有，**没有"改角色"接口** | 读 `backend/api/v1/admin.py` |
| 前端 | 无成员管理页；`/access-control` 只做平台限制与旧 `users.permissions` 分配 | 读 `AccessControlPage.tsx`、`config/navigation.tsx` |

审计结论写进了 `FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md` §11 与 `docs/api/06`；修改计划按"先库后接口再前端、最后测试与文档"执行，未动任何与本任务无关的模块。

---

## 2. 任务一：五组模块项目隔离

### 2.1 数据库（迁移 `0025_project_scope_extensions`）

| 表 | 新增 | 约束 |
|---|---|---|
| `analysis_runs` | `project_id` | `String`，FK → `test_campaigns.id`，`ON DELETE SET NULL`，可空，建索引 |
| `crawl_runs` | `project_id` | 同上 |
| `content_jobs` | `project_id` | 同上 |
| `egress_profiles` | `project_id` | 同上（NULL 语义＝全局公共出口 / 待归属） |
| `laboratories` | `project_id` | 同上（NULL 时由环境推导） |
| `audit_log` | `campaign_id` | 同上，供项目级审计过滤 |

设计要点（全部有实测证据）：

- **不回填**：迁移不写任何 `project_id`。历史 14/5/3/2/1 行 100% 保持 `NULL`，进入"待归属"，只有全局管理员可见 —— 不猜归属、不塞默认项目、不删数据。
- **可升级可回滚**：先在数据库副本验证 `0024 → 0025 → 0024 → 0025`，再应用到真实库。
- **SQLite 兼容坑**：Alembic 的 `op.add_column` 带外键会抛 `NotImplementedError: No support for ALTER of constraints`。实现里 `_add_column_with_fk()` 在 SQLite 上直接执行 `ALTER TABLE ... ADD COLUMN ... REFERENCES "test_campaigns" ("id") ON DELETE SET NULL`，非 SQLite 仍走 Alembic；索引单独 `op.create_index`。
- **种子幂等**：新增权限码按 `codename` 判重插入，重复 upgrade 不会产生重复行。
- **权限增量**：`permissions` 44 → **46**（`developer.center.read`、`developer.center.project.read`），`role_permissions` 88 → **93**。

迁移验证探针（`scripts/audit/probe_0025_migration.py`，副本库执行）实测输出：

```
copy was already at 0025 -> downgraded to 0024 for baseline
AFTER UPGRADE   revision=0025  permissions=46 role_permissions=93
                analysis_runs/crawl_runs/content_jobs/egress_profiles/laboratories 均有 project_id+索引
                行数 14/5/3/2/1，unassigned 与行数相同（100% NULL）
                audit_log 有 campaign_id+索引
AFTER DOWNGRADE revision=0024  permissions=44 role_permissions=88
                五表 project_id 与索引消失，audit_log.campaign_id 消失，行数不变
AFTER REUPGRADE revision=0025  permissions=46 role_permissions=93
RESULT PASS
```

真实库升级：`python -m backend.db.migrate` → `0025_project_scope_extensions`（升级前自动备份 `test_database.db.bak-20261225163114`）；`migrate verify` → `database revision is at head: 0025_project_scope_extensions`。

### 2.2 隔离实现（统一走 `backend/core/authz.py`，没有第二套机制）

| 能力 | 实现 |
|---|---|
| 对象 → 项目 | `campaign_of_analysis_run/crawl_run/content_job/egress_profile/laboratory(db, lab)`；实验室支持 `environment_id → test_environments.project_id` |
| 对象级读校验 | `ensure_analysis_run_access / ensure_crawl_run_access / ensure_content_job_access / ensure_egress_profile_access / ensure_laboratory_access`：不属于任何项目（待归属）→ 只放行 `is_global_admin`；跨项目 → **404**（`对象不存在或无权访问`，不泄露对象是否存在）并写 `audit_log(action=authz.denied, campaign_id=…)` |
| 写入归属 | `resolve_write_project(ctx, project_ref, permission)`：显式 `project_id` → `ensure_project` + 权限码；无 ref 且可从关联对象推导（环境/实验室）→ 用推导值；都推不出 → 全局管理员写"待归属"，项目成员 **422** |
| 列表 / 统计 | SQL 阶段 `ctx.scope_query(Model.project_id)` 或 `?project_id=` 显式过滤（非自己项目 404）；计数与列表同条件 |

接口改造与权限映射（不新增五组模块专属权限码，复用 0024 目录）：

| 模块 | 读 / 写权限 | 改造点 |
|---|---|---|
| `/analysis`（整文件重写） | `workspace.redteam.read` / `.write` | `AnalysisRunCreate` 加 `project_id`；创建走 `ensure_environment_access` + `resolve_write_project`；`execute_plan()` 落 `project_id` |
| `/crawler` | 同上 | 同上；`preview`（不落库）同样校验成员 |
| `/content` | 同上 | `preview` 与 `jobs` 双路径都校验；jobs 列表/详情/解读隔离 |
| `/egress`（整文件重写） | `tool.read` / `tool.manage` | 列表＝自己项目 + `project_id IS NULL` 全局项；写全走 `ensure_egress_profile_access`；`/exit-ip` 支持 `project_id` |
| `/laboratories`、`/operation-modes` | `range.read` / `range.manage` | `LaboratoryCreate` 加 `project_id`；列表/历史/恢复测试按项目过滤；`/operation-modes/switch` 仍超管（全局配置 BY_DESIGN） |

### 2.3 本轮实测暴露并修掉的真实缺陷

| 缺陷 | 现象 | 修复 |
|---|---|---|
| 写闸门未登记五组模块 | `backend/main.py` 的 `RBAC_WRITE_PREFIXES` 不含新模块 → 有写权限码的项目成员调 `/analysis/runs` 等写接口，被旧闸门 403「该写接口尚未接入项目级鉴权」，**项目成员永久写不了自己项目** | 追加 `/api/v1/{analysis,crawler,content,egress,laboratories,operation-modes,admin/project-scope}` |
| `egress.profile_to_dict` 缺字段 | 接口不回 `project_id`，前端/测试无法判断归属（专项测试 KeyError） | 补输出 `project_id` |
| 开发中心 `lab_devices` 计数 | 代码读 `LabDevices.project_id`，而该表**没有此列**（会 500） | 改经 `environment_id → test_environments.project_id` 子查询，并补 `TestEnvironments` import |

### 2.4 待归属与显式归属（新增管理端点，全部 `require_superadmin`）

| 端点 | 行为 |
|---|---|
| `GET /api/v1/admin/project-scope/unassigned` | 五类待归属分组（`total_unassigned` + `groups[].unassigned/items`），每条带 `derivable_project_hint`（**只提示，不自动采用**）与 `policy` |
| `POST /api/v1/admin/project-scope/assign` | 显式归属一条记录，写 `audit_log(action=project_scope.assign, risk=high, campaign_id=目标项目)`，返回 `previous_project_id` |
| `GET /api/v1/admin/project-scope/handover` | 项目清单 / 用户清单 / 现有成员关系 / 无项目归属账号 / 需管理员确认项，`auto_assignment=false` |

真实库探针（`scripts/audit/probe_members_api.py`，TestClient + 真实 JWT，只读）：

```
roles=4  members=0  auto_assignment=False
unassigned: analysis_run=14 crawl_run=5 content_job=3 egress_profile=2 laboratory=1
operator /api/v1/admin/members                       -> 403 {"detail":"需要超级管理员权限"}
operator /api/v1/admin/project-scope/unassigned      -> 403 {"detail":"需要超级管理员权限"}
observer /api/v1/admin/members                       -> 403 {"detail":"需要超级管理员权限"}
observer /api/v1/admin/project-scope/unassigned      -> 403 {"detail":"需要超级管理员权限"}
GET /api/v1/developer-center/audit?action=member     -> 200 (scope=system)
RESULT PASS
```

---

## 3. 任务二：Developer & Operations Control Center 权限联动

- **两层权限**：全局系统监控 `developer.center.read`（superadmin 独占）与项目业务监控 `developer.center.project.read`（superadmin + redteam/blueteam/observer 各 1 个只读码）。7 个全局端点改 `get_authz` + `ctx.require('developer.center.read')`，`actor=ctx.user`。
- **`/audit` 双模**：有全局码 → 全量（可加 `campaign_id`，`scope=system`）；否则要求项目码且强制 `AuditLog.campaign_id.in_(ctx.campaign_ids)`（`scope=project`），实现"系统审计"和"项目审计"不再混在一起。
- **新增 4 个项目业务监控端点**（SQL 阶段项目过滤）：`/project/overview`（11 类真实计数 + `data_sources` + `not_available`）、`/project/activity`、`/project/logs`（`severity=all|error|info`，源 `task_events`）、`/project/statistics`。
- **`_require_project_scope()`**：全局不传 `campaign_id` → 422；成员 0 项目 → 404；1 项目自动定位；多项目未传 → 422 + `accessible`；传了非自己项目 → 404。
- **observer 不能写**：所有 DOC 端点都是读接口，写能力仍由 `workspace.*` 与 `RBAC_WRITE_PREFIXES` 管控（专项用例 `test_observer_write_is_rejected_and_audited` 覆盖中间件与路由两层）。
- **8 类能力仍如实标注未实现**：`source_analysis`、`project_intelligence`、`llm_call_records`、`build_jobs`、`test_jobs`、`deploy_jobs`、`runtime_logs`、`error_logs` —— 仓库无表无接口，`NOT_IMPLEMENTED` 保留，未新增假端点、未返回假数字。

---

## 4. 任务三 / 四：前端成员管理与授权初始化

**前端（真实接口，无静态模拟）**：`frontend/src/pages/ProjectMembersPage.tsx`，路由 `/access-control/members`，导航挂「控制中心 → 用户与权限管理 → 项目成员与角色」。

| 页面区块 | 消费接口 |
|---|---|
| 项目成员列表（账号/展示名/项目/角色/状态/最近变更） | `GET /admin/members?campaign_id=` |
| 添加成员 | `POST /admin/members` |
| 改角色（＝移除 + 重新分配，界面明确说明后端无改角色接口） | `DELETE /admin/members/{id}` + `POST /admin/members` |
| 停用 / 启用 | `PATCH /admin/members/{id}` `{is_active}` |
| 移除 | `DELETE /admin/members/{id}`（204） |
| 角色权限详情 | `GET /admin/roles` |
| 成员操作记录 | `GET /developer-center/audit?action=member&limit=50` |
| 授权初始化清单 | `GET /admin/project-scope/handover` |
| 待归属数据 + 归属 | `GET /admin/project-scope/unassigned` + `POST /admin/project-scope/assign` |

- 每次写操作成功后**重新拉取真实数据**；403 时展示 `403 · 当前账号没有权限` + 后端原文（`后端返回：需要超级管理员权限`），不是前端自造文案。
- **授权初始化只输出清单**：项目 1 个（`本机隔离项目`）、`project_memberships` 0 行、待确认账号 `dev-admin` / `dev-observer` / `yeling-user` / `yeling-view`（后两者旧 `role` 字段分别为 `operator` / `observer`）；系统未做任何自动分配，也未用 SQL 绕过业务审计。

---

## 5. 任务五：测试与验收（本轮最终代码状态，全部重新执行）

### 5.1 后端

| 命令 | 结果 |
|---|---|
| `pytest backend\tests\test_project_scope_extensions.py -q` | **24 passed**（71.07s） |
| `pytest backend\tests\test_authz_rbac_isolation.py backend\tests\test_migrations.py backend\tests\test_developer_center.py -q` | **48 passed**（95.00s；TASK-AUTH-001 的 28 条全部保留通过） |
| **`pytest backend\tests -q`（全量，最终代码状态）** | **384 passed / 0 failed / 448.93s（7:28）** — 较 TASK-AUTH-001 的 360 passed 净增 24 条，全部来自新专项文件，无旧用例被删 |

> 说明：早前把 `test_operation_modes` 等 7 个文件放在同一条命令行跑时出现过 1 条 `test_admin_users::test_list_users_reports_roles_and_display_names` 失败（`test_operation_modes` 在共享库留下 `role='operator'` 用户，断言按字母序设计）；按标准全量执行顺序该文件先跑，本轮全量 0 失败，故不再作为缺陷对待，已在 `FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md` §11.8 如实记录。

### 5.2 新增专项 24 条（`backend/tests/test_project_scope_extensions.py`）

真实数据库记录（2 个项目 × 6 类账号 × redteam/blueteam/observer 三种角色）+ 真实 HTTP，**没有 mock 权限结果**：

1. `test_analysis_run_list_read_isolation` — 五组读隔离（分析）
2. `test_analysis_run_detail_cross_project_is_404` — 详情跨项目 404
3. `test_crawler_and_content_read_isolation` — 采集/内容读隔离
4. `test_egress_read_isolation_includes_global_profile` — 出口：自己项目 + 全局项
5. `test_laboratory_read_isolation_with_derived_project` — 实验室经环境推导
6. `test_analysis_and_crawler_and_content_write_cross_project_rejected` — 跨项目写拒（含 3 条 preview）
7. `test_write_requires_project_when_not_derivable` — 推不出项目时项目成员 422
8. `test_egress_and_laboratory_write_require_manage_permission` — 写权限码校验
9. `test_egress_summary_and_analysis_counts_are_scoped` — 统计隔离
10. `test_developer_center_project_overview_counts_are_scoped` — DOC 计数隔离
11. `test_user_without_membership_gets_nothing` — 无成员关系用户
12. `test_observer_write_is_rejected_and_audited` — observer 写拒 + `authz.denied` 审计
13. `test_role_permissions_differ_within_same_project` — 同项目不同角色
14. `test_same_user_multiple_projects_must_specify_campaign` — 多项目必传 `campaign_id`
15. `test_developer_center_project_logs_only_own_project` — DOC 日志隔离
16. `test_developer_center_project_statistics_are_scoped` — DOC 统计隔离
17. `test_developer_center_audit_two_scopes` — 审计双模
18. `test_developer_center_global_endpoints_need_system_permission` — 全局端点对项目角色 403
19. `test_member_management_api_round_trip` — 成员 5 接口往返（幂等 / 改角色 / 降权失效）
20. `test_member_deactivation_takes_effect_immediately` — 停用立即失效 + 恢复
21. `test_member_management_requires_superadmin` — 非超管 403
22. `test_unassigned_history_flow` — 待归属：不可见 → 403 → 归属 → 可见 + 审计 → 清单消失
23. `test_handover_endpoint_is_read_only` — 初始化清单只读
24. `test_migration_0025_upgrade_downgrade_replay` — 迁移升降级重放（副本库）

### 5.3 前端

| 命令 | 结果 |
|---|---|
| `npx tsc --noEmit` | exit 0 |
| `npx vitest run --pool=threads --maxWorkers=2` | **84 passed / 13 files / 223.67s**（新增 `src/test/projectMembers.test.tsx` 3 条：真实接口渲染、403 后端原文案、成员写操作 POST/PATCH/DELETE/归属 请求体契约） |
| `npm run build` | **✓ built in 25.55s** |

### 5.4 其他验收

| 项 | 结果 |
|---|---|
| `migrate current` / `migrate verify` | `0025_project_scope_extensions` / `database revision is at head` |
| 迁移升降级探针（副本库） | `RESULT PASS` |
| 真实库接口探针 | `RESULT PASS`（角色 4 / 成员 0 / 待归属 14·5·3·2·1 / 旧 operator·observer 全部 403） |
| 开发监控自测 | `development-monitor\.venv` → **48 passed / 8.50s** |
| API 清单生成器 | `gen_api_inventory.py` → `routes=180 openapi_paths=152 operations=180 tables=46 pages=44` |
| API 文档生成器 | `gen_api_docs.py` → `02 catalog: 180 endpoints in 26 modules`；`03 mapping: 44 pages, missing 0, uncalled 35, no-service pages 12` |
| 数据库结构文档生成器 | `gen_database_schema_doc.py` → `DATABASE_SCHEMA.md 38518 B`、`tables 46 orm 44 rev 0025_project_scope_extensions`、`only_db ['network_evidence']` |

---

## 6. 四段状态（本轮结论）

| 能力 | CODE_ONLY | CONFIGURED | TESTED | PRODUCTION_ACCEPTED |
|---|---|---|---|---|
| 迁移 0025（六表加列 + 索引 + 种子 46/93） | 已 | 已（真实库已升级，有备份） | 已（副本库升降级重放 + 全量回归） | 未标（无需生产环境动作，但也没有真实成员数据走查） |
| 五组模块项目隔离（读/写/统计/详情） | 已 | 已 | 已（专项 1–9 条 + 全量 384 passed） | **未做** |
| 待归属历史数据 + 显式归属 + 初始化清单 | 已 | 已 | 已（专项 22–23 + 真实库探针） | **未做**（尚未对真实历史数据执行归属） |
| 开发中心权限联动（全局 / 项目 / 审计双模） | 已 | 已 | 已（专项 10、15–18 + 既有 14 条） | **未做** |
| 前端成员与角色管理页 | 已 | 已（路由 + 导航已注册） | 已（tsc / 84 vitest / build + 接口契约探针） | **未做**（没有浏览器点选：真实库无成员，超管 `yeling` 密码未知） |
| observer 只读 / 无成员用户不可见 / 停用立即失效 | 已 | 已 | 已（专项 11–13、20） | **未做** |

**为什么不到 PRODUCTION_ACCEPTED**：`project_memberships` 仍是 0 行（任务要求只输出清单、由管理员确认），没有真实项目成员在真实环境里被授权并走查；前端未做浏览器点选（无可用超管口令）。按纪律不把"单测通过"写成"生产验收完成"。

---

## 7. 文档更新

| 文档 | 更新内容 |
|---|---|
| `docs/status/CURRENT_PROJECT_STATE.md` | 新增 §0「TASK-AUTH-002 快照」（0025 / 46 表 / 46 权限码 / 93 授权 / 152 paths / 180 ops / 成员 0 行 / 待归属 14·5·3·2·1），声明本节数字取代更早章节；§0.1 记录全量 384 passed |
| `docs/status/FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md` | 新增 §11（目标边界 / 0025 设计 / 隔离实现 / 写闸门缺陷 / DOC 联动 / 待归属 / 前端 / 测试 / 四段状态 / 待拍板） |
| `docs/status/FEATURE_ACCEPTANCE_MATRIX.md` | 新增 §4.1 九行基线（五组隔离、写闸门修复、DOC 联动、待归属、前端成员页、0025 迁移、全量回归、快照、未做的浏览器验收） |
| `docs/status/DEVELOPER_CENTER_IMPLEMENTATION.md` | 新增 §17（两层权限模型 / 11 条端点矩阵 / 项目监控真实数据源 / 未实现清单 / 前端位置 / 验证） |
| `docs/api/02_API_INTERFACE_CATALOG.md`、`03_PAGE_API_MAPPING.md`、`api_inventory_snapshot.json` | 生成器重跑（180 endpoints / 26 modules / 44 pages） |
| `docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md` | §1 数字刷新（152/180、32/44 页面有服务调用、35 未引用）；§8 五组模块与 DOC、`/admin/project-scope` 由 OPEN 改 TESTED；§9 遗留重写 |
| `docs/architecture/DATABASE_SCHEMA.md` | 生成器重写（46 表 / orm 44 / rev 0025 / 38518 B） |
| 本文件 | TASK-AUTH-002 实施报告 |

---

## 8. Git diff 摘要（未 commit / 未 push）

`git status --short`：29 个已跟踪文件被修改 + 8 个新文件未跟踪；`git diff --stat` → **29 files changed, 2074 insertions(+), 349 deletions(-)**（完整补丁见同目录 `TASK-AUTH-002_working_tree.diff`，195 KB；untracked 新文件不在 `git diff` 内，清单见下）。

**后端（14 个改动 + 2 个新文件）**

- `backend/db/models.py`：六处加列（五表 `project_id` + `audit_log.campaign_id`）
- `backend/alembic/versions/0025_project_scope_extensions.py`（新，9.0 KB）
- `backend/core/rbac_catalog.py`：+2 权限码、三角色 +1 只读码
- `backend/core/authz.py`：+5 对象→项目解析、+5 `ensure_*_access`、`resolve_write_project`、denial 带 `campaign_id`
- `backend/api/v1/analysis.py`（整文件重写）、`crawler.py`、`content_match.py`、`egress.py`（整文件重写）、`operation_modes.py`、`admin.py`（+3 端点）、`developer_center.py`（权限改造 + 4 端点 + 计数修正）
- `backend/services/plan_analysis.py`（`project_id` 落库）、`backend/services/egress.py`（项目通道 + `summary` 作用域 + `profile_to_dict` 补 `project_id`）、`backend/developer_center/security/audit.py`（`campaign_id`）
- `backend/main.py`：`RBAC_WRITE_PREFIXES` += 7 个前缀（关键缺陷修复）
- 测试：`backend/tests/test_project_scope_extensions.py`（新，39.3 KB，24 条）、`test_developer_center.py`（173→180）、`test_migrations.py`（HEAD 0025）、`test_authz_rbac_isolation.py`（observer 14、46/93、0025）

**前端（3 个改动 + 2 个新文件）**

- `frontend/src/pages/ProjectMembersPage.tsx`（新，23.9 KB）
- `frontend/src/test/projectMembers.test.tsx`（新，8.3 KB，3 条）
- `frontend/src/services/admin.ts`（+8 函数 / 3 类型，125 行）、`src/router/index.tsx`（+lazy +route）、`src/config/navigation.tsx`（+`TeamOutlined` +`access-control-members`）

**文档 / 脚本（8 个改动 + 4 个新文件）**

- `docs/status/*` 5 篇（含本报告与 `TASK-AUTH-002_working_tree.diff`）、`docs/api/*` 4 个、`docs/architecture/DATABASE_SCHEMA.md`
- `scripts/audit/probe_0025_migration.py`（新，4.1 KB）、`scripts/audit/probe_members_api.py`（新，3.1 KB）—— 两个探针从仓库根归位到 `scripts/audit/`，`0025` 探针兼容"副本已在 0025"的常态

**没有做的事**：没有 commit、没有 push、没有 reset、没有删表删数据、没有改真实用户项目归属、没有动与本任务无关的业务模块。

---

## 9. 未决 / 需要管理员拍板

1. **真实授权**：`project_memberships` 仍 0 行。`dev-admin`、`dev-observer`、`yeling-user`（旧 operator）、`yeling-view`（旧 observer）要不要进 `本机隔离项目`、以什么角色进，需要管理员在「项目成员与角色」页逐个确认（每次分配写审计）。
2. **待归属历史数据**：14/5/3/2/1 条仍在待归属，`derivable_project_hint` 只提示不自动采用；是否全部归入现有唯一项目，需要管理员逐条确认后点「归属」。
3. **两个只读权限码的边界**：`developer.center.project.read` 授给了 redteam/blueteam/observer。若产品口径是"只有红蓝方可看项目业务监控"，observer 这一条可以撤（当前无成员关系，撤掉不影响任何现有账号）。
4. **egress 双通道**：保留 `project_id IS NULL` 全局出口，因为爬虫与内容匹配运行时仍调 `egress.active_proxy(db)`；纯项目化会打断执行链路，需要单独评估。
5. **浏览器验收**：没有超管口令，前端只到 `tsc` / `vitest` / `build` + 真实库接口契约层。要补 `PRODUCTION_ACCEPTED`，需要提供可登录的超管账号，并在真实项目里加至少 1 名项目成员走一遍跨项目拒绝。
