# 开发基础设施现状审计报告（DEV_INFRA_AUDIT）

> 审计时点：2026-12-24（UTC+8） · 审计对象：`D:\D\MyRemote-Admin-1.0-main`
> 审计方式：只信磁盘上的真实文件、真实命令输出、真实测试结果；不引用历史聊天记录，不把页面存在当作能力存在。
> 本报告同时承担用户要求的三份清单：**当前开发环境检查报告**（§1–§3）、**开发工具和脚本清单**（§4、§8）、**开发监控能力清单**（§5）。

---

## 0. 结论先行

15 项开发基础设施能力，实测为 **已完成 5 项 / 部分完成 6 项 / 未实现 3 项 / 阻塞 1 项**。

- 已经真实跑通的骨架是 **development-monitor**（独立监控后端 + 采集 Agent + React 看板 + 46 项自测），它已经承担了"文件监听、开发任务上报、后端/前端测试采集、异常与失败记录"五条链路，**不要重复建设**。
- 最大的结构性缺口不是监控，而是 **统一的开发工具层不存在**：没有 `development-tools/`，没有环境体检、仓库扫描、代码质量、浏览器 E2E、数据库结构快照这些可复用的真实脚本，所有检查此前都靠人工临时命令完成，结果不可复现、无法回传监控。
- 第二大缺口是 **版本管理缺失**：仓库没有 `.git/`，`git` 命令可用但无仓库，因此"读取最新 Commit / 分支 / 变更文件"这条能力在磁盘上是空的（BLOCKED），文件变更只能靠 watchdog 观测，无法回溯。
- 本轮修复了 1 个 **P0 环境级缺陷**：中文 Windows 下 `backend/alembic.ini` 含中文注释、Alembic 以 locale(GBK) 读取，导致 **整个后端测试套件在真实仓库里根本无法收集**（不是"某些用例失败"，是 `exit code 4` 中断）。修复后后端套件恢复可运行，实测 **139 passed + 1 failed（偶发时序用例，单独运行通过）**。

---

## 1. Windows 开发环境检查

| 项 | 实测值 | 判定 | 证据（命令） |
|---|---|---|---|
| 操作系统 / 主机 | Windows，`DESKTOP-N6KDEMN` | 可用 | 环境上下文 |
| Shell | PowerShell **7.6.4** | 可用 | `$PSVersionTable` |
| 系统 Python | **3.13.16**（全局 `python`） | 可用，但**不是**后端解释器 | `python --version` |
| 后端解释器 | `backend\venv\Scripts\python.exe` → **3.12.10** | 可用 | `.\backend\venv\Scripts\python.exe -V` |
| 监控解释器 | `development-monitor\.venv\Scripts\python.exe` → **3.12.10** | 可用 | 同上 |
| Node / npm | **v22.23.2** / **10.9.8** | 可用 | `node -v`、`npm -v` |
| Git | **2.56.1.windows.2**（已安装） | 工具可用，**仓库缺失** | `git --version`；`Test-Path .git` → `False` |
| 系统 locale | 中文 Windows，默认 **GBK(cp936)** | **风险源**，已修 1 处 | 见 §6 |
| 后端依赖 | `backend/requirements.txt` 已装入 venv（fastapi/uvicorn/sqlalchemy/alembic/pytest/httpx…） | 可用 | `pytest backend\tests` 可运行（修复后） |
| 前端依赖 | `frontend/node_modules` 已装（npm ci） | 可用 | `npm run build` 通过 |
| 监控依赖 | 监控 venv 已装 fastapi/uvicorn/httpx/watchdog/pytest/websockets | 可用 | 监控 46 项自测通过 |
| 网络边界 | 监控服务仅监听 `127.0.0.1:8787`（实测 `Get-NetTCPConnection` 仅回环地址） | 符合"仅本机"要求 | `Get-NetTCPConnection -LocalPort 8787 -State Listen` |

**环境结论**：三套解释器并存（全局 3.13 / 后端 3.12 / 监控 3.12）是当前最大的环境隐患来源——任何脚本若用全局 `python` 运行都会缺依赖。因此 `development-tools/` 必须**显式绑定解释器路径**，禁止裸 `python`。

---

## 2. Git 仓库状态（BLOCKED）

实测：

- `D:\D\MyRemote-Admin-1.0-main` 下 **无 `.git/` 目录、无 `.github/`**；`git status` 报 `not a git repository`。
- `.gitignore` 存在（已排除 `backend/venv`、`frontend/node_modules`、`dist`、SQLite 库文件等）。
- 因此文档中所有"CI 通过""commit xxxx"的记录，在本机 **不可复现、不可验证**（历史遗留描述，不代表当前事实）。

影响：监控看板的 Git 区块只能如实显示"未检测到 Git 仓库"；用户验收项"提交 Git 后网页显示最新 Commit"当前无法执行。

**建议动作（需用户批准后执行，本轮未执行）**：

```powershell
cd D:\D\MyRemote-Admin-1.0-main
git init -b main
git add -A
git commit -m "chore: baseline snapshot before infra hardening (2026-12-24)"
```

未获批准前，路线文档中所有依赖 Git 的验收项一律标记 `BLOCKED`，不得写成"已完成"。

---

## 3. 十五项开发基础设施能力逐项检查

状态定义沿用功能矩阵：`DONE`（真实可用且有证据）/ `PARTIAL`（有实现但不完整或缺自动化）/ `NOT_IMPLEMENTED` / `BLOCKED`。

| # | 能力 | 状态 | 现有落位（真实文件） | 证据 / 缺口 |
|---|---|---|---|---|
| 1 | Windows 开发环境和依赖 | PARTIAL | `backend/venv`、`frontend/node_modules`、`development-monitor/.venv`、三份 requirements/package.json | 有环境，**无体检脚本**：无法自动输出"解释器版本 / 依赖是否齐 / 端口是否被占 / 编码是否安全" |
| 2 | Git 仓库状态和版本管理 | **BLOCKED** | 无 `.git`；`development-monitor/agent/git_monitor.py`（只读采集，已实现且已用临时仓库验证） | 采集器就绪，**被仓库状态阻塞**；需 `git init` |
| 3 | 项目目录结构扫描 | PARTIAL | 无脚本；本轮用临时命令完成 | 无结构快照、无漂移检测、结果不进库不回传监控 |
| 4 | 文件修改监听 | **DONE** | `development-monitor/agent/file_watcher.py`（watchdog，去抖 `action:rel`，忽略 venv/node_modules/dist/cache） | 实测改动文件后约 5 秒出现 `file_modified` 事件；`tests/test_file_watcher.py` 覆盖 |
| 5 | 开发任务管理 | **DONE** | `development-monitor/agent/ai_task_collector.py`（`start/update/block/complete/fail`）+ `POST /api/ai/task` + `ai_tasks` 表 | 实测 `start` 后 `/api/ai/status` 返回 RUNNING 与 `task_id`；任务 id 持久化 `.ai_task_current.json` |
| 6 | 开发工具调用记录 | PARTIAL | `POST /api/events`、`POST /api/events/batch`、`events` 表 | 有事件通道，**缺统一的命令/脚本包装器**，无法自动记录"谁在什么时候执行了哪条脚本、参数、耗时、退出码" |
| 7 | 后端测试结果采集 | **DONE** | `agent/test_collector.py`（pytest 解析）+ `agent/run_tests.py --suite backend` | 实测上报真实通过数；ANSI 已剥离；曾因双 `-q` 导致汇总行丢失，已规避 |
| 8 | 前端测试结果采集 | **DONE** | `run_tests.py --suite frontend`（Vitest 解析） | 实测 **15 passed**（曾误报 4，根因为 ANSI 颜色码，已修 `strip_ansi` 并补测试） |
| 9 | API 测试结果采集 | PARTIAL | `backend/scripts/smoke_live_api.py`（对运行中 API 的只读冒烟） | 脚本存在但**未接入监控采集**；无契约/回归用例集，无报告落盘 |
| 10 | 浏览器 E2E 测试结果采集 | NOT_IMPLEMENTED | 解析器支持 Playwright/JUnit 文本（`test_collector.py`） | 仓库**无 Playwright 依赖、无配置、无用例**，无 E2E 报告可采 |
| 11 | 代码质量检查 | NOT_IMPLEMENTED | 仅 `tsc --noEmit`（在 `npm run build` 内） | 无 ruff/flake8/black/mypy/eslint/prettier；无复杂度、无死代码、无依赖漏洞扫描（`npm audit` 为一次性人工执行） |
| 12 | 数据库结构和迁移检查 | PARTIAL | `backend/db/migrate.py`、`backend/alembic/versions/0001–0006`、`backend/tests/test_migrations*.py` | 迁移入口已修（§6）；**13 个裸 SQL（`migrations/001–013` 钱包相关）未纳入 Alembic**，运行库中不存在；无 schema 快照与漂移比对 |
| 13 | 文档版本记录 | PARTIAL | `VERSION_HISTORY.md`（29 行）、14 份 `PHASE_*_REPORT.md` | 有记录但**无索引校验、无一致性脚本**；已实测 13 处文档与代码不一致（见 `DEVELOPMENT_GAP_ANALYSIS.md` §8） |
| 14 | 开发异常和失败任务记录 | **DONE** | `issues` 表 + `GET/POST /api/issues` + `POST /api/issues/{fingerprint}/resolve`，测试失败自动开/关 issue | 实测：故意失败探针 → `test_failed` + 自动开 issue；修复重跑 → 自动 fixed，`open=0` |
| 15 | 统一脚本目录 `development-tools/` | NOT_IMPLEMENTED | 不存在 | 见 §8 实施方案 |

**统计**：DONE 5 / PARTIAL 6 / NOT_IMPLEMENTED 3 / BLOCKED 1。

---

## 4. 现有工具与脚本清单（真实存在，可直接调用）

### 4.1 监控子项目（开发期基础设施，已可用）

| 脚本 | 用途 | 调用方式（cwd = `development-monitor`） |
|---|---|---|
| `run_server.py` | 启动监控服务（拒绝非回环 host 启动） | `.\.venv\Scripts\python.exe run_server.py` |
| `agent\run.py` | 启动采集 Agent（文件/Git/心跳；Ctrl+C 上报 `agent_offline`） | `.\.venv\Scripts\python.exe agent\run.py` |
| `agent\run_tests.py` | 跑测试套件并把真实结果上报监控 | `.\.venv\Scripts\python.exe agent\run_tests.py --suite backend\|frontend\|monitor\|all` |
| `agent\ai_task_collector.py` | AI 任务事件上报 CLI | `... ai_task_collector.py start --stage "..." --title "..." [--desc ...]` / `update --progress 40` / `block --reason ...` / `complete --result ...` / `fail --reason ...` |
| `server\api\routes.py` | 19 个接口（18 HTTP + 1 WebSocket `/ws`） | 见 §5.2 |

### 4.2 业务侧既有脚本（只读审计结论，未改动行为）

| 脚本 | 用途 | 局限 |
|---|---|---|
| `backend/scripts/smoke_live_api.py` | 对运行中后端做只读冒烟 | 不产出结构化报告，不入监控 |
| `backend/scripts/create_initial_admin.py` | 创建初始管理员 | 需人工传参，无幂等报告 |
| `backend/db/migrate.py` | 迁移入口（`current/head/verify/upgrade`） | 本轮修复 GBK 读取（§6） |
| `frontend` npm scripts | `dev` / `build`(`tsc --noEmit && vite build`) / `test` / `test:ci` | 无 lint、无 e2e |
| `pytest.ini`（根） | 仅配置 asyncio scope 与 warning 过滤 | **未限定 testpaths**，根级 `pytest` 会把 `development-monitor/tests` 一起收集 → 后端 venv 下因缺 `watchdog` 报错 |

### 4.3 明确"不存在"的工具（避免重复建设误判）

`development-tools/`、`Makefile`、`justfile`、`docker-compose*.yml`、`.github/workflows`、`playwright.config.*`、`.eslintrc*`、`ruff.toml`、`mypy.ini`、`pre-commit` 配置 —— **均不存在**。

---

## 5. 开发监控能力清单（Live Development Monitor）

### 5.1 页面区块（八区域 + 三增强）实现情况

| 用户要求的区域 | 实现 | 数据来源（真实） | 备注 |
|---|---|---|---|
| 总览（完成度/阶段/状态） | 已实现 | `GET /api/overview` | 完成度来自功能矩阵解析，非页面数 |
| AI 工作监控 | 已实现 | `ai_tasks` 表 + `POST /api/ai/task` | 不靠文件变化推断"AI 在工作" |
| 九大子系统进度 | 已实现 | `FEATURE_ACCEPTANCE_MATRIX.md` 解析（48 项） | 非法状态只告警不计分 |
| 实时日志 | 已实现 | `events` 表 | 文件新增/修改/删除、API、DB、测试、Git、阻塞、AI 状态 |
| 测试中心 | 已实现 | `test_runs` 表（pytest/vitest/playwright/JUnit 解析） | **Playwright 无数据可采**（无用例） |
| 任务管理 | 部分实现 | `ai_tasks` 表 | 开发任务可管；**业务任务**属产品后端，不在监控内（设计如此） |
| Git 版本 | 已实现，当前无数据 | `git_snapshots` 表 | 仓库无 `.git` → 如实显示未检测 |
| 问题中心 | 已实现 | `issues` 表，测试失败自动开关 | — |
| 增强①开发时间线 | 已实现 | `GET /api/timeline` | 按时间排序的事件流 |
| 增强②AI 当前任务 | 已实现 | `/api/ai/status` | 阶段/任务/开始时间/阻塞原因 |
| 增强③项目差距分析 | 已实现 | `GET /api/gaps` | 四态：已实现/部分/未实现/阻塞 |

### 5.2 接口清单（19 个，全部真实可用）

`GET /api/health`、`GET /api/overview`、`GET/POST /api/events`、`POST /api/events/batch`、`GET /api/timeline`、`GET /api/ai/status`、`POST /api/ai/task`、`GET /api/tasks`、`GET /api/tests`、`POST /api/tests/run`、`GET/POST /api/git`、`GET /api/progress`、`GET /api/matrix`、`GET /api/gaps`、`GET/POST /api/issues`、`POST /api/issues/{fingerprint}/resolve`、`WS /ws`。

### 5.3 已验证 / 未验证（诚实分栏）

已实测通过：文件变更数秒内入事件流；pytest 真实通过数上报；故意失败 → 失败事件 + 自动 issue，修复后自动关闭；Vitest 真实通过数；AI 任务 start → RUNNING；Git 采集（临时仓库 `master / 6fabea1` 全链路）；监控自测 46 passed；服务仅监听回环地址。

**未验证（本轮如实标注，不写"已完成"）**：浏览器内八区域截图与断线重连可视化、关闭页面重开历史仍在、关闭 Agent 后监控仍正常、敏感信息前端实际渲染检查、监控服务重启后事件不丢（SQLite 层已保证，UI 层未实测）。

---

## 6. 本轮 P0 修复：中文 Windows 下后端测试与迁移入口无法启动

- **现象**：在真实仓库直接执行 `pytest`（或 `pytest backend\tests`），收集阶段即中断：`UnicodeDecodeError: 'gbk' codec can't decode byte 0xae in position 44`，`exit code 4`，**0 个用例被执行**。
- **根因**：`backend/db/migrate.py::build_alembic_config` 用 `Config("backend/alembic.ini")`，Alembic 内部 `configparser.read(..., encoding="locale")`；中文 Windows 的 locale 是 GBK，而 `alembic.ini` 首行含中文注释。`PYTHONUTF8=1` 不改变 `encoding="locale"` 的行为。
- **修复**（最小改动，仅编码层，不改任何业务逻辑）：`backend/db/migrate.py` 新增 `_load_alembic_config()`，以 UTF-8 解析 ini 后注入 `cfg.file_config`；`build_alembic_config()` 改为调用它。`backend/alembic/env.py` 的 `fileConfig` 调用已有 `try/except` 兜底，无需改。
- **修复后证据**：
  - `python -m backend.db.migrate current` → 正常返回（exit 0），不再抛解码异常。
  - `pytest backend\tests -q` → 从"收集失败 0 用例"变为 **139 passed, 1 failed, 130.17s**。
- **同批发现的 P1（未修，已记录）**：`backend/tests/test_phase_1_2_3_budget.py::test_oversized_response_is_not_fully_read` 断言"截断耗时 < 0.5s"，全量运行时实测 9.67s 失败，**单独运行两次均 1.6s 通过** → 属于对机器负载敏感的时序断言（flaky），不是功能回归。修复建议：改为断言"读取字节数不超过上限"，不用墙钟阈值。

---

## 7. 本次测试与执行结果（2026-12-24）

| 套件 | 结果 | 说明 |
|---|---|---|
| 后端 pytest（真实仓库，Phase 1.4 完成后复测） | **144 passed / 0 failed / 122.86s** | 2026-12-24 加完 `task_steps` 与异步执行后全量复测；此前 flaky 用例本轮未复现 |
| 后端 pytest（第二批次：凭据引用中心后） | **152 passed / 0 failed / 198.67s** | 新增 `test_credentials.py` 8 项；含迁移 head `0008_credentials` |
| 后端 pytest（第三批次：角色模型 + 控制台聚合后） | **157 passed / 0 failed / 198.66s** | 新增 `test_admin_permissions.py` 5 项；head `0009_user_role` |
| 后端 pytest（`--suite all` 全量上报，2026-12-24 07:26） | **156 passed / 1 failed / 226.18s** | 唯一失败是墙钟断言的 flaky 用例，见下条 |
| 该 flaky 用例的修法 | **已改断言**（不再看秒数，改为校验异常类型 + 连接已关闭 + 文案） | `test_oversized_response_is_not_fully_read`：机器负载下同一逻辑实测 1.6s→9s 抖动，墙钟阈值必然误判；现在改为"若客户端真去读 10MB 响应体，会先撞 3s 超时抛 `httpx.ReadTimeout`，因此拿到 `RunnerLimitExceeded` 本身即证明未读响应体"。单文件复跑 20 passed |
| **`--suite all` 复跑（07:32，修完之后）** | **backend 157 passed / 219.71s；frontend 15 passed / 87.52s；monitor 48 passed / 71.61s；三者 exit 0** | 三套件第一次同时零失败，且前端数字不再是误报的 4 |
| 监控子项目 pytest | **48 passed** | `development-monitor` 内独立 venv（新增 suite 解析回归 1 条） |
| 前端 vitest | **15 passed**（4 个测试文件） | 真实上报监控；本轮修掉上报端把 suite=frontend 误当 pytest 解析、把"Test Files 4"记成 4 的缺陷 |
| 前端 vitest（界面批次后） | **17 passed** | 新增"控制台真实聚合渲染""观察者无新建入口"两条；`npm run build` 通过（53.28s） |
| 前端 vitest（第四批次后） | **19 passed / 4 files / 52.97s** | 新增能力中心 2 条（真实目录渲染、观察者导入按钮禁用）；`npm run build` 通过（35.81s） |
| 浏览器验收（能力中心，dev-admin 真实登录） | **通过（AX 文本证据）** | `/capabilities` 显示 3 可执行 / 8 未实现 / 11 总数 / 8 分类 / 1 条导入；真实调用 `web.http_baseline` → `executed`（HTTP 200、`requests_sent=1`、250ms）、不可达目标 → `error`（ConnectError）；本批次浏览器视口为 0x0，截图接口不可用，故以 AX 文本为证据 |
| 浏览器端验收（本地 5173 + 后端 8000） | **通过** | dev-admin 登录后首页显示 项目 1 / 环境 1 / 工具 3 / `pending_check × 1` / 9 张来源表；dev-observer 登录后顶栏"观察者只读"、无"新建测试项目"、只读横幅与身份显示正确。截图：`docs/acceptance/admin-console-20261224.png`、`docs/acceptance/observer-readonly-20261224.png` |
| 前端构建 | 通过 | `tsc --noEmit && vite build`，dist 生成 |
| 后端 pytest（第四批次：能力目录 + 工具接入后） | **178 passed / 0 failed / 131.24s** | 新增 `test_capability_registry.py` 21 项（含真实 HTTP 探测、blocked/not_implemented/error 三态、导入审批、观察者 403）；head `0010_capability_registry` |
| 真实 API 冒烟（uvicorn 127.0.0.1:8010 + 本机静态 8020） | **通过** | 能力调用 `executed`（HTTP 200、`requests_sent=1`、422ms）；`planned` → `not_implemented`；不可达端口 → `error`（ConnectError，不再 500）；导入 → `adapter_ok` → `approved` → `TOOL-WEB-001`；观察者 invoke/import 均 403 |
| 监控服务 | 运行中 | `127.0.0.1:8787` 监听，`/api/health` 正常 |
| Git commit | **不存在（BLOCKED）** | 仓库无 `.git`，见 §2 |

> 首版审计记录的 `139 passed / 1 failed` 是修复 GBK 编码后的即时结果；Phase 1.4 完成并新增 4 条用例后为 144 passed。

---

## 8. 缺失能力 → `development-tools/` 实施方案（下一阶段第一步）

设计原则：PowerShell 可调用、参数强校验、结构化 JSON 输出、真实退出码、执行耗时、报告落盘、结果回传监控；**不提供任意系统命令执行入口**。

```
development-tools/
├── README.md                     # 用法与约定（每个脚本 --help 自解释）
├── _common.ps1                   # 统一：参数校验、UTF-8 输出、计时、JSON 封装、上报监控、退出码
├── env/check_env.ps1             # 解释器/依赖/端口/编码/磁盘 体检
├── repo/scan_repo.ps1            # 目录树与代码规模快照（可 diff 出漂移）
├── repo/git_state.ps1            # 只读：分支/commit/status（无仓库时返回 BLOCKED 而非报错崩溃）
├── db/check_migrations.ps1       # alembic current/head/verify + 裸 SQL 未纳管清单
├── db/snapshot_schema.ps1        # 导出表/列/索引快照，用于结构漂移比对
├── test/run_backend.ps1          # 后端 pytest（绑定 backend venv，落报告，上报监控）
├── test/run_frontend.ps1         # vitest（绑定 node，落报告，上报监控）
├── test/run_api_smoke.ps1        # 只读 API 冒烟（复用 smoke_live_api.py，产出结构化报告）
├── test/run_e2e.ps1              # Playwright（依赖缺失时明确 NOT_CONFIGURED，不伪造通过）
├── quality/quality_gate.ps1      # ruff/tsc/eslint 汇总（缺工具时如实报 NOT_INSTALLED）
└── release/preflight.ps1         # 发布前总检：环境+Git+迁移+测试+质量 汇总一份 gate 报告
```

统一契约（所有脚本必须满足）：

1. 入口参数显式声明并校验，非法参数 `exit 2`；
2. 成功 `exit 0`、检查不通过 `exit 1`、环境/依赖缺失 `exit 3`（不得把 3 当 0）；
3. stdout 最后一行输出单行 JSON 摘要；完整报告写入 `development-tools/reports/<tool>-<timestamp>.json`；
4. 每个脚本执行结束调用监控 `POST /api/events`（`source` 区分 `tool`），监控不可达时**不得阻断**开发动作；
5. 报告中禁止出现密码、Token、私钥、连接串中的口令（监控侧另有脱敏层，但工具侧需先自净）。

**本报告不包含任何"已创建"的 `development-tools/` 文件——它尚不存在，方案在下一阶段按上表逐个落地并逐个实测。**

---

## 9. 与后续文档的关系

- 仓库事实与代码规模 → `FULL_REPOSITORY_AUDIT.md`
- 当前状态一句话结论与可运行性 → `CURRENT_PROJECT_STATE.md`
- 数据结构与迁移风险 → `DATABASE_SCHEMA.md`
- 产品功能差距（界面/接口/库/测试/验收五态） → `DEVELOPMENT_GAP_ANALYSIS.md`
- 修订后的总路线与下一阶段可执行任务 → `NEXT_DEVELOPMENT_ROADMAP.md`
