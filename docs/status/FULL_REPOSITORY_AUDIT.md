# 全仓库审计报告（FULL_REPOSITORY_AUDIT）

> 审计时点：2026-12-24 · 范围：`D:\D\MyRemote-Admin-1.0-main` 全仓库（排除 `backend/venv`、`frontend/node_modules`、各类缓存与构建产物）
> 方法：目录枚举 + 文件计数 + 路由/模型/迁移的静态解析 + 关键路径真实启动与测试。**不以历史聊天记录或既有阶段报告作为事实来源。**

---

## 1. 仓库顶层

| 目录 / 文件 | 性质 | 说明 |
|---|---|---|
| `backend/` | 产品后端 | FastAPI + SQLAlchemy + Alembic，7 个子包 |
| `frontend/` | 产品前端 | React 18 + Vite + TypeScript + Ant Design，17 个页面 |
| `development-monitor/` | **开发期基础设施（非产品）** | 独立监控服务 + 采集 Agent + 看板（`127.0.0.1:8787`） |
| `migrations/` | 散装 SQL | 13 个钱包相关裸 SQL，**未纳入 Alembic** |
| `UDA-Manager/` | 关联项目目录 | 防御侧，当前无集成代码接入 |
| `.clinerules/` | AI 协作规则 | `gz.md` 等 |
| `.vscode/`、`.pytest_cache/` | 编辑器与缓存 | 非产品 |
| `pytest.ini` | 根测试配置 | **未限定 testpaths**（见 §7 缺陷 D-4） |
| `test.txt` | 遗留文件 | 无引用，应清理 |
| 20 个 `.md` | 文档 | 见 §6 |
| **`.git/`** | **缺失** | `git status` 不可用；`.gitignore` 存在但无仓库 |

---

## 2. 代码规模（实测）

| 范围 | 文件数 | 行数 |
|---|---|---|
| `backend/**/*.py`（含 alembic、tests，排除 venv） | 59 | 9,333 |
| `frontend/src/**` | 50 | 6,596 |
| `development-monitor/**/*.py`（排除 venv/缓存） | 32 | 2,956 |
| 后端测试 | 15 个 `test_*.py` | — |
| 前端测试 | 4 个 `*.test.ts(x)`（http/services/auth/pages） | — |
| 监控测试 | 11 个文件，46 用例 | — |

**判读纪律**：文件数与行数只用于描述规模，**不参与完成度计算**。完成度唯一来源是 `FEATURE_ACCEPTANCE_MATRIX.md`。

---

## 3. 后端结构

```
backend/
├── main.py                 # 应用装配：路由挂载、CORS、健康检查、异常处理
├── core/                   # config.py（设置/环境）、security.py（JWT、口令哈希）
├── api/                    # 路由层：auth / projects / environments / scenarios / tasks / tools / evidence / events
├── services/               # 业务层
│   ├── runners/            # 真实执行器：web_security.py、authz.py、data_integrity.py（+ base.py 接口）
│   ├── ...                 # 任务编排、策略引擎、证据、场景、工具注册等
├── db/                     # models.py（16 表）、base.py、migrate.py（迁移入口）
├── alembic/                # env.py + versions 0001–0006
├── scripts/                # create_initial_admin.py、smoke_live_api.py
└── tests/                  # 15 个测试文件
```

### 3.1 路由规模

- 路由装饰器 **52 个**，分布：`tasks` 18、`environments` 10、`projects` 5、`scenarios` 5、`auth` 4、`evidence` 4、`tools` 4、`events` 2。
- 运行态 `GET /openapi.json` 聚合为 **45 条 path**（同 path 多方法合并）。
- 统一前缀 `/api/v1`；`GET /health` 返回 `{"status","database","schema_revision"}`。

### 3.2 执行器（Runner）真实能力

仅有 **3 个** 真实 Runner：`web_security`（HTTP 探测，受超时/字节预算/白名单约束）、`authz`（授权/越权检查）、`data_integrity`（数据一致性检查）。相比之下，种子场景有 8 条，其中 NET/APP/DEF 类场景**借用 `web_security_runner`**，属于"能力名大于实现"。

### 3.3 策略与状态机

- Policy Engine 共 **16 项检查**（目标状态、环境隔离、授权范围、审批、资源预算等）。
- 任务状态机缺失 `QUEUED / RUNNING / PARTIAL / UNKNOWN`，且**无 `task_steps` 步骤模型**，因此"每步状态、耗时、日志"这一最终声明要求无法满足。

---

## 4. 数据层

- ORM 表 **16 张**：`users`、`roles`、`permissions`、`user_roles`、`test_campaigns`（对外称 Projects）、`test_environments`、`environment_targets`、`environment_checks`、`attack_scenarios`、`test_tools`、`test_tasks`、`task_executions`、`task_events`、`task_approvals`、`policy_evaluations`、`evidence_records`。
- Alembic 版本 **6 个**：`0001_baseline_core` → `0006_isolation_evidence_and_evidence_link`（当前 head）。
- `migrations/001–013` 为 **13 个未纳管裸 SQL**（钱包测试账户/测试链/合约注册表/用例/签名审计/TRON 权限快照/剪贴板事件/消息完整性/钱包安全报告/allowance 快照），运行库中**不存在这些表**。
- 详见 `DATABASE_SCHEMA.md`。

---

## 5. 前端结构

- 19 条 route（`/login`、`/`、dashboard、projects、tasks、environments、attack-simulation、defense-intelligence、link-simulation、app-factory、vulnerability、tools、evidence、optimization、blockchain、policy、reports、settings、`*`）。
- 17 个页面组件，其中 **7 个是占位页**（统一复用 `ModuleStatusPage`）：`BlockchainWallet`、`DefenseIntelligence`、`LinkSimulation`、`OptimizationCenter`、`Reports`、`TestApplicationFactory`、`VulnerabilityAnalysis`。
- 10 个页面已接真实 API（登录、Dashboard、项目、环境、攻击模拟、任务、工具、证据、策略、设置），页面 ↔ 接口映射见 `frontend/API_PAGE_MATRIX.md`（本仓库唯一一份，**不另建副本**）。
- 认证：JWT Bearer，401 清会话回登录页；403 权限不足；无任何前端直连执行、无任意命令入口。

---

## 6. 文档清单与一致性

25 份 Markdown（20 顶层 + 子项目 + 前端矩阵）。顶层：`攻方最终落地能力说明.md`(543 行)、`项目部署核心.md`(1339)、`PROJECT_ARCHITECTURE.md`(856)、`PHASE_1_READINESS_REPORT.md`(448)、`AI_RED_TEAM_DEPLOYMENT_PLAN.md`(410)、`PHASE_1_2_CORE_EXECUTION_VERIFICATION_REPORT.md`(248)、`PHASE_2_BACKEND_VERIFICATION_REPORT.md`(206)、`FINAL_STATE_DOCUMENT.md`(200)、`PROGRESS_GAP_ASSESSMENT.md`(195→已演进为 `DEVELOPMENT_GAP_ANALYSIS.md`)、`PHASE_2_FRONTEND_INTEGRATION_REPORT.md`(177)、`PHASE_1_2_1_…REPORT.md`(166)、`PHASE_1_3_FRONTEND_BACKEND_INTEGRATION_REPORT.md`(153)、`PHASE_1_UI_IMPLEMENTATION_REPORT.md`(149)、`PHASE_1_2_2_…REPORT.md`(125)、`README.md`(103)、`FEATURE_ACCEPTANCE_MATRIX.md`(94)、`MILESTONE_PROGRESS.md`(54)、`PROJECT_DESCRIPTION.md`(51)、`VERSION_HISTORY.md`(29)、`PHASE_1_2_3_…REPORT.md`(25)。

已确认的文档不一致（13 处，完整列表见 `DEVELOPMENT_GAP_ANALYSIS.md` §8），摘要：README 目录表 5 处目录名与实际不符；多份报告声称 CI 通过（本机无 `.git`、无 workflow，不可复现）；`项目部署核心.md` 21.10 与 21.1 关于迁移方式的表述互相矛盾；React Router 版本描述与实际依赖不符；文档提及的 `llama.cpp` 目录不存在；根目录遗留 `test.txt`。

---

## 7. 缺陷清单（审计发现，按优先级）

| ID | 级别 | 现象 | 证据 | 状态 |
|---|---|---|---|---|
| D-1 | P0 | 中文 Windows 下后端测试与迁移入口收集阶段崩溃（GBK 读 `alembic.ini`） | `pytest` exit 4 / `UnicodeDecodeError 0xae` | **本轮已修**（`migrate.py` UTF-8 载入），修复后 139 passed |
| D-2 | P0 | `POST /tasks/{ref}/execute` 在 `async def` 内同步调用 `execute_task()`，阻塞整个事件循环 | 代码审查 + 并发执行实测 | 未修 |
| D-3 | P1 | `authz_runner` 把明文凭据写入 `task_executions.output` 与事件 payload | 代码审查 | 未修 |
| D-4 | P1 | 根 `pytest.ini` 未限定 testpaths，根级 `pytest` 会收集 `development-monitor/tests`（后端 venv 缺 `watchdog` 而报错） | 实测 2 个 collection error | 未修（`development-tools` 用显式路径规避） |
| D-5 | P1 | `test_phase_1_2_3_budget.py::test_oversized_response_is_not_fully_read` 用墙钟阈值断言，全量运行 9.67s 失败、隔离运行 1.6s 通过 | 三次运行对比 | 未修（flaky） |
| D-6 | P1 | 13 个裸 SQL 未纳入 Alembic，钱包子系统无库表、不可运行 | `migrations/` 与库表比对 | 未修 |
| D-7 | P2 | 任务状态机缺 QUEUED/RUNNING/PARTIAL/UNKNOWN，无 `task_steps` | `models.py` | 未修 |
| D-8 | P2 | 8 条种子场景中 3 类共用同一 Runner，存在"能力虚标" | 场景种子 vs runners 目录 | 未修 |
| D-9 | P2 | 13 处文档与代码不一致；根目录遗留 `test.txt` | 文档核对 | 未修 |

---

## 8. 可复现命令（供复核）

```powershell
cd D:\D\MyRemote-Admin-1.0-main

# 后端测试（真实仓库，修复后）
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q

# 迁移状态
.\backend\venv\Scripts\python.exe -m backend.db.migrate current
.\backend\venv\Scripts\python.exe -m backend.db.migrate head

# 启动后端并检查
.\backend\venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/openapi.json

# 前端测试与构建
cd frontend; npm run test:ci; npm run build

# 监控（独立 venv）
cd ..\development-monitor; .\.venv\Scripts\python.exe run_server.py
.\.venv\Scripts\python.exe -m pytest -q
```

---

## 9. 审计边界（明确未覆盖）

- 未做渗透/安全测试（本阶段只做工程与功能审计）；
- 未验证 PostgreSQL 部署形态（本机仅 SQLite 实测）；
- 未验证 `UDA-Manager/` 的可用性（无集成代码，且属防御侧）；
- 未做性能压测（除 D-2 的事件循环阻塞结论来自代码路径与并发实测）；
- 未做浏览器端视觉验收（见 `DEV_INFRA_AUDIT.md` §5.3 未验证清单）。
