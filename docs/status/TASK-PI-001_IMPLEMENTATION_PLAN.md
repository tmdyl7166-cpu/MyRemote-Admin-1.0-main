# TASK-PI-001 实施方案：通用项目情报引擎

状态：**方案稿（未实施）**。本文件不含任何"已完成"声明。

## 1. 目标

让 DOC 具备"导入一个项目 → 自动识别工程结构 → 形成可查询的项目情报 → 供任务/证据/报告复用"的能力，覆盖以下项目类型：

浏览器扩展 / Python / Node.js / React·Vue Web / Java / Go / Rust / Android / iOS / Windows 桌面 / Docker / 多语言混合。

硬约束：

1. 作为 **DOC 内部业务模块**，不新建独立系统；
2. 复用现有项目管理、权限、任务、工具、日志、证据体系（见 `DOC_MODULE_REUSE_MATRIX.md`）；
3. 不修改 `test_campaigns` 现有字段，不修改 8 张业务表结构；
4. 全部写操作经过 `AuthzContext`，全部项目数据经 `scope_query` 过滤；
5. 无法确定归属的历史数据保持"待归属"，不猜测。

## 2. 现状前提（审计结论）

- 统一项目档案**不存在**：`test_campaigns` 仅 `id/campaign_id/name/description/scope/status/start_date/end_date/created_by/created_at`。
- 无 git 读取服务，无源码扫描服务，无技术栈识别。
- 任务状态机（`PLANNED→SUBMITTED→APPROVED→EXECUTED`）、证据（`evidence_records`）、报告（`reports`）、审计（`audit_log`，已含 `project_id`）均可用且已实测。

## 3. 数据设计（迁移 `0026_project_profiles`）

纯新增，可升级可回滚，不改任何现有表。

### 3.1 `project_profiles`（1:1 挂项目）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | String(36) PK | |
| `project_id` | String(36) UNIQUE FK→`test_campaigns.id` | 一个项目一份档案 |
| `source_kind` | String(32) | `local_repo` / `remote_git` / `archive` / `external_system` |
| `repo_url` | String(512) NULL | |
| `branch` | String(128) NULL | |
| `commit_sha` | String(64) NULL | 识别时刻的 HEAD |
| `source_root` | String(512) NULL | 本机绝对路径 |
| `tech_stack` | JSON NULL | `[{language, framework, version_hint}]` |
| `entrypoints` | JSON NULL | `[{kind, path, evidence}]` |
| `build_command` | String(256) NULL | 建议值，不自动执行 |
| `run_command` | String(256) NULL | 同上 |
| `profile_status` | String(24) | `draft` / `scanned` / `pending_owner` / `failed` |
| `pending_reason` | String(256) NULL | 无法判定归属/技术栈时的原因 |
| `model_binding` | JSON NULL | 预留：`{provider, model}`，**不存密钥** |
| `created_by` / `created_at` / `updated_at` | | |

### 3.2 `project_source_scans`（扫描记录）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | String(36) PK | |
| `project_id` | String(36) FK→`test_campaigns.id` | 索引 |
| `scan_id` | String(32) UNIQUE | `PSS-xxxx` |
| `trigger` | String(24) | `manual` / `task` |
| `task_id` | String(36) NULL | 走任务时关联 `test_tasks` |
| `status` | String(24) | `PENDING` / `RUNNING` / `SUCCEEDED` / `FAILED` / `BLOCKED` |
| `languages` | JSON NULL | `[{name, files, loc_estimate}]` |
| `dependencies` | JSON NULL | `[{manager, file, packages:[{name,version}]}]` |
| `entrypoints` | JSON NULL | |
| `modules` | JSON NULL | 顶层目录 → 职责推断 |
| `build_hint` / `run_hint` | String(256) NULL | |
| `evidence_id` | String(36) NULL | 指向 `evidence_records` |
| `error` | Text NULL | |
| `started_at` / `finished_at` / `created_by` | | |

回滚：`downgrade()` 直接 `drop_table` 两张表；无数据依赖风险（新表无外键被引用）。

## 4. 服务设计（`backend/services/project_profile/`）

```
__init__.py
git_reader.py     # 只读：rev-parse HEAD / --abbrev-ref HEAD / ls-files / status --porcelain
detectors.py      # 12 类项目的识别规则（可扩展注册表）
scanner.py        # 编排：git → 文件清单 → 语言统计 → 依赖解析 → 入口识别 → 模块推断
profile.py        # 档案 CRUD + 权限校验
```

### 4.1 识别规则（12 类，全部基于文件存在性，不做网络请求）

| 类型 | 判定锚点 | 依赖清单 | 构建/运行提示 |
| --- | --- | --- | --- |
| 浏览器扩展 | `manifest.json`（v2/v3） | 无 | 加载已解压扩展 |
| Python | `requirements.txt` / `pyproject.toml` / `setup.py` | pip/poetry | `pytest` / `python -m` |
| Node.js | `package.json`（无前端框架依赖） | npm/yarn/pnpm | `npm run build` |
| React/Vue Web | `package.json` + `react`/`vue` 依赖 或 `vite.config.*`/`next.config.*` | npm | `npm run build` |
| Java | `pom.xml` / `build.gradle(.kts)` | maven/gradle | `mvn -q package` |
| Go | `go.mod` | go modules | `go build ./...` |
| Rust | `Cargo.toml` | cargo | `cargo build` |
| Android | `AndroidManifest.xml` + `build.gradle` | gradle | `./gradlew assembleDebug` |
| iOS | `*.xcodeproj` / `Podfile` / `Package.swift` | cocoapods/spm | `xcodebuild` |
| Windows 桌面 | `*.sln` / `*.csproj` / `*.vcxproj` | nuget/msbuild | `msbuild` |
| Docker | `Dockerfile` / `docker-compose.yml` | — | `docker build` |
| 多语言混合 | 命中 ≥2 类 | 合并 | 取各自主构建命令 |

每条规则产出 `{kind, confidence, evidence:[file]}`；`confidence` 低于阈值的写入 `pending_reason`，**不猜**。

### 4.2 git 读取的安全边界

只允许：

```
git -C <root> rev-parse HEAD
git -C <root> rev-parse --abbrev-ref HEAD
git -C <root> ls-files
git -C <root> status --porcelain
```

禁止出现 `checkout` / `reset` / `clean` / `push` / `pull` / `commit`。实现上用固定参数元组调用，不接受调用方传任意参数。`shutil.which("git")` 缺失时扫描降级为"纯文件识别"，`git` 字段置空并写 `pending_reason`。

### 4.3 与任务/证据/审计的接线

- 扫描可由 `POST /api/v1/projects/{id}/source-scans` 直接触发（同步，短任务），或生成 `test_tasks`（`task_type=source_scan`）走审批状态机；
- 扫描结论写 `evidence_records`（复用 `evidence_id`）；
- 每次扫描写 `audit_log`（`action=project.source_scan`，含 `project_id`）；
- 项目隔离沿用 `scope_query`；写操作 `resolve_write_project` + `ensure_project_access`。

## 5. API 设计（新增于 `backend/api/v1/projects.py`，不新开模块）

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/v1/projects/{id}/profile` | `developer.center.project.read` 或项目成员 | 读档案 |
| PUT | `/api/v1/projects/{id}/profile` | `developer.center.project.manage`（新增码） | 手工补录 repo/source_root/命令 |
| POST | `/api/v1/projects/{id}/source-scans` | `developer.center.project.manage` | 触发扫描 |
| GET | `/api/v1/projects/{id}/source-scans` | 读权限 | 扫描历史 |
| GET | `/api/v1/projects/{id}/source-scans/{scan_id}` | 读权限 | 单次详情 |

若采纳新权限码，`0026` 迁移需同时插入 permission + role_permissions，`LEGACY_ADMIN_PERMISSIONS` 与测试基线（46→48 类）同步更新——**这是本方案唯一会触碰 RBAC 计数的地方，需单独确认**。

## 6. 前端设计（1 个页面，不新建导航分区）

`frontend/src/pages/ProjectProfilePage.tsx`，路由 `/projects/:id`，从 `ProjectsPage` 行点击进入。区块：

1. 档案卡（source_kind / repo / commit / branch / source_root / tech_stack / build·run 建议）；
2. 扫描历史表（时间、触发方式、状态、语言数、依赖数）；
3. 现有 8 类业务计数（复用 `GET /developer-center/project/overview?campaign_id=`）；
4. 成员列表（复用 `GET /admin/members?campaign_id=`）；
5. 缺口位：模型接入 / 构建 / 部署 / 运行日志——显式渲染"未实现"，**禁止假数据**。

权限显示：无 `developer.center.project.read` 且非项目成员时，整页 403 提示；observer 只读（写按钮隐藏 + 后端 `observer_read_only_guard` 兜底）。

## 7. 测试计划（新增 `backend/tests/test_project_profile.py`）

| 用例 | 覆盖 |
| --- | --- |
| 创建档案（真实两项目） | 项目隔离读写 |
| 扫描真实临时仓库（脚本内 `git init` + 提交） | git_reader 真读 commit |
| 12 类识别规则参数化 | 每类用一个最小目录树 |
| 无 git 时降级 | mock `which` 返回 None，断言 `pending_reason` 存在、状态 `pending_owner` |
| 跨项目读档案 | 404 |
| observer 触发扫描 | 403 |
| 扫描写 evidence + audit_log | 断言两表各 +1 |
| 迁移升降级 | `0025 ⇄ 0026` |

## 8. 分阶段落地

| 阶段 | 内容 | 出口标准 |
| --- | --- | --- |
| PI-1 | `0026` 迁移 + 两表 + 迁移往返探针 | `migrate verify` 通过，升降级 PASS |
| PI-2 | `git_reader` + `detectors` + 单测 | 12 类识别全绿 |
| PI-3 | API 5 端点 + 权限 + 审计 | 隔离用例全绿 |
| PI-4 | `ProjectProfilePage` + 前端测试 | `tsc` + `vitest` 通过 |
| PI-5 | 端到端：在真实库上对一个真实仓库扫描 | E2E 报告新增步骤 |

## 9. 明确不做

1. 不做源码语义分析（AST 级缺陷检测）——超出"情报"范围，属后续独立任务；
2. 不自动执行构建命令——只给建议，执行要人确认；
3. 不自动修改项目归属；
4. 不为未实现能力造数据。
