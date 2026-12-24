# 攻防能力工具链与三级攻防模式（设计定稿 + 落地状态）

> 日期：2026-12-24 　适用仓库：`D:\D\MyRemote-Admin-1.0-main`
> 本文档回答两件事：① 三级模式到底怎么落地、现在落地到哪一步；② 工具链要装什么、按什么顺序装、每步如何验证。
> 所有"已实现"结论都可复核（文件 / 接口 / 迁移号 / 测试名 / 截图路径），"未实现"一律直说，不用占位文档充数。

## 0. 一句话结论

三级模式（L1 普通 / L2 破限 / L3 超限）的**控制器与闸门已经真实落地**：模式切换只能由超级管理员执行，每次切换冻结一条不可变策略版本（`MPV-…`），任务创建时冻结模式与版本，实验室降级后旧任务在执行前被策略引擎拦下；没有可销毁靶场后端时 L3 直接 409 拒绝，恢复验证同样拒绝（不伪造通过）。
**工具链本身尚未接入**：本机实测只装了 Git，Docker / Nmap / ZAP / Syft / Grype / Wazuh 全部缺失，因此本轮不声称任何外部工具已集成。

---

## 1. 对你提出的方案的采纳与修正

| 你的建议 | 处理 | 原因（仓库/本机事实） |
| --- | --- | --- |
| 沿用现有 `policy_engine.py`，不新建并行策略引擎 | **采纳并已实施** | 仓库已有 `backend/services/policy_engine.py`（12 项检查 + 写 `policy_evaluations`）；三级模式闸门以 `task_mode_checks()` 形式挂进该引擎第 9.2 项 |
| 新增 8 个 service 文件 | **部分采纳** | `executor.py` / `policy_engine.py` 已存在；本轮只新增 `operation_modes.py`（模式+实验室+策略版本+闸门）。`findings_service.py`、`defense_event_service.py`、`tool_adapter_service.py` 属下一阶段，避免先建空壳 |
| 新增 10 张表 | **分批采纳** | 已建 4 张：`laboratories`、`mode_policy_versions`、`operation_mode_configs`、`operation_mode_history`。`findings` / `defense_events` / `task_defense_correlations` / `tool_installations` / `tool_execution_records` 未建，等对应能力真实开工时再建，避免"表建了但没有写入方" |
| 三个模式"外观不同但行为相同"要避免 | **采纳并已实施** | 三档在策略里是不同参数集：并发 1/2/4、步骤上限 12/40/80、证据 `summary`/`per_step`/`per_step_full`、防御关联 `optional`/`best_effort`/`required`；L2/L3 额外要求实验室、预算、理由（L3 还要可销毁后端 + 24h 内恢复验证） |
| Wazuh 作为第一个防御系统接入 | **方向采纳，顺序后移** | 本机无 Docker（`Test-Path "C:\Program Files\Docker\Docker\Docker Desktop.exe"` = False），Wazuh 无法起服务；先做连接器契约 + 诚实空态，再谈真实告警 |
| "攻方成功 ≠ 防御失败" | **采纳为硬规则** | 防御关联未接入前，报告与界面一律写 `defense: 未接入`，不允许由攻方结果推断检测/拦截结论 |

---

## 2. 真机工具盘点（2026-12-24 实测）

命令：`Get-Command <tool>` 逐个探测 + 关键安装路径存在性检查。

| 工具 | 用途 | 本机实测 | 结论 |
| --- | --- | --- | --- |
| Python 3.12.10 | 后端 / 策略 / Runner | `backend\venv\Scripts\python.exe` 可用 | 已具备 |
| Node 22 / npm 10.9 | 前端 / 构建 | `node`、`npm` 可用 | 已具备 |
| Git | 版本管理 / CI | `C:\Program Files\Git\cmd\git.exe` | 已安装，但仓库**仍无 `.git/`** |
| Docker Desktop | 靶场 / 工具容器 / 可销毁后端 | `docker` 命令缺失；`C:\Program Files\Docker\Docker\Docker Desktop.exe` 不存在 | **缺失**（L3 的硬前置） |
| Nmap | 授权 IP 资产与端口面 | `nmap` 缺失 | 缺失 |
| OWASP ZAP | Web/API 检查 | `zap`/`zaproxy` 缺失 | 缺失 |
| Syft / Grype | SBOM / 依赖漏洞 | 均缺失 | 缺失 |
| Wazuh | 防御侧监控 | `wazuh-agent` 缺失 | 缺失 |
| WSL | Docker 备选后端 | `C:\Windows\system32\wsl.exe` 存在 | 可用但未安装发行版 |
| Chocolatey | 包管理 | `choco` 缺失 | 缺失（安装工具需手动下载安装包） |

结论：**现在能做的是"适配器契约 + 缺失即阻断"，不是"工具已集成"。**

---

## 3. 三级模式：已实现 vs 未实现

### 3.1 已实现（可复核）

| 能力 | 落点 | 证据 |
| --- | --- | --- |
| 模式定义与参数集 | `backend/services/operation_modes.py` `MODE_POLICIES` | 三档 rank / 并发 / 步骤上限 / 证据策略 / 防御关联 / 前置要求 |
| 实验室登记（一个环境一个实验室） | `POST /api/v1/laboratories` | 实测 `LAB-594B794B`（`ENV-D003D8BE`，loopback，max_mode=2，budget 40/40/2）；重复登记同环境 409 |
| 切换前置检查（11 项） | `evaluate_switch()` | 实测 L3 被拒：`laboratory_max_mode`、`isolation_kind_allowed`、`snapshot_backend_present`、`restore_verified_recent`、`restore_evidence_present` 全部 False |
| 切换 + 冻结策略版本 + 审计 | `POST /api/v1/operation-modes/switch` | 实测 `L1→L2` 200，`MPV-7782D8A8`；`L2→L1` 200，`MPV-4522E97A`；`operation_mode_history` 2 条 |
| 恢复验证（诚实拒绝） | `POST /api/v1/laboratories/{ref}/restore-test` | 实测 409「未登记可销毁后端（snapshot_backend=none）」 |
| 任务冻结模式与版本 | `backend/api/v1/tasks.py` 创建分支 | 实测 `TASK-EC61438D`：`operation_mode=L2`、`mode_policy_version=MPV-7782D8A8`、`laboratory_id` 已写入 |
| 执行前闸门 | `policy_engine.evaluate_task_policy` 第 9.2 项 | 实测降级后提交 `TASK-EC61438D` → 403，`mode_policy_current=False`（任务 MPV-7782D8A8 / 当前 MPV-4522E97A）、`mode_config_matches=False` |
| 超级管理员独占 | `get_current_active_superuser` | 测试：operator 登记实验室 403、观察者切换 403 |
| 前端控制台 | `frontend/src/pages/OperationModesPage.tsx`、路由 `/operation-modes`、导航"治理与系统 / 攻防模式" | 浏览器 dev-admin 实测（截图 `docs/acceptance/operation-modes-20261224.png`）：实验室信息、三档差异、L3 blocker 列表、切换历史与逐条检查 |
| 测试 | `backend/tests/test_operation_modes.py` 7 条；`frontend/src/test/pages.test.tsx` 2 条 | 后端全量 **206 passed**；前端 **22 passed**；`tsc --noEmit` 无输出；`npm run build` 21.11s |

### 3.2 未实现（明确列出，不许当成已完成）

| 缺口 | 影响 | 计划 |
| --- | --- | --- |
| 模式参数**尚未驱动执行器**（并发、步骤上限、证据频率只在策略与界面生效） | L2 的"提高覆盖/复杂度"目前只体现为策略允许范围，没有把 `max_parallel_executions`、`evidence_policy` 真正传给 `executor/execution_runner` | 下一刀：执行器读取任务冻结的 `mode_policy_version` 参数，落地并发闸门与逐步骤证据 |
| 无 L2/L3 专用 Runner / 场景 | 现有 3 个 Runner（web_security / authz / data_integrity）都是 L1 级检查 | 随工具适配器一起接：ZAP 场景、压测场景、多阶段仿真场景 |
| 可销毁靶场与恢复验证 | L3 无法进入 | 装 Docker → 起 Juice Shop/WebGoat → 登记 `snapshot_backend=docker` + 快照标识 → 真实 `docker run/stop` 恢复验证 |
| 防御侧事件、关联、对照报告 | 报告只有攻方视角 | 连接器 + `defense_events` + `task_defense_correlations`（下节契约） |
| 工具安装登记与试跑 | 无法知道本机工具是否可用 | `tool_installations` + `tool_adapter_service`（探测 `shutil.which`，缺失即 `not_installed`） |

---

## 4. 数据模型（已建）

| 表 | 关键字段 | 写入方 |
| --- | --- | --- |
| `laboratories` | `laboratory_id`、`environment_id`、`isolation_kind`、`max_mode`、`snapshot_backend`、`snapshot_reference`、`restore_verified_at/by`、`restore_evidence`、`budget`、`status` | `POST /laboratories`、`POST /laboratories/{ref}/restore-test` |
| `mode_policy_versions` | `version`(MPV-)、`mode`、`policy`(JSON)、`policy_hash` | `switch_mode()` 每次切换 |
| `operation_mode_configs` | `laboratory_id`(唯一)、`current_mode`、`policy_version`、`mode_since`、`reason`、`updated_by` | `switch_mode()` |
| `operation_mode_history` | `history_id`(OMH-)、`from_mode`、`to_mode`、`reason`、`actor_id/name`、`policy_version`、`checks` | 同上 |
| `test_tasks`（新增列） | `laboratory_id`、`operation_mode`、`mode_policy_version` | 任务创建时冻结 |

迁移：`backend/alembic/versions/0013_operation_modes.py`（幂等建表 + 加列 + 索引；降级先删索引再删列）。库中现为 **27 张表**，head `0013_operation_modes`。

---

## 5. 闸门规则（真实执行，不是文案）

### 5.1 切换时（`evaluate_switch`）

| 检查名 | L1 | L2 | L3 |
| --- | --- | --- | --- |
| `actor_is_superuser` | 必过 | 必过 | 必过 |
| `laboratory_present` / `laboratory_active` | 必过 | 必过 | 必过 |
| `environment_ready`（active + 隔离已验证 + 最近检查 passed） | 必过 | 必过 | 必过 |
| `laboratory_max_mode` | ≥1 | ≥2 | =3 |
| `isolation_kind_allowed` | 任意 | 任意 | 仅 container / isolated_network / vm |
| `budget_declared`（`max_requests_per_task` + `max_steps`） | 不要求 | 必过 | 必过 |
| `reason_provided`（≥8 字符） | 不要求 | 必过 | 必过 |
| `snapshot_backend_present`（docker/vm + 快照标识） | 不要求 | 不要求 | 必过 |
| `restore_verified_recent`（24h 内） | 不要求 | 不要求 | 必过 |
| `restore_evidence_present`（`restored=true`） | 不要求 | 不要求 | 必过 |

### 5.2 任务执行前（`task_mode_checks`）

| 检查 | 规则 |
| --- | --- |
| `operation_mode` | 历史任务（NULL）按 L1 放行，不打断既有链路 |
| `mode_laboratory_binding` | L2/L3 必须绑定 active 且与任务环境一致的实验室 |
| `mode_laboratory_capacity` | 任务模式 ≤ 实验室 `max_mode` |
| `mode_policy_current` | 任务冻结的 `MPV-` 必须等于实验室当前 `MPV-`，否则「模式已切换，需重新创建或重新审批」 |
| `mode_config_matches` | L2/L3 任务模式必须等于实验室当前模式 |
| `mode_restore_verified` | L3 额外要求 24h 内恢复验证 |

---

## 6. 防御侧接入契约（未实现，先定契约）

目标：把 Wazuh / Webhook / 日志源的真实事件与攻方任务关联，输出「发现什么 / 检测到什么 / 拦住了什么 / 漏了什么 / 恢复是否成功」。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `task_id` | str | 对应攻方任务 |
| `laboratory_id` | str | 对应实验室 |
| `operation_mode` | str | L1/L2/L3（取自任务冻结值） |
| `source_event_id` | str | 防御侧原始事件 ID（Wazuh `rule.id` + `alert.id`） |
| `event_type` | enum | `detect` / `alert` / `block` / `isolate` |
| `detection_status` | enum | `detected` / `not_detected` / `unknown` |
| `blocking_status` | enum | `blocked` / `not_blocked` / `unknown` |
| `event_timestamp` | datetime | 防御事件时间（不是采集时间） |
| `correlation_confidence` | float 0–1 | 依据：同主机、时间窗、目标端口、行为签名 |
| `evidence_hash` | str | 原始事件载荷 SHA-256 |
| `connector_status` | enum | `healthy` / `degraded` / `unreachable` |
| `connector_lag_seconds` | int | 采集延迟；超阈值时不允许输出 `not_detected` |

硬规则：
1. **无事件 ≠ 未检测**：连接器不健康或延迟超阈值时，`detection_status` 只能是 `unknown`，并写入 `limitations`。
2. **攻方成功 ≠ 防御失败**：攻方 `EXECUTED` 不推导 `detection_status`；必须来自真实防御事件。
3. 关联必须可回溯：每条关联记录保存 `source_event_id` + `evidence_hash` + 关联依据。

## 7. 工具适配器契约（未实现，先定契约）

```text
tool_installations      tool_key / binary / version / detected_at / status(installed|not_installed|incompatible) / probe_command / probe_output_hash
tool_execution_records  execution_id / tool_key / argv(脱敏) / started_at / finished_at / exit_code / stdout_hash / stderr_hash / findings_count / mode
```

适配器只做三件事：探测（`shutil.which` + `--version` 解析）、受控调用（超时、输出上限、参数白名单）、结果归一化（写统一发现模型）。**不做**：shell 拼接、任意参数透传、无预算运行。

---

## 8. 安装与验证顺序（每条都要有真实命令与结果）

| 步骤 | 动作 | 验证命令 | 通过标准 |
| --- | --- | --- | --- |
| 1 | 装 Docker Desktop（WSL2 后端） | `docker version` | 客户端与服务端版本都能打印 |
| 2 | 起隔离靶场网络 | `docker network create artlab-isolated` | `docker network ls` 出现该网络 |
| 3 | 起 Juice Shop / WebGoat | `docker run -d --network artlab-isolated --name artlab-juice bkimminich/juice-shop` | `docker ps` 显示 running，容器内端口可达 |
| 4 | 登记实验室为 `snapshot_backend=docker` + 快照标识 | `POST /laboratories`（或更新） | `GET /operation-modes` 中 L3 的 `snapshot_backend_present` 变为 True |
| 5 | 真实恢复验证 | `POST /laboratories/{ref}/restore-test` | 200；`restore_evidence.restored=true`；L3 `restore_verified_recent` 通过 |
| 6 | 装 Nmap | `nmap --version` | 打印版本；适配器探测返回 `installed` |
| 7 | 装 ZAP（headless） | `zap.sh -version` 或 `zaproxy -version` | 打印版本；能被自动化计划调用 |
| 8 | 装 Syft / Grype | `syft version`、`grype version` | 各自打印版本 |
| 9 | 装 Wazuh（单节点 docker-compose） | `curl -k https://127.0.0.1:55000` | API 可达；连接器 `healthy` |
| 10 | 端到端：L2 跑 ZAP 场景 + Wazuh 关联 | 任务 → 执行 → 报告 | 报告出现「检测/拦截/未知」三元状态字段 |

> 每一步失败都必须在文档记录真实报错，不允许写"已完成"。当前第 1 步即失败（Docker 未安装）。

---

## 9. 验收标准（本阶段）

1. 非超级管理员不能切换模式、不能登记实验室（已通过测试）。
2. 每次切换产生唯一 `MPV-` 且 `policy_hash` 与策略内容一致（已通过测试）。
3. 切换必须留审计：`from/to/reason/actor/checks` 齐全（已通过测试 + 真机 2 条历史）。
4. 任务创建冻结模式与版本，降级后旧任务被拒（真机实测 403）。
5. L3 在无可销毁后端时被拒，且拒绝原因逐项可见（真机 409 + 5 项失败）。
6. 恢复验证不得伪造（真机 409）。
7. 观察者只读（前端按钮禁用 + 后端 403）。
8. 缺失工具必须显式 `not_installed`，不得默认可用（待工具适配器落地）。

## 10. 风险与停止条件

| 风险 | 处理 |
| --- | --- |
| 把 L2/L3 当成"加权限跑得更猛" | 模式只放大强度/覆盖/复杂度；授权、目标登记、范围校验、人工审批四项在模式之外独立校验，任何模式都不能跳过 |
| L3 打穿到宿主或家庭网络 | 要求 `isolation_kind ∈ {container, isolated_network, vm}` + 可销毁后端 + 24h 恢复验证；loopback 环境一律不允许 L3 |
| 防御侧"没报警"被当成"没检测" | 连接器健康度与延迟进入判定；不健康只能 `unknown` |
| 工具装了但没纳管 | 未登记的二进制不允许被任务调用（下一阶段由 `tool_installations` 强制） |
| 模式切换过于频繁导致审计噪音 | 每次切换都留历史；同一实验室同日多次切换在控制台按时间倒序可见（后续可加变更窗口） |

## 11. 本阶段命令速查

```powershell
# 迁移与校验
.\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify   # 期望 head = 0013_operation_modes

# 后端 / 前端回归
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q       # 期望 206 passed
cd frontend; npx tsc --noEmit; npm run test:ci; npm run build      # 期望 22 passed

# 控制器真机验证
GET  /api/v1/operation-modes
POST /api/v1/operation-modes/switch            {"laboratory":"LAB-…","mode":"L2","reason":"…"}
POST /api/v1/laboratories/LAB-…/restore-test   # 无 Docker 时 409 是正确结果
```
