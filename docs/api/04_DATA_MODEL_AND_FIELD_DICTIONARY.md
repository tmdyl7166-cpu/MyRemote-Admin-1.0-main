# 04 · 数据模型与字段字典

> 数据事实：`test_database.db` **51 张表**（Alembic 版本 `0029_tool_health_checks`），2026-12-25 实测。表清单与逐列 DDL 由 `scripts/audit/gen_database_schema_doc.py` 从真实库重新生成到 `docs/architecture/DATABASE_SCHEMA.md`；本文回答**对象之间的关系、状态枚举和对外字段口径**，避免同一字段在文档里出现两套定义。
> 数字口径（以本条为准）：51 表 = ORM 49 + `network_evidence` + `alembic_version`；`permissions` **49**、`role_permissions` **100**（0028 新增 `finding.read` / `finding.manage`，0029 未加权限码）；`attack_tools` 34（0027 补登 `syft` / `grype`）；`findings` / `finding_events` 为 0028 新增，`tool_health_checks` 为 0029 新增。

## 1. 核心业务对象与表

| 业务对象 | 主要表 | 现状 | 说明 |
| --- | --- | --- | --- |
| 用户与权限 | `users`(5)、`roles`(4)、`user_roles`(2)、`permissions`(**49**)、`role_permissions`(**100**)、`project_memberships`(0) | 已启用（0024，0026/0028 加码） | RBAC 四表已有关联；项目级身份靠 `project_memberships`（真实库仍 0 行，属人工授权未做）；旧 `users.role/permissions/is_superuser` 仅兼容保留，见 1.1 |
| 项目 | `test_campaigns`(1) | 真实 | `campaign_id`、`name`、`scope`(JSON：targets/allowed_tests) |
| 环境 | `test_environments`(1)、`environment_targets`(4)、`environment_checks`(7) | 真实 | 环境与目标、连通检查 |
| 任务 | `test_tasks`(3)、`task_steps`(8)、`task_executions`(2)、`task_events`(29)、`task_approvals`(4) | 真实 | 任务 → 步骤 → 执行 → 事件；审批独立成表 |
| 工具 | `attack_tools`(34)、`test_tools`(3)、`tool_imports`(1) | 真实 | 台账（探测/安装状态）+ 项目挂载 + 导入分析；0027 补登 `syft`、`grype`（初始 `not_installed`，安装状态由真实 PATH 探测刷新） |
| 能力 | `capability_catalog`(17) | 真实 | `capability_key`、`status`(`available`/`planned`)、`category` |
| 场景 | `attack_scenarios`(8) | 真实 | L1/L2/L3 攻防场景定义 |
| 模式与策略 | `operation_mode_configs`(1)、`operation_mode_history`(2)、`mode_policy_versions`(2)、`policy_evaluations`(14) | 真实 | 策略版本化；判定结果留档 |
| 出口 | `egress_profiles`(2) | 真实 | 代理 / IP 查询 / 证书配置 |
| 凭据 | `credentials`(0) | 已建未用 | 只存引用与掩码，不存明文 |
| 采集与分析 | `crawl_runs`(5)、`analysis_runs`(14)、`content_jobs`(3)、`content_matches`(10) | 真实 | 采集、分析、匹配三类运行记录 |
| 设备测试（同意优先） | `laboratories`(1)、`lab_devices`(1)、`lab_consents`(2)、`lab_tasks`(2)、`lab_events`(11) | 真实 | 设备登记、授权范围、合成样本任务、心跳与事件 |
| 信息获取能力 | `info_capability_records`(0) | 已建未用 | 12 类信息的结果位；没有采集器，因此 0 行 |
| 远程靶场 | `range_targets`(2)、`range_checks`(2) | 真实 | 目标登记、四阶段连通检查（DNS/TCP/TLS/HTTP） |
| 证据 | `evidence_records`(4)、`network_evidence`(0) | 真实 | 证据元数据 + 哈希；`network_evidence` 已建未用 |
| 报告 | `reports`(1) | 真实 | 每次测试一份报告，独立追加 |
| 事件与审计 | `audit_log`(11)、`api_calls`(1832)、`api_endpoints`(173)、`platform_limits`(1) | 真实 | 审计（含 `authz.denied` 越权拒绝、`member.*` 成员分配）、调用观测、接口快照、平台开关 |
| 迁移 | `alembic_version`(1) | 真实 | 当前 `0024_auth_rbac_project_scope` |

**尚未建表的业务**（文档必须写清，不能当成已有数据）：蓝方八类业务 `defense_assets / defense_sources / defense_alerts / defense_incidents / defense_rules / defense_responses`，测试载体 `carriers / carrier_visits / carrier_consents / test_sessions`，执行节点 `execution_nodes`，远程采集 `range_collections`。

### 1.1 身份 / 角色 / 权限 / 项目成员（0024）

四张表的关系（缺一条 RBAC 就不成立）：

```
users ──< user_roles >── roles ──< role_permissions >── permissions
  └──< project_memberships >── roles（只允许 scope='PROJECT'）
        │
        └── campaign_id → test_campaigns.id
```

| 表 | 关键列 | 约束 | 说明 |
| --- | --- | --- | --- |
| `roles` | `id` / `code`(unique) / `name` / `description` / `scope` / `is_system_role` | `code` 唯一索引 | `code` ∈ `superadmin`/`redteam`/`blueteam`/`observer`；`scope` ∈ `GLOBAL`/`PROJECT` |
| `permissions` | `id` / `name` / `codename`(unique) / `description` | `codename` 唯一 | **49 条**，权限码即 `codename`（`task.read`、`role.assign`、`developer.center.project.manage`、`finding.read`、`finding.manage`…） |
| `role_permissions` | `role_id` → `roles.id` / `permission_id` → `permissions.id` / `granted_at` | 复合主键 `(role_id, permission_id)` | 角色→权限唯一事实源；种子来自 `backend/core/rbac_catalog.py` |
| `user_roles` | `user_id` → `users.id` / `role_id` → `roles.id` / `assigned_at` | 复合主键 `(user_id, role_id)` | 全局角色；现库 2 行 = `dev-admin`、`yeling` → `superadmin`（迁移由 `is_superuser=1` 映射） |
| `project_memberships` | `id` / `campaign_id` → `test_campaigns.id` / `user_id` → `users.id` / `role_id` → `roles.id` / `is_active` / `assigned_by` → `users.id` / `created_at` / `updated_at` | `uq_project_membership (campaign_id, user_id, role_id)`；三个索引 | 项目级角色（红/蓝/观察）；`is_active=0` 立即失去该项目访问；同一个用户在同一项目可以有多个不同角色，但不能重复同一角色 |

**鉴权口径（对外必须一致）**

| 判断 | 依据 |
| --- | --- |
| 是否超级管理员 | `users.is_superuser=1`（等价于全局 `superadmin` 角色），可跨项目 |
| 某项目有什么身份 | `project_memberships` 中该 `campaign_id` 且 `is_active=1` 的 `role_id` |
| 有没有某权限 | 角色 → `role_permissions` → `permissions.codename`，**并同时要求项目成员关系有效** |
| 未归属项目的数据（`project_id IS NULL`） | 仅超级管理员可见（如未归属的靶场目标、信息记录） |
| 旧字段 | `users.role`（`admin`/`operator`/`observer`）与 `users.permissions` 不再是授权来源，只保留兼容读与中间件前缀判断 |

## 2. 关键状态枚举

### 2.1 信息获取能力九态（`backend/redteam/info_capability.py::STATUS_TAXONOMY`）

| code | label | 层级 | 含义 |
| --- | --- | --- | --- |
| `NOT_DEVELOPED` | 未开发 | capability | 只有界面规划，没有数据结构，也没有接口位置 |
| `RESERVED` | 已预留 | capability | 已有数据结构或接口位置，但真实数据来源未接入 |
| `CONNECTED` | 已接入 | capability | 已连接真实数据来源，记录由真实执行写入 |
| `TESTABLE` | 可测试 | capability | 能力与授权都就绪，可在授权环境真实执行 |
| `IDENTIFIED` | 已识别 | result | 识别到信息，但未取回数据本体 |
| `ACQUIRED` | 已获取 | result | 取得授权范围内数据（或明确标注的合成样本） |
| `NOT_FOUND` | 未发现 | result | 已实际执行，没有发现目标信息 |
| `FAILED` | 执行失败 | result | 执行未成功，必须写失败原因 |
| `NEEDS_REVIEW` | 待审核 | result | 需管理员确认后才能留存或使用 |

### 2.2 其他枚举

| 枚举 | 取值 | 出处 |
| --- | --- | --- |
| 数据来源类型 | `REAL` 真实请求响应 / `SAMPLE` 合成样本 / `REDACTED` 脱敏信息 | `info_capability.SOURCE_TYPES` |
| 敏感度 | `LOW` / `MEDIUM` / `HIGH` / `CRITICAL` | `info_capability.SENSITIVITY` |
| 红方活动六态 | 计划执行 → 申请获批 → 已下发 → 已执行 → 已获得结果 → 已保存证据 | `/api/v1/redteam/activity-ledger` 的 `status.reached` |
| 靶场连通 | `REACHABLE` / `UNREACHABLE` | `range_targets.connection_status` |
| 防御日志接入 | `CONNECTED` / `NOT_CONNECTED` | `range_targets.defense_log_status` |
| 授权判定 | `AUTO_APPROVE` / `MANUAL_REVIEW` / `NO_SCOPE` | `/api/v1/range/authorize`（只读，`writes_performed=false`） |
| 载体四组状态 | 载体 / 链接 / 授权 / 测试会话，各自独立 5 态 | `frontend/src/config/carrier.ts`（**前端结构，无后端表**） |
| 能力状态 | `available` / `planned` | `capability_catalog.status` |
| 工具状态 | `installed` / `not_installed` | `attack_tools.status` |
| 角色作用域 | `GLOBAL`（仅 superadmin）/ `PROJECT`（红/蓝/观察） | `roles.scope` |
| 项目成员状态 | `is_active=1` 有效 / `0` 已停用（立即失去该项目访问） | `project_memberships.is_active` |
| 审计结果 | `success` / `failure` | `audit_log.result`（越权拒绝为 `failure` + `action='authz.denied'`） |

## 3. 12 类信息目录（I01–I12）

| 编号 | key | 名称 | 字段位 | 敏感度 | 当前状态 | 已有来源 |
| --- | --- | --- | --- | --- | --- | --- |
| I01 | `image` | 图片与媒体 | 8 | HIGH | `RESERVED` | `lab_devices`（合成样本） |
| I02 | `contact` | 联系人信息 | 8 | HIGH | `RESERVED` | `lab_devices`（合成样本） |
| I03 | `identity` | 账号与身份 | 6 | HIGH | `RESERVED` | `laboratories` |
| I04 | `credential` | 密钥与凭据 | 6 | CRITICAL | `NOT_DEVELOPED` | 无（只识别字段名与掩码） |
| I05 | `file` | 文件与文档 | 8 | MEDIUM | `RESERVED` | `lab_devices`（合成样本） |
| I06 | `device` | 设备信息 | 6 | MEDIUM | `CONNECTED` | `lab_devices` |
| I07 | `network` | 网络信息 | 6 | MEDIUM | `CONNECTED` | `range_checks` |
| I08 | `website` | 网站信息 | 6 | LOW | `CONNECTED` | `range_checks`、`crawl_runs` |
| I09 | `application` | 应用信息 | 8 + 3 平台档案 | MEDIUM | `NOT_DEVELOPED` | 无 |
| I10 | `security` | 安全信息 | 6 | MEDIUM | `CONNECTED` | `range_checks` |
| I11 | `system` | 系统与运行 | 6 | LOW | `NOT_DEVELOPED` | 无 |
| I12 | `business` | 业务资料 | 6 | MEDIUM | `NOT_DEVELOPED` | 无 |

- 字段位合计 **77 个**（`fields_total`，由 `/api/v1/redteam/info/capabilities` 实时计算，不在文档里写死）。
- `HIGH_SENSITIVITY_CATEGORIES = ("contact", "identity", "credential")`。
- I09 另有 `platform_profiles`：Android（APK/AAB）、iOS（IPA）、Windows（EXE/DLL/MSI/MSIX），三者共用一套档案字段，`status` 均为 `NOT_BUILT`。
- 结果位记录数现在为 **0**：没有采集器，就没有结果。页面只能显示结构示例，且必须标 `SAMPLE`。

## 4. 统一结果字段（`info_capability_records`）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `record_ref` | string | 是 | 结果编号（对外展示） |
| `category_key` | enum(I01–I12) | 是 | 信息类别 |
| `source_type` | enum | 是 | `REAL` / `SAMPLE` / `REDACTED` |
| `status` | enum | 是 | 结果五态之一 |
| `project_id` | uuid | 是 | 所属项目（授权依据） |
| `target_ref` | string | 否 | 靶场目标或设备编号 |
| `task_id` | uuid | 否 | 关联任务 |
| `payload` | JSON | 否 | 字段值（按类别字段位渲染；凭据只存掩码） |
| `evidence_ref` | string | 否 | 证据编号 |
| `sensitivity` | enum | 是 | 继承类别，可上调不可下调 |
| `stored` | bool | 是 | 是否留存 |
| `retain_until` | datetime | 否 | 留存期限 |
| `review_status` | enum | 是 | 审核状态 |
| `created_at` | datetime | 是 | 获取时间 |

## 4.1 统一发现项字段（`findings` / `finding_events`，0028）

`findings` 只由真实执行结果产生（`executor` → `services/findings.record_findings`），**没有手工创建 API**。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `finding_id` | string | 对外编号 `FIND-XXXXXXXXXXXX` |
| `project_id` | uuid | 所属项目（NOT NULL，外键 `test_campaigns.id`）——一切权限判定与统计的范围根 |
| `fingerprint` | string(64) | `sha256(project_id\|tool_key\|kind\|subject)`，**唯一**，去重键；跨环境合并，待 Phase 2 评估 |
| `kind` | string | 发现类型（`open_port` / `dependency_vulnerability` / 内置检查名…） |
| `title` / `detail` / `recommendation` | text | 展示与修复建议（`detail` 随最新一次执行刷新） |
| `severity` | enum | `critical / high / medium / low / info`，**只升不降**（人工 PATCH 除外） |
| `status` | enum | `open / triaged / accepted / fixed / verified / ignored / false_positive` |
| `subject` | string | 对象标识（`127.0.0.1:8020`、`lodash@4.17.20`…） |
| `occurrences` | int | 复现次数（首次为 1） |
| `first_seen_at` / `last_seen_at` | datetime | 首次 / 最近发现（重复出现只刷 `last_seen_at`） |
| `resolved_at` / `verified_at` | datetime | 进入 `fixed` / `verified` 的时间；重开时清空 |
| `assignee_id` | uuid | 处理人（PATCH 校验存在性，未知用户 422） |
| `resolution_note` / `ignored_reason` | text | 处置说明 / 忽略原因 |
| `evidence_ids` | JSON list | 证据编号（重复出现合并，上限 20） |
| `source` | string | 产生来源（默认 `executor`；人工校正可区分） |
| `task_id` / `execution_id` / `environment_id` / `target_id` / `tool_key` / `tool_version` | — | 关联引用（只存引用，不复制对象数据） |

`finding_events`：`event_id`(unique) / `finding_pk`(→`findings.id`, CASCADE) / `event_type`(`created` / `reproduced` / `status_changed` / `assigned`) / `from_status` / `to_status` / `actor_id` / `actor_name` / `note` / `payload` / `created_at`。

状态流转白名单（后端唯一事实源 `ALLOWED_TRANSITIONS`）：

```
open      → triaged | accepted | fixed | ignored | false_positive
triaged   → accepted | fixed | ignored | false_positive | open
accepted  → triaged | fixed | ignored
fixed     → verified | open
verified  → open
ignored   → open
false_positive → open
```

## 4.2 工具健康检查字段（`tool_health_checks`，0029）

一次检查一行、只追加；探测逻辑复用 `services/tool_lifecycle.evaluate_tool`，本表只做"快照 + 差异"，**不是**第二份工具台账。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `check_ref` | string(32) | 对外编号 `HC-XXXXXXXXXX`，唯一 |
| `tool_key` | string | 被检查工具 key（`attack_tools.tool_key` 或 `test_tools.plugin_key`） |
| `tool_source` | string | `external`（外部工具）/ `builtin`（内置 Runner） |
| `check_type` | string | `manual`（页面/人工）/ `api`（脚本/探针）/ `scheduled`（Phase 9 调度器） |
| `installation_status` | string | `INSTALLED` / `NOT_INSTALLED`（来自真实 PATH / 服务配置探测） |
| `version` / `path` / `probe_command` | string | 真实版本输出、可执行文件路径、探测命令 |
| `adapter_status` | string | `ADAPTER_READY` / `MISSING` |
| `compatible` | bool/null | 兼容性结论；未带环境/目标时为 `null`（不默认 true） |
| `ready` | bool | 六阶段 ①–⑤ 全通过才为 true；仅"装了"不等于 ready |
| `blocked_at` | string | 首个未通过阶段（`installation` / `adaptation` / `compatibility` …） |
| `detail` | text | 人读原因（缺失、无适配器、未给上下文、版本变化说明） |
| `changes` | JSON | 与同一工具上一条记录比较：`version_changed` / `installation_changed` / `adapter_changed` / `path_changed`；无变化为空对象 |
| `duration_ms` | int | 该次检查耗时 |
| `actor_id` / `actor_name` | — | 触发者（定时任务为 system / 为空） |
| `created_at` | datetime | 检查时间（索引 + `(tool_key, created_at)` 复合索引） |

## 4.3 执行节点字段（`execution_nodes` / `execution_node_events`，0030）

执行节点是"真正跑工具的那台机器"的登记记录。两张表都是新表，**不复用** `test_environments.config["execution_node"]` 那种字符串标记；`test_environments` 仍表示"被测环境"，`execution_nodes` 表示"执行侧算力"，两者是不同概念。

`execution_nodes`（21 列，`node_ref` 唯一，3 索引）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `node_ref` | string(32) | 对外编号 `NODE-XXXXXXXX`，唯一 |
| `name` | string(128) | 节点名称 |
| `node_type` | string(32) | `local` / `isolated_lab` / `remote_agent`（服务层白名单校验） |
| `host` / `os_name` / `arch` / `agent_version` | string | 节点自报事实；未上报则为 `NULL`，**不填默认值** |
| `status` | string(16) | **配置状态**：`online` / `offline` / `draining` / `disabled`；它**不是**在线与否的最终答案 |
| `capability_tags` / `declared_tools` | JSON | 节点自报的能力标签与已安装工具（仅声明，不等于可用） |
| `max_concurrency` | int | 并发上限 1–64（服务层与 Pydantic 双重校验） |
| `running_tasks` | int | 最近一次心跳自报的占用数 |
| `project_id` | FK `test_campaigns.id`（`NULL` 允许） | `NULL` = 平台级节点（所有持有 `node.read` 的身份可见）；非空 = 项目隔离节点，非成员一律 404 |
| `token_hash` | string(64) | **只存** `sha256(明文令牌)`，明文只出现在注册/轮换响应一次 |
| `token_hint` | string(16) | `…` + 末 6 位，供人辨认，不构成凭据 |
| `token_rotated_at` | datetime | 最近轮换时间 |
| `last_heartbeat_at` | datetime | **在线判定的唯一事实来源** |
| `notes` / `created_by` / `created_at` / `updated_at` | — | 备注、创建者、时间 |

派生字段（服务层计算，不落库）：

| 派生值 | 规则 |
| --- | --- |
| `status`（API 返回值） | `disabled` → `disabled`；`draining` → `draining`；否则按 `last_heartbeat_at` 与 120 秒阈值算 `online` / `offline` / `heartbeat_timeout` |
| `status_reason` | 人读原因（"最后一次心跳在 421 秒前，超过 120 秒阈值"） |
| `heartbeat_age_seconds` | 距最后一次心跳的秒数；从未上报为 `null` |
| `stale` | 是否超过阈值 |
| `available_slots` | `max_concurrency - running_tasks`（不为负） |

`execution_node_events`（只追加，`event_id` 唯一）：

| 字段 | 说明 |
| --- | --- |
| `node_pk` | FK `execution_nodes.id`，`ON DELETE CASCADE` |
| `event_id` | `NEV-XXXXXXXXXX` |
| `event_type` | `registered` / `heartbeat` / `status_changed` / `token_rotated` |
| `actor_id` / `actor_name` | 人工动作记用户；心跳记 `node:<node_ref>` |
| `detail` | JSON 事实（类型、占用、旧状态→新状态、备注）；**不含令牌明文** |

> 权限码：`node.read`（红/蓝/观察/超管）、`node.manage`（仅 `superadmin`）。

## 4.4 任务队列与 Worker 字段（`task_queue` / `workers` / `worker_events`，0031 + 0032）

### 4.4.1 `task_queue`（一行 = 一次执行请求）

| 字段 | 语义与约束 |
| --- | --- |
| `job_ref` | `JOB-XXXXXXXX`，UNIQUE；前端与 API 对外只用它 |
| `task_id` | FK `test_tasks.id`，`ON DELETE CASCADE` |
| `campaign_id` | FK `test_campaigns.id`，`ON DELETE CASCADE`；**项目隔离的唯一作用域列** |
| `requested_by` | FK `users.id` SET NULL；谁提交的执行请求 |
| `status` | `QUEUED` / `LEASED` / `RUNNING` / `SUCCEEDED` / `FAILED` / `CANCELLED` / `TIMEOUT` / `DEAD_LETTER` |
| `priority` | 数值，越大越先（默认 5） |
| `attempt` / `max_attempts` | 尝试次数 / 上限；重试保留 `attempt`，超限进 `DEAD_LETTER` |
| `available_at` | 最早可领取时间（重试退避 30 秒） |
| `lease_token` / `lease_expires_at` / `worker_pk` | 租约令牌、到期时间、持有 Worker（FK `workers.id` SET NULL）；**重排时 `worker_pk` 与 `started_at` 一并清空** |
| `generation`（0032） | 执行代次：每次成功领取 `+1`；`start`/`finish` 必须带同代次，旧代次回写 409。只保证写入互斥，不终止旧进程 |
| `requirements`（0032） | 派发要求 JSON：`os` / `arch` / `tools[]` / `env_types[]` / `min_memory_mb`；`NULL`=不限制；写入前由 `normalize_requirements` 白名单清洗（`os/arch` 归一、`tools/env_types` 小写排序去重、非法内存丢弃） |
| `cancel_requested` | 取消请求登记；`RUNNING` 时只登记，不打断进程内调用；`QUEUED` 取消会把任务状态一并收敛为 `CANCELLED` |
| `timeout_seconds` / `lease_seconds` | 超时（事后判定）/ 租约时长 |
| `execution_id` | 真实执行记录 `EXE-*`（来自 `task_executions`），未执行为空 |
| `last_error` | 最后一次失败原因原文（策略拒绝/执行失败），不美化 |
| `started_at` / `finished_at` / `created_at` / `updated_at` | 时间戳 |

约束：部分唯一索引 `uq_task_queue_open_task`（`status IN ('QUEUED','LEASED','RUNNING')`）保证同一 `task_id` 同时只有一条未结束条目。

队列状态 → `task_events.status` 映射（`TASK_EVENT_STATUS_MAP`）：`QUEUED→QUEUED`、`LEASED→QUEUED`、`RUNNING→RUNNING`、`SUCCEEDED→EXECUTED`、`FAILED→FAILED`、`TIMEOUT→UNKNOWN`、`DEAD_LETTER→FAILED`、`CANCELLED→CANCELLED`。

### 4.4.2 `workers`

| 字段 | 语义与约束 |
| --- | --- |
| `worker_ref` | `WRK-XXXXXXXX`，UNIQUE |
| `node_pk` | FK `execution_nodes.id` SET NULL；可选绑定执行节点（节点 `disabled/draining` 时其 Worker 不领新任务） |
| `configured_status` | 人工态：`online` / `offline` / `draining` / `disabled`（注册默认 offline） |
| `status` | 自报/计算态（只在心跳时更新）；**`online` 只能由心跳产生** |
| `token_hash` / `token_hint` | `sha256(明文)` + `…` 末 6 位；明文只在注册/轮换响应出现一次 |
| `capability_tags` / `max_concurrency` / `running_tasks` | 自由文本能力标签、并发上限、当前占用（领取/结束维护） |
| `os_name` / `arch`（0032） | 归一后的操作系统与架构（`windows`/`linux`/`macos`；`x86_64`/`arm64`/`x86`） |
| `cpu_cores` / `memory_mb`（0032） | 本机自检核数与内存（内存不足时任务按 `min_memory_mb` 不派） |
| `declared_tools`（0032） | JSON 数组：本机 `shutil.which` **真实命中**的工具名（取不到就不报） |
| `runtime_versions`（0032） | JSON：运行时版本（如 `{"python": "3.12.10"}`） |
| `network_caps` / `environments`（0032） | JSON 数组：`ipv4`/`ipv6`；可用于执行的环境类型（`windows`/`linux`/`network`…） |
| `last_heartbeat_at` | 最后心跳；读取时按 90 秒阈值算 `heartbeat_timeout`，**不写库** |

`capabilities_reported` 是序列化字段（不是列）：任一能力列有值即为 `true`；页面据此显示能力清单或「未上报」。

### 4.4.3 `worker_events`

`worker_pk`（FK CASCADE）、`event_id`（`WEV-*` UNIQUE）、`event_type`（`registered` / `heartbeat` / `status_changed` / `token_rotated` / `capabilities_updated`）、`actor_id`/`actor_name`（人工记用户，心跳记 `worker:<ref>`）、`detail`（JSON，**不含令牌明文**）。

> 权限码：不新增。队列读 `task.read`、取消/重试 `task.update`、Worker 台账 `node.read`/`node.manage`。

### 4.5 工具状态机与执行记录（迁移 0033 / TASK-TOOL-001 第二批）

#### 4.5.1 `attack_tools` 新增 16 列

| 字段 | 含义 |
| --- | --- |
| `lifecycle_state` | 15 态之一；**只有 `READY` 可执行**（`EXECUTABLE_STATES`），`enabled=false` 一律不可执行 |
| `state_changed_at` / `state_changed_by` | 最近一次迁移时间与触发者（`system` 或用户名） |
| `enabled` | 人工启用开关；`disable` 置 false，`enable` 只回到 `REGISTERED`（需再经健康检查回 READY） |
| `installed_version` / `install_method` | 真实探测到的版本与安装方式（`builtin` / `external` / `package`…） |
| `platforms` / `dependencies` / `required_capabilities` | JSON 数组：可运行平台、依赖、执行节点需具备的能力 |
| `input_schema` / `output_schema` | JSON：入参/出参契约（当前内置适配器只做字段白名单，schema 供前端提示） |
| `timeout_seconds` | 记录的执行预算（内置工具默认 120；**执行侧尚未强制中断**，归 EXECUTION-004） |
| `resource_budget` | JSON：资源预算描述（尚未驱动调度） |
| `health_check_method` | 健康检查方式（`adapter_probe` / `subprocess_version`…） |
| `artifact_hash` | 产物/清单哈希（可空） |
| `last_error` | 最近一次失败原文（降级原因也写这里） |

#### 4.5.2 `tool_state_events`（append-only 迁移账本）

`tool_pk`（FK `attack_tools` CASCADE）、`event_ref`（`TEV-*` UNIQUE）、`from_state`（可空）、`to_state`（非空）、
`action`（迁移动作名）、`result`（`ok` / `rejected` / `failed`）、`actor_id`/`actor_name`、`reason`、`error`、`detail`（JSON）、`created_at`。

**被拒也记账**：非法迁移先写 `rejected` 行（带原因），再向调用方抛 409，事后可完整回溯"谁在什么状态下试了什么"。

#### 4.5.3 `tool_execution_runs`（一次真实执行一行）

`run_ref`（`TRUN-*` UNIQUE）、`tool_key`/`tool_version`、`status`（`QUEUED` / `RUNNING` / `SUCCEEDED` / `FAILED` / `BLOCKED`）、
`state_at_start`、`project_id`/`environment_id`/`target_id`、`params`（JSON）、`command`（JSON 数组，CLI 型工具的真实命令行）、
`exit_code`、`duration_ms`、`error`、`artifacts`（JSON 数组：`file` / `path` / `bytes` / `sha256` / `sha256_on_disk` / `integrity` / `data_type` / `source`）、
`result`（JSON：`summary` / `metrics` / `findings` / `evidence` / `limitations`）、`requested_by`、`started_at` / `finished_at` / `created_at`。

`GET /tools/runs/{run_ref}` 返回时附 `integrity{total,verified,failed,items}` —— 由 `verify_artifacts()` **从磁盘重新读文件复算**得出，不是存下来的结论。

> 权限码：不新增。状态与执行记录读 `tool.read`、状态动作与发起执行 `tool.manage`（发起执行另需该环境的写权限）。

## 5. 前端 ↔ 后端字段对照（容易踩坑的几处）

| 前端类型 | 后端字段 | 备注 |
| --- | --- | --- |
| `ApiProject.scope.targets` | `test_campaigns.scope` JSON | 有索引签名，取长度前需 `as string[]` |
| `RangeTarget.target_ref` | `range_targets.target_ref` | 业务编号，不是 UUID |
| `LabEvent` | `lab_events.event_type / message / created_at` | 没有 `event_id`、没有 `at` |
| `AttackToolItem.status` | `attack_tools.status` | 只有 `installed` / `not_installed`，没有 `available` |
| `CapabilityCatalogItem.capability_key` | `capability_catalog.capability_key` | 不是 `key` |
| `InfoCategoryDetail.platform_profiles` | `info_capability.category_view()` 输出 | 仅 I09 有值，其余为空数组 |

## 6. 数据纪律

1. 新增业务对象先核对 46 张表能否复用；不能复用再建表，且必须写 Alembic 迁移 + 更新 `DATABASE_SCHEMA.md` + 更新本文第 1 节。
2. 任何"设计中的对象"（载体、蓝方八类、执行节点）**不得**提前写进本文第 1 节的"主要表"列，只能写在"尚未建表"。
3. 高敏类别（I01/I02/I03/I04）的示例数据只允许 `SAMPLE` 或 `REDACTED`；凭据类只允许字段名与掩码，禁止任何真实密钥、Token、私钥。
4. 行数是验收时点快照，会随测试变化；引用时必须带时点。
5. 新增权限码只能加在 `backend/core/rbac_catalog.py`（唯一事实源），再走幂等种子迁移落到 `permissions` / `role_permissions`；禁止在路由里硬编码角色名或模块名做判断。
