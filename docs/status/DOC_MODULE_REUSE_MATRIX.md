# DOC 模块复用矩阵（TASK-DOC-001）

目的：在 `TASK-PI-001`（通用项目情报引擎）开工前，先把"哪些能力已经有、能直接复用；哪些只有半截、要接线；哪些完全没有、必须新建"钉死，避免重复造第二套项目/权限/任务/日志体系。

图例：

- ✅ **可复用**：接口 + 服务 + 表 + 页面真实存在且有实测证据，PI-001 只调用不重写。
- 🟡 **可复用但需接线**：主体存在，缺一处聚合或字段，接线即可。
- 🔴 **需新建**：仓库内无实现，PI-001 必须新增表与服务。

## 1. 按 DOC 能力域

| 能力域 | 承载模块（文件） | 表 | 页面 | 复用判定 | 复用方式 |
| --- | --- | --- | --- | --- | --- |
| 项目管理 | `backend/api/v1/projects.py`、`backend/services/`（无独立服务，逻辑在路由内） | `test_campaigns` | `ProjectsPage.tsx` | ✅ | 项目主键 `test_campaigns.id` 作为全部聚合外键；**不新建项目表** |
| 项目授权登记 | `projects.py`（`/projects/{id}/authorization`） | `test_campaigns.scope` | `ProjectsPage.tsx` | ✅ | 沿用同一 PATCH/POST 契约 |
| 权限与成员 | `backend/core/authz.py`、`rbac_catalog.py`、`api/v1/admin.py` | `permissions`、`role_permissions`、`roles`、`user_roles`、`project_memberships` | `AccessControlPage.tsx`、`ProjectMembersPage.tsx` | ✅ | 统一 `AuthzContext` + `resolve_write_project` + `scope_query`；**禁止第二套权限判断** |
| 环境管理 | `api/v1/environments.py`（30.5 KB）、`services/environment_service.py`、`environment_recognition.py` | `test_environments`、`environment_targets`、`environment_checks` | `EnvironmentsPage.tsx` | ✅ | PI-001 只做"环境 ↔ 项目档案"关联展示 |
| 出口网络 | `api/v1/egress.py`、`services/egress.py` | `egress_profiles` | `EgressPage.tsx` | ✅ | 区分全局公共服务出口与项目专属出口，沿用 `project_id=None` 语义 |
| 采集 | `api/v1/crawler.py`、`services/crawler/*` | `crawl_runs` | `CrawlerPage.tsx` | ✅ | 已有 `project_id` 过滤与写权限校验 |
| 内容匹配 | `api/v1/content_match.py`、`services/content_match.py` | `content_jobs`、`content_matches` | `ContentMatchPage.tsx` | ✅ | 同上 |
| 方案分析 | `api/v1/analysis.py`、`services/plan_analysis.py` | `analysis_runs`、`policy_evaluations` | `TargetAnalysisPage.tsx` | ✅ | 注意：这是**目标方案分析**，不是源码静态分析 |
| 任务与执行 | `api/v1/tasks.py`（34.7 KB）、`services/executor.py`、`execution_runner.py`、`steps.py` | `test_tasks`、`task_steps`、`task_executions`、`task_approvals`、`task_events` | `TasksPage.tsx`、`PolicyPage.tsx` | ✅ | PI-001 的"扫描/构建/测试"如落任务，直接复用这套状态机 |
| 工具目录 | `api/v1/tools.py`、`attack_tools.py`、`services/attack_tools.py` | `attack_tools`(32)、`attack_scenarios`(8)、`test_tools`(3) | `ToolRegistryPage.tsx`、`CapabilityCenterPage.tsx` | ✅ | 静态种子 + 探测能力 |
| 工具导入 | `api/v1/tool_intake.py`、`services/tool_intake.py` | `tool_imports`(1) | — | 🟡 | 有导入接口，无导入后审核/适配闭环页面 |
| 工具执行 runner | `services/runners/{base,web_security,data_integrity,authz}.py` | — | — | ✅ | 新增 runner 走同一 `base` 接口 |
| 证据 | `api/v1/evidence.py`、`services/evidence_service.py` | `evidence_records`(4) | `EvidenceCenterPage.tsx`、`RangeEvidencePage.tsx` | ✅ | PI-001 的扫描结论应写这里，不新建证据表 |
| 报告 | `api/v1/reports.py`、`services/reports.py` | `reports`(1) | `ReportsPage.tsx`、`RangeReportsPage.tsx` | ✅ | 已实测可下载（3006 bytes） |
| 事件流 | `api/v1/events.py`、`services/events.py` | `task_events`(29)、`lab_events`(11) | `BlueTeamLogsPage.tsx` | ✅ | 项目级日志即基于此 |
| 开发中心观测 | `api/v1/developer_center.py`（38.9 KB）、`backend/developer_center/{registry,monitoring,security}` | `api_endpoints`(173)、`api_calls`(1856)、`audit_log`(11) | `DeveloperCenterPage.tsx`、`PlatformApiMatrixPage.tsx` | ✅ | 新端点上线路由注册后自动进快照 |
| 运维监控（独立） | `development-monitor/`（独立进程 + 48 条自测） | 自带存储 | `DashboardPage.tsx` | 🟡 | 与 DOC 后端是两套进程，未做数据归并 |
| 靶场/红蓝/设备 | `api/v1/{range,redteam,scenarios,capabilities,redteam_info,operation_modes}.py` | `range_*`、`lab_*`、`info_capability_records` 等 | 对应 20+ 页面 | ✅ | 与 PI-001 弱相关，不动 |
| 项目源码情报 | — | — | — | 🔴 | **PI-001 主体**，见 §3 |
| LLM 接入 | — | — | `SettingsPage.tsx`（disabled 占位） | 🔴 | 见 `DOC_MISSING_FEATURES.md` F-06 |
| 构建 / 部署 / 定时 | — | — | — | 🔴 | F-08 / F-11 / F-10 |

## 2. 关键结论

1. **可复用底座足够**：项目、权限、环境、任务状态机、工具 runner、证据、报告、事件、审计、端点快照十类能力都已真实可用，PI-001 不需要新建任何一套。
2. **缺的是"聚合根"**：现在没有一个对象能回答"这个项目的仓库在哪、什么技术栈、入口是什么、用哪个模型、跑过哪些构建和部署"。PI-001 要补的就是这个聚合层。
3. **不要新建的东西**（明确禁止）：
   - 第二套用户/角色/成员模型；
   - 第二套项目表；
   - 第二套任务状态机（扫描任务一律走 `test_tasks`）；
   - 第二套证据/报告存储；
   - 第二套审计日志（一律写 `audit_log`）。

## 3. PI-001 复用清单（按"用哪个现成件"）

| PI-001 子能力 | 复用 | 新建 |
| --- | --- | --- |
| 项目档案（仓库/Commit/技术栈/入口） | `test_campaigns.id` 作外键、`projects.py` 项目详情接口、`AuthzContext` 鉴权 | `project_profiles`（1 张表，1:1 挂项目） |
| 源码结构识别 | 无 | `project_source_scans`（扫描记录 + 结果 JSON） |
| 依赖/入口/API/模块关系 | 无 | 复用 `project_source_scans.result`，不新增表 |
| 扫描任务调度 | `test_tasks` 状态机 + `task_events` | 一个 `scanner` runner（`services/runners/`） |
| Git 读取 | 本机 `git` 可执行（`shutil.which("git")` 已在用） | `services/project_profile/git_reader.py`（只读 `rev-parse`/`ls-files`/`status`） |
| 扫描结果呈现 | `EvidenceCenterPage` / 新增项目档案页（DOC 内部页面） | `ProjectProfilePage.tsx`（1 个页面，挂 `ProjectsPage` 详情） |
| 权限 | `developer.center.project.read`（读）、`developer.center.project.manage`（写，若需新增码） | 最多 2 个权限码 |
| 审计 | `audit_log`（已有 `project_id` 列） | 无 |

结论：PI-001 的最小落地是 **2 张新表 + 1 个服务包 + 1 个 runner + 1 个页面 + ≤2 个权限码**，其余全部复用。
