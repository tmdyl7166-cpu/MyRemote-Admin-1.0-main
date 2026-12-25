# 04 · 数据模型与字段字典

> 数据事实：`test_database.db` 46 张表（Alembic 版本 `0024_auth_rbac_project_scope`），2026-12-25 实测。表清单与逐列 DDL 由 `scripts/audit/gen_database_schema_doc.py` 从真实库重新生成到 `docs/architecture/DATABASE_SCHEMA.md`；本文回答**对象之间的关系、状态枚举和对外字段口径**，避免同一字段在文档里出现两套定义。

## 1. 核心业务对象与表

| 业务对象 | 主要表 | 现状 | 说明 |
| --- | --- | --- | --- |
| 用户与权限 | `users`(5)、`roles`(4)、`user_roles`(2)、`permissions`(44)、`role_permissions`(88)、`project_memberships`(0) | 已启用（0024） | RBAC 四表已有关联；项目级身份靠 `project_memberships`；旧 `users.role/permissions/is_superuser` 仅兼容保留，见 1.1 |
| 项目 | `test_campaigns`(1) | 真实 | `campaign_id`、`name`、`scope`(JSON：targets/allowed_tests) |
| 环境 | `test_environments`(1)、`environment_targets`(4)、`environment_checks`(7) | 真实 | 环境与目标、连通检查 |
| 任务 | `test_tasks`(3)、`task_steps`(8)、`task_executions`(2)、`task_events`(29)、`task_approvals`(4) | 真实 | 任务 → 步骤 → 执行 → 事件；审批独立成表 |
| 工具 | `attack_tools`(32)、`test_tools`(3)、`tool_imports`(1) | 真实 | 台账（探测状态）+ 项目挂载 + 导入分析 |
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
| `permissions` | `id` / `name` / `codename`(unique) / `description` | `codename` 唯一 | 44 条，权限码即 `codename`（`task.read`、`role.assign`…） |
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
