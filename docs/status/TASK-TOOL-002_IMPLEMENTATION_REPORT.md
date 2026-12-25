# TASK-TOOL-002 实施报告：工具健康检查历史（tool_health_checks）

> 阶段：**Phase 2 · 统一工具管理和适配器 → 健康检查与历史**
> 时间：2026-12-25（UTC+8） · 仓库：`D:\D\MyRemote-Admin-1.0-main` · 分支 `main` · HEAD `790ffb83`
> 结论：工具"能不能用"从**每次请求临时探测、看完即丢**，变成**可回溯的检查记录 + 差异告警**；探测逻辑仍只有一份（复用 `tool_lifecycle`），本批次只新增"快照与对比"这一层。全部改动**未提交**。
> 状态：`TESTED`（后端 7 专项 + 前端 6 契约 + 副本库迁移升降级 + 真实 HTTP 25/25）。`PRODUCTION_ACCEPTED` 未标（未在真实业务账号下走查浏览器）。

---

## 一、审计结果（改动前的真实状态）

| 事实 | 取值 | 取证 |
|---|---|---|
| 工具状态是否可回溯 | **不能**。`/tools/lifecycle` 每次请求实时探测（`_detect_installation` 带 30s 缓存），结果只回给当次请求，不落库 | 读 `backend/services/tool_lifecycle.py` |
| 是否有健康检查表 | **不存在**（ORM 48 类，真实库 50 表，无 `tool_health_checks`） | `models.py` 全文 + 真实库只读查询 |
| 版本变化能否发现 | 不能。工具升级/降级后，页面只能看到"当前版本"，没有"上一次是什么版本" | 代码路径 |
| 缺失/不兼容能否通知 | 不能。没有历史，就没有"从已安装变成未安装"这种事件 | — |
| 已验证的工具数量 | 本轮探针实测：`/tools/lifecycle` 共 **37** 个工具（34 个 `attack_tools` + 3 个内置 Runner） | `probe_tool002_health_api.py` 输出 |
| 本机真实安装情况 | 37 个工具里 **31 个未安装**（nmap / zaproxy / syft / grype / docker / go … 全部 NOT_FOUND），仅内置 Runner 与 node 系列可用 | 同上，`summary.missing` 实测 31 条 |
| 迁移 head | `0028_findings_and_events` | `python -m backend.db.migrate verify` |

**结论**：总任务书 §5.5 要求的"手动/周期性健康检查、检查历史、版本变化、缺失与环境不兼容通知"，此前**一项都没有持久化载体**；没有这张表，Phase 9 的 Automation Center 也无处写"定时检查结果"。

## 二、现有代码复用情况

| 复用的既有能力 | 用法 |
|---|---|
| `tool_lifecycle.evaluate_tool(db, tool_key)` | 唯一探测入口：注册、PATH 可执行、版本、适配器、兼容、授权六阶段；本批次**不复制**任何探测代码 |
| `tool_lifecycle.list_lifecycles(db)` | 全量检查的工具清单来源，保证 `/tools/health-checks` 与 `/tools/lifecycle` **同一份清单**，不出现"页面上有、检查里没有"的漂移 |
| `tool_lifecycle.clear_install_cache()` | 测试里 PATH 变更后立即失效（生产不调） |
| `AuthzContext.require` | `tool.read` 读历史、`tool.manage` 触发检查；不新建权限码 |
| `audit_service.write_audit` | 每次触发写 `audit_log(action='tool.health_check')`，与工具启停同一审计通道 |
| `ToolLifecyclePage` + `PanelCard` / `StatCard` / `DataSourceTag` | 前端不新建页面，在既有生命周期页内加一块"健康检查历史"面板 |
| 0028 迁移模板 | 幂等建表 + 反向 downgrade（先删索引再删表，索引不存在时容错） |

**没有**新建：第二份工具登记表、第二套探测实现、第二套权限、第二套页面、第二套审计。

## 三、真正实现的功能

1. **一次检查一行、只追加**：`tool_health_checks`（`check_ref` 唯一 `HC-XXXXXXXXXX`），记录当时真实探测到的 `installation_status / version / path / probe_command / adapter_status / detail`。
2. **`ready` 不撒谎**：只有六阶段 ①–⑤ 全部通过才写 `true`；本机未装 nmap 时是 `NOT_INSTALLED / ready=false / blocked_at=installation`，绝不会因为"台账里登记过"就写就绪。
3. **不伪造兼容性**：不带环境/目标上下文时 `compatible=null`，`detail` 明确写"未提供环境/目标上下文，阶段 ④⑤ 无法判定（不代表可执行）"。
4. **差异比对**：与同工具上一条记录比较，产出 `version_changed / installation_changed / adapter_changed / path_changed`；**两次同状态检查 `changes` 为空**（探针专门验证，防止"每次都说变了"）。
5. **真实规模**：全量检查一次覆盖 37 个工具，`check_type=scheduled` 与页面手动 `manual`、脚本 `api` 区分开。
6. **汇总只基于真实行**：`summarize` 返回 `checks_total / tools_checked / installed / missing[] / adapter_missing[] / version_changes[] / last_checked_at`，`missing` 是逐条列举而非一个数字，页面直接显示"未安装 31 个（nmap、nuclei…）"。
7. **两个 API**：`POST /tools/health-checks`（`tool.manage`，可指定单工具或全量，未知工具 404）、`GET /tools/health-checks`（`tool.read`，`tool_key`/`limit` 过滤，返回 `items + latest + summary`）。
8. **路由顺序**：新端点注册在 `@router.get("/{tool_ref}")` **之前**，否则 `/tools/health-checks` 会被详情路由当工具编号吞掉（`404 工具不存在`）。
9. **审计**：触发即写 `audit_log(action='tool.health_check', target_ref=tool_key|all, after={'checks': [...]})`，risk=low。
10. **前端**：`/tools/lifecycle` 页内"健康检查历史"面板——汇总（已检查 / 已安装 / 未安装名单 / 缺适配器 / 版本变化条数 / 最近检查时间）、历史表（安装、版本+路径、适配、可执行=否（受阻阶段）、变化、时间+触发者+耗时）、"检查全部工具"按钮；403 时原样提示，不假装成功。

## 四、修改和新增文件

新增：

- `backend/alembic/versions/0029_tool_health_checks.py`
- `backend/services/tool_health.py`
- `backend/tests/test_tool_health.py`（7 用例）
- `scripts/audit/probe_tool002_health_api.py`（副本库 + uvicorn 真实 HTTP 探针）

修改：

- `backend/db/models.py`（`ToolHealthChecks` + 补 `Index` 导入）
- `backend/api/v1/tools.py`（`POST/GET /tools/health-checks`，插在 `/{tool_ref}` 之前）
- `backend/tests/test_migrations.py`（HEAD=0029、`EXPECTED_TABLES` + 三张表）
- `backend/tests/test_authz_rbac_isolation.py`、`test_project_scope_extensions.py`、`test_project_profile.py`、`test_tool_lifecycle.py`（迁移 head 同步 0028 → 0029）
- `backend/tests/test_developer_center.py`（端点总数 191 → 193）
- `frontend/src/services/toolLifecycle.ts`（`ToolHealthCheck` 等类型 + `listToolHealthChecks` / `runToolHealthCheck`）
- `frontend/src/pages/ToolLifecyclePage.tsx`（健康检查历史面板 + 单工具触发）
- `frontend/src/test/toolLifecycle.test.tsx`（4 → 6 用例）

## 五、数据库和迁移

| 项 | 内容 |
|---|---|
| 迁移 | `0029_tool_health_checks`（`down_revision=0028_findings_and_events`） |
| 新表 | `tool_health_checks`：18 列 + 3 索引（`tool_key`、`created_at`、`(tool_key, created_at)`）+ `check_ref` 唯一 |
| 权限 | **未新增**（复用 `tool.read` / `tool.manage`），真实库仍 49 权限码 / 100 授权行 |
| 真实库 | 已升级（自动备份 `test_database.db.bak-20261225221108`），`migrate verify` = at head，**51 表**，`project_memberships` 仍 **0 行**，`tool_health_checks` **0 行**（不预置假记录） |
| 升降级 | `test_migration_0029_roundtrip_on_isolated_database`：upgrade → downgrade 到 0028（表消失、`findings`/`finding_events` 保留）→ 再 upgrade |

## 六、API 变化

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/v1/tools/health-checks` | `tool.manage` | body `{tool_key?: str, check_type?: manual\|api\|scheduled}`；空 `tool_key` = 全量；未知工具 404；写审计 |
| GET | `/api/v1/tools/health-checks` | `tool.read` | query `tool_key`、`limit`(1–500)；返回 `{total, items, latest, summary}` |

OpenAPI：**193 operations / 161 paths / 27 modules**（+2）。路由顺序在 `/{tool_ref}` 之前。

## 七、前端变化

- `/tools/lifecycle` 新增"健康检查历史"面板：汇总行 + 历史表 + "检查全部工具"按钮 + "刷新历史"。
- 变化列直接显示 `version_changed` 这类标签与 `旧 → 新`，没有变化显示"无变化"。
- 可执行列显示 `否（② 安装）`，鼠标悬停给出后端 `detail` 原因，**不把"装了"等同于"能用"**。
- 无记录时提示"点检查全部工具触发一次真实探测（需 tool.manage 权限）"，而不是显示 0 条"健康"。

## 八、工具调用结果（真实）

| 检查对象 | 结果 |
|---|---|
| `nmap` | `NOT_INSTALLED`，`version=null`，`adapter_status=ADAPTER_READY`，`ready=false`，`blocked_at=installation` |
| 同状态重复检查 `nmap` | 新 `check_ref`，`changes={}`（未伪造差异） |
| 全量 37 个工具 | 37 条记录，`check_type=scheduled`；`summary.missing` = 31 个（`atomic_red_team / bloodhound / caldera / docker / ffuf / frida / ghidra / gobuster / grype / httpx / hydra / impacket / jadx / juice_shop / linpeas / masscan / metasploit / mimikatz / naabu / netexec / nmap / nuclei / sliver / sqlmap / subfinder / syft / wazuh / webgoat / wireshark / zaproxy / zeek`） |
| 版本变化（假可执行文件） | 先 `Nmap version 7.95 fake fixture` → 改 `7.96` → 第二次检查 `changes.version_changed.from/to` 正确，`detail` 追加"版本变化：… → …" |

> 说明：`nmap/zap/syft/grype/docker/go` 本机均未安装，本批次**没有**安装任何外部工具；所有"未安装"结论都是真实探测结果，不是模拟。

## 九、测试命令

```powershell
# 后端专项
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests\test_tool_health.py -q -p no:cacheprovider
# 受影响基线
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests\test_migrations.py backend\tests\test_authz_rbac_isolation.py backend\tests\test_project_scope_extensions.py backend\tests\test_project_profile.py backend\tests\test_tool_lifecycle.py backend\tests\test_developer_center.py backend\tests\test_findings.py -q -p no:cacheprovider
# 后端全量
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests -q -p no:cacheprovider
# 副本库 + 真实 HTTP
.\backend\venv\Scripts\python.exe scripts\audit\probe_tool002_health_api.py
# 前端
cd frontend; npx tsc --noEmit; npx vitest run --maxWorkers=1; npm run build
```

## 十、真实运行结果

| 检查 | 结果 |
|---|---|
| `test_tool_health.py` | **7 passed** |
| 受影响基线子集 | **154 passed** |
| 后端全量 | **466 passed / 0 failed / 727.60s** |
| 前端 `tsc --noEmit` | exit 0 |
| 前端 `vitest`（全量） | **99 passed / 16 files** |
| 前端 `npm run build` | **27.54s**（`✓ built in 27.54s`） |
| 副本库迁移探针 | 合并在专项用例里，upgrade/downgrade/再 upgrade 通过 |
| 真实 HTTP 探针 | **RESULT PASS 25/25**（uvicorn 8014，副本库迁移 0029，真实 JWT） |
| 生成器 | `routes=193 openapi_paths=161 operations=193 tables=51 pages=47`；`193 endpoints in 27 modules`；`tables 51 orm 49 rev 0029_tool_health_checks` |

## 十一、失败项目

| 失败 | 原因 | 处置 |
|---|---|---|
| 专项首跑 2 条失败 | ① 审计断言取到旧行、`check_ref in dict` 判的是 key；② 首条记录的 `changes` 因上一个用例已写过 `NOT_INSTALLED` 而出现 `version_changed` | 均为**测试写法**问题，按真实语义修正后 7 passed（服务行为未改） |
| 探针首跑 1 条失败 | 断言 `latest.nmap` 等于第二条手动检查，实际是全量检查最后写入的那条 | 断言改为"等于全量检查写入的 check_ref"，25/25 PASS |
| 迁移 head 替换误伤注释 | 批量替换把 `test_project_scope_extensions.py` 里"head 已是 0028"的注释也改了 | 修正注释为"随批次前进（当前 0029）" |

## 十二、未落地部分

- **周期性检查调度**：`check_type=scheduled` 字段与接口已就绪，但定时触发要等 Phase 9 Automation Center（`automation_schedules`）落地，目前由探针/人工调用。
- **健康失败自动禁用 + 重新启用审批**：未实现，当前只"记录与展示"。
- **健康历史进报告中心**：未实现。
- **浏览器点击级走查**：未做（见下）。

## 十三、依赖外部条件

| 条件 | 影响 | 现状 |
|---|---|---|
| 真实业务账号密码（`yeling`） | 无法用真实账号登录走查页面 | 阻塞；本轮用副本库 + JWT 探针替代 |
| 外部工具安装许可（nmap/ZAP/Syft/Grype/Docker/Go） | 只能验证"未安装"分支与假可执行文件的探测管线 | 本机全部 NOT_FOUND，如实记录 |

## 十四、文档更新

- `docs/status/TASK-TOOL-002_IMPLEMENTATION_REPORT.md`（本文件，新建）
- `docs/status/CURRENT_PROJECT_STATE.md` 新增 **§0-E**（0029 / 51 表 / 193 / 161 / 49 / 100 及测试数字）
- `docs/status/FEATURE_ACCEPTANCE_MATRIX.md` 新增 **§4.5**
- `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md`：51 表 / 0029 + 新增 **§4.2** `tool_health_checks` 字段字典
- `docs/api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`：193 / 161 + §3 新增"工具健康检查（0029）"行
- 生成器产物重跑：`docs/api/api_inventory_snapshot.json`、`docs/api/02`、`docs/api/03`、`docs/architecture/DATABASE_SCHEMA.md`

## 十五、回滚与风险

- **回滚**：`alembic downgrade 0028_findings_and_events` 只删 `tool_health_checks` 与其 3 个索引，不动 `attack_tools` / `test_tools` / `findings`；应用侧删除两条路由与面板即回到 0028 行为。
- **风险 1**：未加 `server_default`，其它写入路径若绕过 ORM 需自行给 `created_at`（当前唯一写入方是服务层，已覆盖）。
- **风险 2**：全量检查会对 37 个工具各起一次探测子进程（带 30s 缓存），在机械硬盘/慢机器上可能耗时数秒；接口按同步执行，前端已给 loading 态。后续如需高频调度，应加并发上限或复用缓存窗口。
- **风险 3**：`ready` 依赖上下文，不带环境/目标时恒为 false，页面若只看"可执行=否"可能误读；已在页面用 `否（受阻阶段）` + tooltip 明示。

---

## 阶段状态

| 项 | 状态 |
|---|---|
| 迁移 0029 / ORM / 服务 / API / 前端 | `TESTED` |
| 周期调度 / 自动禁用 / 报告接入 / 浏览器走查 | `NOT_IMPLEMENTED` |
| 总体 | **`TESTED`**（未达 `PRODUCTION_ACCEPTED`，缺真实账号浏览器验收） |
