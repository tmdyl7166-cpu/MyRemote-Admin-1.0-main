# DOC 集成缺口报告（TASK-DOC-001）

本报告只回答一件事：**DOC 现在是不是"一个项目一个入口"？** 结论是**否**——它现在是"10 个功能各自成岛，靠项目 id 松耦合"。下面按缺口排序，每条给出事实、影响、最小修复路径。

## 1. 缺口总览

| # | 缺口 | 严重度 | 事实证据 | 最小修复 |
| --- | --- | --- | --- | --- |
| G-1 | 无统一项目档案 | **阻断** | `test_campaigns` 仅 10 字段（E2E step 2 实测字段清单），无 repo/commit/source_root/tech_stack | PI-001 `project_profiles`（1 表 1:1） |
| G-2 | 项目详情页不存在 | 高 | `ProjectsPage.tsx` 只做列表 + 创建；56 个页面中无 ProjectDetail/ProjectHome | 1 个 `ProjectProfilePage.tsx` 聚合各域计数 |
| G-3 | 源码与仓库未接 | **阻断** | 全仓无 git 读取服务（`git` 关键字 13 文件均为 `shutil.which` 探测）；`external_projects`/`source_analysis` NOT_IMPLEMENTED | `services/project_profile/git_reader.py`（只读 3 条命令） |
| G-4 | 模型/LLM 完全缺失 | 高 | `llm` 关键字 3 文件全为注释或 disabled 占位；无客户端、无调用表 | F-06 + F-04 |
| G-5 | 构建/测试/部署不可在 DOC 内触发 | 高 | `build_jobs`/`test_jobs`/`deploy_jobs` NOT_IMPLEMENTED；当前测试靠人工终端跑 | 复用 `test_tasks` 状态机 + 新 runner |
| G-6 | 运行日志与业务事件混淆 | 中 | `/developer-center/project/logs` 返回业务计数（E2E step 23：task_events 9 等），非进程日志 | 明确命名 + F-10 采集通道 |
| G-7 | 两套监控进程未归并 | 中 | `development-monitor/` 是独立进程（48 条自测独立通过），与 `backend/` 的 `api_calls` 观测不互通 | 先把 monitor 事件写 `api_calls`/`audit_log` 同一库，再做页面合并 |
| G-8 | 项目级观测缺"资源"维度 | 中 | `project/statistics` 只有 tasks/executions/events/evidence/reports/analysis/crawl/content 8 类计数 | 随 PI-001 增加 source_scans/builds/deployments 计数 |
| G-9 | 真实库无成员关系 | 中 | `project_memberships = 0`（实测） | 待用户确认后走 `/admin/members` API（**不自动分配**） |
| G-10 | 无生产环境 | 高 | 无生产库、无远程主机配置、超管密码未知 | 需用户提供目标与凭据，非代码问题 |

## 2. 逐条说明

### G-1 无统一项目档案（阻断）

判定依据不是"缺字段"，而是**关联方向错误**：现在是从业务表 `project_id → test_campaigns.id` 的单向引用。这能保证隔离（AUTH-002 已做），但无法回答"这个项目的工程全貌"。

最小修复不是给 `test_campaigns` 加 8 个字段（会污染核心授权表，且 `test_campaigns` 被 8 张表外键引用，改它风险高），而是**新增 1 张 1:1 档案表**：

```
project_profiles(
  id, project_id UNIQUE FK->test_campaigns.id,
  source_kind, repo_url, commit_sha, branch, source_root,
  tech_stack JSON, entrypoints JSON, build_command, run_command,
  profile_status, pending_reason, created_by, created_at, updated_at
)

project_source_scans(
  id, project_id FK, scan_id, trigger, status,
  languages JSON, dependencies JSON, entrypoints JSON, modules JSON,
  build_hint, run_hint, evidence_id, error, started_at, finished_at, created_by
)
```

两张表都不改现有表结构，`0026` 迁移可纯新增、可回滚。

### G-2 项目详情页缺失

用户原话是"能否通过一个项目档案统一关联源码、模型、工具、测试任务、运行日志、部署记录"。现在点开一个项目，页面没有"详情"可点——`ProjectsPage` 只有表格行。

最小修复：新增 `ProjectProfilePage.tsx`，路由 `/projects/:id`，只做聚合展示：
- 档案卡（G-1 的字段）
- 8 类现有计数（复用 `GET /developer-center/project/overview?campaign_id=`，E2E step 23 已实测可用）
- 成员列表（复用 `GET /admin/members?campaign_id=`）
- 缺口位（源码/模型/构建/部署）显式标注"未实现"，禁止用假数据占位

### G-3 源码与仓库未接

仓库内唯一与 git 有关的代码是工具探测（`shutil.which("git")`），没有任何 `git rev-parse` / `git ls-files` 调用。这意味着"识别当前 Commit"这件事今天**做不到**——E2E step 25 已如实判为 `NOT_AVAILABLE`。

最小修复：只读 3 条命令即可支撑 90% 需求（`rev-parse HEAD`、`rev-parse --abbrev-ref HEAD`、`ls-files`），禁止 `checkout`/`reset`/`clean` 等写命令出现在服务里。

### G-5 构建/测试/部署

关键设计判断：**不要在 DOC 里造第二套任务系统**。现有 `test_tasks` 状态机（PLANNED→SUBMITTED→APPROVED→EXECUTED，E2E step 10–14 实测跑通）已经具备审批闸门，构建/测试完全可以用 `task_type` 区分，把结果写 `task_steps` + `evidence_records`。这样 AUTH-002 的项目隔离与 observer 只读闸门自动生效，不用重复实现权限。

### G-6 日志语义混淆

`project/logs` 当前返回业务事件条目。这不是 bug，但**命名误导**：运维看"日志"期待 stdout/stderr。修复优先级低（改文档与响应字段说明即可），真正缺的是 F-10。

### G-9 真实库无成员关系

这是**有意为之**，不是缺口。用户明确要求"不要自动给旧账号分配所有项目"。当前状态：

- 真实库 `users = 5`（`yeling` 超管、`dev-admin`、`dev-observer`、`yeling-user` operator、`yeling-view` observer）
- `project_memberships = 0`
- 唯一真实项目 `test_campaigns` 1 行

**需要管理员确认的清单**见 `TASK-DOC-001_IMPLEMENTATION_REPORT.md` §5，本轮不执行任何真实授权。

## 3. 集成判断：现在该做什么、不该做什么

**该做（本轮已做的最小化修改）**：
- 补 4 处响应体缺 `project_id`（`analysis_runs`/`crawl_runs`/`content_jobs`/`laboratories`），否则项目级客户端无法判断归属 —— 这是"项目档案聚合"的前置条件。

**不该做（本轮明确不做）**：
- 不新建第二套项目管理模块；
- 不给 `test_campaigns` 加工程字段；
- 不为了"页面看起来完整"而给未实现能力加假数据页；
- 不在 PI-001 方案落地前动 8 张业务表的结构。

**下一步（PI-001）**：见 `TASK-PI-001_IMPLEMENTATION_PLAN.md`，核心是"1 张档案表 + 1 张扫描表 + 1 个只读 git 服务 + 1 个扫描 runner + 1 个项目详情页"，全部复用现有权限/任务/证据/审计。
