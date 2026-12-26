"""TASK-LOCAL-AI-P3-001 (P3A-03/09): 0037_provider_domain 隔离数据库迁移往返测试。

只操作 tmp_path 下的临时 SQLite 文件，不触碰仓库主库 test_database.db。
"""
from __future__ import annotations

import sqlite3

from alembic import command

from backend.db.base import Base
from backend.db.migrate import build_alembic_config, run_migrations

NEW_TABLES = (
    "model_artifacts",
    "model_versions",
    "model_instances",
    "model_capabilities",
    "model_test_runs",
)
MODEL_PERMISSIONS = {"model.read", "model.manage", "model.execute"}


def _connect(path):
    return sqlite3.connect(path)


def test_migration_0036_isolated_upgrade_downgrade_upgrade(tmp_path, migration_revision):
    assert migration_revision == "0037_provider_domain"
    db_path = tmp_path / "p3_migration_0036.db"
    url = f"sqlite:///{db_path}"
    cfg = build_alembic_config(url)

    assert run_migrations(url, backup=False) == "0037_provider_domain"
    con = _connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert set(NEW_TABLES) <= tables
        assert 77 == len(Base.metadata.tables), f"ORM 表数量预期 72，实际 {len(Base.metadata.tables)}"
        for table_name in NEW_TABLES:
            orm_cols = set(Base.metadata.tables[table_name].columns.keys())
            db_cols = {row[1] for row in con.execute(f"PRAGMA table_info({table_name})")}
            assert db_cols == orm_cols, f"{table_name} 列不一致: db={db_cols ^ orm_cols}"
        indexes = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert {
            "ix_model_artifacts_project_status",
            "ix_model_instances_project_id",
            "ix_model_versions_sha256",
            "ix_model_artifacts_artifact_ref",
            "ix_model_instances_status",
        } <= indexes
        # SQLite 的 UNIQUE 约束以内联 autoindex 实现；命名唯一约束在 ORM/DDL 元数据与唯一性行为中校验
        from sqlalchemy import UniqueConstraint

        orm_unique = {
            c.name
            for t in NEW_TABLES
            for c in Base.metadata.tables[t].constraints
            if isinstance(c, UniqueConstraint)
        }
        assert {
            "uq_model_artifact_ref",
            "uq_model_version_ref",
            "uq_model_version_artifact_version",
            "uq_model_instance_ref",
            "uq_model_capability_version_key",
            "uq_model_test_run_ref",
        } <= orm_unique
        con.execute(
            "INSERT INTO model_artifacts (id, artifact_ref, name, format, status, created_at) "
            "VALUES ('dup-1', 'MDL-DUP', 'dup', 'GGUF', 'REGISTERED', '2026-01-01')"
        )
        try:
            con.execute(
                "INSERT INTO model_artifacts (id, artifact_ref, name, format, status, created_at) "
                "VALUES ('dup-2', 'MDL-DUP', 'dup2', 'GGUF', 'REGISTERED', '2026-01-01')"
            )
            raise AssertionError("artifact_ref 唯一约束未生效")
        except sqlite3.IntegrityError:
            pass
        con.rollback()
        # 删除临时测试行，避免干扰后续降级/数据保留断言
        con.execute("DELETE FROM model_artifacts WHERE id='dup-1'")
        con.commit()
        assert con.execute("SELECT count(*) FROM permissions").fetchone()[0] == 56
        assert con.execute("SELECT count(*) FROM role_permissions").fetchone()[0] == 117
        def _role_codes(codename):
            return {
                row[0]
                for row in con.execute(
                    "SELECT r.code FROM role_permissions rp JOIN permissions p ON p.id = rp.permission_id "
                    "JOIN roles r ON r.id = rp.role_id WHERE p.codename = ?",
                    (codename,),
                ).fetchall()
            }

        assert _role_codes("model.manage") == {"superadmin"}
        assert _role_codes("model.read") == {"superadmin", "redteam", "blueteam", "observer"}
        assert _role_codes("model.execute") == {"superadmin", "redteam"}
        assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0037_provider_domain"
        assert con.execute("SELECT count(*) FROM network_evidence").fetchone()[0] == 0

        # 写入跨版本必须保留的既有业务数据（项目/任务），不写入任何模型业务数据
        con.execute(
            "INSERT INTO test_campaigns (id, campaign_id, name, status, created_at) "
            "VALUES ('p3-c1', 'P3-C1', 'p3 migration project', 'planned', '2026-01-01')"
        )
        con.execute(
            "INSERT INTO test_tasks (id, task_id, campaign_id, name, platform, scope, status, created_at, updated_at) "
            "VALUES ('p3-t1', 'P3-T1', 'p3-c1', 'p3 task', 'attack_simulation', '{}', 'PLANNED', '2026-01-01', '2026-01-01')"
        )
        con.commit()
    finally:
        con.close()

    # 降级回 0035：只删除 0036 建的表与权限种子，业务数据不变
    command.downgrade(cfg, "0035_execution_control")
    con = _connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not (set(NEW_TABLES) & tables)
        assert "network_evidence" in tables
        assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0035_execution_control"
        assert con.execute("SELECT count(*) FROM permissions").fetchone()[0] == 51
        assert con.execute("SELECT count(*) FROM role_permissions").fetchone()[0] == 105
        codes = {row[0] for row in con.execute("SELECT codename FROM permissions").fetchall()}
        assert not (MODEL_PERMISSIONS & codes)
        assert con.execute("SELECT count(*) FROM test_campaigns WHERE id='p3-c1'").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM test_tasks WHERE id='p3-t1'").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM network_evidence").fetchone()[0] == 0
    finally:
        con.close()

    # 再次升级到 head（幂等重放）并复核数据/权限/结构
    assert run_migrations(url, backup=False) == "0037_provider_domain"
    assert run_migrations(url, backup=False) == "0037_provider_domain"
    con = _connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert set(NEW_TABLES) <= tables
        assert con.execute("SELECT count(*) FROM permissions").fetchone()[0] == 56
        assert con.execute("SELECT count(*) FROM role_permissions").fetchone()[0] == 112
        assert con.execute("SELECT count(*) FROM test_campaigns WHERE id='p3-c1'").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM test_tasks WHERE id='p3-t1'").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM model_artifacts").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM network_evidence").fetchone()[0] == 0
        # 0036 之后仍处于 head
        assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0037_provider_domain"
    finally:
        con.close()