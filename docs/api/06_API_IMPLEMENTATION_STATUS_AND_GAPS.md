# 06 · API 实现状态与差距清单

> 判定口径：**代码里注册了接口 ≠ 功能完成**。本文按 `IMPLEMENTED / PARTIAL / INTERFACE_ONLY / CODE_ONLY / NOT_IMPLEMENTED / BLOCKED` 分级，证据来自路由注册、前端调用、数据库行数与真机实测。
> 时点：2026-12-25（TASK-AUTH-002 之后），`0025_project_scope_extensions`，46 表 / 180 操作 / 152 路径。

## 1. 当前一致性核对（代码生成，可直接复现）

| 检查项 | 结果 | 说明 |
| --- | --- | --- |
| 前端调用但后端未注册 | **0** | `frontend/src/services/*.ts` 中的每条路径都能在 OpenAPI 中找到；有新增漏注册会立刻在 `03` 里暴露 |
| 页面有服务调用 | 32 / 44 个页面 | 其余 12 个是纯结构预览或静态说明页（`gen_api_docs.py` → `44 pages, missing 0, uncalled 35, no-service pages 12`） |
| 后端注册但服务层未静态引用 | 35 条 | 见第 2 节分类，多为设备代理、下载、凭据与 CLI 用途，**不是缺陷** |
| OpenAPI 路径 / 操作 | 152 / 180 | 启动快照 `api_endpoints` 180 行（0025 新增 4 条开发中心项目监控 + 3 条项目范围管理） |
| 真实调用记录 | `api_calls` 1832 行 | 证明"被调用过"，不证明业务完成 |

## 2. 31 条服务层未引用接口的分类

| 类别 | 接口 | 用途 | 结论 |
| --- | --- | --- | --- |
| 设备代理（非浏览器） | `POST /redteam/devices/{ref}/heartbeat`、`GET .../tasks`、`POST .../tasks/pull`、`POST .../tasks/{task_ref}/complete`、`GET /redteam/portal/detect`、`GET /redteam/portal/download/{os_family}` | Windows 代理上报心跳、拉任务、回报结果、探测下载中心 | 设计如此：代理不走 Web UI |
| 凭据引用 | `GET/POST /credentials`、`GET /credentials/{ref}`、`/availability`、`/enable`、`/disable`、`/rotate` | 只存引用与掩码 | 前端暂无凭据管理页（有意留空，避免误操作） |
| 环境连接 | `POST /environments/{id}/connect-test`、`POST/DELETE /environments/{id}/credential` | 环境连通与凭据挂载 | 当前由 CLI/测试脚本使用 |
| 授权写入 | `GET/POST /projects/{id}/authorization`、`POST .../revoke` | 项目授权范围维护 | 页面只读展示；写路径未在前端开放 |
| 下载 | `GET /evidence/{ref}/download`、`GET /reports/{ref}/download` | 证据与报告下载 | 页面用 service 里的 `downloadEvidence` 走 `fetch`，未计入静态匹配 |
| 账号 | `POST /auth/register`、`POST /auth/change-password` | 注册与改密 | 注册默认关闭，改密在登录页使用 |
| 工具/能力细节 | `GET /capabilities/{key}`、`GET /tools/imports/{ref}`、`GET /tasks/{ref}/steps`、`POST /tasks/{ref}/execute-async` | 详情与异步执行 | 由详情页按需调用，静态匹配未覆盖 |
| 健康 | `/health`、`/api/v1/health`、`/api/v1/status` | 存活与版本 | 由启动脚本与监控使用 |

## 3. 已实现（有真实业务链路 + 真实数据）

| 能力 | 关键接口 | 证据 |
| --- | --- | --- |
| 登录与身份 | `/auth/login`、`/auth/me` | `users` 5 行；JWT 实测可登录 |
| 只读闸门 | 中间件 | 观察用户写操作 403（有截图 `docs/acceptance/readonly-no-permission-20261224.png`） |
| 项目管理 | `/projects` CRUD | `test_campaigns` 1 行（`ACC-CONSOLE-001`） |
| 任务与审批 | `/tasks*`、审批 | `test_tasks` 3 / `task_approvals` 4 / `task_steps` 8 |
| 工具台账与探测 | `/attack-tools`、`/attack-tools/detect` | `attack_tools` 32，真实探测状态 |
| 能力目录与调用 | `/capabilities`、`/{key}/invoke` | `capability_catalog` 17 |
| 目标分析与采集 | `/analysis`、`/crawler`、`/content` | `analysis_runs` 14 / `crawl_runs` 5 / `content_matches` 10 |
| 出口配置 | `/egress/*` | `egress_profiles` 2 |
| 证据与报告 | `/evidence`、`/reports` | `evidence_records` 4 / `reports` 1，SHA-256 校验可复算 |
| 设备测试（同意优先，合成样本） | `/redteam/devices*`、`/consent*`、`/tasks*` | `lab_devices` 1 / `lab_consents` 2 / `lab_tasks` 2 / `lab_events` 11 |
| 红方活动台账 | `/redteam/activity-ledger` | 六态口径，真实活动可查 |
| 信息获取目录 | `/redteam/info/capabilities`、`/{key}`、`/records` | 12 类 / 77 字段位 / 记录 0 行 |
| 远程靶场 | `/range/*` | `range_targets` 2 / `range_checks` 2，四阶段检查实测（43ms / 2049ms / WinError 10061） |
| 平台结构与 API 矩阵 | `/platform/*`、`/developer-center/*` | 59 模块 / 168 端点 / 1459 调用 |
| 攻防模式 | `/operation-modes/*` | 策略版本 2 / 判定 14 |

## 4. 部分实现（PARTIAL）——必须写清"缺哪一段"

| 能力 | 已有 | 缺什么 |
| --- | --- | --- |
| 红方信息获取 | 12 类目录、字段位、九态、结果位表 | **没有任何采集器**：`info_capability_records` 0 行；I04/I09/I11/I12 仍 `NOT_DEVELOPED` |
| 远程靶场 | 目标登记、连通检查、授权判定（只读） | 独立执行节点、任务调度、目标侧日志采集、自动批准写路径 |
| 设备测试 | 设备登记、心跳、同意范围、合成样本任务 | 只有 Windows 代理源码；无 Android/iOS 代理；无安装包 |
| 蓝方工作区 | 8 个页面窗口 + 红蓝对照页 | **没有任何蓝方业务表**：资产/日志/告警/事件/规则/响应/验证全部无数据 |
| 观察方 | 全局只读视图（项目/红方/信息/蓝方/关联/证据） | 蓝方数据为空 → 一切防御结论"不可判定" |
| 报告 | 任务报告 + 靶场检查报告导出 | 统一报告模板、跨工作区汇总报告未做 |

## 5. 仅接口位置 / 仅代码（INTERFACE_ONLY / CODE_ONLY）

| 对象 | 现状 | 不允许写成 |
| --- | --- | --- |
| `credentials` 表 | 表在、接口在、行数 0 | "凭据中心已完成" |
| `network_evidence` 表 | 表在、无写入方 | "网络证据已采集" |
| `roles` / `user_roles` / `permissions` | 表在、未启用 | "RBAC 已实现"（实际靠 `users.role` + 中间件） |
| `info_capability_records` | 表在、无写入方 | "信息已获取" |
| `laboratories` / `lab_*` | 真实可写，但样本是合成的 | "已采集真实照片/联系人/文件" |
| 四种身份 | 仅前端身份视图 + `platform/catalog.py` 声明 | "后端已按四身份做权限隔离" |

## 6. 未实现（NOT_IMPLEMENTED）——预留接口登记

以下接口**尚未注册**，前端页面已按结构预留。它们不能出现在 `02`，只能在这里登记，等真正实现时再改文档。

### 6.1 测试载体（HTML / APK / IPA / Windows）

| 设计接口 | 方法 | 用途 | 依赖表 |
| --- | --- | --- | --- |
| `/api/v1/carriers` | GET / POST | 载体列表、创建载体 | `carriers`（未建） |
| `/api/v1/carriers/{carrier_ref}` | GET / PATCH | 载体详情、更新有效期 | `carriers` |
| `/api/v1/carriers/{carrier_ref}/publish` | POST | 发布公共链接（短链 + 二维码） | `carriers`、发布服务 |
| `/api/v1/carriers/{carrier_ref}/revoke` | POST | 撤销链接并写台账 | `carriers`、`audit_log` |
| `/api/v1/carriers/{carrier_ref}/visits` | GET | 访问记录 | `carrier_visits`（未建） |
| `/api/v1/carriers/{carrier_ref}/consents` | GET / POST | 逐项授权确认 | `carrier_consents`（未建） |
| `/api/v1/test-sessions` | GET | 测试会话列表 | `test_sessions`（未建） |
| `/api/v1/test-sessions/{test_ref}` | GET | 会话时间线与回传结果 | `test_sessions` |

### 6.2 蓝方八类业务

| 设计接口 | 用途 | 依赖表 |
| --- | --- | --- |
| `/api/v1/blue/assets` | 防御资产台账 | `defense_assets` |
| `/api/v1/blue/sources` | 数据源与接入状态 | `defense_sources` |
| `/api/v1/blue/monitor` | 设备在线、事件流 | 心跳 + `defense_events` |
| `/api/v1/blue/alerts` | 告警列表与详情 | `defense_alerts` |
| `/api/v1/blue/incidents` | 事件调查 | `defense_incidents` |
| `/api/v1/blue/rules` | 检测规则与命中 | `defense_rules` |
| `/api/v1/blue/responses` | 响应处置与回执 | `defense_responses` |
| `/api/v1/blue/verification` | 红蓝对照与验证报告 | 需要红蓝两侧数据 |

### 6.3 靶场与执行

| 设计接口 | 用途 | 依赖 |
| --- | --- | --- |
| `/api/v1/range/nodes` | 执行节点登记、心跳、能力 | `execution_nodes`（未建） |
| `/api/v1/range/collections` | 目标侧采集任务与结果 | 采集器（未实现） |
| `/api/v1/range/reports` | 靶场独立报告（现有仅前端导出 JSON） | 报告服务 |

### 6.4 信息获取结果写入

| 设计接口 | 用途 | 依赖 |
| --- | --- | --- |
| `POST /api/v1/redteam/info/records` | 写入一条结果（必须带 source_type / 授权 / 证据） | 采集器 + 审核流 |

## 7. 已知缺陷与风险（必须修）

| 编号 | 问题 | 影响 | 处理建议 |
| --- | --- | --- | --- |
| GAP-01 | ~~`/platform/*`、`/redteam/activity-ledger`、`/range/*`、`/redteam/info/*` 只按登录过滤，**无对象级隔离**~~ | ~~任一登录用户可读全部项目/目标~~ | **已修复（0024 / TASK-AUTH-001，2026-12-25）**：`backend/core/authz.py` 统一鉴权 + 上述四组接口全部改成 SQL 阶段项目过滤 + 详情统一 404；证据见 `test_authz_rbac_isolation.py`（28 条）与完整回归 360 passed。**状态：TESTED（本机）**；生产环境验收未做 |
| GAP-02 | `POST /range/authorize` 只读、不写审批 | 授权判定结果无法作为审批凭据 | 明确"判定 ≠ 审批"，需要审批时走 `task_approvals` |
| GAP-03 | ~~`roles/user_roles/permissions` 三表未启用~~ | ~~权限模型与表结构不一致，容易误判~~ | **已修复（0024，2026-12-25）**：补 `role_permissions`（88 条关联）与 `project_memberships`，`roles` 增 `code/scope`；四身份走 RBAC，旧 `users.role/permissions` 仅兼容。**状态：TESTED（本机，含迁移回滚重放）**；现库 `project_memberships` 仍 0 行——真实账号的项目角色尚未分配，属人工授权动作，不是代码缺口 |
| GAP-04 | 观察方页面在蓝方无数据时仍需明确"不可判定" | 易被读成"未检测" | 页面强制文案 + 关联页禁止出现"已检测"（已有测试） |
| GAP-05 | `/blueteam/sources` 导航指向 `/blueteam/logs`（复用真实日志状态页） | 路由与区域键不一致，易误解 | 保持复用，但页面标题明确"数据源与日志（真实接入状态）" |
| GAP-06 | 38 个接口的参数化调用静态匹配脆弱 | 文档覆盖率统计会波动 | 生成脚本已归一化；新增 service 请用 `encodeURIComponent` 模板写法 |
| GAP-07 | 前端路由曾出现同路径重复声明（`/app-factory` 同时指向旧 `TestApplicationFactoryPage` 与新 `CarrierCenterPage`），React Router 取先声明者 | 页面看起来"改了但没生效"，验收会被假象误导 | **已于 2026-12-25 修掉**（删除旧路由与 lazy import）；新增路由后必须扫重复 path，浏览器逐页截图确认 heading 与内容一致 |
| GAP-08 | 后端改代码后未重启就验收 | 接口仍返回旧结构（I09 少 5 个字段位、页面显示"后端没有返回平台档案"） | 截图/验收前必须重启 uvicorn 并先 `curl` 关键接口核对字段数 |

## 8. 项目级隔离逐接口状态（0024 / TASK-AUTH-001 实测）

> 分级：**TESTED** = 有自动化用例覆盖并通过；**CODE_ONLY** = 代码已改但没有专项用例；**BY_DESIGN** = 全局数据，本来就不该按项目过滤；**OPEN** = 仍是缺口。

| 前缀（操作数） | 隔离方式 | 状态 | 证据 |
| --- | --- | --- | --- |
| `/projects`(8) | `scope_query` + `ensure_project` + 授权读写按 `project.update/read` | TESTED | `test_redteam_reads_own_project_only`、`test_cross_project_write_is_404` |
| `/tasks`(21) | 列表 SQL 过滤；详情/子资源经 `ensure_task_access`；写端点按 `task.update/approve/execution.run` | TESTED | `test_cross_project_task_read_is_404`、`test_same_user_different_role_per_project` |
| `/environments`(14) | 列表 SQL 过滤；`ensure_environment_access`；凭据挂载校验父子同项目 | TESTED | `test_task_ref_tampering_on_relation_fields`、完整回归 |
| `/credentials`(7) | 列表 SQL 过滤；`ensure_credential_access`；写按 `credential.manage` | TESTED | `test_cross_project_range_and_credentials_is_404` |
| `/reports`(3) | `project_id IN scope OR task_id IN (scope 内任务)`；详情/下载 404 | TESTED | `test_report_and_evidence_lists_are_scoped` |
| `/evidence`(4) | 经 `task_id → test_tasks.campaign_id` 过滤；无归属仅超管 | TESTED | 同上 |
| `/events`(2) | `campaign_id IN scope OR task_id IN (scope)` | TESTED | `test_campaign_id_filter_cannot_widen_scope` |
| `/range`(10) | 目标列表 SQL 过滤 + `total` 同条件；总览/观察摘要按 `campaign_ids`；写 `range.manage` | TESTED | `test_range_overview_counts_are_scoped` |
| `/redteam`(19) | 设备按 环境→项目 过滤；设备详情/授权/任务走 `ensure_device_access`；`/events` 按设备集合；`/activity-ledger` 按 `campaign_ids` | TESTED | `test_activity_ledger_is_scoped`、`test_observer_can_read_authorized_scope` |
| `/redteam/info`(3) | 记录与统计按 `project_id IN scope`；`project_id IS NULL` 不对普通用户计数 | TESTED | `test_info_capability_counts_are_scoped` |
| `/platform`(4) | 目录登录可读，但 `rows`/行数仅全局管理员；审批策略预览带 `project_id` 时先校验 | CODE_ONLY | 仅回归通过，无专项用例 |
| `/admin`(14) | `dashboard/system/limits` 保持旧 admin 口径（全局计数）；`members/roles` 仅超管，分配 scope 校验 + 审计 | TESTED | `test_member_cannot_assign_roles_or_escalate`、`test_assign_and_remove_member_real_flow` |
| `/auth`(4)、`/health`、`/status` | 与项目无关 | BY_DESIGN | — |
| `/capabilities`(4)、`/scenarios`(5)、`/tools`(9)、`/attack-tools`(3) | 全局能力/场景/工具目录 | BY_DESIGN | 目录不含项目业务数据 |
| `/analysis`(6) | 迁移 `0025` 加 `project_id`；列表 SQL 过滤（`scope_query` 或 `?project_id=`）；创建走 `ensure_environment_access` + `resolve_write_project`；详情/解读走 `ensure_analysis_run_access`；写 `workspace.redteam.write` | TESTED | `test_analysis_runs_are_project_scoped`、`test_cross_project_analysis_run_is_404` |
| `/crawler`(6) | 同上（`crawl_runs.project_id`）；写 `workspace.redteam.write` | TESTED | `test_crawler_runs_are_project_scoped`、`test_cross_project_write_is_rejected` |
| `/content`(6) | 同上（`content_jobs.project_id`）；`preview` 不落库但同样校验项目成员 | TESTED | `test_content_jobs_are_project_scoped`、`test_cross_project_preview_is_rejected` |
| `/egress`(8) | `egress_profiles.project_id`；列表＝自己项目 + `project_id IS NULL` 全局公共出口；写 `tool.manage`；`/exit-ip` 支持 `project_id` | TESTED | `test_egress_profiles_scope_and_global_items` |
| `/laboratories`(3)、`/operation-modes`(3) | `laboratories.project_id`（空时经 `environment_id → test_environments.project_id` 推导）；写 `range.manage`；`/operation-modes/switch` 仍仅超管（全局模式配置 BY_DESIGN） | TESTED | `test_laboratory_inherits_environment_project` |
| `/developer-center`(11) | 全局 7 条 `developer.center.read`；新增 4 条 `/project/{overview,activity,logs,statistics}` 按 `campaign_id` 在 SQL 阶段过滤；`/audit` 双模（`scope=system` / `scope=project`） | TESTED | `test_developer_center_project_logs_are_scoped`、`test_developer_center_audit_dual_scope`、`test_global_developer_center_endpoints_reject_project_role` |
| `/admin/project-scope`(3) | 待归属清单 / 显式归属 / 授权初始化清单，全部 `require_superadmin`，归属动作写 `audit_log(project_scope.assign)` | TESTED | `test_unassigned_records_flow_and_assignment_audit`、`test_handover_is_read_only` |
| `/projects/{id}/profile`(2)、`/projects/{id}/source-scans`(3) | PI-001（0026）：读复用 `project.read`、写用 `developer.center.project.manage`；全部 `ctx.ensure_project()`，非成员 404；`credential_ref` 只存短引用且不回显；响应内置 6 项 `implemented` + 6 项 `NOT_IMPLEMENTED` 能力清单 | TESTED | `test_project_profile.py`（44 条）、`scripts/audit/probe_pi001_api.py`（26/26 PASS） |

## 9. 遗留（本轮未做，必须写明）

1. 五组模块的历史数据（analysis 14 / crawl 5 / content 3 / egress 2 / laboratory 1）**仍在待归属**：迁移不回填、不猜归属，需管理员在 `/access-control/members`（或 `POST /admin/project-scope/assign`）逐条确认。
2. 现库 `project_memberships` 为 0 行：`yeling-view`、`yeling-user`、`dev-observer` 这些旧账号在严格模式下看不到任何项目数据，需要管理员显式分配（有意的安全默认，不是缺陷）。`GET /admin/project-scope/handover` 已输出「需管理员确认的账号 × 项目」清单，`auto_assignment=false`。
3. `egress` 保留"全局公共出口（`project_id IS NULL`）+ 项目专属出口"双通道，因为爬虫（`services/crawler/fetch.py`）与内容匹配（`services/content_match.py`）运行时仍调 `egress.active_proxy(db)`；改成纯项目化会打断既有执行链路，需单独评估。
4. 开发中心 8 类能力里，**源码分析与项目情报已落地只读 MVP**（TASK-PI-001 / 迁移 0026：`project_profiles` + `project_source_scans` + 5 条接口 + `/projects/:id` 页面，只读 Git 与静态扫描，不执行仓库代码）；**LLM 调用 / 构建 / 测试调度 / 部署 / 运行日志 / 错误日志 / 定时任务仍 `NOT_IMPLEMENTED`**，无表无接口，未伪造。
5. `analysis_runs` 语义固定为**目标方案分析记录**（输入 HTTP 地址），**不是**源码静态分析记录；源码静态扫描结果只落 `project_source_scans`，两套完成度分开统计（用户已拍板，未改名、未合并）。
6. 远端仓库（`repo_url`）本轮**只登记不拉取**：要开放必须补来源/目标校验与受控凭据引用，不能把 Git 读取能力变成任意网络访问入口。
7. 前端成员管理页与项目档案页只做到 `tsc` / `vitest` / `build` + 真实接口契约探针；真实库无项目成员、超管 `yeling` 密码未知，**没有浏览器点选验收**。

## 10. 完成度纪律

1. 完成度只能来自 `docs/status/FEATURE_ACCEPTANCE_MATRIX.md`；本文只描述 API 维度状态。
2. 单元测试通过 ≠ 接口可用；接口可用 ≠ 业务完成；业务完成 ≠ 生产验收。
3. 任何"预留接口"在实现前不得出现在 `02`，也不得在前端写成"可执行"。
4. 新增业务表必须同时更新：Alembic 迁移、`04`、`DATABASE_SCHEMA.md`、`FEATURE_ACCEPTANCE_MATRIX.md`。
