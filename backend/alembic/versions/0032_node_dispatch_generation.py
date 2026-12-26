"""多节点能力派发与执行代次（异步任务队列 0032 / TASK-QUEUE-002）

变更：

1. `task_queue` 增加 `generation`（执行代次，fencing token）与 `requirements`（派发要求）。
2. `workers` 增加 `os_name` / `arch` / `cpu_cores` / `memory_mb` /
   `declared_tools` / `runtime_versions` / `network_caps` / `environments`。

设计说明：

- `generation` 在每次领取时 +1；Worker 回写结果必须带匹配的代次，
  旧代次（租约过期后被重新派发）的写入会被拒绝，避免"新 Worker 已跑、旧 Worker 覆盖结果"。
- `requirements` 为空（NULL）表示不限制；否则按 `os` / `arch` / `tools` / `env_types` /
  `min_memory_mb` 与 Worker 自报能力做匹配。能力由 Worker 本机检测后上报，服务端不推断。

Revision ID: 0032_node_dispatch_generation
Revises: 0031_task_queue_workers
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0032_node_dispatch_generation"
down_revision = "0031_task_queue_workers"
branch_labels = None
depends_on = None


WORKER_CAPABILITY_COLUMNS = (
    ("os_name", sa.String(length=32)),
    ("arch", sa.String(length=32)),
    ("cpu_cores", sa.Integer()),
    ("memory_mb", sa.Integer()),
    ("declared_tools", sa.JSON()),
    ("runtime_versions", sa.JSON()),
    ("network_caps", sa.JSON()),
    ("environments", sa.JSON()),
)


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return False
    return column in {item["name"] for item in inspector.get_columns(table)}


def upgrade() -> None:
    if not _has_column("task_queue", "generation"):
        op.add_column(
            "task_queue",
            sa.Column("generation", sa.Integer(), nullable=False, server_default=sa.text("1")),
        )
    if not _has_column("task_queue", "requirements"):
        op.add_column("task_queue", sa.Column("requirements", sa.JSON(), nullable=True))
    for name, column_type in WORKER_CAPABILITY_COLUMNS:
        if not _has_column("workers", name):
            op.add_column("workers", sa.Column(name, column_type, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(WORKER_CAPABILITY_COLUMNS):
        if _has_column("workers", name):
            op.drop_column("workers", name)
    if _has_column("task_queue", "requirements"):
        op.drop_column("task_queue", "requirements")
    if _has_column("task_queue", "generation"):
        op.drop_column("task_queue", "generation")
