# Phase 1.2 攻方核心执行链路验证报告

- 验证日期：2026-12-20
- 验证范围：Phase 1.2 攻方侧核心执行链路 —— Alembic-only schema 生命周期、隔离验证证据与目标 IP 固定、三个受限执行器（Web / AuthZ / Data Integrity）、执行器与 Policy 引擎纵深防御、后端自动化测试、真实服务端到端冒烟、前端构建、CI 工作流
- 运行环境：Linux，Python 3.14.2，Node v24.22.2，npm 11.19.1，pytest 9.2.0
- 结论：**后端 99 项 pytest 全部通过（0 失败 / 0 跳过）；真实 uvicorn + 独立回环 HTTP 目标的端到端冒烟 34/34 通过；前端 `tsc --noEmit && vite build` 构建成功；CI 工作流已落地。** 遗留项见第 11 节（前端展示字段缺口、mock 页面、大 chunk、遗留表、git 历史凭据、`.gitmodules` 缺失）。

> 说明：本报告严格区分「实际验证通过 / 已实现但未验证 / 尚未实现 / 需要人工处理」。所有测试与构建结论均来自真实命令输出（pytest、uvicorn、httpx、tsc、vite），非仅凭代码存在推断。报告中不包含任何生产环境凭据、真实 JWT 或密钥；第 12 节冒烟命令中的口令仅用于一次性本地临时库。

---

## 1. 结论总览

| 分类 | 项目 | 状态 |
| --- | --- | --- |
| 实际验证通过 | Alembic-only schema 生命周期：`backend/db/migrate.py` + `backend/main.py` 启动校验 revision 与 head 一致 | ✅ |
| 实际验证通过 | 迁移 `0006_isolation_evidence_link`：升级 / 降级幂等，旧数据保留（`test_migrations.py` 5 项） | ✅ |
| 实际验证通过 | 环境隔离证据：`isolation_verified` 仅在有真实证据时置真，失败重检清空证据与目标 IP 固定值 | ✅ |
| 实际验证通过 | 目标 IP 固定（`verified_ips` / `verified_at`）+ 漂移检测（`target_dns_pinned`） | ✅ |
| 实际验证通过 | 三个受限执行器统一使用 `HttpBudget`（请求预算、超时、响应大小上限、重定向关闭） | ✅ |
| 实际验证通过 | Policy 引擎：`target_dns_pinned`、`tool_environment_requirements`、证据门控 `execution_isolation` | ✅ |
| 实际验证通过 | 执行器纵深防御：`_limits` 上限钳制、`_preflight_block_reason` 二次校验、事件载荷 | ✅ |
| 实际验证通过 | 证据与执行关联：`evidence_records.execution_id` + 执行结果 `output["isolation"]` | ✅ |
| 实际验证通过 | 后端 pytest：**99 passed, 66 warnings in 55.77s**（12 个测试模块） | ✅ |
| 实际验证通过 | 真实服务端到端冒烟（uvicorn + 独立 HTTP 目标，真实登录 / 迁移 / 建库 / 执行 / 验签 / 下载）：34/34 | ✅ |
| 实际验证通过 | 前端构建：`tsc --noEmit && vite build`，3084 modules，`EXIT=0` | ✅ |
| 实际验证通过 | CI 工作流 `.github/workflows/ci.yml`（后端 pytest + 前端构建） | ✅（本地静态校验，未在 GitHub Actions 实跑） |
| 已实现但未验证 | Docker 网络隔离路径（`ENABLE_ISOLATED_EXECUTION=true`）仅有单元测试覆盖，未在真实 Docker 守护进程上执行 | ⏳ |
| 尚未实现 | 前端 `types/api.ts` 与 `EnvironmentsPage` 尚未展示 `isolation_evidence` / `verified_ips` 等新字段 | ⏳ |
| 尚未实现 | Policy / Reports / Optimization / 测试应用工厂 / 区块链钱包 / 链路仿真 / 漏洞分析 / 防御情报等页面仍为演示数据 | ⏳ |
| 需要人工处理 | 遗留表（`devices` / `wallet_*` / `defense_*`）归属、git 历史凭据轮换、`llama.cpp` 缺失 `.gitmodules` | ⚠️ |

---

## 2. 交付物清单

| 文件 | 变更类型 | 作用 |
| --- | --- | --- |
| `backend/db/migrate.py` | 已有（本阶段实现） | Alembic 迁移入口，升级至 head 并输出当前 revision |
| `backend/main.py` | 已有（本阶段实现） | 启动时校验数据库 revision 与 alembic head 一致，禁止绕过迁移直接运行 |
| `backend/alembic/versions/0006_isolation_evidence_and_evidence_link.py` | 新增（本阶段） | `test_environments.isolation_evidence / isolation_verified_at`、`environment_targets.verified_ips / verified_at`、`evidence_records.execution_id + 索引` |
| `backend/services/environment_service.py` | 修改（本会话修正） | 隔离证据拆分 `isolation_passed` / `checks_passed`，总体 `passed = iso_ok and passed`（原实现可能把整体失败误记为 `passed: true`） |
| `backend/services/policy_engine.py` | 已有（本阶段实现） | 新增 `target_dns_pinned`、`tool_environment_requirements`、证据门控 `execution_isolation` |
| `backend/services/executor.py` | 已有（本阶段实现） | `_limits` 钳制、`_preflight_block_reason` 二次校验、`output["isolation"]`、事件载荷、证据 `execution_id` |
| `backend/services/runners/base.py` 及 `web_security.py` / `authz.py` / `data_integrity.py` | 已有（本阶段实现） | 统一 `HttpBudget` 预算与受限 HTTP 请求 |
| `backend/services/evidence_service.py` | 已有（本阶段实现） | 证据写入 `execution_id`、SHA-256 记录、只读校验与下载 |
| `backend/tests/conftest.py` | 修改 | 合成目标 HTTP 服务 fixture（真实回环端口）与迁移后测试库 |
| `backend/tests/factories.py` | 修改 | 目标 / 环境 / 工具 / 任务工厂，按新 schema 构造 |
| `backend/tests/test_environment_isolation.py` | 新增（12 项） | 隔离证据与 IP 固定 / 清除 / 409 / 参数化循环网段 |
| `backend/tests/test_e2e_core_execution.py` | 新增（4 项） | 三执行器全链路 + 失败矩阵 + 恢复 |
| `backend/tests/test_execution_defense.py` | 修改（9 项） | 钳制期望值修正为执行器默认值 + `settings.EXECUTION_REQUEST_TIMEOUT` |
| `backend/tests/test_policy_engine.py` | 修改（15 项） | 新增 pinned / 证据 dict 与节点不匹配 / 工具环境要求用例 |
| `backend/tests/test_authz_runner.py` | 修改 | 适配 `HttpBudget` |
| `backend/scripts/smoke_live_api.py` | 新增（验证脚本） | 面向真实 uvicorn 的接口契约冒烟（非 pytest，不会被收集） |
| `.github/workflows/ci.yml` | 新增 | 后端 pytest（Python 3.11）+ 前端 `npm ci && npm run build`（Node 20） |
| `PHASE_1_2_CORE_EXECUTION_VERIFICATION_REPORT.md` | 新增 | 本报告 |

---

## 3. Alembic-only Schema 生命周期

- 数据库结构只允许通过 Alembic 变更：`python3 -m backend.db.migrate` 升级到 head 并打印 `[migrate] database upgraded to revision: 0006_isolation_evidence_link`。
- `backend/main.py` 启动时读取 `alembic_version` 与脚本目录 head 比对，不一致直接拒绝启动，避免「模型已改、库未迁移」的静默漂移。
- 迁移链（实测从空库一次升级成功，6 步全部执行）：

| revision | 说明 |
| --- | --- |
| `0001_baseline_core` | 核心基线表（users / roles / permissions / campaigns / tasks / environments / evidence） |
| `0002_attack_simulation_core` | 攻击模拟核心表（environments / scenarios / tools / policy / tasks / events） |
| `0003_seed_registered_tools` | 注册三个内置受限执行器插件 |
| `0004_seed_attack_scenarios` | 8 类无害攻击模拟场景种子 |
| `0005_normalize_task_statuses` | 归一化历史任务状态 |
| `0006_isolation_evidence_link` | 隔离证据、目标 IP 固定、证据→执行关联 |

`0006_isolation_evidence_link` 全部为「追加可空列」，升级 / 降级均做存在性检查（幂等），不修改既有数据：

- `test_environments.isolation_evidence`（JSON，可空）、`test_environments.isolation_verified_at`（DateTime，可空）
- `environment_targets.verified_ips`（JSON，可空）、`environment_targets.verified_at`（DateTime，可空）
- `evidence_records.execution_id`（String(50)，可空）+ 索引 `ix_evidence_records_execution_id`

---

## 4. 隔离验证证据与目标 IP 固定

`backend/services/environment_service.py::run_environment_check` 逐项记录 9 个检查项：

1. `environment_authorization` —— 环境授权状态与有效期
2. `isolation_level` —— 隔离级别声明必须为 `strict` / `isolated`
3. `environment_type` —— 环境类型合法
4. `network_cidr` —— 允许测试网段合法
5. `targets_registered` —— 至少一个启用目标
6. `targets_dns_resolution` —— 全部目标可解析
7. `targets_in_network_scope` —— 全部目标解析地址落在允许网段内
8. `targets_reachable` —— 真实连通性探测（HTTP 目标 `GET`，其他 TCP 连接）
9. `isolation_verification` —— 隔离验证证据

隔离证据（`isolation_evidence` JSON）实际落库字段（来自真实运行库读取）：

```json
{
  "execution_node": "local-restricted",
  "isolation_level": "strict",
  "network_cidr": "127.0.0.0/8",
  "verified_at": "2026-12-21T00:27:09.045779+00:00",
  "loopback_only_scope": true,
  "pinned_targets": [{"target_id": "TGT-3B878C83", "resolved_ips": ["127.0.0.1"]}],
  "isolation_passed": true,
  "checks_passed": false,
  "passed": false
}
```

契约（本会话修正后的关键语义）：

- `isolation_passed`：仅表示回环 / Docker 隔离条件是否成立；
- `checks_passed`：全部 9 项检查是否通过；
- `passed = isolation_passed and checks_passed`（旧实现只取隔离项，导致 `targets_reachable` 失败时仍可能存 `passed: true`，现已被 `test_environment_isolation.py` 覆盖）；
- 只有 `passed` 为真时环境才置 `active`、`isolation_verified=True`、`isolation_verified_at`，并把每个目标的解析地址写入 `verified_ips` / `verified_at`；
- 重新检查失败时清空 `isolation_evidence`、`isolation_verified`、`verified_ips` / `verified_at`；
- 环境被禁用后调用重新检查返回 **409**；
- 修改环境 / 新增目标同样清空既有证据与固定值（防止「检查后改目标」绕过）。

> 上例 JSON 来自一次**真实失败重检**（目标不可达，见下文），恰好证明修正后的证据语义：`isolation_passed=true` 但 `checks_passed=false` → `passed=false`，环境为 `check_failed`、`isolation_verified=0`、目标 `verified_ips=NULL`。若为修正前实现，此场景会错误落库 `passed=true`。

真实运行中观察到的一个行为（已记录，未改动）：环境检查使用阻塞 HTTP/TCP 探针；当目标地址指向**同一个 uvicorn 进程**（`127.0.0.1:8137`）时，探针 `ReadTimeout` 导致 `targets_reachable: false`。正常场景目标应为独立服务；冒烟脚本因此启动独立的回环 HTTP 目标（`127.0.0.1:8138`）后检查通过。

---

## 5. 三个受限执行器与纵深防御

### 5.1 执行器与 `HttpBudget`

- `backend/services/runners/base.py` 提供 `HttpBudget`：统一限制请求总数、单请求超时、响应体大小、禁止自动重定向、禁止读取环境代理（`trust_env=False`），并按目标固定解析地址校验结果。
- 三个内置执行器全部迁移到 `HttpBudget`：
  - `web_security_runner`（`backend/services/runners/web_security.py`）—— 受限 HTTP 探测（状态码 / 安全响应头等）；
  - `authz_runner`（`backend/services/runners/authz.py`）—— 未认证访问被拒、测试账号登录、已认证访问、越权访问检查；
  - `data_integrity_runner`（`backend/services/runners/data_integrity.py`）—— 只读数据完整性校验。
- 注册信息由迁移 `0003_seed_registered_tools` 写入 `test_tools`，可通过 `GET /api/v1/tools` 与 `GET /api/v1/tools/runners` 读取。

### 5.2 Policy 引擎（`backend/services/policy_engine.py`）

在既有检查（授权、目标登记、目标网段、场景条件、工具白名单、审批要求等）基础上新增 / 强化：

| 检查项 | 语义 |
| --- | --- |
| `execution_isolation` | 要求环境隔离级别为 `strict` / `isolated`，**且** `isolation_verified=True`、`isolation_evidence` 为 dict 且 `passed is True`、证据 `execution_node` 与环境 `config.execution_node` 一致（缺失时不匹配） |
| `target_dns_pinned` | 目标必须有 `verified_ips` 且与当前解析结果一致；未固定或漂移（如 `verified_ips=["10.9.9.9"]`）均拒绝 |
| `tool_environment_requirements` | 按工具声明的 `environment_requirements`（隔离级别 / 目标类型 / 是否要求隔离校验）逐项校验 |

- 策略按阶段评估（`create` / `submit` / `approve` / `execute`），结果持久化到任务策略评估记录，可由 `GET /api/v1/tasks/{ref}/policy-evaluations` 查询。
- 实测：`create` 阶段返回 `requires_approval`；执行阶段检查集合包含 `target_dns_pinned`、`tool_environment_requirements`、`execution_isolation`。

### 5.3 执行器纵深防御（`backend/services/executor.py`）

即使 Policy 通过，执行器在执行前仍独立复核：

- `_limits`：请求预算 / 超时 / 响应大小等按全局上限钳制，工具或任务传入更大值时取全局上限（`test_limits_are_clamped_to_global_maxima` 覆盖）；
- `_preflight_block_reason`：再次校验隔离证据存在且 `passed is True`、`execution_node` 匹配、目标固定地址未漂移；不通过时抛出策略拒绝且**不产生任何 `task_executions` 记录**；
- 执行结果 `output["isolation"]` 记录本次执行的隔离上下文（含 `target_verified_ips`）；
- 证据写入时带 `execution_id`（`evidence_records.execution_id` 索引），`GET /api/v1/tasks/{ref}/evidence` 与 `GET /api/v1/evidence` 均可按任务过滤并核对关联；
- 执行事件载荷写入任务事件流（`GET /api/v1/events?task_id=...`）。

---

## 6. 后端自动化测试

命令：`python3 -m pytest backend/tests -q`（测试库为 conftest 自建临时 SQLite，经 Alembic 迁移到 head，无外部数据库 / 网络依赖）

结果：**`99 passed, 66 warnings in 55.77s`**（0 failed / 0 skipped）

| 测试模块 | 用例数 | 覆盖重点 |
| --- | --- | --- |
| `backend/tests/test_authz_runner.py` | 4 | AuthZ 执行器步骤与检查项（适配 `HttpBudget`） |
| `backend/tests/test_data_integrity_runner.py` | 4 | Data Integrity 执行器只读校验 |
| `backend/tests/test_e2e_core_execution.py` | 4 | 三执行器全链路（create→submit→approve→execute→status/timeline/executions/evidence/verify/download/event/policy stages）+ 失败矩阵（未检查环境、批准后证据被清、IP 漂移、目标禁用、恢复、409 重复执行） |
| `backend/tests/test_environment_isolation.py` | 12 | 证据与 IP 固定、失败重检清空、回环范围要求、Docker 需 `ENABLE_ISOLATED_EXECUTION`、`is_loopback_network` 参数化、`check_target_pinning` 未固定 / 漂移、API 证据暴露与清空（编辑 / 加目标 / 禁用）、禁用后重检 409 |
| `backend/tests/test_environment_scope.py` | 15 | 网段范围与目标解析边界 |
| `backend/tests/test_evidence_service.py` | 15 | 证据写入、哈希、校验、只读约束 |
| `backend/tests/test_execution_defense.py` | 9 | 钳制到全局上限、preflight 拦截、证据节点不匹配、漂移、无执行记录副作用 |
| `backend/tests/test_executor.py` | 6 | 执行主流程与状态流转 |
| `backend/tests/test_migrations.py` | 5 | 迁移升级 / 降级幂等、旧数据保留 |
| `backend/tests/test_policy_engine.py` | 15 | 各阶段策略、`target_dns_pinned`、证据 dict / 节点不匹配、`tool_environment_requirements` |
| `backend/tests/test_task_workflow_api.py` | 5 | 任务 API 工作流 |
| `backend/tests/test_web_security_runner.py` | 5 | Web 执行器探测与预算 |
| **合计** | **99** | |

说明：`66 warnings` 全部为同一条 SQLAlchemy 底层告警（`sqlalchemy/engine/default.py:1192 DeprecationWarning: The default datetime adapter is deprecated as of Python 3.12`，其中 `test_migrations.py` 55 条、其余 11 条来自其他用例），属于 Python 3.12+ 与 SQLAlchemy 的既有兼容性提示，与本阶段代码无关，也未修改依赖版本。

---

## 7. 真实服务端到端冒烟（uvicorn + 独立回环目标）

- 脚本：`backend/scripts/smoke_live_api.py`（非 pytest，不会被收集；文件头注释含完整复现命令）
- 环境：临时 SQLite `/tmp/smoke_db_phase12.db`（`python3 -m backend.db.migrate` + `python3 -m backend.scripts.create_initial_admin`）、`ENVIRONMENT=test`、`EXECUTION_REQUEST_TIMEOUT=5`、`ENABLE_ISOLATED_EXECUTION=false`
- 进程：API `python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8137`；目标 `python3 -m http.server 8138 --bind 127.0.0.1`
- 结果：**`SMOKE_SUMMARY total=34 failed=0`，`SMOKE_EXIT=0`**

逐页面通过项（真实 HTTP 调用，非 mock）：

| 页面 | 冒烟项 | 结果 |
| --- | --- | --- |
| LoginPage | `POST /auth/login` 200、`GET /auth/me` 返回用户 id | ✅ |
| ProjectsPage | 创建项目 201、列表包含新项目且字段齐全（`id`/`campaign_id`/`name`/`scope`/`status`）、详情 200 | ✅ |
| EnvironmentsPage | 创建环境（`isolation_verified=false`）、新增目标（`verified_ips=[]`）、环境检查 200、详情同时含 `isolation_evidence.passed=true`、目标 `verified_ips=["127.0.0.1"]`、`latest_check` | ✅ |
| ToolRegistryPage | `GET /tools` 返回 3 个工具且含 `plugin_key`/`environment_requirements`/`resource_limits`/`enabled`、`GET /tools/runners` 非空 | ✅ |
| AttackSimulationPage | `GET /scenarios` 返回 ≥3 个场景且含 `scenario_id`/`execution_conditions`/`allowed_tools` | ✅ |
| TasksPage | 创建任务 201 且 `policy.decision=requires_approval`；submit / approve / execute；执行 `status=executed`、`output.requests_sent≥1`、`output.isolation.target_verified_ips=["127.0.0.1"]`；`/status` 为 `EXECUTED` 且 timeline ≥5 条；`/result`、`/executions`、`/evidence`、`/policy-evaluations`、`/approvals` 全部 200 | ✅ |
| EvidenceCenterPage | 任务证据 2 条且 `execution_id` 与本次执行一致；`GET /evidence?task_id=...` 200；每条证据 `/verify` 返回 `verification.match=true`、`read_only=true`；`/download` 字节 SHA-256 等于 `original_hash_at_capture` | ✅ |
| DashboardPage | `GET /events?task_id=...` 返回 ≥5 条事件、`GET /health` 200 | ✅ |

---

## 8. 前端构建

命令：`cd frontend && npm run build`（脚本为 `tsc --noEmit && vite build`）

结果：**`EXIT=0`**

```
vite v5.4.21 building for production...
✓ 3084 modules transformed.
dist/index.html                     0.42 kB │ gzip:   0.34 kB
dist/assets/index-CSinGwo6.css      9.73 kB │ gzip:   2.96 kB
dist/assets/index-zKu9aNCe.js   1,348.68 kB │ gzip: 422.29 kB
(!) Some chunks are larger than 500 kB after minification. ...
✓ built in 6.68s
```

- TypeScript 类型检查（`tsc --noEmit`）通过，无类型错误；
- 构建产物 `dist/index.html` 与 CSS / JS 资源生成完整；
- 存在 1 条大 chunk 警告（单 JS 包 1,348.68 kB），不阻塞构建，见第 11 节。

---

## 9. 前端页面真实 API 接入盘点（现状记录，本阶段未改动前端页面）

| 页面 | 数据来源 | 说明 |
| --- | --- | --- |
| `LoginPage.tsx` | 真实 API（`services/auth.ts`） | `POST /auth/login`、`GET /auth/me`，冒烟已覆盖 |
| `ProjectsPage.tsx` | 真实 API | 项目 CRUD，冒烟已覆盖 |
| `EnvironmentsPage.tsx` | 真实 API | 环境 / 目标 / 检查，冒烟已覆盖；**未展示** `isolation_evidence`、`verified_ips`、`verified_at` |
| `TasksPage.tsx` | 真实 API | 任务创建 / 提交 / 审批 / 执行 / 状态 / 结果 / 执行记录 / 证据 / 策略评估，冒烟已覆盖 |
| `EvidenceCenterPage.tsx` | 真实 API | 证据列表 / 详情 / 校验 / 下载，冒烟已覆盖 |
| `AttackSimulationPage.tsx` | 真实 API（场景列表） | 冒烟已覆盖 |
| `ToolRegistryPage.tsx` | 真实 API（工具 / 执行器列表） | 冒烟已覆盖 |
| `SettingsPage.tsx` | 部分真实 API | 含用户 / 系统设置相关调用，未纳入本次冒烟 |
| `DashboardPage.tsx` | 混合 | 既有真实 API 调用，也引用演示数据 `demoDefenseResponses` |
| `ReportsPage.tsx` | 演示数据 | 无 `services/` 引用 |
| `PolicyPage.tsx` | 演示数据 | 无 `services/` 引用 |
| `OptimizationCenterPage.tsx` | 演示数据 | 无 `services/` 引用 |
| `TestApplicationFactoryPage.tsx` | 演示数据 | 无 `services/` 引用 |
| `BlockchainWalletPage.tsx` | 演示数据 | 无 `services/` 引用 |
| `LinkSimulationPage.tsx` | 演示数据 | 无 `services/` 引用 |
| `VulnerabilityAnalysisPage.tsx` | 演示数据 | 无 `services/` 引用 |
| `DefenseIntelligencePage.tsx` | 演示数据 | 无 `services/` 引用 |

类型缺口：`frontend/src/types/api.ts` 已有 `execution_id`，但 `ApiEnvironment` / `ApiEnvironmentTarget` 尚未声明后端已返回的 `isolation_evidence`、`isolation_verified_at`、`verified_ips`、`verified_at`。

---

## 10. CI 工作流

`.github/workflows/ci.yml`（触发：`push` 到 `main` 与所有 `pull_request`）：

- **backend**：`ubuntu-latest` + Python 3.11，`pip install -r backend/requirements.txt`，执行 `python -m pytest backend/tests -q`（conftest 自建临时 SQLite 并迁移到 head，无需外部数据库 / 网络服务）；
- **frontend**：`ubuntu-latest` + Node 20，`working-directory: frontend`，`npm ci` 后执行 `npm run build`（即 `tsc --noEmit && vite build`）。

说明：工作流文件已写入仓库，本地无法实际触发 GitHub Actions 运行，属于「已实现但未在 CI 平台实跑」。

---

## 11. 遗留问题与未完成项

### 11.1 已实现但未验证

- Docker 网络隔离路径（`ENABLE_ISOLATED_EXECUTION=true`）：仅有单元测试断言「Docker 环境必须开启该开关」，未在真实 Docker 守护进程上执行过隔离容器；
- CI 工作流未在 GitHub Actions 上实跑（本地已按相同命令分别验证 pytest 与 `npm run build`）。

### 11.2 尚未实现（本阶段范围外）

- 前端 `types/api.ts` 与 `EnvironmentsPage` 尚未展示隔离证据与固定 IP（增强项，不影响当前构建）；
- 8 个演示数据页面（Reports / Policy / OptimizationCenter / TestApplicationFactory / BlockchainWallet / LinkSimulation / VulnerabilityAnalysis / DefenseIntelligence）尚未接入真实 API，`DashboardPage` 仍混用演示数据；
- 前端单 JS chunk 1,348.68 kB（Vite 建议代码分割 / `manualChunks`），当前仅告警。

### 11.3 已知行为（已记录，未改动）

- 环境检查的连通性探针为阻塞 HTTP / TCP 调用：当目标地址与 API 为**同一 uvicorn 进程**时探针会 `ReadTimeout`（事件循环被同一进程阻塞），导致 `targets_reachable: false`。真实使用中目标应为独立服务，冒烟已验证独立目标可正常通过。

### 11.4 需要人工决策 / 处理

1. **遗留表**：`devices`、`wallet_*`、`defense_*` 等旧表是否纳入后续 Alembic 迁移或保持孤立（本阶段未改动，避免超出范围）；
2. **git 历史凭据**：历史提交中曾出现凭据，建议轮换相关密钥 / 口令（仅建议，未改写历史）；
3. **`llama.cpp` 目录**：为 gitlink 但仓库缺少 `.gitmodules`，克隆后该目录可能为空；
4. **本地数据库文件**：仓库根目录存在未跟踪的 `test_database.db` / `-shm` / `-wal`（已被 `.gitignore` 忽略，未纳入提交）。

---

## 12. 复现命令

```bash
# 1) 后端测试（仓库根目录）
python3 -m pytest backend/tests -q
# => 99 passed, 66 warnings in 55.77s

# 2) 前端类型检查与构建
cd frontend && npm ci && npm run build
# => tsc --noEmit 通过；vite 3084 modules；EXIT=0

# 3) 真实服务端到端冒烟（临时库 + 独立回环目标，详见 backend/scripts/smoke_live_api.py 文件头）
export DATABASE_URL=sqlite:////tmp/smoke_db_phase12.db
export EVIDENCE_STORAGE_PATH=/tmp/smoke_evidence_phase12
export ENVIRONMENT=test
export SECRET_KEY=<48+ 位随机字符串>
export FIRST_SUPERUSER_USERNAME=smokeadmin
export FIRST_SUPERUSER_PASSWORD=Smoke@123456789
export EXECUTION_REQUEST_TIMEOUT=5
python3 -m backend.db.migrate
python3 -m backend.scripts.create_initial_admin
mkdir -p /tmp/smoke_static && echo smoke-target > /tmp/smoke_static/index.html
python3 -m http.server 8138 --bind 127.0.0.1 --directory /tmp/smoke_static &
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8137 &
python3 -m backend.scripts.smoke_live_api
# => SMOKE_SUMMARY total=34 failed=0
```







