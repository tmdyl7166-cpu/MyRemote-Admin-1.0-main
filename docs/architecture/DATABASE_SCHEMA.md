# 数据库结构与迁移说明（DATABASE_SCHEMA）

> **P1 基线提示（2026-12-26，`TASK-LOCAL-AI-P1-001`）**：本文档为 2026-12-26 12:25（迁移 `0034_workflow_engine`、64 表）生成的**旧版现状快照**，其中迁移 head/表数/操作数等数字已过期，**不再作为当前事实来源**。当前真实基线：迁移 head `0035_execution_control`、实际 **69 表** / ORM **67 模型**（证据 `docs/status/evidence/local_ai_p0_database_inventory.json`、`docs/status/CURRENT_PROJECT_STATE.md`）；面向新领域的数据库设计、逻辑实体/ER、迁移与回滚策略、`network_evidence` 处置与 13 个裸 SQL 清单以 `docs/architecture/LOCAL_AI_DATABASE_DESIGN.md` 为准；本文档逐列细节仅作旧表现状参考，待后续阶段按真实库刷新。P1 未修改数据库、未新增迁移。

> 生成方式：对**当前真实库** `test_database.db` 执行 `PRAGMA table_info` / `PRAGMA foreign_key_list` + 读取 `backend/db/models.py` 的 ORM 元数据，逐表导出（**不是**从旧文档抄写，脚本为 `scripts/audit/gen_database_schema_doc.py`）。
> 生成时点：2026-12-26 12:25 · 迁移 head：`0034_workflow_engine` · 库中实际表：**64 张**
> 上一版本文档停留在 `0019` / 38 张表，已整体重写；数字一律以本页实测为准。

---

## 1. 关键事实

| 项 | 实测值 |
|---|---|
| Alembic 版本 | 34 个：`0001_baseline_core` … `0034_workflow_engine` |
| 库中实际表 | **64 张**（含 `alembic_version`） |
| ORM 模型表 | **62 张**（`backend/db/models.py`） |
| 只有表没有模型 | network_evidence |
| 只有模型没有表 | 无 |
| 种子/现库行数 | roles 4、permissions 51、role_permissions 105、user_roles 2、project_memberships 0 |
| 迁移入口 | `backend/db/migrate.py`（`current / head / verify / upgrade [--no-backup]`；降级用 `alembic.command.downgrade`） |
| 中文 Windows 兼容 | `migrate.py` 以 UTF-8 读 `alembic.ini`（Alembic 默认按 locale 编码，GBK 下会崩） |

---

## 2. 表清单与列（64 张，方括号内为真实行数）

### 2.1 身份与权限（0024 本轮新增两张关系表）

**`users`** [5]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `username` | VARCHAR | 是 |  |  |
| 2 | `email` | VARCHAR | 是 |  |  |
| 3 | `password_hash` | VARCHAR | 是 |  |  |
| 4 | `is_superuser` | BOOLEAN | 是 | 0 |  |
| 5 | `is_active` | BOOLEAN | 是 | 1 |  |
| 6 | `date_joined` | DATETIME | 是 |  |  |
| 7 | `last_login` | DATETIME |  |  |  |
| 8 | `role` | VARCHAR(20) | 是 | 'observer' |  |
| 9 | `display_name` | VARCHAR(100) |  |  |  |
| 10 | `permissions` | JSON |  |  |  |

唯一索引：`sqlite_autoindex_users_3`、`sqlite_autoindex_users_2`、`sqlite_autoindex_users_1`

**`roles`** [4]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `name` | VARCHAR | 是 |  |  |
| 2 | `description` | TEXT |  |  |  |
| 3 | `is_system_role` | BOOLEAN | 是 | 0 |  |
| 4 | `code` | VARCHAR(40) |  |  |  |
| 5 | `scope` | VARCHAR(20) | 是 | 'PROJECT' |  |

唯一索引：`ix_roles_code`、`sqlite_autoindex_roles_2`、`sqlite_autoindex_roles_1`

**`user_roles`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `user_id` | VARCHAR | 是 |  | 是 |
| 1 | `role_id` | VARCHAR | 是 |  | 是 |
| 2 | `assigned_at` | DATETIME | 是 |  |  |

外键：`role_id` → `roles.id`；`user_id` → `users.id`

唯一索引：`sqlite_autoindex_user_roles_1`

**`permissions`** [51]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `name` | VARCHAR | 是 |  |  |
| 2 | `codename` | VARCHAR | 是 |  |  |
| 3 | `description` | TEXT |  |  |  |

唯一索引：`sqlite_autoindex_permissions_3`、`sqlite_autoindex_permissions_2`、`sqlite_autoindex_permissions_1`

**`role_permissions`** [105]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `role_id` | VARCHAR | 是 |  | 是 |
| 1 | `permission_id` | VARCHAR | 是 |  | 是 |
| 2 | `granted_at` | DATETIME | 是 | CURRENT_TIMESTAMP |  |

外键：`permission_id` → `permissions.id`；`role_id` → `roles.id`

唯一索引：`sqlite_autoindex_role_permissions_1`

**`project_memberships`** [0]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `campaign_id` | VARCHAR | 是 |  |  |
| 2 | `user_id` | VARCHAR | 是 |  |  |
| 3 | `role_id` | VARCHAR | 是 |  |  |
| 4 | `is_active` | BOOLEAN | 是 | 1 |  |
| 5 | `assigned_by` | VARCHAR |  |  |  |
| 6 | `created_at` | DATETIME | 是 | CURRENT_TIMESTAMP |  |
| 7 | `updated_at` | DATETIME | 是 | CURRENT_TIMESTAMP |  |

外键：`assigned_by` → `users.id`；`role_id` → `roles.id`；`user_id` → `users.id`；`campaign_id` → `test_campaigns.id`

唯一索引：`sqlite_autoindex_project_memberships_2`、`sqlite_autoindex_project_memberships_1`

### 2.2 项目 / 环境 / 目标 / 凭据

**`test_campaigns`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `campaign_id` | VARCHAR(50) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `description` | TEXT |  |  |  |
| 4 | `scope` | JSON |  |  |  |
| 5 | `status` | VARCHAR(20) | 是 | 'planned' |  |
| 6 | `start_date` | DATETIME |  |  |  |
| 7 | `end_date` | DATETIME |  |  |  |
| 8 | `created_by` | VARCHAR |  |  |  |
| 9 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`sqlite_autoindex_test_campaigns_2`、`sqlite_autoindex_test_campaigns_1`

**`test_environments`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `environment_id` | VARCHAR(50) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `env_type` | VARCHAR(30) | 是 |  |  |
| 4 | `isolation_level` | VARCHAR(30) |  |  |  |
| 5 | `project_id` | VARCHAR |  |  |  |
| 6 | `status` | VARCHAR(20) | 是 | 'inactive' |  |
| 7 | `config` | JSON |  |  |  |
| 8 | `network_cidr` | VARCHAR(64) |  |  |  |
| 9 | `description` | TEXT |  |  |  |
| 10 | `created_by` | VARCHAR |  |  |  |
| 11 | `created_at` | DATETIME | 是 |  |  |
| 12 | `updated_at` | DATETIME |  |  |  |
| 13 | `authorization_status` | VARCHAR(20) |  | 'pending' |  |
| 14 | `authorized_by` | VARCHAR |  |  |  |
| 15 | `authorization_reference` | VARCHAR(100) |  |  |  |
| 16 | `authorization_expires_at` | DATETIME |  |  |  |
| 17 | `isolation_verified` | BOOLEAN |  | 0 |  |
| 18 | `last_check_status` | VARCHAR(20) |  |  |  |
| 19 | `last_check_at` | DATETIME |  |  |  |
| 20 | `isolation_evidence` | JSON |  |  |  |
| 21 | `isolation_verified_at` | DATETIME |  |  |  |
| 22 | `credential_ref` | VARCHAR |  |  |  |
| 23 | `recognition` | JSON |  |  |  |
| 24 | `recognized_at` | DATETIME |  |  |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`sqlite_autoindex_test_environments_2`、`sqlite_autoindex_test_environments_1`

**`environment_targets`** [4]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `target_id` | VARCHAR(50) | 是 |  |  |
| 2 | `environment_id` | VARCHAR | 是 |  |  |
| 3 | `name` | VARCHAR | 是 |  |  |
| 4 | `target_type` | VARCHAR(30) | 是 |  |  |
| 5 | `address` | VARCHAR(255) | 是 |  |  |
| 6 | `port` | INTEGER |  |  |  |
| 7 | `path` | VARCHAR(255) |  |  |  |
| 8 | `protocol` | VARCHAR(10) |  | 'http' |  |
| 9 | `enabled` | BOOLEAN | 是 | 1 |  |
| 10 | `notes` | TEXT |  |  |  |
| 11 | `created_by` | VARCHAR |  |  |  |
| 12 | `created_at` | DATETIME | 是 |  |  |
| 13 | `verified_ips` | JSON |  |  |  |
| 14 | `verified_at` | DATETIME |  |  |  |

外键：`environment_id` → `test_environments.id`

唯一索引：`sqlite_autoindex_environment_targets_2`、`sqlite_autoindex_environment_targets_1`

**`environment_checks`** [8]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `check_id` | VARCHAR(50) | 是 |  |  |
| 2 | `environment_id` | VARCHAR | 是 |  |  |
| 3 | `status` | VARCHAR(20) | 是 |  |  |
| 4 | `checks` | JSON |  |  |  |
| 5 | `results` | JSON |  |  |  |
| 6 | `checked_by` | VARCHAR |  |  |  |
| 7 | `checked_at` | DATETIME | 是 |  |  |

外键：`environment_id` → `test_environments.id`

唯一索引：`sqlite_autoindex_environment_checks_2`、`sqlite_autoindex_environment_checks_1`

**`credentials`** [0]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `credential_id` | VARCHAR(50) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `kind` | VARCHAR(30) | 是 |  |  |
| 4 | `provider` | VARCHAR(40) | 是 |  |  |
| 5 | `reference` | VARCHAR(255) | 是 |  |  |
| 6 | `username` | VARCHAR(100) |  |  |  |
| 7 | `description` | TEXT |  |  |  |
| 8 | `secret_fingerprint` | VARCHAR(64) |  |  |  |
| 9 | `status` | VARCHAR(20) | 是 | 'active' |  |
| 10 | `project_id` | VARCHAR |  |  |  |
| 11 | `created_by` | VARCHAR |  |  |  |
| 12 | `created_at` | DATETIME | 是 |  |  |
| 13 | `updated_at` | DATETIME |  |  |  |
| 14 | `rotated_at` | DATETIME |  |  |  |
| 15 | `last_used_at` | DATETIME |  |  |  |
| 16 | `last_used_by` | VARCHAR |  |  |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`ix_credentials_credential_id`、`sqlite_autoindex_credentials_1`

### 2.3 场景 / 工具 / 任务 / 策略

**`attack_scenarios`** [8]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `scenario_id` | VARCHAR(50) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `category` | VARCHAR(50) | 是 |  |  |
| 4 | `version` | VARCHAR(20) | 是 | '1.0' |  |
| 5 | `description` | TEXT |  |  |  |
| 6 | `execution_conditions` | JSON |  |  |  |
| 7 | `allowed_tools` | JSON |  |  |  |
| 8 | `authorization_requirement` | VARCHAR(30) | 是 | 'task-approval' |  |
| 9 | `expected_result` | TEXT |  |  |  |
| 10 | `evidence_requirements` | JSON |  |  |  |
| 11 | `risk_level` | VARCHAR(20) | 是 | 'low' |  |
| 12 | `status` | VARCHAR(20) | 是 | 'active' |  |
| 13 | `created_by` | VARCHAR |  |  |  |
| 14 | `created_at` | DATETIME | 是 |  |  |
| 15 | `updated_at` | DATETIME |  |  |  |

唯一索引：`sqlite_autoindex_attack_scenarios_2`、`sqlite_autoindex_attack_scenarios_1`

**`test_tools`** [3]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `tool_id` | VARCHAR(50) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `category` | VARCHAR(50) |  |  |  |
| 4 | `purpose` | TEXT |  |  |  |
| 5 | `version` | VARCHAR(20) | 是 |  |  |
| 6 | `plugin_key` | VARCHAR(50) | 是 |  |  |
| 7 | `runtime` | VARCHAR(50) |  |  |  |
| 8 | `environment_requirements` | JSON |  |  |  |
| 9 | `authorization_requirement` | VARCHAR(30) | 是 | 'task-approval' |  |
| 10 | `resource_limits` | JSON |  |  |  |
| 11 | `timeout_seconds` | INTEGER |  | '10' |  |
| 12 | `execution_status` | VARCHAR(20) | 是 | 'available' |  |
| 13 | `enabled` | BOOLEAN | 是 | 1 |  |
| 14 | `risk_level` | VARCHAR(20) | 是 | 'low' |  |
| 15 | `created_at` | DATETIME | 是 |  |  |
| 16 | `updated_at` | DATETIME |  |  |  |

唯一索引：`sqlite_autoindex_test_tools_3`、`sqlite_autoindex_test_tools_2`、`sqlite_autoindex_test_tools_1`

**`attack_tools`** [38]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `tool_key` | VARCHAR(60) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `group_key` | VARCHAR(30) | 是 |  |  |
| 4 | `phase` | VARCHAR(40) | 是 |  |  |
| 5 | `plain_purpose` | TEXT |  |  |  |
| 6 | `plain_results` | TEXT |  |  |  |
| 7 | `binary_candidates` | JSON |  |  |  |
| 8 | `exec_mode` | VARCHAR(20) | 是 | 'cli' |  |
| 9 | `status` | VARCHAR(20) | 是 | 'not_installed' |  |
| 10 | `detected_path` | VARCHAR |  |  |  |
| 11 | `detected_version` | VARCHAR(120) |  |  |  |
| 12 | `probe_command` | VARCHAR |  |  |  |
| 13 | `last_probe_at` | DATETIME |  |  |  |
| 14 | `safety_note` | TEXT |  |  |  |
| 15 | `doc_source` | VARCHAR |  |  |  |
| 16 | `created_at` | DATETIME | 是 |  |  |
| 17 | `updated_at` | DATETIME |  |  |  |
| 18 | `lifecycle_state` | VARCHAR(24) | 是 | 'REGISTERED' |  |
| 19 | `state_changed_at` | DATETIME |  |  |  |
| 20 | `state_changed_by` | VARCHAR(120) |  |  |  |
| 21 | `enabled` | BOOLEAN |  |  |  |
| 22 | `installed_version` | VARCHAR(120) |  |  |  |
| 23 | `install_method` | VARCHAR(32) |  |  |  |
| 24 | `platforms` | JSON |  |  |  |
| 25 | `dependencies` | JSON |  |  |  |
| 26 | `input_schema` | JSON |  |  |  |
| 27 | `output_schema` | JSON |  |  |  |
| 28 | `timeout_seconds` | INTEGER |  |  |  |
| 29 | `resource_budget` | JSON |  |  |  |
| 30 | `required_capabilities` | JSON |  |  |  |
| 31 | `health_check_method` | VARCHAR(40) |  |  |  |
| 32 | `artifact_hash` | VARCHAR(128) |  |  |  |
| 33 | `last_error` | TEXT |  |  |  |

唯一索引：`sqlite_autoindex_attack_tools_1`

**`tool_imports`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `import_id` | VARCHAR(50) | 是 |  |  |
| 2 | `filename` | VARCHAR | 是 |  |  |
| 3 | `stored_path` | VARCHAR |  |  |  |
| 4 | `size_bytes` | INTEGER | 是 | '0' |  |
| 5 | `sha256` | VARCHAR(64) | 是 |  |  |
| 6 | `language` | VARCHAR(30) |  |  |  |
| 7 | `entrypoint` | VARCHAR |  |  |  |
| 8 | `dependencies` | JSON |  |  |  |
| 9 | `risk_flags` | JSON |  |  |  |
| 10 | `capability_tags` | JSON |  |  |  |
| 11 | `declared_plugin_key` | VARCHAR(60) |  |  |  |
| 12 | `declared_category` | VARCHAR(40) |  |  |  |
| 13 | `status` | VARCHAR(20) | 是 | 'pending_review' |  |
| 14 | `health_check` | JSON |  |  |  |
| 15 | `reviewer` | VARCHAR |  |  |  |
| 16 | `reviewed_at` | DATETIME |  |  |  |
| 17 | `notes` | TEXT |  |  |  |
| 18 | `created_by` | VARCHAR |  |  |  |
| 19 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`sqlite_autoindex_tool_imports_2`、`sqlite_autoindex_tool_imports_1`

**`test_tasks`** [3]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `task_id` | VARCHAR(50) | 是 |  |  |
| 2 | `campaign_id` | VARCHAR |  |  |  |
| 3 | `name` | VARCHAR |  |  |  |
| 4 | `description` | TEXT |  |  |  |
| 5 | `platform` | VARCHAR(20) |  |  |  |
| 6 | `scope` | JSON |  |  |  |
| 7 | `technique` | VARCHAR(100) |  |  |  |
| 8 | `status` | VARCHAR(20) | 是 | 'pending' |  |
| 9 | `ai_agent_id` | VARCHAR |  |  |  |
| 10 | `approved_at` | DATETIME |  |  |  |
| 11 | `approved_by` | VARCHAR |  |  |  |
| 12 | `started_at` | DATETIME |  |  |  |
| 13 | `completed_at` | DATETIME |  |  |  |
| 14 | `evidence_requirements` | JSON |  |  |  |
| 15 | `priority` | INTEGER |  | '5' |  |
| 16 | `created_at` | DATETIME | 是 |  |  |
| 17 | `environment_id` | VARCHAR |  |  |  |
| 18 | `scenario_id` | VARCHAR |  |  |  |
| 19 | `tool_id` | VARCHAR |  |  |  |
| 20 | `target` | VARCHAR(255) |  |  |  |
| 21 | `created_by` | VARCHAR |  |  |  |
| 22 | `updated_at` | DATETIME |  |  |  |
| 23 | `submitted_at` | DATETIME |  |  |  |
| 24 | `paused_at` | DATETIME |  |  |  |
| 25 | `reject_reason` | TEXT |  |  |  |
| 26 | `policy_decision` | VARCHAR(20) |  |  |  |
| 27 | `laboratory_id` | VARCHAR |  |  |  |
| 28 | `operation_mode` | VARCHAR(4) |  |  |  |
| 29 | `mode_policy_version` | VARCHAR(50) |  |  |  |

外键：`campaign_id` → `test_campaigns.id`

唯一索引：`sqlite_autoindex_test_tasks_2`、`sqlite_autoindex_test_tasks_1`

**`task_steps`** [8]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `step_id` | VARCHAR(50) | 是 |  |  |
| 2 | `task_id` | VARCHAR | 是 |  |  |
| 3 | `execution_id` | VARCHAR(50) |  |  |  |
| 4 | `step_no` | INTEGER | 是 |  |  |
| 5 | `name` | VARCHAR(100) | 是 |  |  |
| 6 | `status` | VARCHAR(20) | 是 | 'PLANNED' |  |
| 7 | `started_at` | DATETIME |  |  |  |
| 8 | `finished_at` | DATETIME |  |  |  |
| 9 | `duration_ms` | INTEGER |  |  |  |
| 10 | `log_ref` | TEXT |  |  |  |
| 11 | `error` | TEXT |  |  |  |
| 12 | `created_at` | DATETIME | 是 |  |  |
| 13 | `updated_at` | DATETIME | 是 |  |  |

外键：`task_id` → `test_tasks.id`

唯一索引：`ix_task_steps_step_id`、`sqlite_autoindex_task_steps_1`

**`task_executions`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `execution_id` | VARCHAR(50) | 是 |  |  |
| 2 | `task_id` | VARCHAR | 是 |  |  |
| 3 | `runner_key` | VARCHAR(50) | 是 |  |  |
| 4 | `status` | VARCHAR(20) | 是 |  |  |
| 5 | `attempt_number` | INTEGER | 是 | '1' |  |
| 6 | `started_at` | DATETIME |  |  |  |
| 7 | `finished_at` | DATETIME |  |  |  |
| 8 | `output_summary` | TEXT |  |  |  |
| 9 | `output` | JSON |  |  |  |
| 10 | `error` | TEXT |  |  |  |
| 11 | `created_at` | DATETIME | 是 |  |  |

外键：`task_id` → `test_tasks.id`

唯一索引：`sqlite_autoindex_task_executions_2`、`sqlite_autoindex_task_executions_1`

**`task_events`** [29]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `event_id` | VARCHAR(50) | 是 |  |  |
| 2 | `task_id` | VARCHAR |  |  |  |
| 3 | `campaign_id` | VARCHAR |  |  |  |
| 4 | `event_category` | VARCHAR(50) |  |  |  |
| 5 | `event_type` | VARCHAR(50) |  |  |  |
| 6 | `source` | VARCHAR(50) |  |  |  |
| 7 | `action` | VARCHAR(100) |  |  |  |
| 8 | `status` | VARCHAR(20) |  |  |  |
| 9 | `message` | TEXT |  |  |  |
| 10 | `payload` | JSON |  |  |  |
| 11 | `evidence_ids` | JSON |  |  |  |
| 12 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`sqlite_autoindex_task_events_2`、`sqlite_autoindex_task_events_1`

**`task_approvals`** [4]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `approval_id` | VARCHAR(50) | 是 |  |  |
| 2 | `task_id` | VARCHAR | 是 |  |  |
| 3 | `action` | VARCHAR(20) | 是 |  |  |
| 4 | `actor_id` | VARCHAR | 是 |  |  |
| 5 | `comment` | TEXT |  |  |  |
| 6 | `created_at` | DATETIME | 是 |  |  |

外键：`task_id` → `test_tasks.id`

唯一索引：`sqlite_autoindex_task_approvals_2`、`sqlite_autoindex_task_approvals_1`

**`policy_evaluations`** [14]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `evaluation_id` | VARCHAR(50) | 是 |  |  |
| 2 | `task_id` | VARCHAR |  |  |  |
| 3 | `campaign_id` | VARCHAR |  |  |  |
| 4 | `stage` | VARCHAR(20) | 是 |  |  |
| 5 | `decision` | VARCHAR(20) | 是 |  |  |
| 6 | `checks` | JSON |  |  |  |
| 7 | `reasons` | JSON |  |  |  |
| 8 | `evaluated_by` | VARCHAR |  |  |  |
| 9 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`sqlite_autoindex_policy_evaluations_2`、`sqlite_autoindex_policy_evaluations_1`

### 2.4 证据与报告

**`evidence_records`** [4]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `evidence_id` | VARCHAR(50) | 是 |  |  |
| 2 | `task_id` | VARCHAR |  |  |  |
| 3 | `event_id` | VARCHAR(50) | 是 |  |  |
| 4 | `marker_id` | VARCHAR(50) |  |  |  |
| 5 | `file_hash` | VARCHAR(64) | 是 |  |  |
| 6 | `file_size` | INTEGER |  |  |  |
| 7 | `data_type` | VARCHAR(50) | 是 |  |  |
| 8 | `access_status` | VARCHAR(20) |  | 'none' |  |
| 9 | `transfer_status` | VARCHAR(20) |  | 'none' |  |
| 10 | `received_at` | DATETIME |  |  |  |
| 11 | `original_hash_at_capture` | VARCHAR(64) | 是 |  |  |
| 12 | `hash_verification_status` | VARCHAR(20) |  | 'pending' |  |
| 13 | `source_platform` | VARCHAR(20) | 是 |  |  |
| 14 | `source_device_id` | VARCHAR | 是 |  |  |
| 15 | `captured_at` | DATETIME |  |  |  |
| 16 | `captured_by` | VARCHAR(50) | 是 |  |  |
| 17 | `storage_location` | VARCHAR(100) | 是 |  |  |
| 18 | `storage_path` | VARCHAR(255) | 是 |  |  |
| 19 | `execution_id` | VARCHAR(50) |  |  |  |

外键：`task_id` → `test_tasks.id`

唯一索引：`sqlite_autoindex_evidence_records_2`、`sqlite_autoindex_evidence_records_1`

**`network_evidence`** [0]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `evidence_id` | VARCHAR(50) |  |  |  |
| 2 | `task_id` | VARCHAR |  |  |  |
| 3 | `event_id` | VARCHAR(50) | 是 |  |  |
| 4 | `request_method` | VARCHAR(10) | 是 |  |  |
| 5 | `request_url` | TEXT | 是 |  |  |
| 6 | `request_headers` | JSON |  |  |  |
| 7 | `request_body_hash` | VARCHAR(64) |  |  |  |
| 8 | `response_status_code` | INTEGER |  |  |  |
| 9 | `response_headers` | JSON |  |  |  |
| 10 | `response_body_hash` | VARCHAR(64) |  |  |  |
| 11 | `received_at` | DATETIME |  |  |  |
| 12 | `received_data_hash` | VARCHAR(64) |  |  |  |
| 13 | `hash_match` | BOOLEAN |  | 0 |  |
| 14 | `direction` | VARCHAR(20) |  | 'outbound' |  |
| 15 | `destination_ip` | TEXT |  |  |  |
| 16 | `destination_domain` | VARCHAR(255) |  |  |  |

外键：`task_id` → `test_tasks.id`

唯一索引：`sqlite_autoindex_network_evidence_2`、`sqlite_autoindex_network_evidence_1`

**`reports`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `report_id` | VARCHAR(50) | 是 |  |  |
| 2 | `report_type` | VARCHAR(30) | 是 | 'task_execution' |  |
| 3 | `format_version` | INTEGER | 是 | '1' |  |
| 4 | `project_id` | VARCHAR |  |  |  |
| 5 | `environment_id` | VARCHAR |  |  |  |
| 6 | `task_id` | VARCHAR | 是 |  |  |
| 7 | `execution_id` | VARCHAR(50) |  |  |  |
| 8 | `title` | VARCHAR | 是 |  |  |
| 9 | `status` | VARCHAR(20) | 是 | 'generated' |  |
| 10 | `content` | JSON |  |  |  |
| 11 | `content_hash` | VARCHAR(64) |  |  |  |
| 12 | `evidence_count` | INTEGER | 是 | '0' |  |
| 13 | `step_count` | INTEGER | 是 | '0' |  |
| 14 | `generated_by` | VARCHAR |  |  |  |
| 15 | `generated_at` | DATETIME | 是 |  |  |
| 16 | `notes` | TEXT |  |  |  |

外键：`task_id` → `test_tasks.id`；`environment_id` → `test_environments.id`；`project_id` → `test_campaigns.id`

唯一索引：`ix_reports_report_id`、`sqlite_autoindex_reports_1`

### 2.5 能力目录

**`capability_catalog`** [17]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `capability_key` | VARCHAR(60) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `category` | VARCHAR(30) | 是 |  |  |
| 4 | `attack_stage` | VARCHAR(40) | 是 |  |  |
| 5 | `kind` | VARCHAR(30) | 是 |  |  |
| 6 | `risk_level` | VARCHAR(20) | 是 | 'medium' |  |
| 7 | `runner_key` | VARCHAR(60) |  |  |  |
| 8 | `status` | VARCHAR(20) | 是 | 'planned' |  |
| 9 | `description` | TEXT |  |  |  |
| 10 | `input_contract` | JSON |  |  |  |
| 11 | `output_contract` | JSON |  |  |  |
| 12 | `evidence_types` | JSON |  |  |  |
| 13 | `requires_authorization` | BOOLEAN | 是 | 1 |  |
| 14 | `created_at` | DATETIME | 是 |  |  |
| 15 | `updated_at` | DATETIME |  |  |  |
| 16 | `plain_purpose` | TEXT |  |  |  |
| 17 | `plain_results` | TEXT |  |  |  |
| 18 | `requires_tools` | JSON |  |  |  |
| 19 | `plan_hint` | TEXT |  |  |  |
| 20 | `probe_key` | VARCHAR(60) |  |  |  |

唯一索引：`sqlite_autoindex_capability_catalog_2`、`sqlite_autoindex_capability_catalog_1`

### 2.6 三级攻防模式

**`operation_mode_configs`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `config_id` | VARCHAR(50) | 是 |  |  |
| 2 | `laboratory_id` | VARCHAR | 是 |  |  |
| 3 | `current_mode` | VARCHAR(4) | 是 | 'L1' |  |
| 4 | `policy_version` | VARCHAR(50) |  |  |  |
| 5 | `mode_since` | DATETIME | 是 |  |  |
| 6 | `reason` | TEXT |  |  |  |
| 7 | `updated_by` | VARCHAR |  |  |  |
| 8 | `updated_at` | DATETIME |  |  |  |

外键：`laboratory_id` → `laboratories.id`

唯一索引：`ix_operation_mode_configs_laboratory_id`、`ix_operation_mode_configs_config_id`、`sqlite_autoindex_operation_mode_configs_1`

**`operation_mode_history`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `history_id` | VARCHAR(50) | 是 |  |  |
| 2 | `laboratory_id` | VARCHAR | 是 |  |  |
| 3 | `from_mode` | VARCHAR(4) |  |  |  |
| 4 | `to_mode` | VARCHAR(4) | 是 |  |  |
| 5 | `reason` | TEXT |  |  |  |
| 6 | `actor_id` | VARCHAR |  |  |  |
| 7 | `actor_name` | VARCHAR |  |  |  |
| 8 | `policy_version` | VARCHAR(50) |  |  |  |
| 9 | `checks` | JSON |  |  |  |
| 10 | `created_at` | DATETIME | 是 |  |  |

外键：`laboratory_id` → `laboratories.id`

唯一索引：`ix_operation_mode_history_history_id`、`sqlite_autoindex_operation_mode_history_1`

**`mode_policy_versions`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `version` | VARCHAR(50) | 是 |  |  |
| 2 | `mode` | VARCHAR(4) | 是 |  |  |
| 3 | `policy` | JSON | 是 |  |  |
| 4 | `policy_hash` | VARCHAR(64) |  |  |  |
| 5 | `created_by` | VARCHAR |  |  |  |
| 6 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`ix_mode_policy_versions_version`、`sqlite_autoindex_mode_policy_versions_1`

### 2.7 出口 / 采集 / 分析

**`egress_profiles`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `profile_id` | VARCHAR(50) | 是 |  |  |
| 2 | `name` | VARCHAR(120) | 是 |  |  |
| 3 | `kind` | VARCHAR(30) | 是 |  |  |
| 4 | `endpoint` | VARCHAR(500) |  |  |  |
| 5 | `auth_ref` | VARCHAR(200) |  |  |  |
| 6 | `ca_bundle_path` | VARCHAR(500) |  |  |  |
| 7 | `client_cert_path` | VARCHAR(500) |  |  |  |
| 8 | `client_key_path` | VARCHAR(500) |  |  |  |
| 9 | `verify_tls` | BOOLEAN | 是 | 1 |  |
| 10 | `waiver_acknowledged` | BOOLEAN | 是 | 0 |  |
| 11 | `is_active` | BOOLEAN | 是 | 0 |  |
| 12 | `notes` | TEXT |  |  |  |
| 13 | `status` | VARCHAR(20) | 是 | 'unverified' |  |
| 14 | `last_test_at` | DATETIME |  |  |  |
| 15 | `last_test_result` | JSON |  |  |  |
| 16 | `created_by` | VARCHAR |  |  |  |
| 17 | `created_at` | DATETIME | 是 |  |  |
| 18 | `updated_at` | DATETIME |  |  |  |
| 19 | `project_id` | VARCHAR |  |  |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`ix_egress_profiles_profile_id`、`sqlite_autoindex_egress_profiles_1`

**`crawl_runs`** [6]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `run_id` | VARCHAR(50) | 是 |  |  |
| 2 | `environment_id` | VARCHAR |  |  |  |
| 3 | `environment_ref` | VARCHAR(50) |  |  |  |
| 4 | `seed_url` | VARCHAR(500) | 是 |  |  |
| 5 | `keyword` | VARCHAR(200) |  |  |  |
| 6 | `max_pages` | INTEGER | 是 | '10' |  |
| 7 | `max_depth` | INTEGER | 是 | '1' |  |
| 8 | `delay_ms` | INTEGER | 是 | '500' |  |
| 9 | `respect_robots` | BOOLEAN | 是 | 1 |  |
| 10 | `status` | VARCHAR(20) | 是 | 'PLANNED' |  |
| 11 | `summary` | TEXT |  |  |  |
| 12 | `robots` | JSON |  |  |  |
| 13 | `pages` | JSON |  |  |  |
| 14 | `skipped` | JSON |  |  |  |
| 15 | `assets` | JSON |  |  |  |
| 16 | `hits` | JSON |  |  |  |
| 17 | `coverage` | JSON |  |  |  |
| 18 | `results_hash` | VARCHAR(64) |  |  |  |
| 19 | `error` | TEXT |  |  |  |
| 20 | `created_by` | VARCHAR |  |  |  |
| 21 | `created_at` | DATETIME | 是 |  |  |
| 22 | `finished_at` | DATETIME |  |  |  |
| 23 | `project_id` | VARCHAR |  |  |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`ix_crawl_runs_run_id`、`sqlite_autoindex_crawl_runs_1`

**`analysis_runs`** [15]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `run_id` | VARCHAR(50) | 是 |  |  |
| 2 | `input_type` | VARCHAR(20) | 是 |  |  |
| 3 | `input_value` | VARCHAR(500) | 是 |  |  |
| 4 | `environment_id` | VARCHAR |  |  |  |
| 5 | `environment_ref` | VARCHAR(50) |  |  |  |
| 6 | `operation_mode` | VARCHAR(4) |  |  |  |
| 7 | `status` | VARCHAR(20) | 是 | 'PLANNED' |  |
| 8 | `plan` | JSON |  |  |  |
| 9 | `results` | JSON |  |  |  |
| 10 | `summary` | TEXT |  |  |  |
| 11 | `step_total` | INTEGER | 是 | '0' |  |
| 12 | `step_executed` | INTEGER | 是 | '0' |  |
| 13 | `step_blocked` | INTEGER | 是 | '0' |  |
| 14 | `created_by` | VARCHAR |  |  |  |
| 15 | `created_at` | DATETIME | 是 |  |  |
| 16 | `finished_at` | DATETIME |  |  |  |
| 17 | `project_id` | VARCHAR |  |  |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`sqlite_autoindex_analysis_runs_1`

**`content_jobs`** [3]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `job_id` | VARCHAR(50) | 是 |  |  |
| 2 | `mode` | VARCHAR(20) | 是 |  |  |
| 3 | `query_text` | VARCHAR(500) |  |  |  |
| 4 | `scope` | VARCHAR(500) |  |  |  |
| 5 | `region` | VARCHAR(200) |  |  |  |
| 6 | `threshold` | FLOAT |  |  |  |
| 7 | `environment_id` | VARCHAR |  |  |  |
| 8 | `environment_ref` | VARCHAR(50) |  |  |  |
| 9 | `image_sha256` | VARCHAR(64) |  |  |  |
| 10 | `image_hash` | VARCHAR(64) |  |  |  |
| 11 | `status` | VARCHAR(20) | 是 | 'PLANNED' |  |
| 12 | `summary` | TEXT |  |  |  |
| 13 | `coverage` | JSON |  |  |  |
| 14 | `results` | JSON |  |  |  |
| 15 | `results_hash` | VARCHAR(64) |  |  |  |
| 16 | `error` | TEXT |  |  |  |
| 17 | `created_by` | VARCHAR |  |  |  |
| 18 | `created_at` | DATETIME | 是 |  |  |
| 19 | `finished_at` | DATETIME |  |  |  |
| 20 | `project_id` | VARCHAR |  |  |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`ix_content_jobs_job_id`、`sqlite_autoindex_content_jobs_1`

**`content_matches`** [10]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `match_id` | VARCHAR(50) | 是 |  |  |
| 2 | `job_id` | VARCHAR(50) | 是 |  |  |
| 3 | `match_type` | VARCHAR(20) | 是 |  |  |
| 4 | `source_url` | VARCHAR(1000) |  |  |  |
| 5 | `image_url` | VARCHAR(1000) |  |  |  |
| 6 | `similarity` | FLOAT |  |  |  |
| 7 | `snippet` | TEXT |  |  |  |
| 8 | `width` | INTEGER |  |  |  |
| 9 | `height` | INTEGER |  |  |  |
| 10 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`ix_content_matches_match_id`、`sqlite_autoindex_content_matches_1`

### 2.8 设备测试中心与平台限制

**`laboratories`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `laboratory_id` | VARCHAR(50) | 是 |  |  |
| 2 | `name` | VARCHAR | 是 |  |  |
| 3 | `description` | TEXT |  |  |  |
| 4 | `environment_id` | VARCHAR | 是 |  |  |
| 5 | `isolation_kind` | VARCHAR(30) | 是 | 'loopback' |  |
| 6 | `max_mode` | INTEGER | 是 | '1' |  |
| 7 | `snapshot_backend` | VARCHAR(20) | 是 | 'none' |  |
| 8 | `snapshot_reference` | VARCHAR(255) |  |  |  |
| 9 | `restore_verified_at` | DATETIME |  |  |  |
| 10 | `restore_verified_by` | VARCHAR |  |  |  |
| 11 | `restore_evidence` | JSON |  |  |  |
| 12 | `budget` | JSON |  |  |  |
| 13 | `status` | VARCHAR(20) | 是 | 'active' |  |
| 14 | `created_by` | VARCHAR |  |  |  |
| 15 | `created_at` | DATETIME | 是 |  |  |
| 16 | `updated_at` | DATETIME |  |  |  |
| 17 | `project_id` | VARCHAR |  |  |  |

外键：`environment_id` → `test_environments.id`；`project_id` → `test_campaigns.id`

唯一索引：`ix_laboratories_laboratory_id`、`sqlite_autoindex_laboratories_1`

**`lab_devices`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `device_ref` | VARCHAR(20) | 是 |  |  |
| 2 | `os_family` | VARCHAR(20) | 是 |  |  |
| 3 | `model` | VARCHAR(120) |  |  |  |
| 4 | `os_version` | VARCHAR(60) |  |  |  |
| 5 | `agent_version` | VARCHAR(40) |  |  |  |
| 6 | `status` | VARCHAR(20) | 是 | 'PENDING' |  |
| 7 | `scopes` | JSON |  |  |  |
| 8 | `device_token_hash` | VARCHAR(128) | 是 |  |  |
| 9 | `owner` | VARCHAR(100) |  |  |  |
| 10 | `environment_id` | VARCHAR |  |  |  |
| 11 | `note` | TEXT |  |  |  |
| 12 | `last_heartbeat` | DATETIME |  |  |  |
| 13 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`ix_lab_devices_device_ref`、`sqlite_autoindex_lab_devices_1`

**`lab_consents`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `device_id` | VARCHAR | 是 |  |  |
| 2 | `scope` | VARCHAR(40) | 是 |  |  |
| 3 | `action` | VARCHAR(20) | 是 |  |  |
| 4 | `actor` | VARCHAR(100) |  |  |  |
| 5 | `reason` | TEXT |  |  |  |
| 6 | `created_at` | DATETIME | 是 |  |  |

外键：`device_id` → `lab_devices.id`

唯一索引：`sqlite_autoindex_lab_consents_1`

**`lab_tasks`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `task_ref` | VARCHAR(20) | 是 |  |  |
| 2 | `device_id` | VARCHAR | 是 |  |  |
| 3 | `kind` | VARCHAR(30) | 是 |  |  |
| 4 | `status` | VARCHAR(20) | 是 | 'QUEUED' |  |
| 5 | `payload` | JSON |  |  |  |
| 6 | `result` | JSON |  |  |  |
| 7 | `reject_reason` | TEXT |  |  |  |
| 8 | `created_by` | VARCHAR(100) |  |  |  |
| 9 | `created_at` | DATETIME | 是 |  |  |
| 10 | `completed_at` | DATETIME |  |  |  |

外键：`device_id` → `lab_devices.id`

唯一索引：`ix_lab_tasks_task_ref`、`sqlite_autoindex_lab_tasks_1`

**`lab_events`** [11]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `device_id` | VARCHAR |  |  |  |
| 2 | `event_type` | VARCHAR(40) | 是 |  |  |
| 3 | `message` | TEXT | 是 |  |  |
| 4 | `payload` | JSON |  |  |  |
| 5 | `created_at` | DATETIME | 是 |  |  |

外键：`device_id` → `lab_devices.id`

唯一索引：`sqlite_autoindex_lab_events_1`

**`platform_limits`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `key` | VARCHAR(60) | 是 |  | 是 |
| 1 | `value` | JSON | 是 |  |  |
| 2 | `label` | VARCHAR(120) | 是 |  |  |
| 3 | `description` | TEXT |  |  |  |
| 4 | `group_key` | VARCHAR(40) | 是 | 'general' |  |
| 5 | `updated_by` | VARCHAR(100) |  |  |  |
| 6 | `updated_at` | DATETIME | 是 |  |  |

唯一索引：`sqlite_autoindex_platform_limits_1`

### 2.9 信息获取能力记录

**`info_capability_records`** [0]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `record_ref` | VARCHAR(32) | 是 |  |  |
| 2 | `category` | VARCHAR(40) | 是 |  |  |
| 3 | `sub_type` | VARCHAR(60) |  |  |  |
| 4 | `title` | VARCHAR(300) | 是 |  |  |
| 5 | `source_type` | VARCHAR(16) | 是 | 'SAMPLE' |  |
| 6 | `source_label` | VARCHAR(200) |  |  |  |
| 7 | `summary` | TEXT |  |  |  |
| 8 | `payload` | JSON |  |  |  |
| 9 | `status` | VARCHAR(20) | 是 | 'IDENTIFIED' |  |
| 10 | `sensitivity` | VARCHAR(16) | 是 | 'LOW' |  |
| 11 | `risk_level` | VARCHAR(16) |  |  |  |
| 12 | `target_ref` | VARCHAR(32) |  |  |  |
| 13 | `project_id` | VARCHAR |  |  |  |
| 14 | `task_id` | VARCHAR |  |  |  |
| 15 | `device_ref` | VARCHAR(64) |  |  |  |
| 16 | `tool_key` | VARCHAR(100) |  |  |  |
| 17 | `authorization_ref` | VARCHAR(200) |  |  |  |
| 18 | `approval_ref` | VARCHAR(200) |  |  |  |
| 19 | `is_stored` | BOOLEAN | 是 | 0 |  |
| 20 | `storage_location` | VARCHAR(500) |  |  |  |
| 21 | `retention_until` | DATETIME |  |  |  |
| 22 | `evidence_id` | VARCHAR(64) |  |  |  |
| 23 | `review_status` | VARCHAR(16) | 是 | 'NOT_REQUIRED' |  |
| 24 | `reviewed_by` | VARCHAR |  |  |  |
| 25 | `reviewed_at` | DATETIME |  |  |  |
| 26 | `review_note` | TEXT |  |  |  |
| 27 | `discovered_at` | DATETIME |  |  |  |
| 28 | `created_by` | VARCHAR |  |  |  |
| 29 | `created_at` | DATETIME | 是 |  |  |
| 30 | `updated_at` | DATETIME |  |  |  |

唯一索引：`ix_info_capability_records_record_ref`、`sqlite_autoindex_info_capability_records_1`

### 2.10 远程靶场

**`range_targets`** [3]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `target_ref` | VARCHAR(32) | 是 |  |  |
| 2 | `name` | VARCHAR(200) | 是 |  |  |
| 3 | `project_id` | VARCHAR |  |  |  |
| 4 | `target_type` | VARCHAR(32) | 是 |  |  |
| 5 | `address` | VARCHAR(500) | 是 |  |  |
| 6 | `port` | INTEGER |  |  |  |
| 7 | `environment_note` | TEXT |  |  |  |
| 8 | `owner` | VARCHAR(100) |  |  |  |
| 9 | `expires_at` | DATETIME |  |  |  |
| 10 | `authorization_scope` | JSON |  |  |  |
| 11 | `connection_mode` | VARCHAR(40) |  |  |  |
| 12 | `connection_status` | VARCHAR(20) | 是 | 'UNCHECKED' |  |
| 13 | `defense_log_status` | VARCHAR(20) | 是 | 'NOT_CONNECTED' |  |
| 14 | `is_active` | BOOLEAN | 是 | 0 |  |
| 15 | `last_checked_at` | DATETIME |  |  |  |
| 16 | `created_by` | VARCHAR |  |  |  |
| 17 | `created_at` | DATETIME | 是 |  |  |
| 18 | `updated_at` | DATETIME |  |  |  |

唯一索引：`ix_range_targets_target_ref`、`sqlite_autoindex_range_targets_1`

**`range_checks`** [2]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `check_ref` | VARCHAR(32) | 是 |  |  |
| 2 | `target_id` | VARCHAR | 是 |  |  |
| 3 | `status` | VARCHAR(20) | 是 | 'FAILED' |  |
| 4 | `dns` | JSON |  |  |  |
| 5 | `tcp` | JSON |  |  |  |
| 6 | `tls` | JSON |  |  |  |
| 7 | `http` | JSON |  |  |  |
| 8 | `duration_ms` | INTEGER |  |  |  |
| 9 | `error` | TEXT |  |  |  |
| 10 | `created_by` | VARCHAR |  |  |  |
| 11 | `created_at` | DATETIME | 是 |  |  |

唯一索引：`ix_range_checks_check_ref`、`sqlite_autoindex_range_checks_1`

### 2.11 观测与审计

**`api_endpoints`** [185]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `endpoint_identity` | VARCHAR(400) | 是 |  |  |
| 2 | `method` | VARCHAR(10) | 是 |  |  |
| 3 | `path` | VARCHAR(400) | 是 |  |  |
| 4 | `normalized_path` | VARCHAR(400) | 是 |  |  |
| 5 | `module` | VARCHAR(200) |  |  |  |
| 6 | `file_path` | VARCHAR(400) |  |  |  |
| 7 | `func_name` | VARCHAR(200) |  |  |  |
| 8 | `summary` | TEXT |  |  |  |
| 9 | `tags` | JSON |  |  |  |
| 10 | `auth_kind` | VARCHAR(30) | 是 | 'unknown' |  |
| 11 | `permission_source` | VARCHAR(20) | 是 | 'none' |  |
| 12 | `has_frontend_page` | BOOLEAN |  |  |  |
| 13 | `route_hash` | VARCHAR(64) | 是 |  |  |
| 14 | `status` | VARCHAR(20) | 是 | 'active' |  |
| 15 | `first_seen_at` | DATETIME | 是 |  |  |
| 16 | `last_seen_at` | DATETIME | 是 |  |  |
| 17 | `created_at` | DATETIME | 是 |  |  |
| 18 | `updated_at` | DATETIME | 是 |  |  |
| 19 | `auth_type` | VARCHAR(30) | 是 | 'unknown' |  |
| 20 | `permission_level` | VARCHAR(30) | 是 | 'UNKNOWN' |  |
| 21 | `discovery_source` | VARCHAR(30) | 是 | 'startup_scan' |  |
| 22 | `is_active` | BOOLEAN | 是 | 1 |  |
| 23 | `metadata_json` | JSON |  |  |  |

唯一索引：`ix_api_endpoints_endpoint_identity`、`sqlite_autoindex_api_endpoints_1`

**`api_calls`** [2765]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `call_id` | VARCHAR(32) | 是 |  |  |
| 2 | `correlation_id` | VARCHAR(64) | 是 |  |  |
| 3 | `method` | VARCHAR(10) | 是 |  |  |
| 4 | `path` | VARCHAR(400) | 是 |  |  |
| 5 | `status_code` | INTEGER | 是 |  |  |
| 6 | `ok` | BOOLEAN | 是 | 0 |  |
| 7 | `duration_ms` | FLOAT | 是 | 0 |  |
| 8 | `actor_id` | VARCHAR |  |  |  |
| 9 | `client_ip` | VARCHAR(64) |  |  |  |
| 10 | `req_bytes` | INTEGER |  |  |  |
| 11 | `resp_bytes` | INTEGER |  |  |  |
| 12 | `error_type` | VARCHAR(120) |  |  |  |
| 13 | `created_at` | DATETIME | 是 |  |  |
| 14 | `endpoint_id` | VARCHAR |  |  |  |
| 15 | `endpoint_identity` | VARCHAR(400) |  |  |  |
| 16 | `actor_type` | VARCHAR(20) | 是 | 'anonymous' |  |
| 17 | `route_class` | VARCHAR(20) | 是 | 'api' |  |

外键：`actor_id` → `users.id`；`endpoint_id` → `api_endpoints.id`

唯一索引：`ix_api_calls_call_id`、`sqlite_autoindex_api_calls_1`

**`audit_log`** [13]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `audit_id` | VARCHAR(32) | 是 |  |  |
| 2 | `actor_id` | VARCHAR |  |  |  |
| 3 | `actor_name` | VARCHAR(100) |  |  |  |
| 4 | `action` | VARCHAR(80) | 是 |  |  |
| 5 | `target_type` | VARCHAR(60) | 是 |  |  |
| 6 | `target_ref` | VARCHAR(200) |  |  |  |
| 7 | `before_json` | JSON |  |  |  |
| 8 | `after_json` | JSON |  |  |  |
| 9 | `result` | VARCHAR(20) | 是 | 'success' |  |
| 10 | `risk` | VARCHAR(10) | 是 | 'low' |  |
| 11 | `correlation_id` | VARCHAR(64) |  |  |  |
| 12 | `created_at` | DATETIME | 是 |  |  |
| 13 | `actor_type` | VARCHAR(20) | 是 | 'user' |  |
| 14 | `source_ip` | VARCHAR(64) |  |  |  |
| 15 | `campaign_id` | VARCHAR |  |  |  |

外键：`actor_id` → `users.id`；`campaign_id` → `test_campaigns.id`

唯一索引：`ix_audit_log_audit_id`、`sqlite_autoindex_audit_log_1`

### 2.12 项目源码档案与静态扫描（PI-001 / 迁移 0026 新增）

**`project_profiles`** [0]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `project_id` | VARCHAR | 是 |  |  |
| 2 | `source_kind` | VARCHAR(24) | 是 | 'local_repo' |  |
| 3 | `repo_url` | VARCHAR(512) |  |  |  |
| 4 | `repo_path` | VARCHAR(512) |  |  |  |
| 5 | `branch` | VARCHAR(128) |  |  |  |
| 6 | `commit_sha` | VARCHAR(64) |  |  |  |
| 7 | `credential_ref` | VARCHAR(200) |  |  |  |
| 8 | `tech_stack` | JSON |  |  |  |
| 9 | `entrypoints` | JSON |  |  |  |
| 10 | `build_hint` | VARCHAR(256) |  |  |  |
| 11 | `run_hint` | VARCHAR(256) |  |  |  |
| 12 | `profile_status` | VARCHAR(24) | 是 | 'draft' |  |
| 13 | `pending_reason` | TEXT |  |  |  |
| 14 | `last_scan_id` | VARCHAR(32) |  |  |  |
| 15 | `last_scanned_at` | DATETIME |  |  |  |
| 16 | `created_by` | VARCHAR |  |  |  |
| 17 | `created_at` | DATETIME | 是 | CURRENT_TIMESTAMP |  |
| 18 | `updated_at` | DATETIME | 是 | CURRENT_TIMESTAMP |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`sqlite_autoindex_project_profiles_2`、`sqlite_autoindex_project_profiles_1`

**`project_source_scans`** [0]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `id` | VARCHAR | 是 |  | 是 |
| 1 | `project_id` | VARCHAR | 是 |  |  |
| 2 | `scan_id` | VARCHAR(32) | 是 |  |  |
| 3 | `trigger` | VARCHAR(24) | 是 | 'manual' |  |
| 4 | `status` | VARCHAR(16) | 是 | 'PENDING' |  |
| 5 | `source_path` | VARCHAR(512) |  |  |  |
| 6 | `commit_sha` | VARCHAR(64) |  |  |  |
| 7 | `branch` | VARCHAR(128) |  |  |  |
| 8 | `file_total` | INTEGER |  |  |  |
| 9 | `languages` | JSON |  |  |  |
| 10 | `dependencies` | JSON |  |  |  |
| 11 | `configs` | JSON |  |  |  |
| 12 | `entrypoints` | JSON |  |  |  |
| 13 | `modules` | JSON |  |  |  |
| 14 | `risks` | JSON |  |  |  |
| 15 | `build_hint` | VARCHAR(256) |  |  |  |
| 16 | `run_hint` | VARCHAR(256) |  |  |  |
| 17 | `evidence_id` | VARCHAR(64) |  |  |  |
| 18 | `error` | TEXT |  |  |  |
| 19 | `created_by` | VARCHAR |  |  |  |
| 20 | `started_at` | DATETIME |  |  |  |
| 21 | `finished_at` | DATETIME |  |  |  |
| 22 | `created_at` | DATETIME | 是 | CURRENT_TIMESTAMP |  |

外键：`project_id` → `test_campaigns.id`

唯一索引：`ix_project_source_scans_scan_id`、`sqlite_autoindex_project_source_scans_1`

### 2.13 框架表

**`alembic_version`** [1]

| # | 列 | 类型 | 非空 | 默认 | 主键 |
|---|---|---|---|---|---|
| 0 | `version_num` | VARCHAR(32) | 是 |  | 是 |

唯一索引：`sqlite_autoindex_alembic_version_1`

### 2.14 未登记分组（需补进 GROUPS）

**`execution_node_events`** [0] 列：id、node_pk、event_id、event_type、actor_id、actor_name、detail、created_at

**`execution_nodes`** [0] 列：id、node_ref、name、node_type、host、os_name、arch、agent_version、status、capability_tags、declared_tools、max_concurrency、running_tasks、project_id、token_hash、token_hint、token_rotated_at、last_heartbeat_at、notes、created_by、created_at、updated_at

**`finding_events`** [0] 列：id、finding_pk、event_id、event_type、from_status、to_status、actor_id、actor_name、note、payload、created_at

**`findings`** [0] 列：id、finding_id、project_id、environment_id、target_id、task_id、execution_id、tool_key、tool_version、fingerprint、kind、title、severity、status、subject、detail、recommendation、occurrences、first_seen_at、last_seen_at、resolved_at、verified_at、assignee_id、resolution_note、ignored_reason、evidence_ids、source、created_at、updated_at

**`task_queue`** [0] 列：id、job_ref、task_id、campaign_id、requested_by、status、priority、attempt、max_attempts、available_at、lease_token、lease_expires_at、worker_pk、execution_id、cancel_requested、timeout_seconds、lease_seconds、last_error、started_at、finished_at、created_at、updated_at、generation、requirements

**`tool_execution_runs`** [0] 列：id、run_ref、tool_pk、tool_key、tool_version、project_id、environment_id、target_id、status、state_at_start、params、command、exit_code、raw_stdout、raw_stderr、result、artifacts、error、worker_ref、requested_by、started_at、finished_at、duration_ms、created_at

**`tool_health_checks`** [0] 列：id、check_ref、tool_key、tool_source、check_type、installation_status、version、path、probe_command、adapter_status、compatible、ready、blocked_at、detail、changes、duration_ms、actor_id、actor_name、created_at

**`tool_state_events`** [0] 列：id、event_ref、tool_pk、from_state、to_state、action、result、actor_id、actor_name、reason、error、detail、created_at

**`worker_events`** [0] 列：id、worker_pk、event_id、event_type、actor_id、actor_name、detail、created_at

**`workers`** [0] 列：id、worker_ref、name、host、process_id、version、node_pk、configured_status、status、capability_tags、max_concurrency、running_tasks、started_at、last_heartbeat_at、token_hash、token_hint、token_rotated_at、notes、created_by、created_at、updated_at、os_name、arch、cpu_cores、memory_mb、declared_tools、runtime_versions、network_caps、environments

**`workflow_approvals`** [0] 列：id、approval_ref、run_id、node_run_id、node_key、status、title、instruction、requested_by、decided_by、decision_reason、requested_at、decided_at、created_at

**`workflow_definitions`** [0] 列：id、workflow_ref、project_id、name、description、status、current_version、enabled、created_by、created_at、updated_at

**`workflow_events`** [0] 列：id、event_ref、run_id、node_run_ref、event_type、from_status、to_status、actor_id、actor_name、detail、created_at

**`workflow_node_runs`** [0] 列：id、node_run_ref、run_id、node_key、node_type、title、status、attempt、depends_on、on_failure、tool_key、params、requires_approval、tool_run_ref、approval_ref、result、error、started_at、finished_at、duration_ms、created_at

**`workflow_runs`** [0] 列：id、run_ref、definition_id、workflow_ref、version_id、version_no、project_id、environment_id、status、idempotency_key、idempotent_replay、input、output、node_total、node_succeeded、node_failed、node_skipped、error、triggered_by、started_at、finished_at、duration_ms、created_at

**`workflow_versions`** [0] 列：id、definition_id、version、status、graph、content_hash、node_count、frozen_at、frozen_by、created_by、created_at

- 实测：库中 64 张表、ORM 62 张表；只有表无模型：network_evidence；只有模型无表：无。
- `network_evidence` 是历史「有表无模型」的死表（0019 之前遗留），本轮未接管、未删除，也不对外提供接口。
- 0024 之前 `roles` / `permissions` / `user_roles` 三表为空且**没有角色→权限关联**，RBAC 名存实亡；0024 建 `role_permissions` 并把 `rbac_catalog` 的 4 角色 / 44 权限码 / 88 条关联幂等写入。
- `project_memberships` 目前 0 行：没有任何用户的项目角色被自动分配（迁移只把 `is_superuser=1` 映射为全局 `superadmin`）。

---

## 4. 迁移操作手册（实测可用）

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m backend.db.migrate current   # 当前版本
.\backend\venv\Scripts\python.exe -m backend.db.migrate head      # 代码 head
.\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade   # 升级（SQLite 自动备份 <db>.bak-<时间戳>）
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify    # 必须输出 at head
```

回滚（`migrate.py` 没有 downgrade 子命令，用 Alembic API，且**只在副本库上做**）：
```python
from alembic import command
from backend.db.migrate import build_alembic_config
cfg = build_alembic_config("sqlite:///D:/path/to/copy.db")
command.downgrade(cfg, "0023_info_capability")
command.upgrade(cfg, "head")
```

---

## 5. 变更纪律

1. 改结构只能走 Alembic 迁移；禁止直接改库文件、禁止改历史迁移（发现写错就新建一条修）。
2. 新增表/列必须同时更新：本文件（重跑 `scripts/audit/gen_database_schema_doc.py`）、`docs/api/04`、前端 `types/api.ts`（若对外暴露）。
3. 种子数据必须幂等（按业务码判重），重复 `upgrade` 不得产生重复行。
4. 迁移前必须确认：`current` / `head`、目标库用途、已有备份；迁移失败先分析，不允许靠删表清库过关。
5. 降级只在副本上验证，且必须写 `downgrade`。
