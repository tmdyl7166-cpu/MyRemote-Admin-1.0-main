# DOC 当前实现审计（TASK-DOC-001）

- 审计对象：Developer & Operations Control Center（下称 DOC），仓库 `D:\D\MyRemote-Admin-1.0-main`
- 审计时工作区状态：分支 `main`，HEAD `8bdac5b5 更新TASK-AUTH-001`，`origin/main...main = 0 0`
- 工作区含 TASK-AUTH-001（已提交）之后 TASK-AUTH-002 的全部未提交改动；本次审计**未** reset / checkout / clean / commit / push
- 数据库：`test_database.db`，`alembic_version = 0025_project_scope_extensions`
- 审计脚本（只读）：`scripts/audit/doc_capability_audit.py` → `docs/status/doc_audit_facts.json`；`scripts/audit/count_tables.py`
- 端到端闭环脚本：`scripts/audit/doc_e2e_closure.py` → `docs/status/doc_e2e_result.json`（在数据库副本上运行，不写真实库）

## 1. 事实底稿（全部为脚本实测，非文档引用）

| 指标 | 实测值 | 取证方式 |
| --- | --- | --- |
| 迁移版本 | `0025_project_scope_extensions` | `python -m backend.db.migrate current` |
| 表数量 | 46（45 张业务表 + `alembic_version`） | `scripts/audit/count_tables.py` 读 `sqlite_master` |
| 权限码 | 46 | 读 `permissions` 表 |
| 角色授权关系 | 93 | 读 `role_permissions` 表 |
| 角色 | 4（superadmin / redteam / blueteam / observer） | 读 `roles` 表 |
| 项目成员关系 | **0** | 读 `project_memberships` 表 |
| 用户 | 5 | 读 `users` 表 |
| OpenAPI | 152 paths / 180 operations / 180 routes | `app.openapi()` + 路由表 |
| 后端模块（按路由前缀分组） | 25 组 | `doc_audit_facts.json → modules` |
| 前端页面 | 56 个 `.tsx`，其中 44 个有真实接口调用 | 扫描 `frontend/src/pages` + `services/*.ts` |
| 开发中心端点 | 11 个 | `doc_audit_facts.json → modules["developer-center"]` |

模块端点分布（实测）：

```
tasks 21 / redteam 19 / admin 17 / environments 14 / developer-center 11 / range 10 /
tools 9 / egress 8 / projects 8 / credentials 7 / analysis 6 / content 6 / crawler 6 /
scenarios 5 / auth 4 / capabilities 4 / evidence 4 / platform 4 / attack-tools 3 /
laboratories 3 / operation-modes 3 / reports 3 / events 2 / health 2 / status 1
```

真实库业务行数（审计取样，非全部）：

```
test_campaigns 1 / test_environments 1 / test_tasks 3 / task_events 29 / task_executions 2 /
evidence_records 4 / reports 1 / analysis_runs 14 / crawl_runs 5 / content_jobs 3 /
egress_profiles 2 / laboratories 1 / lab_events 11 / range_targets 2 / attack_tools 32 /
attack_scenarios 8 / api_endpoints 173 / api_calls 1856 / audit_log 11 / tool_imports 1 /
project_memberships 0
```

## 2. 能力逐项判定（用户点名的 22 类 + 证据与报告 = 23 项）

判定规则（本次执行口径）：

- `PRODUCTION_ACCEPTED`：在真实部署环境、真实用户、真实浏览器/客户端操作下验收通过。**本次无任何一项满足**（无生产库、无部署环境、超管密码未知无法浏览器登录）。
- `TESTED`：页面 + API + 业务服务 + 数据库真实连通，且有本次或既有可复现的自动化/脚本实测证据。
- `CONFIGURED`：配置与接线存在，但缺少可复现的执行证据。
- `CODE_ONLY`：代码/接口存在，未验证真实运行链路。
- `NOT_IMPLEMENTED`：仓库内无对应数据模型或无服务实现。

| # | 能力 | 判定 | 证据 | 缺口 |
| --- | --- | --- | --- | --- |
| 1 | 项目管理 | **TESTED** | `backend/api/v1/projects.py` 8 端点；`ProjectsPage.tsx`；E2E step 1/2 在副本库真实创建 `DOC-E2E-*` 并读回（字段：campaign_id/name/description/scope/status/start_date/end_date/created_by/created_at/id）；step 21/22 验证成员只见自己项目、跨项目 404 | 无项目档案结构化字段（见 §3） |
| 2 | 项目导入 | **NOT_IMPLEMENTED** | `developer_center.py` `NOT_IMPLEMENTED` 含 `external_projects`；全仓无 zip/git/URL 导入服务 | 无导入入口、无导入记录表 |
| 3 | 项目配置 | **NOT_IMPLEMENTED** | `test_campaigns` 仅 10 字段，无 repo/commit/source_root/tech_stack/model 配置；仅 `scope` JSON 与各业务表松耦合 | 结构化配置模型缺失 |
| 4 | 环境管理 | **TESTED** | `environments.py` 14 端点；`EnvironmentsPage.tsx`；E2E step 4–7：创建 `ENV-*` → `pending_check` → 注册目标 `127.0.0.1:<port>` → check `passed`+`isolation_verified=True` → recognize 读回 `Server: DocE2E/1.0` | 无容器/远程主机编排，仅 HTTP/隔离检查 |
| 5 | 本地 AI 模型管理 | **NOT_IMPLEMENTED** | 关键字 `llm` 全仓命中 3 个文件，均为注释/占位：`developer_center.py`（`providers` NOT_IMPLEMENTED）、`DashboardPage.tsx`（"llama.cpp/OpenHands/Gemini CLI 均未配置"）、`SettingsPage.tsx`（`disabled` 的"本地模型服务（llama.cpp）"） | 无 Provider 表、无连接服务 |
| 6 | llama.cpp / llama-server 接入 | **NOT_IMPLEMENTED** | 全仓无 `openai`/`llama`/`ollama` 客户端代码；无 `/models` 探测、无健康检查、无推理调用 | 见 `DOC_MISSING_FEATURES.md` F-06 |
| 7 | AI 调用记录 | **NOT_IMPLEMENTED** | `llm_call_records` 在 `NOT_IMPLEMENTED`；无 llm 调用表；现有 `api_calls` 只记录 HTTP 端点调用，不含模型 token/耗时/成本 | 需独立表或扩 `api_calls` 语义 |
| 8 | 工具目录 | **TESTED** | `tools.py` 9 端点 + `attack_tools.py` 3 端点；`attack_tools` 32 行 / `attack_scenarios` 8 行；`ToolRegistryPage.tsx`、`CapabilityCenterPage.tsx` | 目录为静态种子 + 探测能力，非任意工具动态注册 |
| 9 | 工具导入与适配 | **CONFIGURED** | `tool_intake.py` + `services/tool_intake.py`；`tool_imports` 表 1 行；`runners/` 提供 `web_security`、`data_integrity`、`authz` 三个真实 runner | 导入后自动适配/审核流程未跑通证据 |
| 10 | 工具健康检查 | **CODE_ONLY** | `capabilities`/`attack-tools` 提供只读探测与字典查询；无独立"工具健康检查"接口与巡检记录表 | 缺 health 记录与调度 |
| 11 | 工具调用 | **TESTED** | E2E step 13/14：`web_security_runner` 经 `task_execute` 真实执行，`task_executions` +2、`task_steps` +8、`task_events` +13，`result.executed=True` | 调用沙箱只有策略闸门，无进程级隔离 |
| 12 | 代码分析（源码） | **NOT_IMPLEMENTED** | `source_analysis` NOT_IMPLEMENTED；`TargetAnalysisPage` 是**目标方案分析**（`analysis_runs`），不是源码静态分析 | 见 F-07；与 PI-001 重叠 |
| 13 | 构建管理 | **NOT_IMPLEMENTED** | `build_jobs` NOT_IMPLEMENTED；`build` 关键字仅 2 个文件且都是未实现注释；无构建表/接口 | 见 F-08 |
| 14 | 测试管理（平台自测调度） | **NOT_IMPLEMENTED** | `test_jobs` NOT_IMPLEMENTED；平台自测目前只有仓库内 pytest 与 `development-monitor` 独立套件，未纳入 DOC | 见 F-09 |
| 15 | 任务调度（手动状态机） | **TESTED** | `tasks.py` 21 端点；E2E step 10–14 走完 `PLANNED → SUBMITTED → APPROVED → EXECUTED`；`task_approvals` 4 行 | 无定时/事件触发（见 #16） |
| 16 | 定时任务 | **NOT_IMPLEMENTED** | 全仓无 `apscheduler`/cron 实现；`schedule` 关键字命中 2 处且均非调度实现 | 见 F-10 |
| 17 | 部署管理 | **NOT_IMPLEMENTED** | `deploy_management`/`deploy_jobs` NOT_IMPLEMENTED；仅有 `migrate verify/upgrade` 与 `probe_*` 脚本 | 见 F-11 |
| 18 | 服务监控（全局） | **TESTED** | `developer-center` overview/endpoints/calls/audit 真实返回；`api_endpoints` 173 行、`api_calls` 1856 行由启动快照与中间件真实写入；`DashboardPage.tsx`、`DeveloperCenterPage.tsx`；`development-monitor` 独立 48 条自测通过 | 无实时事件流（`monitoring` P5 未实现） |
| 19 | 日志管理 | **CODE_ONLY** | 项目级 `GET /developer-center/project/logs` 存在，E2E step 23 返回项目计数（task_events 9 等），是**业务事件日志**而非进程/容器运行日志；`runtime_logs`/`error_logs` 未实现 | 见 F-12 |
| 20 | 异常管理 | **NOT_IMPLEMENTED** | `error_logs` NOT_IMPLEMENTED；无异常聚合表、无告警规则、无告警通道 | 见 F-12 |
| 21 | 数据库状态 | **TESTED** | `migrate current/verify` 均返回 `0025_project_scope_extensions`；`gen_database_schema_doc.py` 生成 `DATABASE_SCHEMA.md`；`count_tables.py` 46 表；`probe_0025_migration.py` 升降级往返 PASS | 无在线容量/锁等待指标 |
| 22 | 权限管理 | **TESTED** | TASK-AUTH-001/002：46 权限码、4 角色、`AuthzContext`、`rbac_catalog.py`；`/admin/members`、`/admin/roles`、`/admin/project-scope/*`；`ProjectMembersPage.tsx`；E2E step 20/21/22/24 真实授权、只见自己项目、跨项目 404、停用后 403 | 真实库 `project_memberships = 0`（未授权任何真实账号） |
| 23 | 证据与报告 | **TESTED** | E2E step 15–17：`RPT-*` 创建、`/reports/{ref}/download` 返回 3006 bytes、`/evidence?task_id=` 返回 2 条；`EvidenceCenterPage.tsx`、`ReportsPage.tsx` | 无签名/校验链（`integrity` 字段在该响应为空） |

统计（23 项）：`TESTED` 9 项、`CONFIGURED` 1 项、`CODE_ONLY` 2 项、`NOT_IMPLEMENTED` 11 项、`PRODUCTION_ACCEPTED` 0 项。其中用户点名的 22 类不含第 23 行「证据与报告」（该项由任务第八部分要求补充判定）。

## 3. 统一项目档案：结论是"不存在"

`backend/db/models.py::TestCampaigns` 实际字段：

```
id, campaign_id, name, description, scope(JSON), status, start_date, end_date, created_by, created_at
```

判定依据与推论：

1. 没有 `repository_url`、`commit_sha`、`source_root`、`tech_stack`、`runtime_env`、`model_config`、`tool_config` 中的任何一个字段；
2. 项目与业务数据的关联只有单向弱引用：`test_environments.project_id`、`test_tasks.campaign_id`、`analysis_runs.project_id`、`crawl_runs.project_id`、`content_jobs.project_id`、`egress_profiles.project_id`、`laboratories.project_id`、`audit_log.project_id`；
3. 也就是说，"一个项目档案能统一关联源码 / 模型 / 工具 / 测试任务 / 运行日志 / 部署记录"这件事**当前做不到**。项目只是一个命名空间 + 授权主体，不是一个工程档案。

E2E step 2 读回的真实字段列表为：`campaign_id, created_at, created_by, description, end_date, id, name, scope, start_date, status` —— 与代码一致。

因此 PI-001 不是"给已有档案加字段"，而是"在 DOC 内新建一个项目档案层（Project Profile），并让它成为现有业务表的聚合根"。最小化整合方案见 `TASK-PI-001_IMPLEMENTATION_PLAN.md`，原则是**只新增、不改写**：新增 `project_profiles` 等表，用 `project_id` 外键指向 `test_campaigns.id`，现有 8 张业务表一个字段都不动。

## 4. 8/9 类 NOT_IMPLEMENTED 的口径差异（必须说明）

`backend/api/v1/developer_center.py` 的 `NOT_IMPLEMENTED` 共 **19** 项。其中属于"项目业务侧、当前无表"的尾部 9 项是：

```
external_projects, source_analysis, project_intelligence, llm_call_records,
build_jobs, test_jobs, deploy_jobs, runtime_logs, error_logs
```

TASK-AUTH-002 报告写作"8 类"，是因为 `project_intelligence` 被单列为下一阶段（PI-001）对象，未计入"无表能力"。本次统一口径为 **9 项**，逐项剖析见 `DOC_MISSING_FEATURES.md`。

## 5. 端到端闭环实测（`docs/status/doc_e2e_result.json`）

执行命令：

```powershell
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\doc_e2e_closure.py
```

环境：复制 `test_database.db` 到 `%TEMP%\doc_e2e_*`，通过 `DATABASE_URL` 指向副本；脚本内起 `ThreadingHTTPServer` 作为真实抓取目标；真实 JWT；真实 RBAC。

结果：**VERIFIED 24 / FAILED 0 / NOT_AVAILABLE 10**。

| 步骤 | 状态 | 关键返回值 |
| --- | --- | --- |
| 1.create_project | VERIFIED | `DOC-E2E-*`，返回 id |
| 2.read_project | VERIFIED | 10 字段（见 §3） |
| 3.register_authorization | VERIFIED | HTTP 200，回填授权信息 |
| 4.create_environment | VERIFIED | `ENV-*`，`pending_check`，`isolation_verified=false` |
| 5.register_target | VERIFIED | `TGT-*`，`127.0.0.1:<port>` |
| 6.environment_check | VERIFIED | `check.status=passed` → `isolation_verified=true` |
| 7.environment_recognize | VERIFIED | `Server: DocE2E/1.0` |
| 8.analysis_run | VERIFIED | `RUN-*`，`EXECUTED`，`project_id` 已回填 |
| 9.crawler_run | VERIFIED | HTTP 201，`CR-*`，`EXECUTED`，2 页 / 2 图 / 2 链接 / 关键词命中 4 处 / 结果指纹 |
| 10–14 任务链路 | VERIFIED | `TASK-*` PLANNED→SUBMITTED→APPROVED→EXECUTED，`result.executed=True` |
| 15.create_report | VERIFIED | `RPT-*` |
| 16.report_download | VERIFIED | HTTP 200，3006 bytes |
| 17.evidence_list | VERIFIED | 2 条证据 |
| 18.task_events | VERIFIED | 13 条事件 |
| 20.assign_member | VERIFIED | 成员关系 id + `role=redteam` |
| 21.member_scope_list | VERIFIED | 可见项目 1 个，等于自己项目 |
| 22 / 22b 跨项目 | VERIFIED | 均 `404 对象不存在或无权访问`（不泄露存在性） |
| 23.doc_project_overview | VERIFIED | 项目计数：tasks 1 / task_executions 1 / task_events 9 / evidence 2 / reports 1 / analysis_runs 1 / crawl_runs 1 |
| 24.deactivate_member | VERIFIED | `PATCH=200`，随后该项目访问 `403` |
| 25–34 十项能力 | NOT_AVAILABLE | Git 关联、技术栈扫描、模型服务、模型调用、构建、测试调度、部署、运行日志、错误日志、定时调度 |

其中 25–34 的 `NOT_AVAILABLE` 是**如实标注**，不是脚本失败：仓库内确实无对应表/接口/服务。

### 5.1 本轮修复的两个真实缺陷

| 缺陷 | 证据 | 修复 | 状态 |
| --- | --- | --- | --- |
| `analysis_runs` / `crawl_runs` / `content_jobs` / `laboratories` 的响应体不含 `project_id`，项目级客户端无法判断记录归属 | 首轮 E2E step 8 打印 `project_id=None`；`plan_analysis.run_to_dict`、`crawler/engine.run_to_dict`、`content_match.job_to_dict`、`operation_modes.laboratory_to_dict` 均漏该字段 | 四个序列化函数各加一行 `"project_id": getattr(row, "project_id", None)`，其余字段不动 | TESTED（E2E step 8/9 已回填真实 project_id） |
| 探针自身判据错误（把 HTTP 201 当失败、把 `{"items":…}` 假定为唯一响应形状） | 首轮 `9.crawler_run` 假 FAILED、step 17 抛 `AttributeError` | 修改 `scripts/audit/doc_e2e_closure.py` 判据与响应解析 | TESTED（连续三次运行收敛到 0 FAILED） |

## 6. 349 行删除逐项核查（用户点名项）

`git diff --numstat` 实测：`29 files changed, 2074 insertions(+), 349 deletions(-)`。逐文件阅读 `git diff -U0` 后，349 行删除全部归入四类，**未发现旧业务逻辑、权限判断、兼容接口或测试覆盖被删**：

| 类别 | 涉及文件 | 说明 |
| --- | --- | --- |
| (a) 模块 docstring 重写 | `analysis.py`、`crawler.py`、`content_match.py`、`egress.py`、`developer_center.py`、`operation_modes.py` | 仅注释文本，无逻辑 |
| (b) 依赖替换 | 同上 6 个文件 | `get_current_user` / `get_current_admin_user` → `get_authz` + `AuthzContext`；旧依赖函数本身未删，其他模块仍在用 |
| (c) 无过滤查询被替换 | `analysis.py`（`select(AnalysisRuns).order_by(...)`）、`egress.py`（`select(EgressProfiles)`）、`operation_modes.py`（`db.query(Laboratories)`）、`developer_center.py`（`db.query(AuditLog)`） | 新实现加 `scope_query` / `ensure_*_access`，删除的是**未做项目过滤**的旧查询 |
| (d) 基线硬编码更新 | `test_authz_rbac_isolation.py`、`test_developer_center.py`、`test_migrations.py` | observer 13→14、权限 44→46、role_permissions 88→93、迁移 `0024`→`0025`、端点 173→180（测试断言随真实结构更新，测试条数净增） |

`backend/services/egress.py` 的 `active_profile/active_proxy/active_certificate/effective_egress/summary/deactivate_others` 是**签名扩展 + 默认参数**，`project_id=None` 时保持"全局唯一启用项"旧行为；运行时链路 `crawler/fetch.py`、`content_match.py` 不受影响。`operation_modes.py` 的 `/operation-modes/switch` 仍要求 `get_current_active_superuser`，权限未放宽。

## 7. 三库区分（用户点名项）

| 库 | 实际对象 | 用途 | 本次是否触碰 |
| --- | --- | --- | --- |
| 开发测试库 | pytest 每次运行生成的临时库（`conftest` 内建） | 自动化测试 | 是（后端全量 pytest） |
| 本地真实业务库 | `D:\D\MyRemote-Admin-1.0-main\test_database.db`（`0025`，46 表） | 本机演示与探针的只读事实源 | 只读（`migrate current/verify`、`SELECT`） |
| 副本库 | `%TEMP%\doc_e2e_*`、`%TEMP%\probe_0025_*` | 迁移往返与端到端写入验证 | 是（写入仅发生在这里） |
| 生产部署库 | **不存在** | — | 无配置、无凭据、无主机 |

`DATABASE_URL` 由 `backend/core/config.py::settings.DATABASE_URL` 决定，默认 `sqlite:///./test_database.db`，可用同名环境变量覆盖（副本库即用此机制）。**副本库通过 ≠ 生产库通过；本机真实库通过 ≠ 远程服务器已迁移**，本次报告中所有结论仅覆盖前三行。

## 8. 未验证项（明确列出，不冒充）

1. 浏览器端真实登录与页面操作验收：超管 `yeling` 密码未知，前端 84 条 vitest + 生产构建通过，但**未做人工浏览器走查**。
2. 真实项目成员关系：`project_memberships = 0`，E2E 的成员授权发生在副本库。
3. 任何 `PRODUCTION_ACCEPTED` 判定。
4. 25–34 十项能力的真实运行（不存在实现，故无法验证）。
5. 真实用户的项目归属分配（用户已明确要求暂不批量分配）。
