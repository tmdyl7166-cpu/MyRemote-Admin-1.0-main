# 数据库结构与迁移说明（DATABASE_SCHEMA）

> 生成方式：在空开发库上真实执行 `python -m backend.db.migrate upgrade`，再用 `PRAGMA table_info` 导出实际结构（**不是**从文档抄写）。
> 生成时点：2026-12-24 · 数据库：`sqlite:///./test_database.db`（`backend/core/config.py` 的 `DATABASE_URL` 默认值）
> 迁移 head：`0019_recon_cookie_redirect`（`migrate upgrade` + `verify` 实测通过，2026-12-24 设备中心 + 限制中心 + 两条侦察能力）

---

## 1. 关键事实

| 项 | 实测值 |
|---|---|
| Alembic 版本 | 19 个：`0001_baseline_core` … `0016_crawler_runs`、`0017_user_display_name`、`0018_redteam_lab`、`0019_recon_cookie_redirect` |
| ORM 模型表 | **36 张**（`backend/db/models.py`，含 `task_steps`、`credentials`、`capability_catalog`、`tool_imports`、`reports`、4 张模式表、`attack_tools`、`analysis_runs`、`egress_profiles`、`content_jobs`、`content_matches`、`crawl_runs`，以及 0018 新增的 `lab_devices`/`lab_consents`/`lab_tasks`/`lab_events`/`platform_limits`） |
| 库中实际表 | **38 张** = 36 ORM 表 + `alembic_version` + **`network_evidence`**（有表无模型的死表） |
| 种子数据 | `attack_scenarios` 8 行、`test_tools` 3 行（3 个真实 Runner）、`capability_catalog` 17 行（**10 条 `available`＝3 Runner + 7 只读探针**，7 条 `planned`）、`attack_tools` 32 行 |
| 裸 SQL 未纳管 | `migrations/001–013`，共 **13 个** SQL，运行库中**不存在**这些表 |
| 迁移入口 | `backend/db/migrate.py`（`current / head / verify / upgrade [--no-backup]`） |
| 中文 Windows 兼容 | **本轮修复**：`migrate.py` 以 UTF-8 读 `alembic.ini`（原实现用 Alembic 默认 locale 编码，GBK 下崩溃） |

> 38 张表的构成（实测 `sqlite_master` 计数，2026-12-24）：`alembic_version` + **36 张 ORM 表**（含后期新增的 `capability_catalog`、`tool_imports`、`reports`、4 张模式表、`attack_tools`、`analysis_runs`、`egress_profiles`、`content_jobs`、`content_matches`、`crawl_runs`、5 张设备中心/限制表）+ `network_evidence`（有表无模型的历史死表，未接管也未删除）。

---

## 2. 实际表清单与列（33 张）

> 方括号内为迁移后的真实行数。

### 2.1 身份与权限

| 表 | 列 |
|---|---|
| `users` [5] | id, username, email, password_hash, **display_name**（0017 新增，界面展示名，如「夜灵」）, is_superuser, is_active, **role**（admin/observer/**operator**，0018 扩展）, **permissions**（0018 新增，JSON 模块权限，admin/superuser 不受限）, date_joined, last_login |
| `roles` [0] | id, name, description, is_system_role |
| `permissions` [0] | id, name, codename, description |
| `user_roles` [0] | user_id, role_id, assigned_at |

### 2.2 项目 / 环境 / 目标

| 表 | 列 |
|---|---|
| `test_campaigns` [0] | id, campaign_id, name, description, scope, status, start_date, end_date, created_by, created_at |
| `test_environments` [0] | id, environment_id, name, env_type, isolation_level, project_id, status, config, network_cidr, description, created_by, created_at, updated_at, authorization_status, authorized_by, authorization_reference, authorization_expires_at, isolation_verified, last_check_status, last_check_at, isolation_evidence, isolation_verified_at, **credential_ref** |
| `environment_targets` [0] | id, target_id, environment_id, name, target_type, address, port, path, protocol, enabled, notes, created_by, created_at, verified_ips, verified_at |
| `environment_checks` [0] | id, check_id, environment_id, status, checks, results, checked_by, checked_at |
| `credentials` [0] | id, credential_id, name, kind, provider, reference, username, description, secret_fingerprint, status, project_id, created_by, created_at, updated_at, rotated_at, last_used_at, last_used_by |

> `credentials` 只保存**秘密的存放位置**（凭据管理器目标名 / 环境变量名 / 文件路径 / 外部说明），不保存密码、私钥、Token 明文；`test_environments.credential_ref` 存 `credentials.id`。

### 2.3 场景 / 工具 / 任务

| 表 | 列 |
|---|---|
| `attack_scenarios` [8] | id, scenario_id, name, category, version, description, execution_conditions, allowed_tools, authorization_requirement, expected_result, evidence_requirements, risk_level, status, created_by, created_at, updated_at |
| `test_tools` [3] | id, tool_id, name, category, purpose, version, plugin_key, runtime, environment_requirements, authorization_requirement, resource_limits, timeout_seconds, execution_status, enabled, risk_level, created_at, updated_at |
| `test_tasks` [3] | id, task_id, campaign_id, name, description, platform, scope, technique, status, ai_agent_id, approved_at, approved_by, started_at, completed_at, evidence_requirements, priority, created_at, environment_id, scenario_id, tool_id, target, created_by, updated_at, submitted_at, paused_at, reject_reason, policy_decision, **laboratory_id**, **operation_mode**, **mode_policy_version**（0013 新增 3 列） |
| `task_executions` [0] | id, execution_id, task_id, runner_key, status, attempt_number, started_at, finished_at, output_summary, output, error, created_at |
| `task_events` [0] | id, event_id, task_id, campaign_id, event_category, event_type, source, action, status, message, payload, evidence_ids, created_at |
| `task_approvals` [0] | id, approval_id, task_id, action, actor_id, comment, created_at |
| `task_steps` [0] | id, step_id, task_id, execution_id, step_no, name, status, started_at, finished_at, duration_ms, log_ref, error, created_at, updated_at |
| `policy_evaluations` [0] | id, evaluation_id, task_id, campaign_id, stage, decision, checks, reasons, evaluated_by, created_at |

### 2.4 证据

| 表 | 列 |
|---|---|
| `evidence_records` [0] | id, evidence_id, task_id, event_id, marker_id, file_hash, file_size, data_type, access_status, transfer_status, received_at, original_hash_at_capture, hash_verification_status, source_platform, source_device_id, captured_at, captured_by, storage_location, storage_path, execution_id |
| `network_evidence` [0] | id, evidence_id, task_id, event_id, request_method, request_url, request_headers, request_body_hash, response_status_code, response_headers, response_body_hash, received_at, received_data_hash, hash_match, direction, destination_ip, destination_domain |

### 2.5 攻方能力与工具接入（0010 新增）

| 表 | 列 |
|---|---|
| `capability_catalog` [15] | id, capability_key, name, category, attack_stage, kind, risk_level, runner_key, status, description, input_contract, output_contract, evidence_types, requires_authorization, **plain_purpose, plain_results, requires_tools, plan_hint, probe_key**（0014 新增 5 列）, created_at, updated_at |
| `tool_imports` [1] | id, import_id, filename, stored_path, size_bytes, sha256, language, entrypoint, dependencies, risk_flags, capability_tags, declared_plugin_key, declared_category, status, health_check, reviewer, reviewed_at, notes, created_by, created_at |

> `capability_catalog.status` 只有 `available` / `planned` 两种：`available` 必须绑定真实 `runner_key`（否则 `/capabilities/inventory` 会把它列入 `misconfigured_available_capabilities`）；`planned` 必须无 runner，调用时固定返回 `not_implemented`。
> `capability_catalog.kind` 限定 `static_check` / `behavior_sim` / `isolated_validation`，用于区分"静态检查、行为模拟、隔离验证"，禁止用同一种执行方式冒充。
> `tool_imports` 只登记上传文件的元信息与静态分析结论（`dependencies` / `risk_flags` / `capability_tags` 为 JSON），文件本体落 `var/tool_imports/<import_id>/`；`status` 取值 `pending_review` / `approved` / `rejected`；`health_check` 存 `adapter_ok` / `no_runner` / `not_adaptable` / `adapter_problem` 的结论与时间。**平台不执行导入文件**。

### 2.6 攻方工具台账与手动分析（0014 新增，2026-12-24 实测列）

| 表 | 行数 | 列 |
|---|---|---|
| `attack_tools` | 32 | id, tool_key, name, group_key, group_label, purpose, plain_results, install_hint, safety_boundary, detect_kind, detect_command, version_command, required_for, status, last_checked_at, created_at, updated_at |
| `analysis_runs` | 10 | id, run_id, input_value, input_type, environment_id, operation_mode, status, summary, plan（JSON）, results（JSON）, results_hash, step_total, step_executed, step_blocked, created_at, finished_at |

> 索引（实测）：`attack_tools` 上 `ix_attack_tools_tool_key`（唯一）、`ix_attack_tools_group_key`；`analysis_runs` 上 `ix_analysis_runs_run_id`（唯一）、`ix_analysis_runs_environment_id`、`ix_analysis_runs_created_at`。
> `attack_tools.group_key` 五组：`offense`（侦察/漏扫/C2/提权横向）、`defense`（Wazuh/Zeek/Wireshark）、`lab`（Docker/Juice Shop/WebGoat）、`reverse`（Ghidra/JADX/Frida）、`base`（Python/Node/Git）。`detect_kind` 取 `which` / `docker_image`；`status` 只由真实探测写入（`installed` / `not_installed`），不接受手工置位。
> `analysis_runs.plan`/`results` 为 JSON：方案含每步 `plain_purpose`/`plain_results`/`executable`/`blocked_reason`/`requires_tools`；结果含逐 step 的 `status`/`summary`/`findings`/`evidence`/`error`。`results_hash` = 对 results 规范化 JSON 取 sha256，漂移即不匹配。

### 2.7 三级攻防模式（0013 新增，2026-12-24 实测列）

| 表 | 行数 | 列 |
|---|---|---|
| `laboratories` | 1 | id, laboratory_id, name, description, environment_id, isolation_kind, max_mode, snapshot_backend, snapshot_reference, restore_verified_at, restore_verified_by, restore_evidence, budget, status, created_by, created_at, updated_at |
| `mode_policy_versions` | 2 | id, version, mode, policy, policy_hash, created_by, created_at |
| `operation_mode_configs` | 1 | id, config_id, laboratory_id（唯一）, current_mode, policy_version, mode_since, reason, updated_by, updated_at |
| `operation_mode_history` | 2 | id, history_id, laboratory_id, from_mode, to_mode, reason, actor_id, actor_name, policy_version, checks, created_at |

> 索引（实测 `sqlite_master`）：`laboratories` 上 `ix_laboratories_laboratory_id`、`ix_laboratories_environment_id`；`mode_policy_versions` 上 `ix_mode_policy_versions_version`、`ix_mode_policy_versions_mode`；`operation_mode_configs` 上 `ix_operation_mode_configs_config_id`、`ix_operation_mode_configs_laboratory_id`；`operation_mode_history` 上 `ix_operation_mode_history_history_id`、`ix_operation_mode_history_laboratory_id`、`ix_operation_mode_history_created_at`。
> `mode_policy_versions` 只追加不修改：每次切换写一条 `MPV-` + `policy`(JSON) + `policy_hash`(sha256)；`operation_mode_configs` 一个实验室一行，存当前模式与当前版本；`operation_mode_history` 存 `from/to/reason/actor/checks` 供审计。
> `test_tasks` 的三列在**任务创建时冻结**，之后不随实验室当前模式变化；执行前由 `policy_engine` 的 9.2 段比对，不一致即拒绝。

### 2.8 攻方出口与内容匹配（0015 新增，2026-12-24 实测列）

| 表 | 行数 | 列 |
|---|---|---|
| `egress_profiles` | 2 | id, profile_id, name, kind, endpoint, auth_ref, ca_bundle_path, client_cert_path, client_key_path, verify_tls, waiver_acknowledged, is_active, notes, status, last_test_at, last_test_result, created_by, created_at, updated_at |
| `content_jobs` | 3 | id, job_id, mode, query_text, scope, region, threshold, environment_id, environment_ref, image_sha256, image_hash, status, summary, coverage（JSON）, results（JSON）, results_hash, error, created_by, created_at, finished_at |
| `content_matches` | 10 | id, match_id, job_id, match_type, source_url, image_url, similarity, snippet, width, height, created_at |

> 索引（实测 `sqlite_master`）：`egress_profiles` 上 `ix_egress_profiles_profile_id`（唯一）、`ix_egress_profiles_kind`、`ix_egress_profiles_is_active`、`ix_egress_profiles_created_at`；`content_jobs` 上 `ix_content_jobs_job_id`（唯一）、`ix_content_jobs_mode`、`ix_content_jobs_status`、`ix_content_jobs_created_at`；`content_matches` 上 `ix_content_matches_match_id`（唯一）、`ix_content_matches_job_id`、`ix_content_matches_created_at`（共 11 个显式索引 + 3 个唯一自增索引）。
> `egress_profiles.kind` 四类：`proxy`（HTTP 正向代理）、`socks_proxy`、`ip_lookup`（出口 IP 查询 API）、`client_cert`（mTLS 客户端证书）。**不存密钥**：`auth_ref` 只存环境变量名（运行时 `resolve_auth` 取值），证书只存 `ca_bundle_path`/`client_cert_path`/`client_key_path` 文件路径；接口返回前 `sanitize_endpoint()` 剥掉 `user:pass@`。
> 代理类配置必须 `waiver_acknowledged=true`（服务层 422 强制），因为它绕开 `HttpBudget` 的对端 IP 固定校验；每次经代理取证的结果里固定写 `pinning_waived=true` + `waiver_note`，如实标注豁免范围。
> `content_jobs.mode` 两种：`image`（`image_sha256` + `image_hash` 存参考图指纹，原图不入库）、`keyword`；`threshold` 仅图片模式有效（默认 0.85）；`scope` 为目标网址/域名，`region` 当前只作记录（单独使用时任务被置 `BLOCKED` + `error=region_provider_missing`）；`results.coverage` 记页面/图片级计数，`results_hash` = 结果规范化 JSON 的 sha256。
> `content_matches.match_type`：`page_text`（正文关键词片段）/`image_alt`（图片说明命中）/`image_similarity`（相似度命中，带 `similarity`/`width`/`height`）。

### 2.9 爬虫采集（0016 新增，2026-12-24 实测列）

| 表 | 行数 | 列 |
|---|---|---|
| `crawl_runs` | 5 | id, run_id, environment_id, environment_ref, seed_url, keyword, max_pages, max_depth, delay_ms, respect_robots, status, summary, robots（JSON）, pages（JSON）, skipped（JSON）, assets（JSON）, hits（JSON）, coverage（JSON）, results_hash, error, created_by, created_at, finished_at |

> 索引（实测 `sqlite_master`）：`ix_crawl_runs_run_id`（唯一）、`ix_crawl_runs_status`、`ix_crawl_runs_created_at`；`test_migrations.py` 断言 `crawl_runs` 的 22 个业务列 + 2 个显式索引存在，并复查重复迁移幂等。
> `respect_robots` 默认 true：为 false 时仍会把 `robots.mode` 记为 `ignored` 并在 `summary` 里写明「未遵守 robots」，不做静默跳过。
> `pages/skipped/assets/hits/coverage` 存规范化后的 JSON；**不存页面正文与图片二进制**，只留标题、URL、字节数、耗时、片段（截断 200 字）与计数，因此库体量随页数线性可控。
> `results_hash` = 结果规范化 JSON 的 sha256：同一入口重跑可对比差异，也是「结果没被改过」的自证。
> 落库粒度：一次采集一行（同步执行），`status ∈ EXECUTED / BLOCKED / ERROR`；`BLOCKED` 时 `pages` 为空且 `summary` 写明闸门原因（如环境未通过隔离验证）。

### 2.10 设备测试中心与平台限制（0018 新增，2026-12-24 实测列）

| 表 | 行数 | 列 |
|---|---|---|
| `lab_devices` | 1 | id, device_ref（唯一）, os_family, model, os_version, agent_version, status, scopes（JSON）, device_token_hash, owner, environment_id, note, last_heartbeat, created_at |
| `lab_consents` | 3 | id, device_id（FK）, scope, action（grant/revoke）, actor, reason, created_at |
| `lab_tasks` | 2 | id, task_ref（唯一）, device_id（FK）, kind, status, payload（JSON）, result（JSON）, reject_reason, created_by, created_at, completed_at |
| `lab_events` | 13 | id, device_id（FK，可空）, event_type, message, payload（JSON）, created_at |
| `platform_limits` | 0（全部走默认值） | key（PK）, value（JSON）, label, description, group_key, updated_by, updated_at |

> 索引（实测 `sqlite_master`，共 13 个显式索引）：`lab_devices` 上 `ix_lab_devices_device_ref`（唯一）、`ix_lab_devices_os_family`、`ix_lab_devices_status`、`ix_lab_devices_created_at`；`lab_consents` 上 `ix_lab_consents_device_id`、`ix_lab_consents_created_at`；`lab_tasks` 上 `ix_lab_tasks_task_ref`（唯一）、`ix_lab_tasks_device_id`、`ix_lab_tasks_status`、`ix_lab_tasks_created_at`；`lab_events` 上 `ix_lab_events_device_id`、`ix_lab_events_event_type`、`ix_lab_events_created_at`。
> **边界写进表结构**：`lab_devices.device_token_hash` 只存设备令牌的 sha256，明文只在登记响应返回一次；`lab_devices.scopes` 是**用户显式授予**的测试范围（photo/contact/file），撤销即从数组移除并写一条 `lab_consents.action=revoke`；`lab_tasks.kind ∈ photo_sample/contact_sample/file_sample`，`result` 只接 `synthetic=true` 的合成样本；没有任何"远程命令/文件下载执行/屏幕采集"字段，因为不提供该能力。
> `lab_events.event_type` 实测值：`device_registered` / `heartbeat` / `consent` / `task_queued` / `task_done` / `task_rejected`。
> `platform_limits` 用"未落库即默认值"的设计：`get_all()` 对 5 个 key 全部返回当前值 + 默认值 + `source=db|default`，所以"解除全部限制"= 删行回到默认，不是把限制改成 0。

### 2.11 框架表

| 表 | 列 |
|---|---|
| `alembic_version` [1] | version_num |

---

## 3. 结构与代码的一致性问题

| ID | 问题 | 影响 | 建议 |
|---|---|---|---|
| DB-1 | `network_evidence` 表存在（由 `0001` 创建），但 `backend/db/models.py` **无对应 ORM 模型**，全仓库除迁移外无任何读写代码 | 表是"死表"：网络证据无法入库，证据中心实际只覆盖 `evidence_records` | 要么补 ORM 模型 + 写入路径，要么在后续迁移中显式删除，不能长期悬空 |
| DB-2 | `migrations/001–013`（钱包测试账户/测试链/合约注册表/钱包与 Permit 用例/签名审计/TRON 权限快照与事件/剪贴板事件/消息完整性/钱包安全报告/allowance 快照）**未纳入 Alembic** | 区块链与钱包安全子系统的数据层**完全不存在**；`BlockchainWalletPage` 因此只能是占位页 | 在链路模拟/钱包模块立项时统一纳入 Alembic 版本化，禁止再新增裸 SQL |
| DB-3 | ~~无 `task_steps` 表~~ **已解决（2026-12-24，Phase 1.4）**：`0007_task_steps` 新增步骤表，执行器按"策略校验 / 执行前纵深校验 / Runner 执行 / 证据归档"逐步落库，步骤状态、耗时、错误、execution_id 均可查询 | 已消除 | 后续：前端任务页接入步骤时间线（P14-2） |
| DB-4 | `test_tasks.status` 为自由文本，无数据库级约束；状态集合已补充 `QUEUED / RUNNING / PARTIAL`（`services/events.py`），但库层仍不校验 | 非法状态仍可被直接写入 | 后续用 `0008` 迁移加 CHECK 约束或状态字典表 |
| DB-5 | `task_executions.output` 明文保存执行输出（`authz_runner` 会把凭据写进去） | 敏感信息落库，违反"不采集展示凭据"底线 | 输出入库前脱敏 + 单独加密字段/文件存储 |
| DB-6 | 开发库默认落在仓库根 `test_database.db` | 与测试用例共用同名文件，易被误清空/误提交 | 改为 `data/dev.db` 并加入 `.gitignore`（已在忽略清单，但路径仍在根目录） |
| DB-7 | `test_environments.credential_ref` 未加 FK 约束（SQLite `ALTER TABLE ADD COLUMN` 无法直接加外键） | 引用可能指向已被删除的凭据（接口返回 `credential: null`，不会崩溃，但存在悬挂引用） | 后续用 batch 迁移重建表补 FK，或在服务层加"引用存在性校验 + 清理任务"；当前由 `bind` 接口与查询时的 `db.get` 兜底 |

| DB-8 | `operation_mode_configs.laboratory_id` 已在模型层 `unique=True`（建表即唯一索引），但 `laboratories.environment_id` **没有**唯一约束，「一个环境只允许一个实验室」只由 `POST /laboratories` 服务层查重保证 | 绕过 API 直接写库仍可为同一环境插入两个实验室，模式语义会出现歧义 | 迁移 `0014+` 给 `laboratories.environment_id` 补唯一索引（batch 迁移），并在 `test_migrations.py` 加索引断言 |

---

## 4. 迁移操作手册（实测可用）

```powershell
cd D:\D\MyRemote-Admin-1.0-main
$py = ".\backend\venv\Scripts\python.exe"

& $py -m backend.db.migrate head       # 代码 head：0019_recon_cookie_redirect
& $py -m backend.db.migrate upgrade    # 升级（SQLite 自动先备份）
& $py -m backend.db.migrate verify     # 校验是否在 head；不在 head 时退出码非 0
```

**本轮实测记录（0016 批次）**：`migrate head` → `0016_crawler_runs`；`migrate upgrade` 自动备份 `test_database.db.bak-20261224165115` 后执行；`migrate verify` → at head，exit 0；`sqlite_master` 计数 **33 张表**；`crawl_runs` 5 行（`CR-0901DE7221` / `CR-86B190DB05` / `CR-77F8C22877` / `CR-2A559533BE` 为 EXECUTED，`CR-46C44CF38B` 因出口代理 8899 已停如实记 ERROR）；3 个索引已建；`test_migrations.py` 的 `HEAD` 常量同步改 0016 并断言 `crawl_runs` 列与索引。

**本轮实测记录（0017 批次，2026-12-24）**：`migrate head` → `0017_user_display_name`；`migrate upgrade` 自动备份 `test_database.db.bak-20261224174217` 后执行 `0016_crawler_runs -> 0017_user_display_name`（user display name），exit 0；`/health` 返回 `schema_revision=0017_user_display_name`；`sqlite_master` 仍 **33 张表**（只加列不加表）；`users` 4 行：`dev-admin`（superuser）、`dev-observer`（observer）、`yeling`（display_name=夜灵 / admin / superuser）、`yeling-view`（display_name=只读访客 / observer），后两者经 `POST /api/v1/admin/users` 真实创建。**本轮实测记录（0015 批次）**：`migrate head` → `0015_egress_and_content_match`；`migrate upgrade` 自动备份 `test_database.db.bak-20261224154420` 后执行；`migrate verify` → at head，exit 0；`sqlite_master` 计数 **32 张表**；`egress_profiles` 2 行（`EGR-D4DE3642BA` proxy/passed、`EGR-CCC9E4456A` ip_lookup/unverified）、`content_jobs` 3 行（`CJ-7CE7F52CB4`、`CJ-93318F4CAB`、`CJ-1F4016518F` 全部 EXECUTED）、`content_matches` 10 行；11 个显式索引已建；`test_migrations.py` 的 `HEAD` 常量同步改 0015 并断言 3 张新表。

**0013 批次实测记录**：`migrate head` → `0013_operation_modes`；`migrate upgrade` 自动备份 `test_database.db.bak-20261224134824` 后执行；`migrate verify` → at head，exit 0；`sqlite_master` 计数 **27 张表**；`laboratories` 1 行、`mode_policy_versions` 2 行、`operation_mode_configs` 1 行、`operation_mode_history` 2 行；降级路径已实测（先删索引再删列，否则 SQLite 报 `error in index ... after drop column`）。

**历史实测记录**：

- 0010 批次：`migrate head` → `0010_capability_registry`；`migrate upgrade` 自动备份 `test_database.db.bak-20261224081504` 后执行；`migrate verify` → at head，exit 0；`sqlite_master` 计数 **22 张表**；`capability_catalog` 11 行、`tool_imports` 0 行（真实 API 冒烟后为 1 行，见 §2.5 方括号内实测值）。
- 0009 批次：`migrate head` → `0009_user_role`；`migrate verify` → at head；`users.role` 已回填历史 `is_superuser=1` 账号为 `admin`。
- 0008 批次：`migrate head` → `0008_credentials`；新增 `task_steps`、`credentials`。
- 产物：仓库根 `test_database.db`（约 320KB），升级前自动备份为 `test_database.db.bak-<时间戳>`，均已由 `.gitignore` 覆盖。

---

## 5. 变更纪律（后续必须遵守）

1. 任何表结构变更只能通过新增 `0018+` 迁移完成，禁止手改库、禁止新增裸 SQL 目录。
2. 每次迁移必须同时更新本文件（表/列/索引）与 `FEATURE_ACCEPTANCE_MATRIX.md` 中对应功能的"数据库状态"列。
3. 迁移脚本必须可在中文 Windows 与 UTF-8 环境双向下执行（已由 `migrate.py` 的 UTF-8 载入保证）。
4. 涉及敏感字段（凭据、Token、私钥）时，迁移中必须显式声明脱敏或加密存储策略。
