# TASK-TOOL-001 实施报告：工具调用体系第一段（六阶段生命周期 + 统一输出契约 + 第一批安全工具适配器）

> 仓库：`D:\D\MyRemote-Admin-1.0-main` · 分支 `main` · 当前 HEAD：`790ffb8354935fa5a777342f2e0b89793e59f457`（`790ffb83`，"DOC-001"；该提交在 TASK-TOOL-001 开工前已存在于工作区，本轮未再 commit）
> 执行时间：2026-12-25 晚（UTC+8）· 解释器 `backend\venv\Scripts\python.exe`（3.12.10）· 迁移 head `0027_tool_lifecycle_seed`
> **工作区状态：TASK-TOOL-001 全部改动仍未 commit / 未 push**（用户明确禁止 reset / clean / commit / push；`git status` 见 §2.4）。
> 结论口径：所有"通过"都来自本轮最终代码状态的实际执行输出；未执行或无法执行的写"未验证"。

---

## 1. 本轮目标与边界（对齐用户的六阶段定义）

| 用户要求 | 本轮实际做到 |
|---|---|
| 工具能力六阶段生命周期：REGISTERED → INSTALLED / NOT_INSTALLED → ADAPTER_READY / MISSING → COMPATIBLE / INCOMPATIBLE → AUTHORIZED / BLOCKED → EXECUTED / FAILED | `backend/services/tool_lifecycle.py`：六阶段顺序固定；"能否进入任务执行链"只看阶段 ①–⑤（阶段 ⑥ 是执行之后的事实记录）；无环境/目标上下文时阶段 ④⑤ 一律 `NOT_EVALUATED`（不伪造兼容/授权）；阶段 ⑥ 从 `task_executions` 真实记录推导（`EXECUTED` / `FAILED` / `NOT_EXECUTED`） |
| 不能再让"工具已安装"等于"工具可以调用" | 列表接口对每个工具逐阶段给 `status / passed / detail / evidence`，并给 `ready_for_execution`、`blocked_at`、`blocker` |
| 统一输出契约 `tool_result` | `backend/services/tool_result.py`（`contract_version: tool-result/1.0`：`tool_key / tool_version / adapter_version / status / summary / findings / metrics / evidence / limitations / started_at / finished_at / error`）；执行器真实写入 `task_executions.output["tool_result"]`，旧键全部保留 |
| 第一批安全工具：Nmap / ZAP / Syft / Grype | `backend/services/tool_adapters/`：`NmapAdapter`（子进程受限端口扫描，XML 解析）、`ZapAdapter`（ZAP HTTP API：version → spider → 轮询 status → alerts）、`SyftAdapter`（只读目录 → `syft-json` SBOM）、`GrypeAdapter`（只读 SBOM → 漏洞匹配、去重、修复版本） |
| 不新增"每工具执行 API"，统一走任务执行器 + Runner 注册体系 | 本轮**没有**新增任何执行端点；只新增 2 条 **GET 只读**生命周期端点。四个外部适配器也**没有**注册进 `_RUNNERS`（那会改变 `/tools/runners` 与能力目录的既有断言）——外部工具真正进入任务执行链属于后续，本轮不宣称已完成 |
| 扫描只静态读取：不执行仓库脚本、不装依赖、不跑用户源码 | Syft 只把仓库目录当数据读取；Grype 只读 SBOM 文件；Nmap 只做有限端口连接；没有任何构建/安装/执行仓库代码的路径 |
| 外部仓库地址校验，Git 读取不能变任意网络入口 | 本轮四个工具都不访问任意外部仓库地址：Nmap 目标必须已在环境中登记并通过 `target_scope_reasons`（enabled + `check_target_in_scope` + `check_target_pinning`），且环境须 `strict/isolated` + 隔离验证通过；Syft 路径必须绝对、存在、是目录；Grype 路径必须绝对、存在、`.json` 且 ≤100MB；ZAP 只允许 `web_service` 类型目标且走已配置的 `ZAP_API_BASE_URL` |
| 凭据不明文入库/日志/API | ZAP API Key 只从环境/`.env` 读取（`ZAP_API_BASE_URL` / `ZAP_API_KEY` / `ZAP_API_TIMEOUT_SECONDS`，`backend/core/config.py`），不进 evidence、不进 metrics、不回显 |
| 权限复用 | 生命周期读取：列表 `get_current_user`（全局目录）；带环境/目标上下文时复用 `project.read`（**未新增任何权限码**，仍为 47 个）；`permission="project.read"` 是因为 blueteam / observer 没有 `environment.read` 但有 `project.read` |
| 本轮不做：AI 推理 / 真实构建 / 测试调度 / 部署 / 运行日志与错误日志 / 定时任务 | 全部保持 `NOT_IMPLEMENTED`，无任何对应代码；工具生命周期页只展示生命周期，不出现这些能力的完成态 |
| 以新实际探测为准，不引用旧设备盘点 | 本轮在**当前机器**重新探测：`nmap / zaproxy / syft / grype / docker / wazuh-agent` 均 `NOT_FOUND`（不在 PATH），`ZAP_API_BASE_URL` 未设置 → 适配器真实探测结果是 `NOT_INSTALLED`，与生命周期接口返回值一致 |

---

## 2. 代码产物（全部为本轮真实落盘文件）

### 2.1 后端新增

| 文件 | 作用 |
|---|---|
| `backend/alembic/versions/0027_tool_lifecycle_seed.py` | 迁移：幂等向 `attack_tools` 补登 `syft`（group `sca`，阶段「软件成分」，bins `["syft"]`）与 `grype`（group `sca`，阶段「依赖漏洞」，bins `["grype"]`），初始 `status='not_installed'`；`INSERT … SELECT … WHERE NOT EXISTS`；降级只删这两条种子行。**不新增表、不改任何既有表结构** |
| `backend/services/tool_result.py` | 统一输出契约 `tool-result/1.0`：`normalize_severity`、`normalize_finding`（兼容 kind 风格与 `name+passed+detail` check 风格）、`extract_findings`、`extract_metrics`、`extract_limitations`、`build_tool_result`、`validate_tool_result` |
| `backend/services/tool_adapters/__init__.py` | `ADAPTER_CLASSES`、`get_adapter / has_adapter / list_adapters / adapter_keys` |
| `backend/services/tool_adapters/base.py` | `AdapterContext`、`AdapterCheck`、`AdapterOutcome`（`evidence` 为 `{data_type, content: bytes, source}`）、`run_subprocess`（`shell=False`、超时强杀、1MB 截断标记）、`ToolAdapter` 基类（安装 → 兼容 → 授权 → 命令 → 子进程 → 解析）；共用门禁 `environment_isolation_reasons` / `target_scope_reasons` / `authorization_gate`（复用 `policy_engine` 的环境/项目授权检查） |
| `backend/services/tool_adapters/nmap.py` | `validate_port_spec`（默认 `1-100`，最多 128 端口，拒 `0` / `65536` / 非数字 / 空段）、`validate_host`（IP 或主机名，拒 `-` 开头）；命令固定 `-Pn -n -T3 -sT --max-retries 1 --host-timeout … -p <ports> -oX - <host>`；解析 nmap XML → `open_port` 发现项、metrics、`nmap_xml` 证据 |
| `backend/services/tool_adapters/zap.py` | 服务型适配器：`ZAP_API_BASE_URL` 配置即视为已安装；兼容需 base url 为 http(s) + 目标 `web_service` + 隔离/范围门禁；真实 httpx（`trust_env=False`）流程 `GET /JSON/version/` → `POST /JSON/spider/action/start/` → 轮询 `GET /JSON/spider/view/status/` → `GET /JSON/alert/view/alerts/`；`parse_alerts` → `zap_alert`；apikey 不入 evidence/metrics |
| `backend/services/tool_adapters/syft.py` | 兼容 = 仓库/目录路径校验；命令 `syft dir:<path> -o syft-json --quiet`；解析 artifacts → `sbom_package`（最多 200 条，超出标 `findings_truncated`）；输出截断判失败；`syft_sbom` 证据 |
| `backend/services/tool_adapters/grype.py` | SBOM 路径校验（绝对、存在、文件、`.json`、≤100MB）；命令 `grype sbom:<path> -o json --quiet`；解析 matches 按 `(漏洞 id, 包名, 包版本)` 去重 → `dependency_vulnerability`（含 fixed_versions、by_severity）；`grype_vulnerabilities` 证据 |
| `backend/services/tool_lifecycle.py` | 六阶段评估：`evaluate_tool(db, tool_key, environment=None, target=None)`、`list_lifecycles(db)`；安装探测 30s TTL 缓存（PATH 变化自动失效）+ `clear_install_cache()`；`_latest_sbom_path`（从 `evidence_records` 里找 `syft_sbom` 的实际落盘路径）；`_execution_stage`（读 `task_executions` 最近一条；交付结果 status=`executed` → `EXECUTED`，否则 `FAILED`，无记录 → `NOT_EXECUTED`） |
| `backend/tests/test_tool_lifecycle.py` | 专项 19 条（见 §6.1） |
| `scripts/audit/probe_0027_migration.py` | 副本库迁移往返探针（12 项 CHECK） |
| `scripts/audit/probe_tool001_api.py` | 副本库 + 真实 uvicorn + 真实 JWT 的 HTTP 端到端探针 |

### 2.2 后端修改（增量，不改既有业务语义）

| 文件 | 改动 |
|---|---|
| `backend/services/executor.py` | 记录 `tool_started_at`；在既有 `output["evidence"]` 之后追加 `output["tool_result"] = build_tool_result(...)`（把内置 Runner 的输出按契约归一化，附 `limitations`）；**原有 output 键一个未动** |
| `backend/services/attack_tools.py` | `GROUP_LABELS` 加 `sca`；`VERSION_ARGS` 加 `syft: ["version"]`、`grype: ["version"]` |
| `backend/core/config.py` | `Settings` 新增 `ZAP_API_BASE_URL`、`ZAP_API_KEY`、`ZAP_API_TIMEOUT_SECONDS`（默认空/10s，只从环境读取） |
| `backend/api/v1/tools.py` | 新增 `GET /api/v1/tools/lifecycle`（全量六阶段，登录可读）与 `GET /api/v1/tools/lifecycle/{tool_key}?environment_id=&target_id=`（带上下文评估 ④⑤）；放在 `GET /{tool_ref}` **之前**避免路径冲突；上下文解析复用 `ensure_environment_access(permission="project.read")` 与 `authz.can_access_campaign` + `require("project.read")`；跨项目环境/目标 404，未知工具 404 "工具未登记" |
| `backend/tests/test_migrations.py`、`test_authz_rbac_isolation.py`、`test_project_scope_extensions.py`、`test_project_profile.py` | 迁移基线 head `0026_project_source_profiles` → `0027_tool_lifecycle_seed`（仅常量/断言字符串，未删用例、未放宽断言） |
| `backend/tests/test_developer_center.py` | 方法级端点计数 `185 → 187`（+2 条只读生命周期端点），并补注释说明来源 |

### 2.3 前端新增/修改

| 文件 | 改动 |
|---|---|
| `frontend/src/services/toolLifecycle.ts`（新） | `listToolLifecycle()` / `getToolLifecycle(toolKey, {environment_id, target_id})` 与全部类型 |
| `frontend/src/pages/ToolLifecyclePage.tsx`（新） | `/tools/lifecycle` 页：六阶段列 + 准入/受阻阶段 + 详情抽屉（逐阶段 detail + evidence JSON）+ 带环境/目标上下文重新评估（404 等后端错误原样显示，不伪造） |
| `frontend/src/test/toolLifecycle.test.tsx`（新） | 4 条组件/服务契约测试 |
| `frontend/src/router/index.tsx` | lazy 路由 `tools/lifecycle` |
| `frontend/src/config/navigation.tsx` | 工具调用中心组新增子组 `D 能力生命周期` 与导航项 `tool-lifecycle`（`/tools/lifecycle`） |

### 2.4 文档与生成器

| 文件 | 改动 |
|---|---|
| `docs/api/02_API_INTERFACE_CATALOG.md`、`03_PAGE_API_MAPPING.md`、`api_inventory_snapshot.json` | 生成器重跑：`routes=187 openapi_paths=157 operations=187 tables=48 pages=46`；`02 catalog: 187 endpoints in 26 modules`；`03 mapping: 46 pages, missing 0, uncalled 34, no-service pages 12` |
| `docs/architecture/DATABASE_SCHEMA.md` | `gen_database_schema_doc.py` 重跑（40777 B，`tables 48 orm 46 rev 0027`） |
| `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md` | 修掉历史过期数字：0024/46 表 → 0027/48 表；权限 44/88 → 47/94；`attack_tools` 32 → 34（注明 0027 补登） |
| `docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md` | 抬头与 §1 数字改为当前事实；§3 新增生命周期行；§8 拆分 `/tools` 与 `/tools/lifecycle` 隔离行；§9 追加工具调用体系与任务引擎两条"未做"说明 |
| `docs/status/TASK-TOOL-001_IMPLEMENTATION_REPORT.md` | 本文件 |
| `docs/status/CURRENT_PROJECT_STATE.md` | 新增 §0-C 快照 |
| `docs/status/FEATURE_ACCEPTANCE_MATRIX.md` | 新增 §4.3 基线与 §7 更新记录 |

---

## 3. 数据模型（迁移 0027，不新增表）

`down_revision = "0026_project_source_profiles"`，`revision = "0027_tool_lifecycle_seed"`。

**没有新增表**（48 表不变），只向既有 `attack_tools` 补登 2 行：

| id | tool_key | group_key | phase | binary_candidates | exec_mode | 初始 status |
|---|---|---|---|---|---|---|
| `tool-syft` | `syft` | `sca` | 软件成分 | `["syft"]` | `cli` | `not_installed` |
| `tool-grype` | `grype` | `sca` | 依赖漏洞 | `["grype"]` | `cli` | `not_installed` |

- 幂等：`INSERT … SELECT … WHERE NOT EXISTS (SELECT 1 FROM attack_tools WHERE id = … OR tool_key = …)`，重复 `upgrade` 不产生重复行。
- 降级：`DELETE FROM attack_tools WHERE id IN ('tool-syft','tool-grype') AND tool_key IN ('syft','grype')`，只删自己写入的两行。
- 权限码不变（47），`role_permissions` 不变（94）。

---

## 4. 接口清单（2 条，均为只读 GET；**无任何执行端点**）

| 方法 | 路径 | 鉴权 | 说明 |
|---|---|---|---|
| GET | `/api/v1/tools/lifecycle` | 登录（`get_current_user`） | 返回 `{total, counts, items, evaluated_at}`；`counts` = `total / external / builtin / registered / installed / adapter_ready / ready_for_execution / waiting_for_context` |
| GET | `/api/v1/tools/lifecycle/{tool_key}` | 登录；带 `environment_id`/`target_id` 时需该项目 `project.read` | 单工具六阶段；带上下文时阶段 ④⑤ 被真实评估并返回 `context:{environment_id, target_id}`；未知工具 404；跨项目环境/目标 404 |

阶段状态枚举（每阶段 `status / passed / detail / evidence`）：

| 阶段 | label | 可能状态 |
|---|---|---|
| `registration` | 工具登记 | `REGISTERED` |
| `installation` | 安装检测 | `INSTALLED` / `NOT_INSTALLED`（外部工具=真实 PATH 探测；内置 Runner=随代码发布） |
| `adaptation` | 适配检测 | `ADAPTER_READY` / `MISSING` |
| `compatibility` | 环境检测 | `COMPATIBLE` / `INCOMPATIBLE` / `NOT_EVALUATED` |
| `authorization` | 授权检查 | `AUTHORIZED` / `BLOCKED` / `NOT_EVALUATED` |
| `execution` | 真实执行 | `EXECUTED` / `FAILED` / `NOT_EXECUTED` |

顶层派生字段：`ready_for_execution`（只看阶段 ①–⑤）、`blocked_at`（第一个未通过阶段）、`blocker`（该阶段 detail）、`execution_status`（阶段 ⑥ 的状态）。

> 修复的一处语义冲突：内置 Runner 的工具目录行本来也有 `execution_status`（`available`/`disabled`），会覆盖阶段 ⑥ 计算出的 `execution_status` —— 已改名为 `registry_status`，顶层 `execution_status` 固定表示阶段 ⑥ 的真实执行状态。

---

## 5. 安全事实（本轮新增代码）

| 约束 | 实现 |
|---|---|
| 子进程不经过 Shell | `run_subprocess` 固定 `shell=False` + 参数数组；无任何字符串拼接命令 |
| 超时与输出上限 | 每次调用有 `timeout_seconds`（默认 30，Nmap `--host-timeout` 取 `max(3, t-2)s`）；stdout/stderr 超过 1MB 截断并标 `truncated`（Syft/Grype 截断直接判失败） |
| 目标范围校验 | Nmap：环境必须 `strict`/`isolated` + `isolation_verified` + `isolation_evidence.passed`，目标必须 `enabled` 且 `check_target_in_scope` + `check_target_pinning` 通过；ZAP：目标必须 `web_service` 且同样过隔离/范围门禁 |
| 授权检查 | `authorization_gate` 直接复用 `policy_engine._environment_authorization_check` / `_project_authorization_check`；Syft 面向本地源码目录，跳过环境授权（`require_environment=False`）但仍过项目授权门禁 |
| 路径安全 | Syft 目录、Grype SBOM 均为绝对路径 + 存在性 + 类型校验；Grype 额外限 `.json` 且 ≤100MB |
| 凭据不落库不回显 | ZAP 的 `ZAP_API_KEY` 只在 httpx 请求参数内使用；`parse_alerts` 只取 alerts 字段；不写入 `evidence` / `metrics` |
| 不做动态执行 | 无 `pip install`、无 `npm`、无 `docker`、无构建、无测试调度、无仓库脚本执行；四个适配器都没有"运行用户源码"的代码路径 |
| 未注册进任务执行链之前不谎称可执行 | 外部适配器不注册进 `_RUNNERS`，`ready_for_execution` 只表示"阶段 ①–⑤ 全过"；阶段 ⑥ 只有在任务执行器真的产出 `task_executions` 记录后才会是 `EXECUTED` |

---

## 6. 测试与实测证据（本轮最终代码状态）

### 6.1 后端专项 `backend/tests/test_tool_lifecycle.py`（19 条）

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_tool_lifecycle.py -q -p no:cacheprovider
```

结果：**19 passed / 1 warning / 36.43s**

覆盖点：

1. 适配器注册表：`nmap / zap / syft / grype` 四个 `has_adapter` 为真，adapter_version 存在；
2. 迁移 0027：独立临时库 upgrade → downgrade → re-upgrade → 再 upgrade 幂等（34 / 32 / 34 / 34 行）；
3. `tool_result` helpers：严重度归一化、两种 findings 风格归一、metrics 抽取、limitations 抽取、契约字段校验；
4. `GET /tools/lifecycle` 列表：每个工具 6 个阶段且顺序固定；未带上下文时阶段 ④⑤ 为 `NOT_EVALUATED`；nmap `ADAPTER_READY`；`web_security_runner` 为 `builtin`；
5. 未知工具 404 / 未登录 401；
6. nmap 安装阶段与本机 `shutil.which("nmap")` 一致（当前机器为 `NOT_INSTALLED`）；
7. 带上下文：observer 成员可查（200），只带 env 不带 target → `INCOMPATIBLE`；未验证隔离的环境 → `INCOMPATIBLE` + 待授权 → `BLOCKED`；
8. **跨项目隔离**：outsider 用项目 A 的环境/目标查生命周期 → 404；所属项目的 red/blue/observer 成员 → 200；
9. 假 nmap（PATH 前置的 `.cmd` fixture）：`ready_for_execution=True`，`-k "nmap or lifecycle_fake"` 首轮 5 passed；
10. nmap 端口/主机校验拒绝非法输入；nmap 命令参数与 XML 解析；
11. 假 nmap 全管线：outcome → `build_tool_result` 契约校验；
12. syft 解析/兼容；grype 解析去重与 SBOM 校验；
13. zap `parse_alerts` + 缺配置情况；zap 对本地桩服务器（线程内 `_ZapStubHandler`）走真实 httpx 流程；
14. executor 输出 `tool_result` 契约 + `web_security_runner` 生命周期阶段 ⑥ 变 `EXECUTED`（带上下文 compatible / authorized）。

### 6.2 后端全量回归

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider
```

结果：**447 passed / 0 failed / 24 warnings / 572.02s（0:09:32）**（日志 `var\tmp\tool001_full_pytest3.log`）
（构成：PI-001 基线 428 + 本轮新专项 `test_tool_lifecycle.py` 19 = 447。）

中间两次全量运行各出现过 1 个与被改代码无关的失败，已定位为机器负载下的墙钟断言 / 计数基线，并分别在修掉后验证：

| 运行 | 失败用例 | 原因 | 处理与复验 |
|---|---|---|---|
| 第 1 次（`tool001_full_pytest.log`） | `test_developer_center.py::test_startup_snapshot_registers_method_level_endpoints`（446 passed / 1 failed） | 本轮新增 2 条 `/tools/lifecycle` 端点，启动快照计数 185 → 187 | 按 0027 口径把断言改为 187 并补注释；单文件复跑 14 passed，第 3 次全量通过 |
| 第 2 次（`tool001_full_pytest2.log`） | `test_phase_1_2_2_hardening.py::test_http_budget_real_slow_target_timeout`（446 passed / 1 failed） | 该用例是墙钟断言 `timeout=0.5s` 且要求总耗时 `< 4s`；失败时实测 4.97s（当时机器同时在跑前端构建 / 其它任务） | 单独复跑 1.89s 通过；机器空闲时第 3 次全量通过 |

三次运行里 `test_tool_lifecycle.py` 19 条、迁移/权限/隔离等既有基线用例均未再失败；**未删任何既有用例、未放宽断言**（唯一改动是端点计数从 185 同步到 187）。

### 6.3 前端

```powershell
cd frontend
npx tsc --noEmit          # exit 0，无输出
npx vitest run --maxWorkers=1
npm run build
```

结果：`tsc --noEmit` exit 0；`vitest` **92 passed / 92**（1053.31s；PI-001 基线 88 + 本轮 `toolLifecycle.test.tsx` 4）；`build` **✓ built in 26.69s**（含 `dist/assets/ToolLifecyclePage-*.js`）。

### 6.4 迁移探针（副本库，不碰真实库）

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe scripts\audit\probe_0027_migration.py
.\backend\venv\Scripts\python.exe scripts\audit\probe_0026_migration.py   # 已兼容真实库在 0027 的情况
```

`probe_0027_migration.py`：`RESULT PASS`，12 项 CHECK 全 true（`before_at_0027 / downgrade_revision / downgrade_seeds_removed / downgrade_total_equals_other / upgrade_revision / upgrade_seed_ids / upgrade_seed_keys / upgrade_seed_status_not_installed / upgrade_total_is_other_plus_two / replay_no_duplicates / other_tools_preserved / business_data_preserved`）。
实测值：`0027 → 0026` 后 `attack_tools 34 → 32`（种子行消失，其余 32 行不变）；`0026 → 0027` 回到 34；再次 `upgrade` 仍 34（幂等）；`test_campaigns 1 / analysis_runs 15 / permissions 47 / role_permissions 94 / project_memberships 0` 全程不变。

`probe_0026_migration.py`：`RESULT PASS`（12 项 CHECK 全 true；副本库内 0025 ↔ 0026 往返照常通过）。

### 6.5 真实 HTTP 端到端探针（副本库 + 真实 uvicorn + 真实 JWT）

```powershell
.\backend\venv\Scripts\python.exe scripts\audit\probe_tool001_api.py
```

结果：**28/28 CHECK PASS**（`RESULT PASS`，workdir `C:\Users\Y\AppData\Local\Temp\tool001-probe-0mz8lq43`）。关键实测：

| 检查 | 实测 |
|---|---|
| 未登录 `GET /tools/lifecycle` | 401 |
| 成员读 `GET /tools/lifecycle` | 200，`total=37`（external 34 + builtin 3）；`counts={installed 6, adapter_ready 7, ready_for_execution 0, waiting_for_context 3}` |
| nmap / syft / grype | 阶段 2 `NOT_INSTALLED`（"执行节点 PATH 中未找到 …"）；阶段 3 `ADAPTER_READY`（`nmap v0.1.0 / syft v0.1.0 / grype v0.1.0`）；无上下文阶段 4/5 `NOT_EVALUATED`、`blocked_at=installation` |
| web_security_runner | `source=builtin`、阶段 2 `INSTALLED`、阶段 3 `ADAPTER_READY` |
| 成员带 A 环境 `ENV-D003D8BE` + 目标 `TGT-AF9BB41C` 查 nmap | 200；阶段 4 `INCOMPATIBLE`（"环境尚未通过隔离验证…；目标固定解析地址校验失败…verified_ips 为空"）；阶段 5 `AUTHORIZED`；`context={environment_id: ENV-D003D8BE, target_id: TGT-AF9BB41C}` |
| 观察方成员查 A 环境 | 200；超管 200 |
| 项目 A 成员拿项目 B 的环境 / 目标 | 404 / 404 |
| 项目 A 观察方拿项目 B 的环境 | 404 |
| 无成员关系用户查 A 环境 | 404 |
| 未知 tool_key | 404（"工具未登记"） |
| OpenAPI | `/tools*` 共 9 条路径，**无 invoke / execute / launch / run 段**；lifecycle 两条只有 GET |
| 副本库 `attack_tools` | 34，`syft`、`grype` 均 `not_installed` |

> 探针首轮为 26/28：两处失败都是探针自身的断言写错（① 上下文回显的是环境业务编号 `ENV-D003D8BE` 而不是内部 id，接口行为正确；② 用子串 `run` 过滤把 `/tools/runners` 误判成执行 API），修正断言后 28/28 通过，**被测接口代码未改动**。

### 6.6 真实库状态（只读核对）

- 真实库本轮**已升级到 0027**（`python -m backend.db.migrate upgrade` 自动备份 `test_database.db.bak-20261225204218`；升级前另手工备份 `test_database.db.bak-20261225204215`），`python -m backend.db.migrate verify` → `at head: 0027_tool_lifecycle_seed`。
  - 原因：`backend/main.py` 启动时调用 `verify_database_revision()`，代码 head 已到 0027，真实库若停在 0026 新代码将无法启动。0027 只向 `attack_tools` 插 2 条种子行，幂等且可降级。
- 升级后真实库只读核对：`revision 0027_tool_lifecycle_seed / tables 48 / attack_tools 34 / permissions 47 / role_permissions 94 / project_memberships 0 / project_profiles 0 / project_source_scans 0 / test_campaigns 1`；`syft`、`grype` 两行 `status='not_installed'`。
- `project_memberships` 仍 **0 行**：本轮未向真实库写入任何成员关系（遵守用户"暂不授权"决定）。

---

## 7. 验收判定（分级）

| 能力 | 判定 | 依据 |
|---|---|---|
| 迁移 0027（补登 syft/grype） | **TESTED** | 副本库探针 12/12 PASS、独立临时库往返用例、真实库 at head |
| 六阶段生命周期服务与 2 条只读端点 | **TESTED** | 19 条专项 + 真实 HTTP 探针详见 §6.5 |
| 统一输出契约 `tool_result`（执行器写入） | **TESTED** | 专项用例断言 `task_executions.output["tool_result"]` 字段与取值 |
| 适配器：Nmap 解析/校验/管线 | **TESTED（假二进制 fixture）** | 本机无 nmap，真实二进制执行 **未验证** |
| 适配器：ZAP 流程 | **TESTED（本地桩服务器）** | 本机无 ZAP 且未配置 `ZAP_API_BASE_URL`，对真实 ZAP 的调用 **未验证** |
| 适配器：Syft / Grype 解析与校验 | **TESTED（fixture）** | 本机无 syft/grype，真实二进制执行 **未验证** |
| 外部工具"真实 EXECUTED"闭环 | **未验证** | 本机新探测：`nmap/zaproxy/syft/grype` 均不在 PATH；真实执行只在假二进制 fixture 上走通 |
| 项目隔离（生命周期查询跨项目 404） | **TESTED** | 专项 + HTTP 探针（详见 §6.5 与 §6.1 第 8 条） |
| 工具生命周期前端页 | **TESTED** | tsc exit 0、vitest 4 passed、build 26.69s |
| 后端 / 前端全量回归 | **TESTED** | 见 §6.2 / §6.3 |
| 浏览器登录态走查 | **未验证** | 真实库 `project_memberships=0`，超管 `yeling` 密码未知；运行中的 uvicorn(8000)/vite(5173) 仍加载改动前代码，重启后才会出现 `/tools/lifecycle` 页 |
| 外部工具接入任务执行链（Task → Runner 调度） | **NOT_IMPLEMENTED** | 本轮适配器未注册进 `_RUNNERS`，也没有"每工具执行 API" |
| 任务引擎增强（持久化调度 / Worker / 取消 / 重试 / 状态统一 / L1-L3 驱动执行器） | **NOT_IMPLEMENTED** | 属 TASK-ENGINE-001，本轮无代码 |
| AI 推理 / 真实构建 / 测试调度 / 部署 / 运行日志 / 定时任务 | **NOT_IMPLEMENTED** | 本轮无代码 |
| 任何一项 `PRODUCTION_ACCEPTED` | **未标** | 缺真实工具安装、真实成员与浏览器验收 |

---

## 8. 遗留与下一步

1. **四个外部工具本机均未安装**（`nmap / zaproxy / syft / grype`；`docker`、`wazuh-agent` 同样缺失）。要拿到真实 `EXECUTED`，需先安装（或提供可用二进制路径 / ZAP API 地址）再复跑 `probe_tool001_api.py` 与真实任务。
2. **适配器接入任务执行链**：需要为外部工具补 `test_tools` 登记行、场景 `allowed_tools` 白名单，并决定是否进入 `_RUNNERS`（会牵动 `test_tool_runners_endpoint.py` 与 `test_capability_registry.py` 的断言，应单列任务）。
3. **`tool_result` 消费方**：目前只有执行器写出该结构；报告中心 / 观察方 / 项目详情页尚未按统一契约渲染发现项。
4. **`GET /tools/lifecycle` 列表未按项目过滤**：它只返回工具目录与"无上下文"阶段状态（不含项目业务数据）；带项目语义的评估必须走 `GET /tools/lifecycle/{tool_key}?environment_id=&target_id=`。
5. **文档数字**：`CURRENT_PROJECT_STATE.md` 更早的 §0-B 之前段落、部分历史报告仍含旧的 0025/180 数字；§0-C 已声明为准，历史段落不再作为事实来源（统一基线属 TASK-BASE-001）。
6. **服务未重启**：运行中的 uvicorn(8000)/vite(5173) 是改动前代码；重启后 `/tools/lifecycle` 才生效（需先确认真实库已 at head 0027 —— 本轮已升级）。
7. **Git 工作区**：本轮 23 项改动全部未提交，等待人工检查 diff；未执行 reset / clean / commit / push。

---

## 9. 复核命令速查

```powershell
# 迁移状态（只读）
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m backend.db.migrate current
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify

# 后端专项 / 全量
.\backend\venv\Scripts\python.exe -m pytest backend\tests\test_tool_lifecycle.py -q -p no:cacheprovider
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider

# 探针（副本库，不影响真实库）
.\backend\venv\Scripts\python.exe scripts\audit\probe_0027_migration.py
.\backend\venv\Scripts\python.exe scripts\audit\probe_0026_migration.py
.\backend\venv\Scripts\python.exe scripts\audit\probe_tool001_api.py

# 文档生成器
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_docs.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_database_schema_doc.py

# 前端
cd frontend; npx tsc --noEmit; npx vitest run --maxWorkers=1; npm run build
```