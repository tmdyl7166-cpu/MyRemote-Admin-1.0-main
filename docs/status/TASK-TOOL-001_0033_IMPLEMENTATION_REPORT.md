# TASK-TOOL-001（第二批）实施报告：工具 15 态状态机 + 统一执行引擎 + 真实工具接入（迁移 0033）

> 批次：Phase 3 第三批（TASK-TOOL-001 第二批）。上一批（0027）交付的是六阶段能力生命周期视图；
> 本批在同一张 `attack_tools` 台账上**新增**状态机与执行引擎，不新建第二套工具注册表、不新建第二套执行器。
> 所有"已通过"均以本机实测日志为准；未执行的内容在 §12 明确标 `NOT_IMPLEMENTED`。

## 一、审计结果（改动前的真实状态）

| 审计项 | 改动前事实 | 结论 |
| --- | --- | --- |
| 工具台账 | `attack_tools` 34 行（0027 交付），字段只有登记信息 + `enabled` + `lifecycle_stage` 之类的视图态 | 没有可迁移的显式生命周期状态，也没有"执行一次"的落点 |
| 执行入口 | 只有 `backend/services/runners/`（内置受限 Runner）+ 任务执行链；无按工具的通用调用入口 | 外部工具（nmap/zap/syft/grype）只能"检测是否安装"，不能真的跑 |
| 健康检查 | `tool_health` 每次探测只写 `tool_health_checks` 历史，**不回写台账状态** | 台账长期停留在静态值，"已安装"与"可调用"无法区分 |
| 本机外部工具 | `nmap / zaproxy / syft / grype / docker / go / wazuh-agent` 全部 `NOT_FOUND`；有 `git / curl / nslookup / node / npm / python` | 外部二元工具无法在本机真实调用，只能做内置 Python 适配器 |
| 执行节点 | `execution_nodes` 0 行；队列/Worker 表 0 行 | 不能依赖外部节点，执行必须在本机进程内可完成 |

## 二、现有代码复用情况（禁止重复建设）

| 需求 | 复用对象 | 处理方式 |
| --- | --- | --- |
| 工具注册表 | `attack_tools` + `tool_lifecycle` 六阶段 | 只加 16 列 + 2 张新表；六阶段视图保留，字段改为从状态机取值 |
| 鉴权 / 项目隔离 | `AuthzContext`、`scope_query` | 6 个新端点全部走同一套 `require()` + 项目作用域，无新权限码 |
| 策略闸门 | `policy_engine`（环境隔离 + 双授权） | 执行前直接调用，不复制判定逻辑 |
| 目标范围校验 | `environment_service.check_target_in_scope` / `check_target_pinning` | 执行前直接调用 |
| 审计 | `developer_center.security.audit.write_audit` | 新增 `tool.state` / `tool.run.start` 两个 action |
| 证据落盘 | `EVIDENCE_STORAGE_PATH` 约定 | 新增 `tool_runs/<run_ref>/` 子目录，沿用同一存储根 |
| 健康检查 | `tool_health.run_health_check` | 末尾追加 `_sync_state_machine()`，不重写探测逻辑 |

## 三、真正实现的功能

1. **15 态状态机**（`backend/services/tool_state.py`）：状态、标签、迁移表、系统动作、可执行态；
   `transition()` 先校验再落 `ok`，非法写 `rejected` 账本后抛 `IllegalTransition`；`can_execute()`、
   `allowed_actions()`、`describe_machine()`、`state_payload()`、`apply_probe_result()`。
2. **真实健康检查驱动状态**：`tool_health._sync_state_machine()` 按真实探测结果把
   `REGISTERED/INSTALLED → HEALTH_CHECKING → READY`，缺适配器/未安装 → `CONFIG_REQUIRED`。
3. **4 个内置 Python 适配器**（真实网络/系统调用）：
   - `http_probe`：`urllib` 发一次 GET/HEAD，不跟随重定向，记状态码、响应头、正文长度、**正文 SHA-256**、缺失安全头清单；跨主机请求直接拒绝。
   - `dns_probe`：`socket.getaddrinfo` 取 A/AAAA + `nslookup` 查 NS/MX/TXT/CNAME/PTR。
   - `tls_probe`：校验/不校验双握手，用 `cryptography.x509` 解析 DER 得到 subject/issuer/有效期/SAN/serial/签名算法与 `days_left`。
   - `host_audit`：只读采集本机 OS/架构/CPU/内存/磁盘/网卡/监听端口基线。
4. **统一执行引擎**（`backend/services/tool_run.py`）：前置校验 → `QUEUED` 落库 → 2 线程有界池执行 →
   证据写盘 + 双 SHA-256 → 结果契约校验 → 终态；`BLOCKED` 且原因指向"未安装/未配置/未找到"时**先把台账降级再写终态**，
   消除"run 已拦截但台账仍 READY"的时间窗；`verify_artifacts()` 从磁盘复算哈希。
5. **6 条新 API**（`backend/api/v1/tools.py`）：状态机定义、执行记录列表/详情（带 `integrity`）、
   单工具状态读写、发起执行（202 + `run_ref` + `poll`）。全部定义在 `/{tool_ref}` 通配路由之前。
6. **前端**：`services/toolState.ts` + `ToolLifecyclePage.tsx` 的状态机区、真实执行面板、执行记录面板；
   `BLOCKED` 显示「已拦截」，非法动作 409 如实报错。

## 四、修改和新增文件

**新增**
- `backend/alembic/versions/0033_tool_state_machine_runs.py`
- `backend/services/tool_state.py`
- `backend/services/tool_run.py`
- `backend/services/tool_adapters/{http_probe,dns_probe,tls_probe,host_audit}.py`
- `backend/tests/test_tool_state_and_runs.py`
- `scripts/audit/probe_tool001_state_api.py`
- `frontend/src/services/toolState.ts`、`frontend/src/test/toolState.test.tsx`
- `docs/architecture/TOOL_ADAPTER_ARCHITECTURE.md`、本报告

**修改**
- `backend/db/models.py`（`AttackTools` +16 列、`ToolStateEvents`、`ToolExecutionRuns`）
- `backend/services/tool_adapters/{base,__init__}.py`（`PythonAdapter`、`AdapterContext.params`、8 适配器注册）
- `backend/api/v1/tools.py`（+6 端点）
- `backend/services/tool_health.py`（`_sync_state_machine`）
- `frontend/src/pages/ToolLifecyclePage.tsx`
- 基线同步：`backend/tests/{test_developer_center,test_task_queue_dispatch,test_tool_lifecycle}.py`

## 五、数据库和迁移

- 迁移 `0033_tool_state_machine_runs`（`down_revision=0032_node_dispatch_generation`）：
  - `attack_tools` +16 列：`lifecycle_state`、`state_changed_at`、`state_changed_by`、`enabled`、`installed_version`、
    `install_method`、`platforms`、`dependencies`、`input_schema`、`output_schema`、`timeout_seconds`、
    `resource_budget`、`required_capabilities`、`health_check_method`、`artifact_hash`、`last_error`；
    每列前 `_has_column()` 幂等守卫，`downgrade()` 逆序删除且不动 0030/0031/0032 结构。
  - 新表 `tool_state_events`（append-only 迁移账本，`event_ref=TEV-*`，`result=ok/rejected/failed`，索引 `tool_pk`/`created_at`）。
  - 新表 `tool_execution_runs`（`run_ref=TRUN-*` UNIQUE，状态/工具/项目/环境/目标/入参/命令/退出码/耗时/错误/artifacts JSON/请求人/起止时间）。
  - 种子 4 个内置工具：`http_probe`/`dns_probe`/`tls_probe`/`host_audit`，`exec_mode='builtin'`、`install_method='builtin'`、
    `lifecycle_state='INSTALLED'`、`timeout_seconds=120`；已存在则跳过（不覆盖用户改过的状态）。
- 往返验证：`var/tmp/mig0033_roundtrip.py` → **9/9 PASS**（upgrade → downgrade → 再 upgrade，降级后 16 列与 2 表均消失）。
- 真实库：`test_database.db` 已 0032 → **0033**（自动备份 `test_database.db.bak-20261226015058`）；
  `var/tmp/verify_0033_real_db.py` 只读核验 **PASS**：34 列齐全、2 新表 + 索引齐全、4 种子 `INSTALLED`、38 行工具状态无空值；
  迁移前后业务行数一致（`test_campaigns 1 / test_environments 1 / environment_targets 4 / test_tasks 3 / task_executions 2 /
  task_events 29 / evidence_records 4 / reports 1 / analysis_runs 15 / users 5`），`tool_state_events` 与 `tool_execution_runs` 仍 0 行。
- 表数量：56 → **58**（`gen_database_schema_doc.py`：`tables 58 orm 56 rev 0033_tool_state_machine_runs`）。
- **不新增权限码**：`permissions 51 / role_permissions 105` 不变。

## 六、API 变化

| 方法 | 路径 | 权限 | 实测语义 |
| --- | --- | --- | --- |
| GET | `/api/v1/tools/state-machine` | 登录 | 15 态、边、可执行态 `["READY"]`、系统动作；未登录 401 |
| GET | `/api/v1/tools/runs` | `tool.read` | 项目作用域列表；他项目成员只看到 0 条 |
| GET | `/api/v1/tools/runs/{run_ref}` | `tool.read` | 详情 + `integrity{total,verified,failed,items}`；跨项目 404、无权限 403 |
| GET | `/api/v1/tools/{tool_key}/state` | `tool.read` | 状态 + `allowed_actions` + 迁移账本 |
| POST | `/api/v1/tools/{tool_key}/state` | `tool.manage` | `{tool_key, event, state}`；非法动作 409、系统动作 409 |
| POST | `/api/v1/tools/{tool_key}/runs` | `tool.manage` + 环境权限 | 202 + `{run_ref, status, poll}`；非 READY 409、被禁用 409、环境/授权不通过 409 |

OpenAPI：217 → **223 operations / 188 paths / 30 modules**（`gen_api_inventory.py` 实测）。

## 七、前端变化

- `frontend/src/services/toolState.ts`：6 个调用 + 15 态中文标签 `STATE_META` + 执行状态 `RUN_STATUS_META`；
  `ToolRunArtifact` 覆盖后端真实字段（`file`/`path`/`sha256`/`sha256_on_disk`/`bytes`/`integrity`）。
- `ToolLifecyclePage.tsx`：
  - 详情抽屉顶部「15 态状态机」：当前态与中文标签、是否可执行、是否启用、后端给出的 `allowed_actions` 按钮、
    版本/安装方式/超时、最近 8 条迁移账本（含 `rejected` 原因）。
  - 「发起真实执行」：环境编号（必填）/目标编号/入参 JSON → 202 后每 1.5s 轮询到终态，展示状态、耗时、退出码、
    产物清单（文件、字节、`sha256` 前缀、绝对路径）与 integrity 复算结果。
  - 页面底部「工具真实执行记录（统一执行引擎）」：执行编号/状态/目标与环境/耗时与退出码/证据份数/错误/时间。
  - 响应归一：`loadMachine` 对 `allowed_actions`/`events` 做 `?? []` 兜底，残缺响应不会打崩整页。

## 八、真实工具调用结果

| 调用 | 结果 |
| --- | --- |
| `http_probe` → `http://127.0.0.1:8019/`（探针内置真实 HTTP 服务） | `SUCCEEDED`；`status_code=200`；`body_bytes=28`；`body_sha256` 与探针独立计算一致；缺失安全头 `['strict-transport-security','content-security-policy','x-frame-options','referrer-policy']`；证据 `evidence-00.bin` 204 字节，磁盘哈希与台账一致 |
| `dns_probe` → `localhost` A | `SUCCEEDED`，结果含 `127.0.0.1` |
| `host_audit` → 本机 | `SUCCEEDED`，`platform=windows` |
| `nmap`（未安装） | `409`「工具当前状态为 REGISTERED（已登记），只有 READY 可以调用」，不伪造成功 |
| 被禁用后再执行 | `409`「工具已被禁用（enabled=false）」 |

## 九、测试命令

```powershell
# 后端专项（状态机 + 执行引擎 + 生命周期）
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests\test_tool_state_and_runs.py -q -p no:cacheprovider
# 后端全量
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider
# 真实 HTTP 探针（副本库 + uvicorn 8018 + 真实目标服务 8019）
.\backend\venv\Scripts\python.exe scripts\audit\probe_tool001_state_api.py
# 前端
cd frontend; npx tsc --noEmit; npx vitest run src/test/toolState.test.tsx src/test/toolLifecycle.test.tsx --maxWorkers=1
npx vitest run --maxWorkers=1; npm run build
# 迁移往返 + 真实库核验
.\backend\venv\Scripts\python.exe var\tmp\mig0033_roundtrip.py
.\backend\venv\Scripts\python.exe var\tmp\verify_0033_real_db.py
# 生成器
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_api_docs.py
.\backend\venv\Scripts\python.exe scripts\audit\gen_database_schema_doc.py
.\backend\venv\Scripts\python.exe scripts\audit\phase0_facts.py
```

## 十、真实运行结果

| 项 | 实测值 |
| --- | --- |
| 迁移往返 | `9/9 PASS` |
| 真实库 0033 核验 | `PASS`（34 列 / 2 表 / 4 种子 INSTALLED / 38 行状态无空） |
| 后端专项 `test_tool_state_and_runs.py` | **17 passed**（连续两次：19.87s / 20.09s） |
| 后端专项合跑（+`test_tool_lifecycle.py`） | **36 passed / 46.70s** |
| 后端全量 | **524 passed / 0 failed / 669.49s**（0032 基线 507 + 17 专项） |
| 真实 HTTP 探针 | **39/39 PASS**（副本库迁移 0033 + uvicorn 8018 + 真实目标服务 8019 + 无 `LOCAL_WORKER_ENABLED`） |
| 前端专项 | **13 passed**（`toolState.test.tsx` 7 + `toolLifecycle.test.tsx` 6）/ 100.23s |
| 前端类型检查 | `npx tsc --noEmit` exit 0 |
| 前端全量 | 全量 vitest（--maxWorkers=1）→ **19 files / 117 tests passed / 0 failed / 988.70s** |
| 前端构建 | `npm run build` **通过 28.12s** |
| 生成器 | `routes=223 openapi_paths=188 operations=223 tables=58 pages=49`；`223 endpoints in 30 modules`；`49 pages, missing 0, uncalled 41, no-service 11`；`tables 58 orm 56 rev 0033_tool_state_machine_runs` |
| 权限基线 | `permissions 51 / role_permissions 105`（探针第 5 项） |

## 十一、失败项目与修正记录（都是真实缺陷，不是放宽断言）

| # | 现象 | 根因 | 修正 |
| --- | --- | --- | --- |
| 1 | `tls_probe` 在 `CERT_NONE` 下 `days_left=None` | `getpeercert()` 返回 `{}`；`strptime("%b %d %H:%M:%S %Y %Z")` 无法解析 `"Jan  1 .. GMT"` | 新增 `_parse_der()` 用 `cryptography.x509` 解析 DER，`not_valid_after_utc` 差值算 `days_left`，解析失败写 `limitations` |
| 2 | 工具 `enable` 后永久卡在 `REGISTERED` | `begin_health_check` 不允许来源 `REGISTERED` | 合法来源补 `REGISTERED` |
| 3 | 专项测试偶发"run 已 BLOCKED 但台账仍 READY" | 降级写在写终态之后，存在时间窗 | 把"BLOCKED + 未装/未配置 → 降级"整段前移到 `_finish` 之前 |
| 4 | CLI 适配器报"执行节点 PATH 中未找到 nmap"未被识别为降级原因 | 关键字表缺 `未找到`/`not found` | 补齐关键字 |
| 5 | 同一库跨测试文件顺序依赖导致初始态断言失败 | 直接改字段、未复位 | 新增 `_reset_to_installed()` 走合法迁移链复位 |
| 6 | 探针首跑 `project_memberships has no column granted_by` | 表真实列是 `assigned_by/created_at/updated_at` | 探针 SQL 改为真实列名 |
| 7 | 探针 `正文 SHA-256` 与 `安全头清单` 取不到 | `http_probe.metrics` **没有**写 `body_sha256`/`missing_security_headers`（真实功能缺口） | 适配器补这两个字段 |
| 8 | 探针与前端拿不到证据文件绝对路径 | `artifacts` 只有 `file`，无 `path` | 执行引擎 artifact 补 `path` |
| 9 | 前端 integrity 显示 `检查 undefined 份` | 前端类型写 `checked`，后端真实是 `total/verified/failed` | 前端类型与展示改为后端真实字段 |
| 10 | 前端提交状态动作后状态不更新 | 前端把 POST 响应当扁平载荷，后端真实是 `{tool_key, event, state}` | `postToolState` 类型改为嵌套，页面取 `res.state` |
| 11 | 探针 `tool.state` 审计断言恒失败 | 断言写在人工状态动作之前 | 审计断言拆两处：执行前后查 `tool.run.start`，禁用/恢复后查 `tool.state` ≥ 2 条 |

## 十二、未落地部分（明确标注，不冒领）

- **取消后硬终止**：执行线程无法被打断，取消只影响队列语义；归 TASK-EXECUTION-004。
- **超时强杀与预算**：`timeout_seconds` 只记录不强制；三级模式预算未驱动执行。
- **外部二进制自动安装**：nmap/zap/syft/grype 本机 `NOT_FOUND`，只能如实 `CONFIG_REQUIRED`。
- **真实账号页面走查**：`yeling` 密码未知，用户正在运行的 uvicorn(8000)/vite(5173) 是旧代码；
  `/tools/lifecycle` 的真机页面走查未做，故本批最高标 `TESTED`，不标 `PRODUCTION_ACCEPTED`。
- **PostgreSQL 实例验证**：本机无实例，迁移与索引仅在 SQLite 实测。
- 适配器结果跨执行聚合/趋势、工作流编排（归 TASK-WORKFLOW-001）。

## 十三、依赖外部条件

- 真实执行依赖本机网络栈（`127.0.0.1` 可达）与 `nslookup`（Windows 自带）。
- TLS 证书解析依赖 `cryptography 51.0.1`（已装）。
- 探针要求 8018/8019 端口空闲。
- 外部工具真实调用需要在执行节点安装对应二进制。

## 十四、文档更新

- 新增：本报告、`docs/architecture/TOOL_ADAPTER_ARCHITECTURE.md`。
- 同步：`docs/status/CURRENT_PROJECT_STATE.md`（§0-I）、`docs/status/FEATURE_ACCEPTANCE_MATRIX.md`（§4.9）、
  `docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`（Phase 3 表）、`docs/status/DEVELOPMENT_GAP_ANALYSIS.md`、
  `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`（0033）、`docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`
  （223/188/58/49 + 0033 行）。
- 生成器产物按 0033 重生成：`docs/api/api_inventory_snapshot.json`、`docs/api/02_API_INTERFACE_CATALOG.md`、
  `docs/api/03_PAGE_API_MAPPING.md`、`docs/architecture/DATABASE_SCHEMA.md`。
- 保留不覆盖：0027 批次的 `docs/status/TASK-TOOL-001_IMPLEMENTATION_REPORT.md` 与 `scripts/audit/probe_tool001_api.py`。

## 十五、回滚与风险

- **回滚**：`alembic downgrade 0032_node_dispatch_generation`（逆序删 16 列与 2 表；已用往返脚本验证）；
  真实库回滚前先停服务并备份 `test_database.db.bak-20261226015058`。
- **风险**：
  1. 执行线程池只有 2 线程且不可中断，长任务会占满槽位（EXECUTION-004 处理）。
  2. `http_probe` 复用 `urllib`，不走系统代理；企业代理环境需另配出口。
  3. 状态机与六阶段生命周期视图并存，读"是否可执行"必须以 `/tools/{key}/state` 为准。
  4. 真实库已升 0033，回退需同时回退代码，否则服务启动会因缺列报错。

## 阶段状态

- **TASK-TOOL-001（第二批 / 0033）：TESTED**。理由：迁移往返、真实库升级、专项与全量回归、真实 HTTP 探针 39/39、
  前端测试与构建均以本机实测日志为证；但真实账号页面走查与 PostgreSQL 实例验证未做，故不标 `PRODUCTION_ACCEPTED`。
- 上一批 0027 的六阶段视图仍 `TESTED`；本批不改变其结论，只把"是否可调用"改为状态机单一事实来源。


