"""isolation verification evidence, pinned target IPs and evidence -> execution link

Revision ID: 0006_isolation_evidence_link
Revises: 0005_normalize_task_statuses
Create Date: 2026-12-20

变更内容：
- test_environments 增加 isolation_evidence / isolation_verified_at：
  只有当环境检查产出真实隔离验证证据时才允许标记 isolation_verified=True；
- environment_targets 增加 verified_ips / verified_at：
  记录检查通过时解析并固定的目标 IP，执行时用于检测 DNS / 地址漂移；
- evidence_records 增加 execution_id：
  将原始证据与具体一次执行（task_executions.execution_id）关联。

全部变更为“追加可空列”，既有数据保持不变；升级 / 降级均幂等。
"""
import sqlalchemy as sa
from alembic import op

revision = "0006_isolation_evidence_link"
down_revision = "0005_normalize_task_statuses"
branch_labels = None
depends_on = None


def _existing_tables() -> set:
    inspector = sa.inspect(op.get_bind())
    return set(inspector.get_table_names())


def _columns(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {col["name"] for col in inspector.get_columns(table)}


def _indexes(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table)}


def upgrade() -> None:
    tables = _existing_tables()

    if "test_environments" in tables:
        cols = _columns("test_environments")
        with op.batch_alter_table("test_environments") as batch:
            if "isolation_evidence" not in cols:
                batch.add_column(sa.Column("isolation_evidence", sa.JSON(), nullable=True))
            if "isolation_verified_at" not in cols:
                batch.add_column(sa.Column("isolation_verified_at", sa.DateTime(), nullable=True))

    if "environment_targets" in tables:
        cols = _columns("environment_targets")
        with op.batch_alter_table("environment_targets") as batch:
            if "verified_ips" not in cols:
                batch.add_column(sa.Column("verified_ips", sa.JSON(), nullable=True))
            if "verified_at" not in cols:
                batch.add_column(sa.Column("verified_at", sa.DateTime(), nullable=True))

    if "evidence_records" in tables:
        cols = _columns("evidence_records")
        with op.batch_alter_table("evidence_records") as batch:
            if "execution_id" not in cols:
                batch.add_column(sa.Column("execution_id", sa.String(50), nullable=True))
        if "ix_evidence_records_execution_id" not in _indexes("evidence_records"):
            op.create_index("ix_evidence_records_execution_id", "evidence_records", ["execution_id"])


def downgrade() -> None:
    tables = _existing_tables()

    if "evidence_records" in tables:
        if "ix_evidence_records_execution_id" in _indexes("evidence_records"):
            op.drop_index("ix_evidence_records_execution_id", table_name="evidence_records")
        cols = _columns("evidence_records")
        with op.batch_alter_table("evidence_records") as batch:
            if "execution_id" in cols:
                batch.drop_column("execution_id")

    if "environment_targets" in tables:
        cols = _columns("environment_targets")
        with op.batch_alter_table("environment_targets") as batch:
            for name in ("verified_ips", "verified_at"):
                if name in cols:
                    batch.drop_column(name)

    if "test_environments" in tables:
        cols = _columns("test_environments")
        with op.batch_alter_table("test_environments") as batch:
            for name in ("isolation_evidence", "isolation_verified_at"):
                if name in cols:
                    batch.drop_column(name)
