"""task steps: per-step status, timing and error for every execution

Revision ID: 0007_task_steps
Revises: 0006_isolation_evidence_link
Create Date: 2026-12-24

变更内容（Phase 1.4 执行引擎基础修复）：
- 新增 task_steps 表：一次执行内的有序步骤（策略校验 / 执行前纵深校验 / Runner 执行 / 证据归档），
  每步独立记录 status、started_at、finished_at、duration_ms、log_ref、error；
- 与 task_executions.execution_id、test_tasks.task_id 关联，task_id 级联删除；
- 追加唯一索引 step_id、普通索引 task_id / execution_id。

升级 / 降级均幂等：表或索引已存在时跳过。
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_task_steps"
down_revision = "0006_isolation_evidence_link"
branch_labels = None
depends_on = None


def _existing_tables() -> set:
    inspector = sa.inspect(op.get_bind())
    return set(inspector.get_table_names())


def _indexes(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table)}


def upgrade() -> None:
    if "task_steps" not in _existing_tables():
        op.create_table(
            "task_steps",
            sa.Column("id", sa.String(), primary_key=True, nullable=False),
            sa.Column("step_id", sa.String(length=50), nullable=False),
            sa.Column(
                "task_id",
                sa.String(),
                sa.ForeignKey("test_tasks.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("execution_id", sa.String(length=50), nullable=True),
            sa.Column("step_no", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PLANNED"),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("log_ref", sa.Text(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    indexes = _indexes("task_steps")
    if "ix_task_steps_step_id" not in indexes:
        op.create_index("ix_task_steps_step_id", "task_steps", ["step_id"], unique=True)
    if "ix_task_steps_task_id" not in indexes:
        op.create_index("ix_task_steps_task_id", "task_steps", ["task_id"], unique=False)
    if "ix_task_steps_execution_id" not in indexes:
        op.create_index("ix_task_steps_execution_id", "task_steps", ["execution_id"], unique=False)


def downgrade() -> None:
    if "task_steps" in _existing_tables():
        op.drop_table("task_steps")
