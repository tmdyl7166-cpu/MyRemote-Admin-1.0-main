"""Alembic 迁移测试：全新库迁移到 head、种子数据、0005 状态归一、0006 隔离证据与数据保留"""

import sqlite3
import uuid
from datetime import datetime, timezone

from alembic import command

from backend.db.migrate import (
    build_alembic_config,
    current_revision,
    head_revision,
    run_migrations,
    verify_database_revision,
)

HEAD = head_revision()  # 动态取脚本目录 head，避免每加一版迁移就误判

EXPECTED_TABLES = {
    "users", "roles", "permissions", "user_roles",
    "test_campaigns", "test_tasks", "test_environments", "environment_targets",
    "environment_checks", "attack_scenarios", "test_tools",
    "policy_evaluations", "task_approvals", "task_events", "task_executions",
    "evidence_records", "task_steps", "credentials",
    "capability_catalog", "tool_imports", "reports",
    "laboratories", "mode_policy_versions", "operation_mode_configs", "operation_mode_history",
    "attack_tools", "analysis_runs",
    "range_targets", "range_checks", "info_capability_records",
    "findings", "finding_events", "tool_health_checks",
    "execution_nodes", "execution_node_events",
    "workers", "worker_events", "task_queue",
}


def test_fresh_database_migrates_to_head(tmp_path):
    db_path = tmp_path / "fresh.db"
    url = f"sqlite:///{db_path}"
    rev = run_migrations(url)
    assert rev == HEAD == current_revision(url) == head_revision()

    conn = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert EXPECTED_TABLES <= tables, f"缺少表: {EXPECTED_TABLES - tables}"

        plugin_keys = {row[0] for row in conn.execute("SELECT plugin_key FROM test_tools")}
        assert {"web_security_runner", "authz_runner", "data_integrity_runner"} <= plugin_keys

        scenario_count = conn.execute("SELECT COUNT(*) FROM attack_scenarios").fetchone()[0]
        assert scenario_count >= 8

        # 0006：隔离证据字段、目标固定 IP 与证据-执行关联
        env_cols = {row[1] for row in conn.execute("PRAGMA table_info(test_environments)")}
        assert {"isolation_evidence", "isolation_verified_at"} <= env_cols
        target_cols = {row[1] for row in conn.execute("PRAGMA table_info(environment_targets)")}
        assert {"verified_ips", "verified_at"} <= target_cols
        evidence_cols = {row[1] for row in conn.execute("PRAGMA table_info(evidence_records)")}
        assert "execution_id" in evidence_cols
        indexes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "ix_evidence_records_execution_id" in indexes

        # 0010：能力目录种子与工具接入表结构
        steps_cols = {row[1] for row in conn.execute("PRAGMA table_info(task_steps)")}
        assert {"step_id", "step_no", "status", "started_at", "finished_at", "execution_id"} <= steps_cols
        cap_cols = {row[1] for row in conn.execute("PRAGMA table_info(capability_catalog)")}
        assert {"capability_key", "runner_key", "status", "kind", "requires_authorization"} <= cap_cols
        import_cols = {row[1] for row in conn.execute("PRAGMA table_info(tool_imports)")}
        assert {"import_id", "sha256", "language", "status", "health_check"} <= import_cols
        cap_rows = conn.execute("SELECT status, runner_key, probe_key FROM capability_catalog").fetchall()
        assert len(cap_rows) >= 15
        assert {key for status, key, _ in cap_rows if status == "available" and key} == {
            "web_security_runner", "authz_runner", "data_integrity_runner"
        }
        assert {probe for status, _, probe in cap_rows if status == "available" and probe} == {
            "dns_profile", "tls_certificate", "http_security_headers", "policy_files", "port_surface",
            "cookie_attributes", "redirect_behavior",
        }
        assert all(key is None and probe is None for status, key, probe in cap_rows if status == "planned")

        # 0011：环境识别字段
        env_cols = {row[1] for row in conn.execute("PRAGMA table_info(test_environments)")}
        assert {"recognition", "recognized_at"} <= env_cols

        # 0012：报告表与索引
        report_cols = {row[1] for row in conn.execute("PRAGMA table_info(reports)")}
        assert {
            "report_id", "report_type", "format_version", "project_id", "environment_id",
            "task_id", "execution_id", "title", "status", "content", "content_hash",
            "evidence_count", "step_count", "generated_by", "generated_at", "notes",
        } <= report_cols
        assert "ix_reports_report_id" in indexes
        assert "ix_reports_generated_at" in indexes

        # 0013：三级模式表、任务模式冻结列与索引
        task_cols = {row[1] for row in conn.execute("PRAGMA table_info(test_tasks)")}
        assert {"laboratory_id", "operation_mode", "mode_policy_version"} <= task_cols
        for name in ("laboratories", "mode_policy_versions", "operation_mode_configs", "operation_mode_history"):
            assert name in tables, f"缺少 0013 表: {name}"
        assert "ix_laboratories_laboratory_id" in indexes
        assert "ix_operation_mode_history_history_id" in indexes
        assert "ix_test_tasks_laboratory_id" in indexes

        # 0014：能力自然语言列、工具台账与方案执行记录
        assert {"plain_purpose", "plain_results", "requires_tools", "plan_hint", "probe_key"} <= cap_cols
        tool_cols = {row[1] for row in conn.execute("PRAGMA table_info(attack_tools)")}
        assert {
            "tool_key", "name", "group_key", "phase", "plain_purpose", "plain_results",
            "binary_candidates", "exec_mode", "status", "detected_path", "detected_version",
            "probe_command", "last_probe_at", "safety_note", "doc_source",
        } <= tool_cols
        run_cols = {row[1] for row in conn.execute("PRAGMA table_info(analysis_runs)")}
        assert {
            "run_id", "input_type", "input_value", "environment_id", "environment_ref",
            "operation_mode", "status", "plan", "results", "summary",
            "step_total", "step_executed", "step_blocked", "created_by", "created_at", "finished_at",
        } <= run_cols
        assert "ix_attack_tools_tool_key" in indexes
        assert "ix_analysis_runs_run_id" in indexes
        tool_rows = conn.execute("SELECT tool_key, plain_purpose, plain_results FROM attack_tools").fetchall()
        assert len(tool_rows) >= 30
        assert all(purpose and results for _, purpose, results in tool_rows)
        assert {"nmap", "nuclei", "wazuh", "docker"} <= {key for key, _, _ in tool_rows}

        # 0016：爬虫任务表与索引（页面/图片/命中/robots 判定全部落库）
        assert "crawl_runs" in tables
        crawl_cols = {row[1] for row in conn.execute("PRAGMA table_info(crawl_runs)")}
        assert {
            "run_id", "environment_id", "environment_ref", "seed_url", "keyword",
            "max_pages", "max_depth", "delay_ms", "respect_robots", "status", "summary",
            "robots", "pages", "skipped", "assets", "hits", "coverage",
            "results_hash", "error", "created_by", "created_at", "finished_at",
        } <= crawl_cols
        assert "ix_crawl_runs_run_id" in indexes
        assert "ix_crawl_runs_status" in indexes

        # 0017：users.display_name（展示名与登录名分离）
        user_cols = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        assert "display_name" in user_cols

        # 0018：设备测试中心五张表 + users.permissions + 平台限制
        assert {
            "lab_devices", "lab_consents", "lab_tasks", "lab_events", "platform_limits",
        } <= tables
        assert "permissions" in user_cols
        device_cols = {row[1] for row in conn.execute("PRAGMA table_info(lab_devices)")}
        assert {
            "device_ref", "os_family", "model", "os_version", "agent_version", "status",
            "scopes", "device_token_hash", "owner", "environment_id", "note",
            "last_heartbeat", "created_at",
        } <= device_cols
        task_cols = {row[1] for row in conn.execute("PRAGMA table_info(lab_tasks)")}
        assert {
            "task_ref", "device_id", "kind", "status", "payload", "result",
            "reject_reason", "created_by", "created_at", "completed_at",
        } <= task_cols

        # 0019：两条只读侦察能力（Cookie 属性 / 跳转与 HSTS）
        probe_rows = conn.execute(
            "SELECT capability_key, probe_key, status FROM capability_catalog WHERE capability_key IN "
            "('web.cookie_attributes', 'web.redirect_behavior')"
        ).fetchall()
        assert len(probe_rows) == 2
        assert all(status == "available" for _, _, status in probe_rows)
        assert {probe for _, probe, _ in probe_rows} == {"cookie_attributes", "redirect_behavior"}
    finally:
        conn.close()

    # 重复迁移幂等
    assert run_migrations(url) == HEAD
    # 显式版本校验
    verify_database_revision(url)


def test_legacy_status_values_normalized_and_data_preserved(tmp_path):
    db_path = tmp_path / "legacy.db"
    url = f"sqlite:///{db_path}"
    cfg = build_alembic_config(url)
    command.upgrade(cfg, "0004_seed_attack_scenarios")

    now = datetime.now(timezone.utc).isoformat()
    rows = [
        ("LEG-001", "pending", "PLANNED"),
        ("LEG-002", "in_progress", "ATTEMPTED"),
        ("LEG-003", "completed", "EXECUTED"),
        ("LEG-004", "error", "FAILED"),
        ("LEG-005", "running", "ATTEMPTED"),
        ("LEG-006", "APPROVED", "APPROVED"),
        ("LEG-007", "canceled", "CANCELLED"),
    ]
    conn = sqlite3.connect(db_path)
    try:
        for task_code, legacy_status, _ in rows:
            conn.execute(
                "INSERT INTO test_tasks (id, task_id, name, description, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), task_code, f"legacy {task_code}", "历史任务", legacy_status, now),
            )
        conn.commit()
    finally:
        conn.close()

    rev = run_migrations(url)
    assert rev == HEAD

    conn = sqlite3.connect(db_path)
    try:
        got = dict(conn.execute("SELECT task_id, status FROM test_tasks").fetchall())
        assert got == {code: expected for code, _, expected in rows}
        names = dict(conn.execute("SELECT task_id, name FROM test_tasks").fetchall())
        assert names["LEG-001"] == "legacy LEG-001"  # 既有数据未丢失 / 未被改写
    finally:
        conn.close()


def _seed_rows_at_0005(db_path):
    """在 0005 版本库中写入历史业务数据（用户 / 项目 / 任务 / 环境 / 目标 / 证据）。"""
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO users (id, username, email, password_hash, is_superuser, is_active, date_joined)"
            " VALUES (?, ?, ?, ?, 1, 1, ?)",
            ("u-legacy", "legacy-admin", "legacy@test.local", "legacy-hash", now),
        )
        conn.execute(
            "INSERT INTO test_campaigns (id, campaign_id, name, status, created_at) VALUES (?, ?, ?, ?, ?)",
            ("p-legacy", "PRJ-LEGACY", "历史项目", "planned", now),
        )
        conn.execute(
            "INSERT INTO test_tasks (id, task_id, campaign_id, name, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("t-legacy", "TASK-LEGACY", "p-legacy", "历史任务", "EXECUTED", now),
        )
        conn.execute(
            "INSERT INTO test_environments (id, environment_id, name, env_type, isolation_level, project_id, status,"
            " network_cidr, created_at, isolation_verified) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
            ("e-legacy", "ENV-LEGACY", "历史环境", "container", "strict", "p-legacy", "active", "127.0.0.0/8", now),
        )
        conn.execute(
            "INSERT INTO environment_targets (id, target_id, environment_id, name, target_type, address, port,"
            " enabled, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
            ("tg-legacy", "TGT-LEGACY", "e-legacy", "历史目标", "web_service", "127.0.0.1", 8000, now),
        )
        conn.execute(
            "INSERT INTO evidence_records (id, evidence_id, task_id, event_id, file_hash, data_type,"
            " original_hash_at_capture, hash_verification_status, source_platform, source_device_id,"
            " captured_by, storage_location, storage_path)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "ev-legacy", "EV-LEGACY", "t-legacy", "EVT-LEGACY", "a" * 64, "http_response",
                "a" * 64, "verified", "test_platform", "local-restricted-node",
                "legacy-admin", "local_fs:legacy", "PRJ-LEGACY/TASK-LEGACY/EV-LEGACY.bin",
            ),
        )
        conn.commit()
    finally:
        conn.close()


def test_upgrade_from_0005_preserves_legacy_rows_and_adds_0006_columns(tmp_path):
    db_path = tmp_path / "legacy-0005.db"
    url = f"sqlite:///{db_path}"
    command.upgrade(build_alembic_config(url), "0005_normalize_task_statuses")
    _seed_rows_at_0005(db_path)

    rev = run_migrations(url)
    assert rev == HEAD == current_revision(url)

    conn = sqlite3.connect(db_path)
    try:
        assert conn.execute("SELECT username FROM users WHERE id='u-legacy'").fetchone()[0] == "legacy-admin"
        assert conn.execute("SELECT name FROM test_campaigns WHERE id='p-legacy'").fetchone()[0] == "历史项目"
        assert conn.execute("SELECT status FROM test_tasks WHERE id='t-legacy'").fetchone()[0] == "EXECUTED"
        env_row = conn.execute(
            "SELECT isolation_evidence, isolation_verified_at, isolation_verified FROM test_environments"
            " WHERE id='e-legacy'"
        ).fetchone()
        assert env_row == (None, None, 1)
        target_row = conn.execute(
            "SELECT verified_ips, verified_at FROM environment_targets WHERE id='tg-legacy'"
        ).fetchone()
        assert target_row == (None, None)
        ev_row = conn.execute(
            "SELECT evidence_id, execution_id, file_hash FROM evidence_records WHERE id='ev-legacy'"
        ).fetchone()
        assert ev_row == ("EV-LEGACY", None, "a" * 64)
        indexes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "ix_evidence_records_execution_id" in indexes
    finally:
        conn.close()


def test_0006_downgrade_and_reupgrade(tmp_path):
    db_path = tmp_path / "roundtrip.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url) == HEAD

    cfg = build_alembic_config(url)
    command.downgrade(cfg, "0005_normalize_task_statuses")

    conn = sqlite3.connect(db_path)
    try:
        env_cols = {row[1] for row in conn.execute("PRAGMA table_info(test_environments)")}
        assert "isolation_evidence" not in env_cols
        target_cols = {row[1] for row in conn.execute("PRAGMA table_info(environment_targets)")}
        assert "verified_ips" not in target_cols
        evidence_cols = {row[1] for row in conn.execute("PRAGMA table_info(evidence_records)")}
        assert "execution_id" not in evidence_cols
    finally:
        conn.close()

    assert run_migrations(url) == HEAD
    verify_database_revision(url)


def test_backup_created_only_when_existing_db_lags_head(tmp_path):
    db_path = tmp_path / "backup.db"
    url = f"sqlite:///{db_path}"
    command.upgrade(build_alembic_config(url), "0005_normalize_task_statuses")

    rev = run_migrations(url)
    assert rev == HEAD
    backups = list(tmp_path.glob("backup.db.bak-*"))
    assert len(backups) == 1

    # 已在 head 的库再次迁移不产生新备份
    assert run_migrations(url) == HEAD
    assert len(list(tmp_path.glob("backup.db.bak-*"))) == 1


# --- 0021_developer_center_alignment：三表增量列的真实升降级 ---

API_ENDPOINT_NEW_COLS = {"auth_type", "permission_level", "discovery_source", "is_active", "metadata_json"}
API_CALL_NEW_COLS = {"actor_type", "route_class", "endpoint_id", "endpoint_identity"}
AUDIT_NEW_COLS = {"actor_type", "source_ip"}


def _cols(conn, table: str) -> set:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def test_0021_adds_columns_and_downgrades_cleanly(tmp_path):
    db_path = tmp_path / "alignment.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url) == HEAD

    conn = sqlite3.connect(db_path)
    try:
        endpoint_cols = _cols(conn, "api_endpoints")
        call_cols = _cols(conn, "api_calls")
        audit_cols = _cols(conn, "audit_log")
    finally:
        conn.close()

    assert API_ENDPOINT_NEW_COLS <= endpoint_cols
    assert API_CALL_NEW_COLS <= call_cols
    assert AUDIT_NEW_COLS <= audit_cols
    # 0020 的列不能被 0021 删掉（增量对齐，不是重建）
    assert {"auth_kind", "permission_source", "route_hash", "status"} <= endpoint_cols
    assert {"call_id", "correlation_id", "ok", "duration_ms"} <= call_cols
    assert {"audit_id", "before_json", "after_json", "correlation_id"} <= audit_cols

    cfg = build_alembic_config(url)
    command.downgrade(cfg, "0020_developer_center_core")

    conn = sqlite3.connect(db_path)
    try:
        assert not (API_ENDPOINT_NEW_COLS & _cols(conn, "api_endpoints"))
        assert not (API_CALL_NEW_COLS & _cols(conn, "api_calls"))
        assert not (AUDIT_NEW_COLS & _cols(conn, "audit_log"))
        assert "auth_kind" in _cols(conn, "api_endpoints")
    finally:
        conn.close()

    # 再升回来：结构与幂等都不破
    assert run_migrations(url) == HEAD
    verify_database_revision(url)
    conn = sqlite3.connect(db_path)
    try:
        assert API_ENDPOINT_NEW_COLS <= _cols(conn, "api_endpoints")
    finally:
        conn.close()



