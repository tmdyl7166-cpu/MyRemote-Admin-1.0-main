"""reports

Revision ID: 0012_reports
Revises: 0011_environment_recognition
Create Date: 2026-12-24

新增测试报告表：
- 一个报告绑定一次真实任务执行（task_executions.execution_id）；
- content 为结构化快照，content_hash 为规范化 JSON 的 SHA-256；
- 与项目 / 环境 / 任务 / 执行建立外键，便于按权限过滤。

升级幂等：表已存在则跳过；降级删表。
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_reports"
down_revision = "0011_environment_recognition"
branch_labels = None
depends_on = None

TABLE = "reports"


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if TABLE in _tables():
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("report_id", sa.String(length=50), nullable=False),
        sa.Column("report_type", sa.String(length=30), nullable=False, server_default="task_execution"),
        sa.Column("format_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("project_id", sa.String(), sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=True),
        sa.Column("environment_id", sa.String(), sa.ForeignKey("test_environments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task_id", sa.String(), sa.ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("execution_id", sa.String(length=50), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="generated"),
        sa.Column("content", sa.JSON(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("evidence_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("step_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("generated_by", sa.String(), nullable=True),
        sa.Column("generated_at", sa.DateTime(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_index("ix_reports_report_id", TABLE, ["report_id"], unique=True)
    op.create_index("ix_reports_project_id", TABLE, ["project_id"], unique=False)
    op.create_index("ix_reports_task_id", TABLE, ["task_id"], unique=False)
    op.create_index("ix_reports_execution_id", TABLE, ["execution_id"], unique=False)
    op.create_index("ix_reports_generated_at", TABLE, ["generated_at"], unique=False)


def downgrade() -> None:
    if TABLE not in _tables():
        return
    for name in (
        "ix_reports_generated_at",
        "ix_reports_execution_id",
        "ix_reports_task_id",
        "ix_reports_project_id",
        "ix_reports_report_id",
    ):
        op.drop_index(name, table_name=TABLE)
    op.drop_table(TABLE)
