"""normalize legacy test_tasks statuses to unified task lifecycle values

Revision ID: 0005_normalize_task_statuses
Revises: 0004_seed_attack_scenarios
Create Date: 2026-12-20

将既有 test_tasks.status 的历史取值（pending / in_progress / completed 等）
归一为统一任务状态（PLANNED / ATTEMPTED / EXECUTED / FAILED ...）。
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_normalize_task_statuses"
down_revision = "0004_seed_attack_scenarios"
branch_labels = None
depends_on = None

MAPPING = {
    "pending": "PLANNED",
    "planned": "PLANNED",
    "submitted": "SUBMITTED",
    "in_progress": "ATTEMPTED",
    "running": "ATTEMPTED",
    "attempted": "ATTEMPTED",
    "completed": "EXECUTED",
    "executed": "EXECUTED",
    "success": "EXECUTED",
    "error": "FAILED",
    "failed": "FAILED",
    "blocked": "BLOCKED",
    "paused": "PAUSED",
    "approved": "APPROVED",
    "rejected": "REJECTED",
    "cancelled": "CANCELLED",
    "canceled": "CANCELLED",
    "unknown": "UNKNOWN",
}


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "test_tasks" not in inspector.get_table_names():
        return
    for old, new in MAPPING.items():
        conn.execute(
            sa.text("UPDATE test_tasks SET status = :new WHERE lower(status) = :old"),
            {"new": new, "old": old},
        )


def downgrade() -> None:
    # 状态归一为单向数据迁移，不回退（避免破坏已执行任务的真实状态）
    pass
