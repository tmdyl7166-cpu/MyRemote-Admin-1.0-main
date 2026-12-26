# LOCAL_AI P3 数据库迁移记录（0036_local_ai_models）

- 任务：`TASK-LOCAL-AI-P3-001`（P3A-03 / P3A-09）
- 日期：2026-12-26（UTC+8）
- 迁移文件：`backend/alembic/versions/0036_local_ai_models.py`
- 迁移链：`0035_execution_control` → **`0036_local_ai_models`**（单 revision，`down_revision="0035_execution_control"`）
- 当前状态：代码与**隔离临时库**已完成升级/降级/再升级往返验证（`LOGIC_VERIFIED`）；**仓库主库 `test_database.db` 未迁移**（仍 `0035_execution_control` / 69 表 / SHA-256 `6f9f161239ac061695f09f985d36514f876b26588465cd6eece6a341df10e1b3`），部署前需备份后迁移。

---

## 1. 基线（迁移前实测）

| 项 | 值 |
|---|---|
| 主库文件 | `test_database.db`（仓库根，Git 忽略） |
| 主库 SHA-256 | `6f9f161239ac061695f09f985d36514f876b26588465cd6eece6a341df10e1b3` |
| 主库 Alembic 版本 / 表数 | `0035_execution_control` / 69 表 |
| ORM 模型数（迁移前） | 67 个（差额含 `network_evidence` 等历史遗留，**本次不触碰**） |
| 权限 / 角色权限（迁移前） | 51 / 105 |
| 迁移前代码 head | `0035_execution_control` |

---

## 2. 迁移内容（仅新增，不改既有业务表）

### 2.1 新增 5 张表（模型领域）

| 表 | 主要列 | 唯一约束 / 索引 / 外键 |
|---|---|---|
| `model_artifacts` | `id`, `artifact_ref`, `name`, `description`, `family`, `source`, `format`(默认 `GGUF`), `project_id`, `status`(默认 `REGISTERED`), `created_by`, `created_at`, `updated_at`, `deleted_at` | 唯一 `artifact_ref`；索引 `artifact_ref`/`status`/`project_id`/`created_at`/`ix_model_artifacts_project_status(project_id,status)`；`project_id → test_campaigns.id ON DELETE SET NULL`；`created_by → users.id ON DELETE SET NULL` |
| `model_versions` | `id`, `version_ref`, `artifact_id`, `version`, `format`, `storage_ref`, `file_size`, `sha256`, `architecture`, `quantization`, `context_length`, `source`, `model_metadata`(JSON), `status`, `file_status`(默认 `VALID`), `validated_at`, `created_by`, `created_at`, `updated_at` | 唯一 `version_ref`、`(artifact_id, version)`；索引 `artifact_id`/`sha256`/`status`/`created_at`；`artifact_id → model_artifacts.id ON DELETE CASCADE`；`created_by → users.id ON DELETE SET NULL` |
| `model_instances` | `id`, `instance_ref`, `version_id`, `project_id`, `runtime`(默认 `llama.cpp`), `host`, `port`, `process_id`, `process_identity`, `status`(默认 `STOPPED`), `runtime_config`(JSON), `resource_summary`(JSON), `error_code`, `error_message`, `started_at`, `stopped_at`, `last_health_check`, `created_by`, `created_at`, `updated_at` | 唯一 `instance_ref`；索引 `instance_ref`/`version_id`/`project_id`/`status`/`created_at`；`version_id → model_versions.id ON DELETE RESTRICT`；`project_id → test_campaigns.id ON DELETE SET NULL`；`created_by → users.id ON DELETE SET NULL` |
| `model_capabilities` | `id`, `version_id`, `capability_key`, `capability_value`(JSON), `verified`(默认 0), `verification_ref`, `created_at`, `updated_at` | 唯一 `(version_id, capability_key)`；索引 `version_id`；`version_id → model_versions.id ON DELETE CASCADE` |
| `model_test_runs` | `id`, `test_run_ref`, `instance_id`, `version_id`, `project_id`, `trace_id`, `test_type`(默认 `chat_completion`), `status`, `latency_ms`, `first_token_latency_ms`, `tokens_per_second`, `prompt_tokens`, `completion_tokens`, `memory_usage`(JSON), `result_summary`(JSON), `error_code`, `error_message`, `evidence_ref`, `created_by`, `created_at`, `started_at`, `finished_at` | 唯一 `test_run_ref`；索引 `test_run_ref`/`instance_id`/`version_id`/`project_id`/`trace_id`/`status`/`created_at`；外键指向 `model_instances`/`model_versions`/`test_campaigns`/`users`（`created_by` `SET NULL`） |

说明：`storage_ref` 仅保存相对受控存储根的路径，**不保存绝对路径/文件 blob**；`process_identity` 仅在实例表内部保存用于 PID 身份核对，API 不返回；`model_test_runs` 不保存 prompt/system_prompt。

### 2.2 权限种子（幂等）

- 新增 3 个权限码：`model.read`（模型读取）、`model.manage`（模型管理）、`model.execute`（模型执行）。
- 角色映射：`superadmin` → `model.read/manage/execute`；`redteam` → `model.read/execute`；`blueteam` → `model.read`；`observer` → `model.read`。
- 幂等：`_seed_model_permissions()` 存在则复用/更新描述，角色映射存在则跳过。
- 迁移后权限/角色权限：**54 / 112**（`backend/core/rbac_catalog.py` 同步新增，`WRITE_PERMISSION_CODES` 含 `model.manage`,`model.execute`）。
- `downgrade()`：`_remove_model_permissions()` 删除 3 个权限及其角色映射 → 逆序删除 5 张表（`model_test_runs → model_capabilities → model_instances → model_versions → model_artifacts`）。

### 2.3 明确不修改

- 不修改任何既有业务表结构与数据；不触碰 `network_evidence`（保持 0 行 / 17 列 / 无 ORM 的既有状态）；不修改 `test_campaigns`/`test_tasks`/`attack_tools` 语义；不改历史迁移文件。

---

## 3. 验证证据（隔离临时库，不触碰主库）

测试：`backend/tests/test_local_ai_p3_migrations.py::test_migration_0036_isolated_upgrade_downgrade_upgrade`  
命令：`.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_local_ai_p3_migrations.py -q`  
最近结果：**`1 passed`**（P3-A 专项运行；全量回归见 `LOCAL_AI_P3_TEST_REPORT.md`）。

断言覆盖（实测）：

1. `run_migrations(tmp_db, backup=False)` → 到达 `0036_local_ai_models`；5 张表存在；ORM 表数 = **72**；每张模型表的实际列集合与 ORM 列集合完全一致（`db_cols == orm_cols`）。
2. 关键索引存在：`ix_model_artifacts_project_status`、`ix_model_instances_project_id`、`ix_model_versions_sha256`、`ix_model_artifacts_artifact_ref`、`ix_model_instances_status` 等。
3. 6 个命名唯一约束存在于 ORM 元数据：`uq_model_artifact_ref`、`uq_model_version_ref`、`uq_model_version_artifact_version`、`uq_model_instance_ref`、`uq_model_capability_version_key`、`uq_model_test_run_ref`；SQLite 继承唯一约束实际生效（重复 `artifact_ref` 插入触发 `IntegrityError`）。
4. 权限计数 54 / 112；`model.manage` 仅 `superadmin`，`model.read` 为 4 角色，`model.execute` 为 `superadmin + redteam`；`version_num=0036_local_ai_models`；`network_evidence` 0 行。
5. 插入既有业务样本（`test_campaigns` `P3-C1`、`test_tasks` `P3-T1`）→ `downgrade(0035_execution_control)`：5 张模型表不存在、`network_evidence` 仍在、`version_num=0035_execution_control`、权限 51 / 角色权限 105、`model.*` 权限被移除、业务样本与 `network_evidence` 保留。
6. 再次升级（含重复 `run_migrations` 两次幂等重放）→ 回到 `0036_local_ai_models`，54/112、业务样本保留、`model_artifacts` 0 行、`network_evidence` 0 行。

> 说明：测试在 `tmp_path` 下独立 SQLite 文件执行，经 `backend/tests/conftest.py` 的 `migration_revision`/临时 `DATABASE_URL` 注入，不会打开或写入 `test_database.db`。

---

## 4. 部署与回滚手册（真实命令）

> **主库当前仍为 0035**。代码已要求 `0036_local_ai_models`；`backend/main.py` 启动时 `verify_database_revision()` 会拒绝在未迁移的库上启动。部署/真机验收前必须按下面步骤迁移；本阶段未执行。

```powershell
Set-Location D:\D\MyRemote-Admin-1.0-main

# 1) 只读确认当前主库版本与哈希（应为 0035 / 69 表 / 6f9f1612...e1b3）
.\backend\venv\Scripts\python.exe -m backend.db.migrate current
Get-FileHash -Algorithm SHA256 test_database.db

# 2) 升级前备份：migrate.py 默认会走 SQLite 在线备份 API 生成 test_database.db.bak-<时间戳>
#    （备份文件已被 .gitignore 的 *.db 与 *.bak-* 规则忽略，不提交）
.\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade

# 3) 校验到达 head
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify

# 4) 如需回滚（仅回滚 0036；不会恢复被删除的模型业务数据，回滚前请先备份）
.\backend\venv\Scripts\python.exe -m backend.db.migrate downgrade --to 0035_execution_control
# 若需从升级前备份恢复：停止后端 → 用备份文件覆盖 test_database.db → 重新启动
```

迁移入口：`backend/db/migrate.py`（`upgrade` 默认自动备份；`verify` 只读校验；`downgrade --to` 回退）。禁止跳过备份直接对主库执行迁移；禁止在生产库上运行 `--no-backup`。

---

## 5. 未验证与边界

- **未在主库上执行 0036**：按任务边界主库保持 `0035` 基线；部署/真机验收前由管理员按 §4 执行（属于真实部署动作，不写入本次证据）。
- 真实业务数据（模型/实例/测试记录）在主库均为 0 行（未迁移、未写入）；所有模型业务测试使用临时库 + 合成 GGUF 头文件，不代表真实模型推理。
- 旧 P0/P1/P2 证据 JSON 与验收报告未修改；P3 证据见 `docs/status/evidence/local_ai_p3_verification.json`。

（完）