# LOCAL_AI P1 执行前基线核对（Baseline）

- 任务编号：`TASK-LOCAL-AI-P1-001`（阶段：P1 产品定位与整体架构重构）
- 核对日期：2026-12-26（UTC+8）
- 核对方式：只读（git 只读命令、只读 SQLite 查询、读取 P0 证据 JSON；未启动写库服务、未修改业务代码/数据库）
- 结论：**基线确认通过，可以开始 P1**；P0 证据仍有效，但当前 HEAD 已推进到 P0 交付提交，本文件记录新的基线。

---

## 1. Git 基线

| 项目 | 本次实测 | 说明 |
|---|---|---|
| 当前分支 | `main` | `git branch --show-current` |
| 当前 HEAD | `8831e4e773438fb69c04cc88c779551ddb940e2a` | `git rev-parse HEAD`；提交信息 `P0交付` |
| P0 审计时基线 | `73bda8651ad3da50e602a73d055f756247bf8465` | P0 报告记录的是执行前基线，**不是当前 HEAD** |
| 工作区状态 | 干净（P1 开始前 `git status --short` 无输出） | 无未提交修改、无未跟踪文件 |
| P0 交付提交范围 | 20 files changed, 20460 insertions(+), 1 deletion(-) | 仅 `.gitignore`、`docs/README.md`、5 份 P0 文档、10 个 P0 证据 JSON、3 个 P0 审计脚本 |
| 业务代码是否变化 | **未变化** | `8831e4e..` 相对 `73bda865` 无 `backend/`、`frontend/`、`worker-agent/`、`migrations/`、`backend/alembic/` 改动 |

结论：`73bda865` 与 `8831e4e` 的后端/前端/数据库迁移代码一致；P0 审计数字对当前代码继续成立，P1 不需要重跑 P0 全量审计，只需做本基线复核。

---

## 2. P0 交付完整性

| 类别 | 文件数 | 核对结果 |
|---|---:|---|
| P0 主文档（`docs/status/LOCAL_AI_P0_*.md`） | 5 | 全部存在：`REPOSITORY_AUDIT` / `MODULE_INVENTORY` / `MIGRATION_MATRIX` / `GAP_LIST` / `ACCEPTANCE` |
| P0 机器证据（`docs/status/evidence/local_ai_p0_*.json`） | 10 | 全部存在且 `ConvertFrom-Json` 解析成功（`json_invalid=0`） |
| P0 可复跑脚本（`scripts/audit/local_ai_p0_*.py`） | 3 | 全部存在：`local_ai_p0_audit.py` / `local_ai_p0_http_probe.py` / `local_ai_p0_assessment.py` |
| P0 文档索引 | — | `docs/README.md` 已登记 5 份 P0 文档与 `status/evidence/local_ai_p0_*.json` |
| P0 证据入库 | — | `8831e4e` 已纳入版本控制；`docs/status/evidence/` 已从 `.gitignore` 的 `evidence/` 规则中豁免 |

P0 验收报告自身注明的基线（`HEAD 73bda865`）属于审计时点，不回改 P0 报告；P1 文档统一引用当前 HEAD `8831e4e` 并注明 P0 审计基线为 `73bda865`。

---

## 3. 数据库基线（只读查询主库）

```text
alembic_version: [('0035_execution_control',)]
tables: 69
```

关键表行数（只读，未修改）：

| 表 | 行数 | 表 | 行数 |
|---|---:|---|---:|
| `users` | 5 | `roles` | 4 |
| `permissions` | 51 | `role_permissions` | 105 |
| `user_roles` | 2 | `project_memberships` | 0 |
| `test_campaigns` | 9 | `test_tasks` | 3 |
| `attack_tools` | 39 | `capability_catalog` | 17 |
| `tool_execution_runs` | 7 | `workflow_runs` | 5 |
| `task_queue` | 0 | `workers` | 0 |
| `execution_nodes` | 0 | `findings` | 0 |
| `evidence_records` | 4 | `credentials` | 0 |
| `api_endpoints` | 185 | `api_calls` | 2765 |
| `audit_log` | 13 | `network_evidence` | 0 |

- 主库 `test_database.db` SHA-256：`6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3`（与 P0 验收时一致）。
- 迁移链：head `0035_execution_control`；35 个迁移文件、线性无断链（P0 `local_ai_p0_database_inventory.json` 已验证）。
- 实际表 69 / ORM 表 67；多出的 1 张无 ORM 表为 `network_evidence`（0 行，17 列，仅定义于 `0001_baseline_core.py`）。
- 13 个根目录 `migrations/*.sql` 钱包裸 SQL 不在 Alembic 链、对应表不存在。P1 不执行、不删除。

---

## 4. 应用与前端基线（沿用 P0 实测，当前业务代码未变化）

| 指标 | 数值 | 取证 |
|---|---:|---|
| 后端 API 操作 | **244** | P0 `local_ai_p0_backend_inventory.json`（`operation_count=244`；`openapi_operation_count=244`） |
| 后端唯一路径 | **206** | 同上（`unique_path_count=206`） |
| 后端路由文件 | 30 | `backend/api/v1/*.py` |
| 前端路由 | **68** | P0 `local_ai_p0_frontend_inventory.json`（`route_count=68`） |
| 前端页面文件 | **61** | 同上（`page_count=61`） |
| 前端导航项 | 62（其中 preview 12） | 同上（`nav_count=62`、`nav_preview_count=12`） |
| 前端 `apiRequest` 调用 | 200（全部匹配后端路由） | 同上（`api_call_count=200`、`api_calls_matched_backend=200`） |
| P0 能力盘点 | 41 项（REAL_IMPLEMENTED 23 / PARTIAL 8 / INTERFACE_ONLY 2 / UNUSED 3 / NOT_EXIST 5） | `local_ai_p0_module_inventory.json` |
| P0 新旧映射 | 36 行（KEEP 4 / EXTEND 16 / MIGRATE 3 / ISOLATE 12 / RETIRE 1；MERGE 0） | `local_ai_p0_migration_matrix.json` |
| P0 缺口 | 20 项（P0 6 / P1 10 / P2 4） | `local_ai_p0_gap_list.json` |

> 当前前端导航仍是旧的“五工作区 + 观察方”（`frontend/src/config/navigation.tsx`），P1 只定义目标信息架构，不修改页面/导航实现（P2 执行）。
> 当前 FastAPI 元数据仍为 `title="AI Red Team API"`（`backend/main.py`），P1 仅将其作为 G-01 的已知证据记录，不在 P1 改代码。

---

## 5. 关键代码核对（只读，确认 P1 约束对象）

| 约束对象 | 实测事实 | P1 处理 |
|---|---|---|
| `backend/db/models.py` | 67 个 ORM 模型/表；无 AI 领域模型；旧业务 `TestCampaigns`/`TestTasks`/`AttackTools`/`CapabilityCatalog` 等保留 | 不改代码；新领域只做逻辑设计，不塞入旧表 |
| `backend/core/authz.py` + `rbac_catalog.py` | `AuthzContext`（`require`/`has`/`ensure_project`/`scope_query` 等）、4 个系统角色、51 个权限码、`project_memberships.campaign_id → test_campaigns.id` | 复用；P1 只定义 AI 资源授权映射，不创建新权限码、不改判定逻辑 |
| `backend/services/tool_state.py` / `tool_lifecycle.py` | 15 态生命周期、`tool_state_events`、`tool_health_checks` | 保留并在 P7 扩展，不重建 |
| `backend/services/tool_run.py` / `execution_control.py` | 统一工具执行与 0035 执行控制（三级预算/进程/取消/超时/事件） | 保留并作为 Execution Domain 底座 |
| `backend/services/workflow_engine.py` | 节点类型 `start/tool/approval/end`；`FAILURE_POLICIES` 3 种 | 保留；P6 在既有引擎上扩展，P1 不改执行行为 |
| `backend/services/task_queue.py` / `worker_runtime.py` / `worker-agent/` | 队列、Worker、租约/代次、外部 Worker | 保留并作为 Execution Domain 调度底座 |
| `backend/developer_center/` | API 注册、`api_calls`、`audit_log`、模块统计 | 复用为 Observability 的现有入口 |
| `backend/services/project_profile/` | 静态项目扫描（Git/目录/技术栈/风险） | 复用为知识库与开发工作台输入 |
| `backend/core/config.py` | 默认 `SECRET_KEY="change-this-to-a-secure-random-key-in-production"`；`ENVIRONMENT="development"`；`ENABLE_ISOLATED_EXECUTION=False`；`is_weak_secret_key()` 可判定弱密钥 | P1 输出安全设计与轮换手册，不修改配置、不轮换密钥 |
| `backend/scripts/smoke_live_api.py` | 存在硬编码凭据赋值行（P0 记为 medium，本文件不复制明文） | P1 输出处置建议，不改文件 |
| `frontend/src/config/navigation.tsx` / `router/index.tsx` | 旧五区导航 62 项；68 路由 | P1 只定义目标 11 区 IA；P2 再改代码 |
| `development-monitor/` | 独立 FastAPI + WebSocket + SQLite + React 子项目，主后端/前端未引用 | P1 明确为开发期辅助工具，不合并、不改造为第二套监控 |

---

## 6. P0 证据引用文件一致性

- P0 报告/映射引用的文件由 `local_ai_p0_assessment.py` 校验：`validation.missing=[]`。
- P0 报告提到的当前仓库文件（`README.md`、`docs/README.md`、`docs/status/CURRENT_PROJECT_STATE.md`、5 份 P0 文档、`backend/db/models.py`、`backend/core/authz.py`、`backend/services/workflow_engine.py`、`backend/services/task_queue.py`、`backend/services/worker_runtime.py`、`backend/services/tool_run.py`、`backend/services/execution_control.py`、`backend/developer_center/`、`frontend/src/config/navigation.tsx`、`frontend/src/router/index.tsx` 等）本次逐一 `Test-Path` 均存在（见 P1 自动化检查 `docs/status/evidence/local_ai_p1_architecture_check.json` 的 `baseline_files` 检查项）。
- 无新提交、无文件缺失、无数据库版本变化、无本地未提交修改，因此 **不需要重跑 P0 审计**；P0 证据统一保留不修改（P1 仅更新 `LOCAL_AI_P0_GAP_LIST.md` 中缺口处理状态，不覆盖 P0 证据 JSON）。

---

## 7. P1 执行约束确认

1. **不改业务代码**：除新增 `scripts/audit/local_ai_p1_architecture_check.py` 外不新增/修改后端、前端、数据库迁移代码。
2. **不新增数据库迁移**：P1 仅做数据架构设计；当前 69 表/67 ORM/`0035_execution_control` 保持不变（P1 无需建表，理由见 `LOCAL_AI_DATABASE_DESIGN.md` §7）。
3. **不删除旧模块/旧文件**：不删除旧业务代码、表、页面、文档、token/session 文件、`node_modules`/`dist`、13 个裸 SQL。
4. **不执行不可逆操作**：不轮换密钥/账号、不执行 `git rm --cached`、不执行 `git filter-repo`、不改写历史、不执行裸 SQL、不清理运行产物。
5. **不提前实现 P3–P12 功能**：不创建模型加载服务、Provider、Agent 执行器、知识库索引、前端新页面或假数据接口。

---

## 8. 基线结论

**PASS**：当前仓库状态与任务书给定基线一致（HEAD `8831e4e7`、分支 `main`、工作区干净；Alembic `0035_execution_control`；实际 69 表 / ORM 67；后端 244 操作 / 206 路径；前端 68 路由 / 61 页面；P0 41 项能力 / 36 项映射 / 20 项缺口；P0 交付文件完整）。可以按 P1-02 至 P1-18 顺序执行。