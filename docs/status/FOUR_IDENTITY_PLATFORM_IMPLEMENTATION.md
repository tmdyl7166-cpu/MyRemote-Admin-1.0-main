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
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q                    # 期望 312 passed
.\backend\venv\Scripts\python.exe -c "from backend.main import app; print(len(app.openapi()['paths']))"   # 期望 131

cd frontend
npx tsc --noEmit ; npx vitest run ; npm run build                              # 期望 55 passed / built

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
