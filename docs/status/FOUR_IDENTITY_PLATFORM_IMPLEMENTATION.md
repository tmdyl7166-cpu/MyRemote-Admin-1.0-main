# 四身份平台 / 控制中心内部架构 / 红方活动台账 · 实施与验收

> 更新：2026-12-25（UTC+8） · 仓库 `D:\D\MyRemote-Admin-1.0-main` · 唯一进度文档（后续本轮相关的进度只写在这里）
> 口径：只写已经落盘并有实测证据的内容。状态分级 `VERIFIED / PARTIAL_VERIFIED / CLAIM_UNVERIFIED / PLANNED`，代码存在不等于已验证。

---

## 1. 本轮需求（用户原话要点）

1. **不新建后台**：继续用现有 **Developer & Operations Control Center（开发与运维控制中心）** 作为统一入口。
2. 在它内部新增 **「通用项目情报与安全测试能力」** 完整业务模块，与 API 管理、工具管理、工作流、监控、部署管理**共用同一套框架**（权限、审计、请求观测）。
3. **红方所有测试活动必须有完整可视化记录**：测试手段类别、涉及设备、设备影响、当前状态、产出数据、留存缓存、每项活动的授权依据 —— 作为页面设计核心。
4. **预先授权范围内自动批准**；超范围、涉及敏感数据、新的测试对象 **必须人工审核**，减少管理员重复操作又不让授权失真。

---

## 2. 交付物（全部已落盘）

### 2.1 后端（新增 / 修改，未提交）

| 文件 | 作用 |
|---|---|
| `backend/redteam/activity_ledger.py` | 只读聚合 `lab_tasks`/`lab_devices`/`lab_consents`/`lab_events`/`test_tasks`/`task_approvals`/`evidence_records` → 七维台账 + 六态 + 缺口 |
| `backend/api/v1/redteam.py` | 新增 `GET /api/v1/redteam/activity-ledger`（`limit`/`offset`/`source=device_task｜project_task`） |
| `backend/platform/approval_policy.py` | R1–R7 策略、`SENSITIVE_CATEGORIES`（7 类）、`evaluate()`（DENY > MANUAL_REVIEW > AUTO_APPROVE）、`describe_policy()`；`writes_performed` 恒为 `false` |
| `backend/platform/catalog.py` | 目录新增 4 个模块声明：`yl_platform_structure`、`yl_devops_intel`、`yl_approval_policy`、`rt_activity_ledger`（共 57 模块） |
| `backend/api/v1/platform.py` | `GET /platform/catalog`、`GET /platform/api-matrix`、`GET /platform/approval-policy`、`POST /platform/approval-policy/preview` |
| `backend/main.py` | 挂载 `platform_router` |

本模块**不需要新迁移**：台账与策略都是只读聚合/评估，head 仍为 `0021_developer_center_alignment`，库 41 张表。

### 2.2 前端（新增 / 修改，未提交）

| 文件 | 作用 |
|---|---|
| `frontend/src/services/redteamLedger.ts` | 台账 / 策略 / 预演三个接口封装 |
| `frontend/src/pages/RedteamActivityLedgerPage.tsx` | `/redteam/activity-ledger`：**活动台账** Tab（4 统计卡 + 来源筛选 + 9 列七维表 + 全链路 Drawer：六态 Steps、设备生效授权项、grant/revoke 历史、缺口、事件时间线）+ **预先授权自动批准** Tab（预演表单 + 决定/理由/命中规则 + 授权证据 + R1–R7 规则表） |
| `frontend/src/pages/DeveloperCenterPage.tsx` | 新增 **「控制中心架构」Tab**：读 `/platform/catalog` 里 yeling 的模块，展示分组/模块/职责/接口 n/m/表 n/m/核对状态，展开看能做/做不到/如何产生/如何使用 —— 说明"同一个后台的内部架构" |
| `frontend/src/services/platform.ts`、`pages/PlatformHubPage.tsx`、`pages/PlatformApiMatrixPage.tsx` | 四身份平台结构总览 + 统一 API 表 |
| `frontend/src/config/navigation.tsx`、`router/index.tsx` | 新增 `平台结构（四身份）` 分组（平台结构总览、统一 API 表、红方活动台账）+ 3 条路由 |

### 2.3 测试（新增）

- `backend/tests/test_platform_catalog.py`：6 条（四工作台 / 声明接口必须命中注册表 / 声明不实降级 / observer 只见观察方 / API 矩阵计数 / 未登录 401）
- `backend/tests/test_redteam_activity_ledger.py`：11 条（设备任务六态不越级 / 项目任务证据与授权 / 无授权不粉饰 / 汇总只数真实事实 / 范围内自动批准 / 敏感+超范围+新对象+无授权人工审核 / 过期与撤销拒绝 / 预演不写库 / 策略说明书 / 未登录 401 / 服务层只读幂等）
- `frontend/src/test/platform.test.tsx`：5 条；`frontend/src/test/redteamLedger.test.tsx`：4 条

---

## 3. 实测证据（本机真机，2026-12-25）

### 3.1 后端全量测试
```
pytest backend\tests -q  →  312 passed, 0 failed  (261.52s)        # p2d_pytest.log
```
> 前一轮基线 301 passed；本轮新增 11 条。

### 3.2 前端
```
npx tsc --noEmit                                          → exit 0
npx vitest run                                            → 9 files / 55 passed (315.53s)   # p2d_vitest.log
npm run build                                             → ✓ built in 24.61s
```

### 3.3 启动快照与接口注册（8011 真机）
```
[startup] api endpoint snapshot: discovered=155 identities=155 paths=131 inserted=3 updated=0 changed=0 removed=0 active=155 request_index=155
app.openapi()['paths'] = 131
```
新增 3 条方法级端点：`GET /api/v1/redteam/activity-ledger`、`GET /api/v1/platform/approval-policy`、`POST /api/v1/platform/approval-policy/preview`。

### 3.4 平台目录（`GET /api/v1/platform/catalog`）
```
modules 57 ; status_counts {'PARTIAL_VERIFIED': 26, 'PLANNED': 29, 'VERIFIED': 2}   # CLAIM_UNVERIFIED 归零
declared endpoints 115 / registered 115 ; tables 141 declared / 97 present ; registry active 155
yl_devops_intel      PARTIAL_VERIFIED  接口 5/5  表 5/5
yl_approval_policy   PARTIAL_VERIFIED  接口 2/2  表 3/3
rt_activity_ledger   PARTIAL_VERIFIED  接口 1/1  表 7/7
```
> 修过一处真实错配：情报模块原声明 `crawler_runs`，真实表名是 `crawl_runs`（迁移 `0016`），改正后 5/5。

### 3.5 红方活动台账（真实库，5 条活动）
```
total 5 ; by_source {device_task: 2, project_task: 3} ; with_evidence 2 ; with_authorization_basis 5
stage_counts {计划执行 5, 申请获批 4, 已下发 2, 已执行 2, 已获得结果 4, 已保存证据 2}
LAB-LT-910CE133 | 合成样本·联系人 | 设备 LD-C0600CBA | 影响 未上报 | 已获得结果 | 证据 0 | 授权 device_consent
LAB-LT-EEB76811 | 合成样本·图片   | 设备 LD-C0600CBA | 影响 未上报 | 已获得结果 | 证据 0 | 授权 device_consent
TASK-EC61438D   | 未登记           | 目标 TGT-AF9BB41C | 计划执行 | 证据 0 | 授权 project_authorization
TASK-0D17D035   | 未登记           | 目标 TGT-AF9BB41C | 已保存证据 | 证据 2 | 授权 project_authorization
TASK-8C491DA1   | 未登记           | 目标 TGT-AF9BB41C | 已保存证据 | 证据 2 | 授权 project_authorization
```
如实呈现的缺口（不补示例值）：设备侧没有回传 `result.device_impact` → 显示"未上报"；设备合成任务不进 `evidence_records` → 留存写"只保存在 lab_tasks.result"；3 条项目任务 `technique` 为空 → 显示"未登记"。

### 3.6 自动批准策略（真实项目 ACC-CONSOLE-001）
```
GET  /platform/approval-policy         → 200 APPROVAL-POLICY-v1, rules R1..R7
POST preview{targets:[127.0.0.1], categories:[system_info]} → MANUAL_REVIEW（命中 R4：项目授权没有登记任何 targets）
POST preview{categories:[photo]}       → MANUAL_REVIEW（R4 + R1）
POST preview{targets:[203.0.113.99]}   → MANUAL_REVIEW（R4，超范围）
task_approvals 前后 4 → 4（预演确实不写库）
```
**真实发现**：现有项目 `ACC-CONSOLE-001` 的 `scope.authorization` 完整（`authorized` / 授权人 / 凭证 / 到期 2027-06-30），但 `scope.targets` 是**空数组**。因此当下**没有任何目标能被自动批准** —— 这是数据缺口，不是策略错误。要让自动批准真正生效，必须先给项目登记授权目标（`scope.targets`）；在有 targets 的项目上，范围内 + 非敏感 + 非新对象才会走 R7 自动批准。

### 3.7 页面真机截图（Playwright，1600 宽 / 已注入真实 token）

| 截图 | 内容 |
|---|---|
| `docs/acceptance/redteam-ledger-overview-20261225.png` | 活动台账：4 统计卡（活动总数 5 / 有授权依据 5 / 有证据入库 2 / 已保存证据阶段 2）+ 5 行七维表 + 缺口说明 |
| `docs/acceptance/redteam-ledger-detail-20261225.png` | 全链路 Drawer：六态 Steps（当前"已获得结果"）、设备影响"未上报"、设备生效授权 photo/contact、grant 历史（yeling-user，含原因）、两条缺口、设备事件时间线 |
| `docs/acceptance/redteam-approval-preview-20261225.png` | 自动批准预演：MANUAL_REVIEW + 命中 R4 的中文理由 + 授权证据（authorized / 到期 2027-06-30 / 授权目标 无 / 超出范围 127.0.0.1）+ R1–R7 规则表 + "只评估不落库"说明 |
| `docs/acceptance/developer-center-architecture-20261225.png` | 开发管理中心新增「控制中心架构」Tab：同一后台下的模块清单与接口/表核对数字（含通用项目情报、自动批准策略、红方活动台账） |
| `docs/acceptance/platform-hub-overview-20261225.png` 等 4 张 | 四身份平台结构总览 / 蓝方预留 / 模块详情 Drawer / 统一 API 表 |

---

## 4. 本轮明确没做（不要当成已完成）

1. **自动批准不落库**：`evaluate()` 只返回决定，不写 `task_approvals`、不改任务状态、不写 `audit_log`。页面上写明"只评估不落库"。
2. **审批中心（10 类申请单、部分批准、期限）未实现**：现在只有策略评估 + 预演。
3. **设备影响与缓存台账未闭环**：设备代理还没有回传 `device_impact`；设备合成任务不进证据库；`retention` 只有项目任务能读到 `storage_location`/哈希状态。
4. **项目测试任务没有设备维度**：项目任务只有 `target`/`platform`，设备级影响只存在于设备合成任务。
5. **对象级隔离未做**：`/platform/*` 与 `/redteam/activity-ledger` 对任何登录用户开放，只按 `viewer_workspaces` 过滤内容。
6. **四固定账号收敛未做**：库里仍是 5 个账户（`dev-admin`、`yeling`、`yeling-user`、`dev-observer`、`yeling-view`），A/B/C 方案用户未选。
7. **功能验收矩阵未收录本轮三项能力**：`development-monitor` 的 `SUBSYSTEM_ORDER` 只认九个业务子系统，平台结构/台账/策略不属于任何一个，是否新增第 10 个子系统待用户决定；因此官方完成度数字**未包含**它们。
8. **Git 未提交**：本轮与上一轮改动都还在工作区。

---

## 5. 复跑方法（改完东西自己验一遍）

```powershell
cd D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q                    # 期望 322 passed
.\backend\venv\Scripts\python.exe -c "from backend.main import app; print(len(app.openapi()['paths']))"   # 期望 139

cd frontend
npx tsc --noEmit ; npx vitest run ; npm run build                              # 期望 63 passed / built

# 真机（后端 8011 在跑）
cd D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe tmp_ledger_live.py                           # 台账 + 策略 + 目录 真实 HTTP 输出
.\backend\venv\Scripts\python.exe tmp_platform_live.py                         # 平台目录 + observer 视角
```
> 注意：`pytest` 与 `vitest` 不要并行跑，本机会出现 `Failed to start forks worker` 的假失败。

---

## 6. 下一步建议（按依赖顺序）

1. **给项目补 `scope.targets`**（例如 `127.0.0.1`、`demo.local`），自动批准才有可用的范围内判定；这是本轮暴露出的唯一数据缺口。
2. **把自动批准接进真实审批流**：命中 R7 时写 `task_approvals(action='approved', actor='SYSTEM:AUTO_APPROVAL_POLICY_v1')` + 写 `audit_log`，并保留人工撤销入口；先做开关（默认关），灰度再开。
3. **设备侧回传 `device_impact`**（快照 CPU/内存/耗时/是否改动系统项），台账"设备影响"列才能真正有数据。
4. **设备合成任务入证据库**（或新增 `lab_evidence`），留存与哈希才能与项目任务对齐。
5. 决定是否给验收矩阵加第 10 个子系统（`platform_governance`），否则这三项能力永远进不了官方完成度。
6. 账号收敛方案选 B（保留 `yeling`、新建 `redteam`/`blueteam`、`yeling-view`→`observer`、`dev-admin` 降为技术账号）。

---

## 7. 靶场批次记录：RANGE-01～03（2026-12-25 第二批）

> 目标：把系统重定位为「开发与运维控制中心 · 远程安全靶场」，**不新建第二个后台、不新建第二套工具目录**，先把远程靶场页面在浏览器端完整部署出来，再逐步接真实执行逻辑。

### 7.1 五个业务工作区（侧边栏分组，可折叠侧拉式）

| 编号 | 分组 | 现有落位 |
|---|---|---|
| 01 | 开发与运维控制中心 | Dashboard / 开发管理中心 / 平台结构 / API 表 / 用户权限 / 审计… |
| 02 | 红方测试工作台 | 红方活动台账 / 攻击模拟中心 / 目标分析与执行 / 网页采集（爬虫手段）/ 图片相似 / 链接安全 / 测试应用工厂 / 漏洞分析 |
| 03 | 蓝方防御工作台 | 蓝方总览 / 防御日志接入 / 红蓝效果对照 / 防御情报中心 |
| 04 | 工具调用中心 | 工具目录 / 能力目录与调用 / 出口与证书 |
| 05 | 远程靶场 | 靶场总览 / 目标管理 / 新增目标 / 连接检查 / 授权范围 / 测试配置 / 任务与执行监控 / 红方成果 / 证据与缓存 / 独立报告 / 执行节点 / 观察方 |

- `frontend/src/config/navigation.tsx` 重写为 `NAV_GROUPS`（01–05，带 `code` 与 `summary`）+ `navItemsOfGroup()`；`findNavByPath` 仍是"精确优先 + 最长前缀"。
- `AdminLayout.tsx` 由并列 `type:'group'` 改为受控 `submenu`（`openKeys`/`onOpenChange`，当前组默认展开）。
- 爬虫归入 02 并改名「网页采集（爬虫手段）」；工具类三项归 04，避免红蓝各自建重复工具目录。

### 7.2 后端（三项真实落地）

1. 迁移 `0022_range_registry`：建 `range_targets`（`target_ref/name/project_id/target_type/address/port/environment_note/owner/expires_at/authorization_scope(JSON)/connection_mode/connection_status/defense_log_status/is_active/last_checked_at/…`）与 `range_checks`（`check_ref/target_id/status/dns(JSON)/tcp(JSON)/tls(JSON)/http(JSON)/duration_ms/error`）。真库 `upgrade` 成功：**41 → 43 张表**，升级前自动备份 `test_database.db.bak-20261225122758`。
2. `backend/range/registry.py`：`parse_address()` 只允许 http/https（裸域名补 `https:443`、拒绝其它 scheme）；`run_check()` 真实发起 DNS → TCP(6s) → TLS(仅 https) → HTTP GET，判 `REACHABLE/DEGRADED/UNREACHABLE` 并把状态码/`Server`/`Content-Type`/采样字节写库；`authorize()` 两层判定（项目 `approval_policy` + 目标 `authorization_scope.targets`），`target_level ∈ IN_SCOPE/OUT_OF_SCOPE/NO_SCOPE`，**`writes_performed=false`**；另有 `activate_target()`（全局唯一 active）、`build_overview()`、`observer_summary()`。
3. `backend/api/v1/range.py` 10 条接口挂在 `/api/v1/range`：`overview`、`targets`(GET/POST)、`targets/{ref}`(GET/PATCH)、`activate`、`check`、`checks`、`authorize`、`observer-summary`；写操作落 `audit_log`（`range.target.create|update|activate|check`）。
4. `platform/catalog.py` 新增模块 `yl_range`（PARTIAL，声明 10 接口 / 6 页面 + blockers）→ 模块总数 **57 → 58**。

### 7.3 真机实测（本机 uvicorn 8011 + 真实 SQLite）

```
RNG-327977F726  http://127.0.0.1:5173   → REACHABLE / 43ms
  dns ok(is_ip_literal) / tcp 16.3ms / tls skipped / http 200 text/html 采样 615 字节
RNG-20C0BA7FD6  http://127.0.0.1:1      → UNREACHABLE / 2049ms
  error: TCP 连接失败：[WinError 10061] 由于目标计算机积极拒绝，无法连接。
/authorize(RNG-20C0BA7FD6) → target_level=NO_SCOPE, policy=MANUAL_REVIEW, 需人工审核, writes_performed=false
/observer-summary → 6 句全部由真实计数拼出（targets 2 / reachable 1 / checks 2 / projects 1 / defense_log_connected 0）
真库计数：range_targets=2、range_checks=2、audit_log(range.*)=4
浏览器内点击「现场判定」→ 页面显示 NO_SCOPE + MANUAL_REVIEW/需人工审核（不是页面写死）
浏览器内点击「导出 JSON」→ 真实下载 range-report-RNG-20C0BA7FD6-*.json（含四阶段原始结果与未覆盖项）
```

### 7.4 测试与构建

| 项 | 结果 |
|---|---|
| 后端全量 | **322 passed / 0 failed**（`test_range_registry.py` 11 条 + 迁移/端点/目录断言同步） |
| openapi paths | 131 → **139**；启动快照方法级端点 155 → **165** |
| 前端 | `tsc` 0 错；vitest **10 files / 63 passed**；`npm run build` **26.52s** |

### 7.5 截图（`docs/acceptance/`，Playwright 真机，已注入真实 token）

`range-overview-20261225.png`、`range-targets-20261225.png`、`range-target-new-20261225.png`、`range-target-detail-20261225.png`、`range-checks-20261225.png`、`range-authorization-20261225.png`、`range-authorization-verdict-20261225.png`、`range-test-config-20261225.png`、`range-tasks-20261225.png`、`range-results-20261225.png`、`range-evidence-20261225.png`、`range-reports-20261225.png`、`range-nodes-20261225.png`、`blueteam-overview-20261225.png`、`blueteam-logs-20261225.png`、`blueteam-correlation-20261225.png`、`observer-summary-20261225.png`、`range-sidebar-scrolled-20261225.png`

### 7.6 这一批明确没做（状态分级）

- `RANGE-04` 执行节点：**NOT_IMPLEMENTED**（无 `range_nodes` 表、无注册/心跳/派发/回传接口），页面如实显示 0 节点。
- `RANGE-05` 授权网页与资产采集：**NOT_IMPLEMENTED**，红方成果页只展示连通与响应元数据，采集类计数标注"可引用，但不算靶场任务产出"。
- `RANGE-06` 安全配置检查：**NOT_IMPLEMENTED**。
- `RANGE-07` 蓝方日志接入：**NOT_IMPLEMENTED**（`defense_*` 0 张表），蓝方页只显示"模块声明 + 真实落地情况"，红蓝对照结论恒为"不可判定"。
- `RANGE-08` 独立报告：**PARTIAL**（JSON 真实导出；HTML/PDF 未做）。
- `RANGE-09` 全链路验收：**NOT_RUN**。
- 自动批准写路径：**NOT_IMPLEMENTED**（`/range/authorize` 只读，页面写明"判定只读，不写 task_approvals / audit_log"）。
- 对象级隔离：`/range/*` 仍只按登录过滤。
- 侧边栏 05 组 12 项在 1169px 视口下需滚动（已确认可滚动到底，12 项均可达）；未做组内二级折叠。
- Git 仍未提交。

### 7.7 复跑命令（靶场批次）

```powershell
cd D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m backend.db.migrate head      # 0023_info_capability
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q      # 期望 332 passed
.\backend\venv\Scripts\python.exe tmp_range_live.py               # 真机建目标/检查/授权/摘要
.\backend\venv\Scripts\python.exe tmp_info_live.py                # 真机信息获取能力目录（12 类 / 0 记录）
```

---

## 8. 红方「信息获取能力」模块（2026-12-25 第三批）

> 目标：在红方工作区建一个**完整的信息获取能力展示模块**——现在不部署、不运行、不真实收集，
> 只把「理论上具备哪些信息识别/采集/提取/整理能力」和「每类现在真实处在什么状态」讲清楚；
> 未来采集能力开发完成后，页面直接显示真实结果，**不需要重新设计页面**。

### 8.1 数据底座：迁移 0023（只建结构）

- 新表 `info_capability_records`（31 列）：12 类信息**共用一条统一结果结构**，按 `category` 区分，按 `payload`（JSON）保存各类别自己的字段。
- 统一管理字段：类别/子类型/标题/来源类型（REAL 真实 / SAMPLE 合成样本 / REDACTED 脱敏）/目标/项目/任务/设备/工具/获取状态/敏感度/风险等级/授权依据/审批单号/是否保存/保存位置/留存期限/证据编号/审核状态与审核人/发现时间。
- 真库 `upgrade` 成功：**43 → 44 张表**，升级前自动备份 `test_database.db.bak-20261225132226`；新表 **0 行**（本批不写任何数据）。

### 8.2 能力目录与状态推导（`backend/redteam/info_capability.py`）

- 12 类：I01 图片与媒体、I02 联系人信息、I03 账号与身份信息、I04 密钥与凭据、I05 文件与文档、I06 设备信息、I07 网络信息、I08 网站信息、I09 应用信息、I10 安全信息、I11 系统与运行信息、I12 业务资料；共 **64 个字段位**。
- 九态口径：能力级 4 态（未开发 / 已预留 / 已接入 / 可测试）+ 结果级 5 态（已识别 / 已获取 / 未发现 / 执行失败 / 待审核）。
- 状态**现场推导**，不写死：
  - 声明的数据来源表都不存在 → 未开发；
  - 来源表存在但该类 0 条记录 → 已预留；
  - 有记录 → 已接入 + 按最新结果状态显示（已获取 > 待审核 > 已识别 > 未发现 > 执行失败）。
- 数据来源也是现场核对（`sqlite_master` + `COUNT(*)`），页面显示的 `exists / rows` 是真实查询结果。
- 高敏类别（联系人 / 账号与身份 / 密钥与凭据）强制：只允许合成样本或脱敏；凭据只记字段名与掩码；留存需管理员审核。平台自身 `users` 表**不列为**账号信息的来源（不拿平台账号冒充目标账号）。

### 8.3 接口（只读，3 条）

| 接口 | 用途 |
|---|---|
| `GET /api/v1/redteam/info/capabilities` | 12 类总览：能力状态、字段数、来源探测、真实记录数、九态口径 |
| `GET /api/v1/redteam/info/capabilities/{category_key}` | 单类详情：统一字段结构、来源探测、结果位、结构示例（未知类别 404） |
| `GET /api/v1/redteam/info/records?category=` | 统一结果记录清单（当前恒 0 条） |

无写接口：本批不接收、不保存、不采集任何数据。openapi 路径 `139 → 142`，启动快照方法级端点 `165 → 168`。

### 8.4 页面（02 红方测试工作台 → 信息获取能力）

- `/redteam/info-capabilities`：5 张统计卡（12 类 / 64 字段位 / 已预留 7 / 未开发 5 / 真实结果 0）、九态口径表、12 类明细表（字段标签、能力状态+原因、结果状态、真实记录、来源表 exists/rows、敏感度）、高敏规则、数据来源口径（REAL/SAMPLE/REDACTED）。
- `/redteam/info-capabilities/:key`：类别档案（能力状态 / 结果状态 / 授权依据 / 留存口径 / 真实记录数）、统一字段结构表、声明的数据来源现场核对表、**结果位**（列头即未来真实记录结构）、结构示例（只有字段位，标注「不是数据」）、每条记录必备管理字段、缺口与下一步。
- 页面明确写：「本页没有任何采集动作：不发起请求、不读取目标、不生成样例数据」。

### 8.5 真机实测（uvicorn 8011 + 真实库）

```
GET /redteam/info/capabilities → categories_total=12, fields_total=64,
  by_capability={RESERVED:7, NOT_DEVELOPED:5}, records_total=0, high_sensitivity=3
  I01 已预留 (crawl_runs 5 / content_matches 10)      I02 未开发
  I03 未开发                                          I04 未开发
  I05 未开发                                          I06 已预留 (lab_devices 1 / lab_events 11)
  I07 已预留 (range_checks 2 / range_targets 2)        I08 已预留 (range_checks 2 / crawl_runs 5)
  I09 未开发                                          I10 已预留 (range_checks 2 / analysis_runs 14)
  I11 已预留 (range_checks 2 / audit_log 10)           I12 已预留 (test_campaigns 1 / evidence_records 4)
GET /redteam/info/capabilities/website → fields=6, result_status=None, records=0
GET /redteam/info/records → total=0
启动快照：discovered=168 identities=168 paths=142 inserted=3 active=168
```

浏览器（Playwright，真实 token）已跑通三张页面截图：`info-capability-overview-20261225.png`、`info-capability-website-20261225.png`、`info-capability-credential-20261225.png`。

### 8.6 测试与构建

| 项 | 结果 |
|---|---|
| 后端全量 | **332 passed / 0 failed**（274.63s；新增 `test_info_capability.py` 10 条） |
| 前端 | `tsc` 0 错；vitest **68 passed / 11 files**（441.66s；新增 `infoCapability.test.tsx` 5 条）；`npm run build` **24.98s** |

其中关键两条测试证明了「不用重做页面」：写入一条 `ACQUIRED` 记录后，总览与详情接口立即把该类从「已预留」变成「已接入 / 已获取」，记录字段（证据编号、留存、审核状态）直接展示。

### 8.7 本批明确没做

- **没有任何采集器**：不发起请求、不解析页面、不读设备、不读目标日志；12 类结果位全部 0 条。
- **没有写接口**：不接收外部写入；真实采集链路（采集器 → 记录表）留到 RANGE-05/06 之后。
- **审核动作未接**：表里有 `review_status / reviewed_by / review_note`，但没有审核接口与页面按钮（只读展示口径）。
- **对象级隔离**：`/redteam/info/*` 与其它模块一样只按登录过滤。
- Git 仍未提交。

---

# 9. FRONT-01～10 批次：前端信息架构收敛 + API 文档体系（2026-12-25）

本批次把前端从"页面零散追加"收敛为一份可交付的信息架构，并把后端接口整理成后端开发人员可直接使用的 API 规范。**本批以文档 + 前端界面层为主，未新增任何采集器、写接口或真实执行链路。**

## 9.1 五工作区与观察方的最终归属

| 工作区 | 路由前缀 | 说明 |
|---|---|---|
| 01 开发与运维控制中心 | `/control/overview`、`/dashboard`、`/developer-center`、`/platform/*` | 登录后默认落地页由 `/dashboard` 改为 `/control/overview` |
| 02 红方测试工作区 | `/redteam/*`（信息获取中心、跨平台软件档案、活动台账） | 12 类信息目录 + 类别详情 |
| 03 蓝方工作区 | `/blueteam/*`（assets / monitor / alerts / incidents / rules / response / verification / logs / correlation） | 只做窗口，统计位一律 `—` |
| 04 工具调用中心 | `/tools/*`、`/capabilities`、`/scenarios` | 复用既有工具目录，不建第二套 |
| 05 远程靶场 | `/range/*`（总览 / 目标 / 连接与授权 / 配置与执行 / 成果与证据 / 报告） | 与全局 tasks / evidence / reports 共享数据源 |
| 观察方（只读视角，非第六工作区） | `/observer` | 五页签：总览 / 红方与信息获取 / 蓝方 / 关联 / 证据 |

`config/navigation.tsx` 里 `/observer` 已从靶场分组拆出，独立成组；`config/identities.ts` 的 `identityOfUser()` 把后端 `role` 映射为 superadmin / admin / redteam / blueteam / observer 五种视图身份，`role` 联合类型仍只允许 `'admin' | 'observer' | 'operator'`（不改后端模型，属前端视图口径）。

## 9.2 载体中心与信息目录（界面层）

- `/app-factory` 五步向导（测试任务配置 → 信息授权配置 → 红方能力匹配 → HTML 载体预览 → 生成），第 5 步只出结构预览，**生成按钮 disabled**。
- HTML 授权页六态预览（`ConsentPreview`）：未授权 / 待确认 / 已授权 / 已拒绝 / 已过期 / 已撤销。
- 载体记录四组状态彼此独立，不合并成单一状态；会话监控五环节缺数据一律显示"未回传"。
- I09 增加 `platform_profiles`（APK/AAB、IPA、EXE/DLL/MSI/MSIX 共用一套档案），信息字段位 64 → **77**，前端新增 `/redteam/software-library`（三平台"未构建"、下载按钮 disabled）。
- 蓝方 `sources` 菜单直接复用已存在的 `/blueteam/logs`（真实日志接入状态），不新建重复页。

## 9.3 API 文档体系（docs/api/01–07）

| 文档 | 内容 | 生成方式 |
|---|---|---|
| `01_API_ARCHITECTURE.md` | 分层、24 个路由模块前缀、统一规范、三道鉴权、观测体系 | 手写 |
| `02_API_INTERFACE_CATALOG.md` | **173** 端点 / 26 模块，API-001 起编号 | **脚本**（`scripts/audit/gen_api_inventory.py` → `scripts/audit/gen_api_docs.py`，读 `app.openapi()`） |
| `03_PAGE_API_MAPPING.md` | 43 个有服务调用页面 + 12 个无调用页面 + 一致性核对 | 同上 |
| `04_DATA_MODEL_AND_FIELD_DICTIONARY.md` | **46** 张表分组、未建表清单、九态枚举、12 类信息目录、前端↔后端字段对照 | 手写（表/DDL 由 `scripts/audit/gen_database_schema_doc.py` 生成到 `DATABASE_SCHEMA.md`） |
| `05_BUSINESS_FLOWS_AND_SEQUENCES.md` | 8 张 mermaid 时序图，未实现链路用灰底标"无接口" | 手写 |
| `06_API_IMPLEMENTATION_STATUS_AND_GAPS.md` | 已实现 15 / PARTIAL 6 / 预留登记 + GAP-01～06 | 手写 |
| `07_API_ACCEPTANCE_AND_INTEGRATION.md` | 验收前置、10 项模板、权限矩阵、联调顺序、交付四层 | 手写 |
| `api_inventory_snapshot.json` | 盘点快照（routes / tables / service_funcs / pages） | 脚本 |

一致性实测（2026-12-25 复跑，0024 / 173 操作）：**前端调用未注册接口 = 0**；服务层 36 条函数未被页面静态引用（清单见 03 与 06）。

## 9.4 关键坑（可复现）

1. FastAPI 0.168.4 的 `app.routes` 只暴露 7 条顶层 Route 与若干 `_IncludedRouter`（无 path/methods），枚举接口**必须**读 `app.openapi()['paths']`。
2. 前端模板路径归一化要处理 `/x/${encodeURIComponent(id)}`、`/x/${id}`、`/x${buildQuery(...)}` 三种形态，只按一种处理会把"前端调用未注册"虚高到 97 条。
3. `pytest` 与 `vitest` 并行（或 vitest 与 Python 脚本同时跑）会 `Failed to start forks worker`，必须串行；vitest 全量约 530s、pytest 约 290s、build 约 28s，均超过单次命令 300s 上限，需后台 + 日志轮询。
4. **重复路由会静默覆盖**：`router/index.tsx` 里原有的 `<Route path="app-factory" element={<TestApplicationFactoryPage />} />` 与新加的 `app-factory → CarrierCenterPage` 同路径，React Router 取先声明者，结果 `/app-factory` 仍渲染旧页（浏览器实测 heading 为「Test Application Factory · 测试应用工厂」）。已删除旧路由与其 lazy import；`/app-factory` 现在真实渲染五步向导。**新增路由后必须扫一遍重复 path**（`Select-String ... Group-Object` 一行即可）。
5. **后端改完必须重启再截图**：`/redteam/info/capabilities/application` 在旧进程里仍返回 `field_count=5`、无 `platform_profiles`，页面对应位置显示「后端没有返回平台档案」。重启 uvicorn 后同一接口返回 `field_count=10 / platform_profiles=3`，总览 `fields_total=77`。

## 9.5 本批测试与构建（真实执行）

| 项 | 结果 |
|---|---|
| `npx tsc --noEmit` | exit 0 |
| `npm run build` | **27.61s** 成功，产出 `dist/` |
| `npx vitest run` | **12 files / 81 passed / 533.85s**，无 unhandled error（`p5_vitest2.log`；新增 `frontendIa.test.tsx` 13 条）。修掉重复路由后复跑 `p5_vitest3.log`：**80 passed + `auth.test.tsx` 1 个 `Failed to start forks worker`**（原因是复跑期间我同时在重启后端，机器争抢导致 worker 启动超时）；单跑 `src/test/auth.test.tsx` **1 passed / 22.67s** 确认非代码问题。**结论：81 条测试全部真实通过，但全量"一次跑绿"需要机器空闲，不能边跑测试边做别的重活。** |
| `pytest backend\tests -q` | **332 passed / 292.99s**（`p5_pytest.log`） |
| 浏览器验收 | 14 张页面截图，见 9.7；截图过程真实修掉 2 个缺陷（重复路由、后端未重启） |

## 9.6 本批明确没做

- 没有做页面物理迁移到 `app/ workspaces/ observer/ shared/` 目标目录（先稳结构再搬迁，纪律写在 `docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md` 第 12 章）。
- 蓝方 8 个区域只有窗口，**没有任何蓝方业务表与接口**；`verification` 页的"不可判定（缺蓝方数据）"是真实结论，不是占位文案。
- 载体中心不生成 HTML 文件、不发链接、不建 `carriers/carrier_visits/carrier_consents/test_sessions` 表；8 条载体接口只在 `06` 登记为预留，**未注册进 FastAPI**。
- 预留接口未接入 CI 校验（生成脚本可复跑，但未加进流水线）。
- 2026-12-25 TASK-AUTH-001 批次已把三个生成脚本从仓库根迁到 `scripts/audit/`（`gen_api_inventory.py` / `gen_api_docs.py` / `gen_database_schema_doc.py`），中间文件改为 `docs/api/api_inventory_source.json`，根目录 `tmp_*`、`p6_*`、`p2e_*` 已清理；`p1_*` / `p3_*` / `p5_*` 运行日志仍留在根目录（被 `.gitignore` 的 `*.log` 忽略，作为历史证据保留）。
- Git 仍未提交（按用户要求本轮不 commit / 不 push）。

## 9.7 浏览器验收截图（2026-12-25，真实 token）

以超级管理员 `yeling` 的真实 JWT 注入 `art_auth_session` 后逐页截图（Playwright，`fullPage`），全部落在 `docs/acceptance/`：

| 截图 | 实测内容 |
|---|---|
| `control-overview-20261225.png` | `/control/overview` 全局总览（登录后默认落地页） |
| `redteam-overview-20261225.png` | `/redteam/overview` 红方工作台总览 |
| `redteam-info-directory-20261225.png` | 信息获取能力总览：12 类 / **77 字段位** |
| `info-capability-application-20261225.png` | I09 详情：10 字段位 + 三平台档案（均「未构建」） |
| `redteam-software-library-20261225.png` | 跨平台软件档案页（三平台共用一套字段） |
| `carrier-center-wizard-20261225.png` | 载体中心五步向导：项目 `ACC-CONSOLE-001` / 靶场目标 `RNG-20C0BA7FD6` 真实数据，目标连通状态 `UNREACHABLE` |
| `carrier-html-preview-20261225.png` | HTML 预览：12 类授权项 + 六态（未选择/已选择/用户已确认/系统权限待处理/系统权限拒绝/测试可用）+ 逐项结果 |
| `carrier-records-20261225.png` | 载体记录 14 字段 / 四组状态 |
| `carrier-sessions-20261225.png` | 会话监控五环节「未回传」 |
| `blueteam-alerts-20261225.png` | 蓝方告警中心窗口，统计位 `—` |
| `blueteam-verification-20261225.png` | 防御验证报告：台账总数真实、结论「不可判定」 |
| `observer-five-tabs-20261225.png` | 观察方五页签总览 |
| `observer-blue-tab-20261225.png` | 观察方「蓝方」：无任何可观察数据，结论「不可判定」 |
| `observer-correlation-tab-20261225.png` | 观察方「红蓝关联」：缺蓝方数据时不可判定 |

截图过程发现并修掉两个真实缺陷（见 9.4 第 4、5 条）：`/app-factory` 重复路由遮住新页面、后端未重启导致 I09 少 5 个字段位；修复后已重截 `carrier-*`、`redteam-software-library`、`info-capability-application`、`redteam-info-directory`。

## 10. TASK-AUTH-001：四身份 RBAC + 项目级对象隔离（2026-12-25 第五批）

### 10.1 目标与边界

把 superadmin / redteam / blueteam / observer 四身份真正落到后端，启用 RBAC（`roles` / `permissions` / `user_roles` / 新增 `role_permissions` / `project_memberships`），并以项目为边界实现对象级隔离，修掉 `06` 里的 GAP-01。

**本轮明确不碰**：前端 UI、蓝方业务、载体中心、靶场执行逻辑；不许删表/清库让迁移通过；不许删旧测试。

### 10.2 数据库（迁移 0024，已在真实库执行）

| 项 | 实测 |
|---|---|
| head | `0024_auth_rbac_project_scope`（down_revision `0023_info_capability`） |
| 升级前备份 | `test_database.db.bak-20261225160702` |
| 表数 | **46**（新增 `role_permissions`、`project_memberships`；`roles` 加 `code` + `scope`） |
| 种子 | roles **4** / permissions **44** / role_permissions **88** / user_roles **2**（`dev-admin`、`yeling` → superadmin）/ project_memberships **0** |
| 兼容 | 只把 `is_superuser=1` 映射为 superadmin，不给 operator/observer 建任何成员关系（不伪造数据） |
| 回滚 | 副本库实测 `0024 → 0023`：两张表消失、`users` 行保留；再 `upgrade` 恢复且不重复（4/44/88） |

### 10.3 权限矩阵（`backend/core/rbac_catalog.py` 为唯一事实源）

| 角色 | scope | 权限数 | 说明 |
|---|---|---|---|
| superadmin | GLOBAL | 44 | 全部权限码 |
| redteam | PROJECT | 18 | 含 `execution.run`、设备与信息能力写 |
| blueteam | PROJECT | 13 | 只读任务/执行 + 蓝方读 |
| observer | PROJECT | 13 | **无任何 `.write`**、无 `execution.run`、无 `task.create/update/approve` |

旧 `role='admin'`（非 superuser）走 `LEGACY_ADMIN_PERMISSIONS` 兼容：保留管理范围，但**不含** `user.manage` / `role.*` / `permission.manage` / `project.create` / `project.manage_members`。

### 10.4 隔离口径（三层）

1. **中间件**（`backend/main.py`）：观察方写方法一律 403（登录/改密除外）；`RBAC_WRITE_PREFIXES` 之外不动。
2. **权限码**：每个端点在 `authz.require(code, campaign_id)` 处判权，无成员关系 → 列表 **403**（不是空数组）；有成员但缺权限 → 403。
3. **对象级**：按业务编号或 UUID 解析对象 → 不属于授权范围统一 **404 `对象不存在或无权访问`**（两种标识 detail 相同，防枚举）；SQL 阶段用 `scope_query` 过滤，不靠取回后再筛。

### 10.5 测试（真实执行）

| 项 | 结果 |
|---|---|
| 专项 `backend\tests\test_authz_rbac_isolation.py` | **28 passed**（约 76s） |
| 后端全量 `pytest backend\tests -q` | **360 passed / 352.97s / exit 0**（较 332 基线 +28） |
| 监控自测 `development-monitor` | **48 passed / 8.92s**（含验收矩阵解析） |
| 迁移回滚重放 | 专项用例内实测（副本库，不动真实库） |

覆盖要点：超管全局、红/蓝/观察按项目读、双身份按项目生效、跨项目读/写 404、`environment_id` 篡改 422/404、传别人 `project_id` 不扩大、无成员 403、observer 五种写 403、普通成员调 `/admin/members` 403、分配 superadmin 422、停用成员立即失效、分配幂等与物理删除、`/admin/roles` 矩阵断言、靶场总览/台账/信息能力计数不泄漏、越权与成员变更留审计。

### 10.6 接口与启动实测

- OpenAPI：**145 paths / 173 operations / 0 重复**；admin 前缀 14 ops（新增 `GET /admin/roles`、`GET|POST /admin/members`、`PATCH|DELETE /admin/members/{id}`）。
- 启动自检日志：`[startup] database schema revision verified: 0024_auth_rbac_project_scope`；快照 `discovered=173 / inserted=5 / updated=7 / active=173`。

### 10.7 四段状态（口径见验收矩阵第 5 节）

| 能力 | CODE_ONLY | CONFIGURED | TESTED | PRODUCTION_ACCEPTED |
|---|---|---|---|---|
| 四身份 + RBAC 表与矩阵 | 已 | 已（真实库 0024 + 种子） | 已（28 专项 + 全量 360） | **未做**（真实项目成员仍为 0 行） |
| 项目级对象隔离 | 已 | 已 | 已 | **未做** |
| 管理员成员/角色管理 API | 已 | 已 | 已 | **未做**（前端无入口，按本轮边界不改前端） |

### 10.8 遗留（需拍板，不在本轮自行决定）

1. `/analysis` `/crawler` `/content` `/egress` `/laboratories` 的表没有 `project_id`，当前仍按全局可见，未做项目隔离。
2. `/developer-center` 的调用/审计**计数**是否按项目过滤未定。
3. 旧 `operator` / `observer` 账号（`yeling-view`、`yeling-user`、`dev-observer`）严格模式下看不到任何项目数据；是否为其补真实成员关系涉及写业务数据，待确认。
4. 前端缺"项目成员/角色"管理界面。

---

## 11. TASK-AUTH-002：五组模块项目隔离 + 开发中心权限联动 + 前端成员管理（2026-12-25 第六批）

### 11.1 目标与边界

在 TASK-AUTH-001（`0024` 四身份 RBAC + 项目级对象隔离）之上补齐三件事，**不重建 RBAC、不另建项目权限机制**：

1. `/analysis`、`/crawler`、`/content`、`/egress`、`/laboratories` 五组模块补齐项目归属与项目级读写隔离（迁移 `0025`）；
2. Developer & Operations Control Center 的全部端点统一走同一个 `AuthzContext` + `rbac_catalog`，并把「全局系统监控」与「项目业务监控」分开；
3. 在既有前端架构里补「项目成员与角色」管理页，只消费既有 `/admin/roles`、`/admin/members` 接口，不建第二套用户系统。

明确没做（边界如实）：不改与任务无关的业务模块、不删 TASK-AUTH-001 任何能力、不给任何存量账号自动分配项目、不 commit / push、不为"源码分析/项目情报/LLM 调用/构建/测试/部署/进程日志"这类仓库里不存在的表与接口伪造端点。

### 11.2 数据库（迁移 0025，已在数据库副本验证后应用到真实库）

| 表 | 新增列 | 说明 |
|---|---|---|
| `analysis_runs` | `project_id` | FK → `test_campaigns.id`，`ON DELETE SET NULL`，可空 + 索引 |
| `crawl_runs` | `project_id` | 同上 |
| `content_jobs` | `project_id` | 同上 |
| `egress_profiles` | `project_id` | 空 = 全局公共出口（所有项目可用）或待归属；有值 = 该项目专属出口 |
| `laboratories` | `project_id` | 空时可经 `environment_id → test_environments.project_id` 推导 |
| `audit_log` | `campaign_id` | 越权拒绝与归属动作可按项目过滤 |

- **不回填**：迁移不写任何 `project_id`，历史 14 条分析 / 5 条采集 / 3 条内容匹配 / 2 条出口 / 1 条实验室全部进入「待归属」，只有全局管理员可见；
- **种子增量**：`permissions` 44 → **46**（新增 `developer.center.read`、`developer.center.project.read`），`role_permissions` 88 → **93**（redteam 19 / blueteam 14 / observer 14 各加一个只读的项目业务监控码）；
- SQLite 坑：Alembic `op.add_column` 带外键会抛 `NotImplementedError: No support for ALTER of constraints`，故 `_add_column_with_fk()` 在 SQLite 上直接 `ALTER TABLE ... ADD COLUMN ... REFERENCES ... ON DELETE SET NULL`；
- 升降级实测（副本库 `%TEMP%`，不动真实库）：`0024 → 0025 → 0024 → 0025` 通过，升后 46/93 且五表 `project_id` 100% 为 `NULL`（数据行数完全不变），降后 44/88 且列与索引消失、行数不变，重放再升仍 46/93；
- 真实库已升级：`python -m backend.db.migrate` → `database upgraded to revision: 0025_project_scope_extensions`（升级前自动备份 `test_database.db.bak-20261225163114`）。

### 11.3 隔离实现（统一走 `backend/core/authz.py`）

| 能力 | 实现 |
|---|---|
| 对象 → 项目解析 | `campaign_of_analysis_run / crawl_run / content_job / egress_profile / laboratory`（实验室支持经环境推导） |
| 对象级校验 | `ensure_analysis_run_access / ensure_crawl_run_access / ensure_content_job_access / ensure_egress_profile_access / ensure_laboratory_access`；不属于任何项目（待归属）只对全局管理员开放；越权统一 **404「对象不存在或无权访问」** 并写 `audit_log`（含 `campaign_id`） |
| 写入归属判定 | `resolve_write_project()`：显式 `project_id` → 校验成员 + 权限码；否则用关联对象推导（如环境自带 `project_id`）；都推不出时全局管理员写「待归属」，项目成员 **422「必须指定项目」** |
| 列表/统计 | SQL 阶段 `ctx.scope_query(...)`（不是取回后再筛）；支持 `?project_id=` 显式过滤，跨项目过滤 404 |

五组模块的权限映射（不新增专属权限码，复用 0024 目录）：

| 模块 | 读 | 写 |
|---|---|---|
| `/analysis`、`/crawler`、`/content` | `workspace.redteam.read` | `workspace.redteam.write` |
| `/egress` | `tool.read` | `tool.manage` |
| `/laboratories`、`/operation-modes` | `range.read` | `range.manage` |

### 11.4 写闸门补齐（本轮实测发现并修复的真实缺陷）

`backend/main.py` 的 `RBAC_WRITE_PREFIXES` 决定"哪些写路径已接入统一鉴权"。五组模块虽然路由层已改造，但前缀没登记 → 有写权限码的项目成员仍被旧闸门以「该写接口尚未接入项目级鉴权」403 拦下（即项目成员永远写不了自己项目的数据）。已补登记：`/api/v1/{analysis,crawler,content,egress,laboratories,operation-modes,admin/project-scope}`。

### 11.5 Developer & Operations Control Center 权限联动

- 7 个全局端点（`/overview`、`/endpoints`、`/endpoints/{id}`、`/endpoints/scan`、`/modules`、`/calls`、`/audit`）从 `get_current_admin_user` 改为 `AuthzContext` + `ctx.require("developer.center.read")`，把 `actor=current_user` 统一换成 `actor=ctx.user`；
- `/audit` 双模：持全局码 → 全量（可按 `campaign_id` 过滤，`scope=system`）；否则要求 `developer.center.project.read` 并强制 `AuditLog.campaign_id.in_(可访问项目)`，返回 `scope=project`；
- 新增 4 个项目业务监控端点（全部按 `campaign_id` 在 SQL 阶段过滤）：
  - `GET /developer-center/project/overview`：11 类真实计数 + `data_sources` 对照 + `not_available`；
  - `GET /developer-center/project/activity`：事件 / 执行 / 审计三类；
  - `GET /developer-center/project/logs`：`severity=all|error|info`，数据源 `task_events`；
  - `GET /developer-center/project/statistics`：任务状态、执行结果、事件分类、按天趋势、审计动作；
- `_require_project_scope()`：全局管理员不传 `campaign_id` → **422**；成员 1 个项目自动定位、多个 → 422 并返回 `accessible` 列表、0 个 → 404；
- 修复：项目总览的 `lab_devices` 原写成 `LabDevices.project_id`（该表没有此列），改为 `lab_devices.environment_id → test_environments.project_id` 子查询；
- 「项目源码分析 / 项目情报 / LLM 调用记录 / 构建任务 / 测试任务 / 部署任务 / 运行日志 / 错误日志」在仓库中**没有表也没有接口**，继续留在 `NOT_IMPLEMENTED`，页面如实标注「未实现」，不返回任何假数字。

### 11.6 待归属历史数据与授权初始化（只输出清单）

新增 3 个管理端点（全部 `require_superadmin`）：

| 端点 | 作用 |
|---|---|
| `GET /admin/project-scope/unassigned` | 五类待归属数据分组 + 最近 50 条 + `derivable_project_hint`（**只作提示，不自动采用**）+ `policy` |
| `POST /admin/project-scope/assign` | 显式归属一条记录，写 `audit_log(action=project_scope.assign, risk=high, campaign_id=项目)`，返回 `previous_project_id` |
| `GET /admin/project-scope/handover` | 项目清单 / 用户清单 / 现有成员关系 / 无项目账号 / 需管理员确认项 + `auto_assignment: False` |

真实库取证（2026-12-25，TestClient + 真实 JWT）：`roles=4`、`members=0`、待归属 `analysis_run=14 / crawl_run=5 / content_job=3 / egress_profile=2 / laboratory=1`、`auto_assignment=False`；`yeling-user`（operator 旧角色）与 `yeling-view`（observer 旧角色）调 `/admin/members`、`/admin/project-scope/unassigned` 均 **403「需要超级管理员权限」**。

### 11.7 前端：项目成员与角色管理（只读现有接口语义）

- 新增页面 `frontend/src/pages/ProjectMembersPage.tsx`，路由 `/access-control/members`，导航挂在「控制中心 → 用户与权限管理」子组（唯一来源 `config/navigation.tsx`），不新建导航体系；
- 页面能力：项目成员列表（账号 / 展示名 / 项目 / 角色 / 状态 / 最近变更）、添加成员、改角色、停用 / 启用、移除、角色权限详情、成员操作记录、待归属数据与显式归属、授权初始化清单；
- **改角色 = 移除旧成员关系 + 按新角色分配**：后端没有"改角色"接口，页面按该语义执行两次真实调用，并在弹窗里写明，不擅自扩展接口语义；
- 全部数据来自真实接口（`/admin/roles`、`/admin/members*`、`/admin/project-scope/*`、`/developer-center/audit`），操作后重新拉取，无静态模拟数据；
- 非超级管理员不隐藏页面，而是展示后端真实 403 文案（`状态 403 · 当前账号没有权限` + `后端返回：需要超级管理员权限`）；
- `services/admin.ts` 新增 7 个封装与 4 个类型（`AdminRoleRow`、`ProjectMemberRow`、`ScopeGroup` 等）。

### 11.8 测试（真实数据库 + 真实 HTTP，未 mock 权限）

| 项 | 结果 |
|---|---|
| 新增专项 `backend\tests\test_project_scope_extensions.py` | **24 passed**（约 71s） |
| RBAC 专项 + 迁移 + 开发中心（`test_authz_rbac_isolation` + `test_migrations` + `test_developer_center`） | **48 passed**（95s，TASK-AUTH-001 的 28 条全保留） |
| 受影响既有模块（egress/content/operation-modes/attack-tools/crawler/developer-center/admin-users/admin-permissions） | **84 passed / 1 failed**，失败项为 `test_admin_users::test_list_users_reports_roles_and_display_names`，原因是该批次命令行把 `test_operation_modes` 排在前面并在共享库留下 `role='operator'` 用户；**按字母序全量不会触发**（见下条全量结果），单文件单跑 6 passed |
| 后端全量 `pytest backend\tests -q`（最终代码状态） | 见 §11.10 |
| 前端 `npx tsc --noEmit` / `npx vitest run` / `npm run build` | exit 0 / **81 passed（12 files）** / **✓ built in 24.23s** |
| 生成器 | `gen_api_inventory.py` → `routes=180 openapi_paths=152 operations=180 tables=46 pages=44` |

新增 24 条覆盖：五组模块读隔离 / 跨项目写隔离 / 统计隔离 / 无成员用户 / observer 写拒绝（含审计）/ 同项目不同角色差异 / 多项目必须指定 campaign / 开发中心项目日志与统计隔离 / 开发中心审计双模 / 全局端点权限 / 成员管理 5 接口往返（幂等、改角色、降权后失效）/ 停用立即失效与恢复 / 待归属流程（不可见 → 非管理员 403 → 管理员归属 → 立即可见 + 审计 → 移出待归属）/ handover 只读 / 迁移 0025 升降级重放。

### 11.9 四段状态

| 能力 | CODE_ONLY | CONFIGURED | TESTED | PRODUCTION_ACCEPTED |
|---|---|---|---|---|
| 五组模块项目隔离（含待归属） | 已 | 已（真实库 0025） | 已（专项 9 条 + 全量） | **未做**（真实库 `project_memberships` 仍 0 行，无真实项目成员走查） |
| 开发中心权限联动（全局 / 项目两层） | 已 | 已 | 已（专项 4 条 + 既有 14 条） | **未做** |
| 待归属清单与显式归属 | 已 | 已 | 已（专项 2 条 + 真实库探针） | **未做**（尚未对真实历史数据执行归属动作） |
| 前端成员管理页 | 已 | 已（已注册路由与导航） | 已（tsc / vitest / build 通过 + 真实库接口契约探针） | **未做**（未在浏览器里以超管账号点击验收：仓库没有 yeling 的密码，无法真实登录） |

### 11.10 明确没做 / 待拍板

1. 真实库 `project_memberships` 仍 0 行（按任务要求只输出清单，不自动授权）；要不要给 `dev-admin` / `dev-observer` / `yeling-user` / `yeling-view` 分配项目，需要管理员在「项目成员与角色」页逐个确认。
2. 五组模块历史数据仍在「待归属」，归属动作需要管理员逐条确认（页面已提供入口，`derivable_project_hint` 只提示不自动采用）。
3. 新增 2 个只读权限码并授给三个项目角色，属"为项目角色新增只读能力"；因真实库无成员关系，目前没有任何账号因此实际获得新数据。
4. `egress` 保留"全局公共出口（`project_id IS NULL`）+ 项目专属出口"双通道，以免打断爬虫 / 内容匹配运行时链路（`services/crawler/fetch.py`、`services/content_match.py` 仍调 `egress.active_proxy(db)`）。
5. 开发中心的 8 类"未实现"能力（源码分析 / 情报 / LLM 调用 / 构建 / 测试 / 部署 / 运行日志 / 错误日志）没有表也没有接口，未伪造。
