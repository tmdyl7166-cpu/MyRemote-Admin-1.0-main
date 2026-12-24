"""operation modes / laboratories

Revision ID: 0013_operation_modes
Revises: 0012_reports
Create Date: 2026-12-24

新增三级攻防模式控制器的数据层：
- laboratories            一个实验室绑定一个已登记测试环境，登记隔离形态、最高模式、可销毁后端与预算
- mode_policy_versions    模式策略的不可变版本快照（任务引用 MPV-xxxxxxxx）
- operation_mode_configs  每个实验室当前生效模式（一个实验室一行）
- operation_mode_history  模式切换审计（谁 / 从哪到哪 / 依据哪个策略版本 / 通过哪些检查）
并在 test_tasks 上冻结 laboratory_id / operation_mode / mode_policy_version。

升级幂等：表或列已存在则跳过；降级删表删列。
"""
import sqlalchemy as sa
from alembic import op

revision = "0013_operation_modes"
down_revision = "0012_reports"
branch_labels = None
depends_on = None

NEW_TABLES = ("laboratories", "mode_policy_versions", "operation_mode_configs", "operation_mode_history")
NEW_COLUMNS = (
    ("laboratory_id", sa.String(), True),
    ("operation_mode", sa.String(length=4), True),
    ("mode_policy_version", sa.String(length=50), True),
)


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    existing = _tables()

    if "laboratories" not in existing:
        op.create_table(
            "laboratories",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("laboratory_id", sa.String(length=50), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("environment_id", sa.String(), sa.ForeignKey("test_environments.id", ondelete="CASCADE"), nullable=False),
            sa.Column("isolation_kind", sa.String(length=30), nullable=False, server_default="loopback"),
            sa.Column("max_mode", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("snapshot_backend", sa.String(length=20), nullable=False, server_default="none"),
            sa.Column("snapshot_reference", sa.String(length=255), nullable=True),
            sa.Column("restore_verified_at", sa.DateTime(), nullable=True),
            sa.Column("restore_verified_by", sa.String(), nullable=True),
            sa.Column("restore_evidence", sa.JSON(), nullable=True),
            sa.Column("budget", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_laboratories_laboratory_id", "laboratories", ["laboratory_id"], unique=True)
        op.create_index("ix_laboratories_environment_id", "laboratories", ["environment_id"])

    if "mode_policy_versions" not in existing:
        op.create_table(
            "mode_policy_versions",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("version", sa.String(length=50), nullable=False),
            sa.Column("mode", sa.String(length=4), nullable=False),
            sa.Column("policy", sa.JSON(), nullable=False),
            sa.Column("policy_hash", sa.String(length=64), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_mode_policy_versions_version", "mode_policy_versions", ["version"], unique=True)
        op.create_index("ix_mode_policy_versions_mode", "mode_policy_versions", ["mode"])

    if "operation_mode_configs" not in existing:
        op.create_table(
            "operation_mode_configs",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("config_id", sa.String(length=50), nullable=False),
            sa.Column("laboratory_id", sa.String(), sa.ForeignKey("laboratories.id", ondelete="CASCADE"), nullable=False),
            sa.Column("current_mode", sa.String(length=4), nullable=False, server_default="L1"),
            sa.Column("policy_version", sa.String(length=50), nullable=True),
            sa.Column("mode_since", sa.DateTime(), nullable=False),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("updated_by", sa.String(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_operation_mode_configs_config_id", "operation_mode_configs", ["config_id"], unique=True)
        op.create_index("ix_operation_mode_configs_laboratory_id", "operation_mode_configs", ["laboratory_id"], unique=True)

    if "operation_mode_history" not in existing:
        op.create_table(
            "operation_mode_history",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("history_id", sa.String(length=50), nullable=False),
            sa.Column("laboratory_id", sa.String(), sa.ForeignKey("laboratories.id", ondelete="CASCADE"), nullable=False),
            sa.Column("from_mode", sa.String(length=4), nullable=True),
            sa.Column("to_mode", sa.String(length=4), nullable=False),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("actor_id", sa.String(), nullable=True),
            sa.Column("actor_name", sa.String(), nullable=True),
            sa.Column("policy_version", sa.String(length=50), nullable=True),
            sa.Column("checks", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_operation_mode_history_history_id", "operation_mode_history", ["history_id"], unique=True)
        op.create_index("ix_operation_mode_history_laboratory_id", "operation_mode_history", ["laboratory_id"])
        op.create_index("ix_operation_mode_history_created_at", "operation_mode_history", ["created_at"])

    if "test_tasks" in existing:
        cols = _columns("test_tasks")
        for name, type_, nullable in NEW_COLUMNS:
            if name not in cols:
                op.add_column("test_tasks", sa.Column(name, type_, nullable=nullable))
        if "ix_test_tasks_laboratory_id" not in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("test_tasks")}:
            op.create_index("ix_test_tasks_laboratory_id", "test_tasks", ["laboratory_id"])


def downgrade() -> None:
    existing = _tables()
    if "test_tasks" in existing:
        indexes = {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("test_tasks")}
        if "ix_test_tasks_laboratory_id" in indexes:
            op.drop_index("ix_test_tasks_laboratory_id", table_name="test_tasks")
        cols = _columns("test_tasks")
        for name, _type, _nullable in NEW_COLUMNS:
            if name in cols:
                op.drop_column("test_tasks", name)
    for table in ("operation_mode_history", "operation_mode_configs", "mode_policy_versions", "laboratories"):
        if table in _tables():
            op.drop_table(table)
