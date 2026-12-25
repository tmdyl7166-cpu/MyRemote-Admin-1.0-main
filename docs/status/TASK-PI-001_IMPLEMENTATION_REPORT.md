# TASK-PI-001 实施报告：通用项目情报引擎 MVP（只读源码与项目档案）

> 仓库：`D:\D\MyRemote-Admin-1.0-main` · 分支 `main` · 检查的 Commit：`8bdac5b5a12879f4b04b8609ca272b62db6579c2`（`8bdac5b5`，"更新TASK-AUTH-001"）
> 执行时间：2026-12-25（UTC+8）· 解释器 `backend\venv\Scripts\python.exe`（3.12.10）· 迁移 head `0026_project_source_profiles`
> **工作区状态：本轮全部改动仍未 commit / 未 push**（用户明确要求保留 AUTH-001 / AUTH-002 / DOC-001 / PI-001 全部未提交修改，等待人工检查 diff）。
> 结论口径：本报告所有"通过"均来自**本轮最终代码状态的实际执行输出**；未执行的一律写"未验证"。

---

## 1. 本轮目标与边界（对应用户拍板）

| 用户批准的范围 | 本轮实际做到 |
|---|---|
| 一次迁移，最多新增两张必要业务表 | 迁移 `0026_project_source_profiles` 只新增 `project_profiles`、`project_source_scans`；未改任何既有表结构 |
| Git 服务只读读取仓库信息/分支/Commit/源码目录/文件内容 | 子命令白名单 5 个，非白名单直接拒绝；无 clone / 无 fetch / 无 pull / 无 push / 无写命令透传 |
| 技术栈静态识别，不运行仓库里的程序 | 12 类识别 + 静态扫描器；专项用例用"陷阱脚本无 marker"证明不执行仓库代码 |
| 项目详情页显示源码关联、Commit、技术栈、扫描结果及实际关联记录 | `/projects/:id` 新页 + `ProjectsPage` 行内"档案"入口 |
| 权限复用 `project.read`，写用新码 `developer.center.project.manage`（46→47） | 读复用 `project.read`（未新增重复读码）；写用新码，只进 `superadmin` |
| 项目范围校验 + 普通成员不能仅凭全局管理权限管理其他项目 | 全部端点经 `ctx.ensure_project()`；专项用例专门验证"带管理码但非成员仍 404" |
| 项目隔离测试：A 成员不能读 B 的仓库信息/Commit/扫描记录/扫描结果 | 专项 4 类资源 × A/B 全 404，并把 B 的 `scan_id` 拼到 A 路径再验一次 404 |
| 凭据只能安全引用，不得明文入库/日志/API | 只有 `credential_ref`（短引用，≤120 字符，含空白即 422）；响应只回 `has_credential_ref`，不回显值 |
| 本轮不做：AI 推理、真实构建、测试调度、部署、运行日志、定时任务 | 六项全部 `NOT_IMPLEMENTED`，页面与 API 都显式标注，未写任何对应代码 |
| 真实库成员授权暂不授权 | 真实库 `project_memberships` 仍 **0 行**，未写入任何新成员关系 |
| 不 commit / 不 push / 不 reset / 不 clean | 已遵守：HEAD 仍 `8bdac5b5`，`git status` 70 项全部为未提交改动 |

---

## 2. 代码产物（全部为本轮真实落盘文件）

### 2.1 后端新增

| 文件 | 行数 | 作用 |
|---|---|---|
| `backend/alembic/versions/0026_project_source_profiles.py` | 211 | 迁移：两张表 + 新权限码（幂等按 codename 判重） |
| `backend/services/project_profile/__init__.py` | 10 | 包导出 |
| `backend/services/project_profile/git_reader.py` | 168 | 只读 Git：白名单、路径与来源校验、二进制回退、结构化错误 |
| `backend/services/project_profile/detectors.py` | 169 | 12 类项目类型识别 + `summarize()` |
| `backend/services/project_profile/scanner.py` | 487 | 静态扫描：语言/依赖/配置/入口/模块/6 类风险 |
| `backend/services/project_profile/profile.py` | 348 | 档案与扫描持久化、证据留存、审计、档案回填 |
| `backend/tests/test_project_profile.py` | 538 | 专项测试 44 条 |
| `scripts/audit/probe_0026_migration.py` | — | 副本库迁移往返探针（12 CHECK） |
| `scripts/audit/probe_pi001_api.py` | — | 真实 uvicorn + 真实 JWT 的 HTTP 端到端探针（26 CHECK） |
| `scripts/audit/smoke_project_scan.py` | — | 只读扫描冒烟 |

### 2.2 后端修改（增量，不改既有业务语义）

| 文件 | 改动 |
|---|---|
| `backend/db/models.py` | 末尾追加 `ProjectProfiles`（19 列）、`ProjectSourceScans`（23 列）；未改既有类 |
| `backend/core/rbac_catalog.py` | 新增 `developer.center.project.manage` 描述（写明"必须在目标项目上有有效成员关系"）并加入 `WRITE_PERMISSION_CODES`；**未**加入 redteam / blueteam / observer 角色元组 |
| `backend/api/v1/projects.py` | 追加 `PROFILE_CAPABILITIES`、`ProjectProfileUpsert`、`ProjectScanRequest`、`_validate_credential_ref` 与 5 个端点；写改动后已把 CRLF 归一为 LF |
| `backend/tests/test_migrations.py` | `HEAD` 常量 `0025` → `0026`（迁移基线） |
| `backend/tests/test_authz_rbac_isolation.py` | 迁移断言 `permissions 46→47`、`role_permissions 93→94`、`revision → 0026` |
| `backend/tests/test_project_scope_extensions.py` | 0025 往返用例升到 head 后断言 `47 / 94 / 0026` |
| `backend/tests/test_developer_center.py` | 方法级端点 `180 → 185`，并补注释说明 +5 的来源 |

### 2.3 前端新增/修改

| 文件 | 改动 |
|---|---|
| `frontend/src/services/projectProfile.ts`（新，132 行） | 档案 / 扫描 API 客户端 + 类型 |
| `frontend/src/pages/ProjectProfilePage.tsx`（新，636 行） | `/projects/:id` 项目档案页 |
| `frontend/src/test/projectProfile.test.tsx`（新，233 行） | 4 条组件测试 |
| `frontend/src/router/index.tsx` | 新增 lazy 路由 `projects/:id` |
| `frontend/src/pages/ProjectsPage.tsx` | 每行新增"档案"入口 |
| `frontend/src/services/developerCenter.ts` | 增 `ProjectMonitorOverview`、`getDeveloperProjectOverview` |

### 2.4 文档与生成器

| 文件 | 改动 |
|---|---|
| `docs/api/02_API_INTERFACE_CATALOG.md`、`03_PAGE_API_MAPPING.md`、`api_inventory_snapshot.json` | 生成器重跑（185 端点 / 155 路径 / 45 页面） |
| `docs/architecture/DATABASE_SCHEMA.md` | 生成器重跑；本轮**补上 §2.12 新表登记**并加"未登记分组"防漏节（重生成 40781 B） |
| `scripts/audit/gen_database_schema_doc.py` | `GROUPS` 增加 PI-001 分组；新增 `uncovered` 检测，避免新表被静默漏掉 |
| `docs/status/CURRENT_PROJECT_STATE.md` | 新增 §0-B PI-001 快照（含 §0-B.1 基线失配修复记录） |
| `docs/status/FEATURE_ACCEPTANCE_MATRIX.md` | 新增 §4.2 十二行基线 + §7 更新记录 |
| `docs/status/TASK-PI-001_IMPLEMENTATION_REPORT.md` | 本文件 |

---

## 3. 数据模型（迁移 0026）

`down_revision = "0025_project_scope_extensions"`，`revision = "0026_project_source_profiles"`。

`project_profiles`（19 列，一项目一份档案）：

`id` / `project_id`（**UNIQUE**，FK → `test_campaigns.id`，约束 `uq_project_profile_project`）/ `source_kind`（`local_repo` `remote_git` `archive` `external_system`）/ `repo_url` / `repo_path` / `branch` / `commit_sha` / `credential_ref` / `tech_stack`(JSON) / `entrypoints`(JSON) / `build_hint` / `run_hint` / `profile_status`（`draft` / `scanned` / `pending_owner` / `failed`）/ `pending_reason` / `last_scan_id` / `last_scanned_at` / `created_by` / `created_at` / `updated_at`

`project_source_scans`（23 列，扫描流水）：

`id` / `project_id` / `scan_id`（业务编号 `PSS-<10hex>`）/ `trigger` / `status`（`PENDING` / `SUCCEEDED` / `FAILED` / `BLOCKED`）/ `source_path` / `commit_sha` / `branch` / `file_total` / `languages` / `dependencies` / `configs` / `entrypoints` / `modules` / `risks` / `build_hint` / `run_hint` / `evidence_id` / `error` / `created_by` / `started_at` / `finished_at` / `created_at`

权限：新增 `developer.center.project.manage`（`permissions 46 → 47`、`role_permissions 93 → 94`，只写 `superadmin`）。迁移幂等：重复 `upgrade` 不产生重复行（探针 `replay_ok=true` 验证）。

---

## 4. 接口清单（5 条，全部挂在 `/api/v1/projects` 前缀下，自动走 RBAC 写闸门）

| 方法 | 路径 | 权限 | 项目范围校验 |
|---|---|---|---|
| GET | `/api/v1/projects/{id}/profile` | `project.read`（复用，不新增读码） | `ctx.ensure_project()` |
| PUT | `/api/v1/projects/{id}/profile` | `developer.center.project.manage` | `ctx.ensure_project()` |
| POST | `/api/v1/projects/{id}/source-scans` | `developer.center.project.manage` | `ctx.ensure_project()` |
| GET | `/api/v1/projects/{id}/source-scans?limit=` | `project.read` | `ctx.ensure_project()` |
| GET | `/api/v1/projects/{id}/source-scans/{scan_ref}` | `project.read` | `ctx.ensure_project()` |

要点：

- 非全局管理员**在该项目上没有成员关系即 404**（不区分"项目不存在"与"无权限"，不泄露存在性）。
- `credential_ref` 只接受短引用（含空白或 >120 字符 → 422）；响应只给 `has_credential_ref: true/false`。
- `repo_url` 必须含 `://`；本轮**只登记、不拉取**（远端仓库读取属于后续阶段）。
- 响应内置 `PROFILE_CAPABILITIES`：6 项 `implemented`（源码关联 / 只读 Git / 12 类识别 / 静态扫描 / 证据留存 / 跨项目隔离）+ 6 项 `NOT_IMPLEMENTED`（AI 推理 / 真实构建 / 测试调度 / 部署 / 运行日志 / 定时任务）。

---

## 5. 只读 Git 与静态扫描的安全事实

| 约束 | 实现 |
|---|---|
| 只跑白名单子命令 | 白名单 `{rev-parse, ls-files, status, log, show}`；`FORBIDDEN_SUBCOMMANDS` 常量被测试直接断言 |
| 不进入交互 / 不读系统配置 | `GIT_TERMINAL_PROMPT=0`、`GIT_ASKPASS=echo`、`GIT_CONFIG_NOSYSTEM=1`、`LC_ALL=C`、`subprocess.run(shell=False, timeout=10)` |
| 路径与来源校验 | `validate_repo_path()` 拒绝 URL / UNC / `~` / 相对路径 / 不存在 / 非目录（9 组参数化用例全拒） |
| 不执行用户代码 | 扫描器只 `read_text()`；专项用例在仓库放"执行即写 marker"的陷阱文件，扫描后 marker 不存在 |
| 不装依赖 / 不构建 / 不联网 | 扫描器无 `pip`/`npm`/网络调用；依赖只从清单文本解析 |
| 密钥不落日志 | 风险只记 `path` + `line` + 信号类型，**绝不截取密钥内容**；6 类信号：`sensitive_file_committed` / `missing_gitignore` / `npm_lifecycle_script` / `docker_no_user` / `private_key_material` / `hardcoded_secret_hint` |
| 大目录不拖死 | `SKIP_DIRS` 跳过 `node_modules` / `venv` / `dist` / `.git` 等；本仓库 `git ls-files` 20378 条里有 19809 条在 `development-monitor/node_modules`，被正确跳过 |

**实测识别结果（本仓库，副本库 + 真实 HTTP 探针）**：`commit_sha=8bdac5b5a12879f4b04b8609ca272b62db6579c2`、`file_total=750`、`primary_kind=python`、入口含 `UDA-Manager/agent/windows/{Desktop,Service}/Program.cs`、`mixed=true`（Python 后端 + React 前端 + Windows 桌面多语言混合）。

> `git` 不在本机 PATH：`_git_binary()` 先读 `GIT_BINARY` 环境变量，再回退常见安装路径，实测解析到 `C:\Program Files\Git\cmd\git.EXE`；找不到时返回结构化 `GitInfo.error`，不让接口 500。

---

## 6. 测试与实测证据（本轮最终代码状态）

### 6.1 后端

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q
```

结果：**428 passed / 0 failed / 24 warnings / 677.34s**（日志 `pi001_full_pytest.log`）

包内构成：AUTH-002 基线 384 + 本轮新专项 `test_project_profile.py` **44** = 428。

专项覆盖（44 条，节选关键项）：

- 读档案只要求 `project.read`；observer 只读（写被全站闸门 403）；redteam 无管理码 → 404；超管可管理。
- **项目 A 成员读 B 的档案 / 按业务编号 / 扫描历史 / 扫描明细全 404；把 B 的 `scan_id` 拼到 A 路径仍 404。**
- **临时造一个持有 `developer.center.project.manage` 的全局角色：A 可管理、B 仍 404** → 管理权限码不能越过项目成员关系。
- 无成员关系用户 404；一项目只能有一份档案（UNIQUE）。
- Git 白名单 / 非白名单拒绝 / 9 种不安全路径拒绝 / 二进制回退 / 真实临时仓库读取 commit。
- 11 类识别参数化；扫描识别技术栈 / 依赖 / 入口 / 风险；**扫描不执行仓库代码**。
- 扫描落库 + 证据 `sha256` 一致；无路径 → `BLOCKED` + `pending_owner`；路径越界 422；凭据引用不回显；6 项未实现能力断言。
- 迁移 0026 升级 / 降级 / 再升级（独立临时库）。

### 6.2 后端基线失配的修复（不删用例、不放宽断言）

首次全量跑出 **10 failed / 418 passed**，全部是"历史测试硬编码旧基线"：

| 失败用例 | 原因 | 处理 |
|---|---|---|
| `test_migrations.py` 6 条 | `HEAD = "0025..."` | 改 `0026_project_source_profiles` |
| `test_authz_rbac_isolation.py::test_migration_downgrade_and_replay` | 断言 `46 / 93 / 0025` | 改 `47 / 94 / 0026` |
| `test_project_scope_extensions.py::test_migration_0025_upgrade_downgrade_replay` | 升到 head 后仍断言 0025 | 改 `47 / 94 / 0026` |
| `test_developer_center.py::test_startup_snapshot_registers_method_level_endpoints` | 断言 180 | 改 185（+5 条 projects 端点） |
| `test_project_scope_extensions.py::test_member_management_api_round_trip` | 本轮新用例临时建的角色 `pytest-pi-manager-*` 污染了"角色集合"断言 | 新用例内 `try/finally` 清理 `role_permissions` / `user_roles` / `project_memberships` / `project_profiles` / `roles`，**既有断言一字未改** |

修完后 5 个受影响文件联合跑 **116 passed / 282.47s**，再全量跑 **428 passed / 0 failed**。

### 6.3 前端

```powershell
cd frontend
npx tsc --noEmit          # exit 0，无输出
npx vitest run --maxWorkers=1
npm run build
```

结果：`vitest` **88 passed / 14 files / 973.09s**（AUTH-002 的 84 + PI-001 的 4）；`build` **✓ built in 44.39s**（含 `dist/assets/ProjectProfilePage-*.js 17.28 kB`）。

### 6.4 迁移探针（副本库，不碰真实库）

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe scripts\audit\probe_0026_migration.py
```

结果：`RESULT PASS`（副本 `C:\Users\Y\AppData\Local\Temp\probe_0026_o6p0smtx\probe.db`），12 项 CHECK 全 `true`：

`upgrade_revision` / `upgrade_tables` / `upgrade_permission` / `upgrade_permission_superadmin_only` / `upgrade_permission_count_47` / `profile_unique_project` / `downgrade_revision` / `downgrade_tables_dropped` / `downgrade_permission_removed` / `downgrade_permission_count_46` / `replay_ok` / `business_data_preserved`

关键实测值：升级后 `revision 0026 / 48 表 / permissions 47 / role_permissions 94`；降级后 `revision 0025 / 46 表 / permissions 46 / role_permissions 93 / 两张表消失`；再升级回 0026；业务行数（`test_campaigns 1` / `analysis_runs 14` / `lab_events 11`）全程未变。

### 6.5 真实 HTTP 端到端探针（副本库 + 真实 uvicorn + 真实 JWT）

```powershell
.\backend\venv\Scripts\python.exe scripts\audit\probe_pi001_api.py
```

结果：**26/26 PASS**（`RESULT PASS`，workdir `C:\Users\Y\AppData\Local\Temp\pi001-probe-mrsntf86`），关键项：

| 检查 | 实测 |
|---|---|
| 成员读 A 档案 | 200 |
| 成员写空档案（无管理码） | 404 |
| 超管写 A 档案 | 200 |
| 成员触发真实扫描 | `SUCCEEDED`，`commit 8bdac5b5…`、`file_total 750` |
| 成员读 A 扫描明细 | 200 |
| B 档案 / B 业务编号 / B 扫描历史 / B 扫描明细 | 全 404 |
| 把 B 的 `scan_id` 拼到 A 路径 | 404 |
| 无成员关系用户读 B 档案 | 404 |
| 成员读项目业务监控 / 读全局系统监控 | 200 / **403** |
| 证据落盘 + sha256 一致 | `evidence/project_scans/ACC-CONSOLE-001/PSS-2C46F23466.json`，`hash_match=true` |
| 档案回填 | `profile_status=scanned`、`last_scan_id=PSS-2C46F23466`、`commit_sha` 一致 |
| 普通成员读成员管理接口 | 403 |

### 6.6 真实库状态（只读核对）

```powershell
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify
# [migrate] database revision is at head: 0026_project_source_profiles
```

- 真实库已升级到 0026（升级前备份 `test_database.db.bak-20261225183306`、`…183309`）；48 表、`permissions 47`、`role_permissions 94`。
- `project_memberships` **0 行**、`project_profiles` **0 行**、`project_source_scans` **0 行** —— 真实库无人触发写接口，属**预期**（用户明确暂不授权真实成员）。
- 业务数据未被改动：`test_campaigns 1`、`analysis_runs 14`、`crawl_runs 5`、`content_jobs 3`、`egress_profiles 2`、`laboratories 1`。

---

## 7. 验收判定（分级，严禁冒名）

| 能力 | 判定 | 依据 |
|---|---|---|
| 迁移 0026（两张表 + 新码） | **TESTED** | 副本库往返探针 12/12 + 真实库 at head |
| 只读 Git 服务 | **TESTED** | 白名单/路径/二进制回退/真实仓库读 commit 用例 + 真实 HTTP 探针 |
| 静态技术栈识别与扫描 | **TESTED** | 11 类参数化 + 真实仓库扫描（750 文件）+ 不执行代码用例 |
| 项目档案读写 API + 范围校验 | **TESTED** | 44 条专项 + 26 项真实 HTTP 探针 |
| 跨项目隔离（A 不得读 B 四类资源） | **TESTED** | 专项 + 探针双重覆盖，含"带管理码仍不能跨项目" |
| 证据链（sha256 + 落盘 + 回填） | **TESTED** | 探针 `hash_match=true`、档案 `last_scan_id` 回填 |
| 项目详情页 | **TESTED** | tsc exit 0、组件测试 4 passed、build 44.39s |
| 后端 / 前端全量回归 | **TESTED** | 428 passed / 88 passed |
| 真实账号浏览器走查 | **未验证** | `yeling` 密码未知、真实库 `project_memberships=0` |
| AI 推理 / 构建 / 测试调度 / 部署 / 运行日志 / 定时任务 | **NOT_IMPLEMENTED** | 本轮无代码，页面显式标注 |
| 任何一项 `PRODUCTION_ACCEPTED` | **未标** | 缺真实成员、真实登录态浏览器走查、部署环境 |

---

## 8. 遗留与下一步

1. **真实成员授权仍待用户给出对应关系**（账号 / 项目 `campaign_id` / 角色 redteam·blueteam·observer），当前 `project_memberships=0` 不变。
2. **浏览器登录态验收**需要可用密码或受控账号，否则项目档案页的点击走查只能继续记"未验证"。
3. **远端仓库读取**未做（本轮 `repo_url` 只登记）：若要做必须补"来源/目标校验 + 受控凭据引用"，不能把 Git 读取变成任意网络入口。
4. **下一步候选**：在现有档案/扫描之上做"依赖与模块关系图"、"扫描结果历史对比"（仍需保持只读，不引入构建/执行）。
5. **Git 工作区**：70 项未提交改动等待人工 review；本报告与代码均未 commit / push。

---

## 9. 复核命令速查

```powershell
# 迁移状态（只读）
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m backend.db.migrate current
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify

# 后端专项 / 全量
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_project_profile.py -q
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q

# 探针（副本库，不影响真实库）
.\backend\venv\Scripts\python.exe scripts\audit\probe_0026_migration.py
.\backend\venv\Scripts\python.exe scripts\audit\probe_pi001_api.py

# 文档生成器
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_docs.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_database_schema_doc.py

# 前端
cd frontend; npx tsc --noEmit; npx vitest run --maxWorkers=1; npm run build
```
