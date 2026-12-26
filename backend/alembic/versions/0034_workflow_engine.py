"""工作流引擎（TASK-WORKFLOW-001 / 0034）

变更：

1. 新表 `workflow_definitions`：项目内的工作流定义（逻辑视图，指向当前发布版本）。
2. 新表 `workflow_versions`：不可变版本快照。`graph` 为节点+边，`content_hash` 为
   规范化 JSON 的 SHA-256；`FROZEN` 之后拒绝任何修改（版本冻结）。
3. 新表 `workflow_runs`：一次真实执行。带 `idempotency_key`（同定义内唯一）与
   版本号快照，历史执行不因版本更新而改变含义。
4. 新表 `workflow_node_runs`：每个节点的执行记录（状态、尝试次数、关联工具执行 `tool_run_ref`、
   审批单 `approval_ref`、失败原因）。
5. 新表 `workflow_approvals`：审批单（`PENDING` → `APPROVED` / `REJECTED`）。
6. 新表 `workflow_events`：只追加运行账本（run/node 生命周期、审批决定、幂等命中）。

设计说明：

- **不新建第二套执行器**。`tool` 节点直接调用 `services/tool_run.py` 的统一执行引擎
  （`enqueue_run` + 等待终态），工具状态机、环境隔离、双授权、证据哈希全部沿用。
- **不新增权限码**：读取走 `task.read`，创建/运行走 `task.create`/`task.update`，
  审批决定走 `task.approve`（工作流即任务编排，权限语义一致）。
- 工作流必须挂在项目上（`project_id` 非空），跨项目读写一律 404。
- 版本冻结后不可修改；执行只能基于 `FROZEN` 版本，草案版本执行直接 409。

Revision ID: 0034_workflow_engine
Revises: 0033_tool_state_machine_runs
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0034_workflow_engine"
down_revision = "0033_tool_state_machine_runs"
branch_labels = None
depends_on = None


def _has_table(table: str) -> bool:
    return table in set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if not _has_table("workflow_definitions"):
        op.create_table(
            "workflow_definitions",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("workflow_ref", sa.String(length=40), nullable=False, unique=True, index=True),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'DRAFT'")),
            sa.Column("current_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    if not _has_table("workflow_versions"):
        op.create_table(
            "workflow_versions",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "definition_id",
                sa.String(),
                sa.ForeignKey("workflow_definitions.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'DRAFT'")),
            sa.Column("graph", sa.JSON(), nullable=False),
            sa.Column("content_hash", sa.String(length=64), nullable=False, index=True),
            sa.Column("node_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("frozen_at", sa.DateTime(), nullable=True),
            sa.Column("frozen_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.UniqueConstraint("definition_id", "version", name="uq_workflow_version"),
        )

    if not _has_table("workflow_runs"):
        op.create_table(
            "workflow_runs",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("run_ref", sa.String(length=40), nullable=False, unique=True, index=True),
            sa.Column(
                "definition_id",
                sa.String(),
                sa.ForeignKey("workflow_definitions.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("workflow_ref", sa.String(length=40), nullable=False, index=True),
            sa.Column(
                "version_id",
                sa.String(),
                sa.ForeignKey("workflow_versions.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("version_no", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column(
                "environment_id",
                sa.String(),
                sa.ForeignKey("test_environments.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("status", sa.String(length=20), nullable=False, index=True),
            sa.Column("idempotency_key", sa.String(length=120), nullable=True),
            sa.Column("idempotent_replay", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("input", sa.JSON(), nullable=True),
            sa.Column("output", sa.JSON(), nullable=True),
            sa.Column("node_total", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("node_succeeded", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("node_failed", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("node_skipped", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("triggered_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.UniqueConstraint("definition_id", "idempotency_key", name="uq_workflow_run_idempotency"),
        )

    if not _has_table("workflow_node_runs"):
        op.create_table(
            "workflow_node_runs",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("node_run_ref", sa.String(length=40), nullable=False, unique=True, index=True),
            sa.Column(
                "run_id",
                sa.String(),
                sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("node_key", sa.String(length=60), nullable=False),
            sa.Column("node_type", sa.String(length=20), nullable=False),
            sa.Column("title", sa.String(length=160), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, index=True),
            sa.Column("attempt", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("depends_on", sa.JSON(), nullable=True),
            sa.Column("on_failure", sa.String(length=20), nullable=True),
            sa.Column("tool_key", sa.String(length=60), nullable=True),
            sa.Column("params", sa.JSON(), nullable=True),
            sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("tool_run_ref", sa.String(length=40), nullable=True),
            sa.Column("approval_ref", sa.String(length=40), nullable=True),
            sa.Column("result", sa.JSON(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
        )

    if not _has_table("workflow_approvals"):
        op.create_table(
            "workflow_approvals",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("approval_ref", sa.String(length=40), nullable=False, unique=True, index=True),
            sa.Column(
                "run_id",
                sa.String(),
                sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column(
                "node_run_id",
                sa.String(),
                sa.ForeignKey("workflow_node_runs.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("node_key", sa.String(length=60), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, index=True),
            sa.Column("title", sa.String(length=160), nullable=True),
            sa.Column("instruction", sa.Text(), nullable=True),
            sa.Column("requested_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("decided_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("decision_reason", sa.Text(), nullable=True),
            sa.Column("requested_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("decided_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
        )

    if not _has_table("workflow_events"):
        op.create_table(
            "workflow_events",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("event_ref", sa.String(length=40), nullable=False, unique=True, index=True),
            sa.Column(
                "run_id",
                sa.String(),
                sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("node_run_ref", sa.String(length=40), nullable=True),
            sa.Column("event_type", sa.String(length=40), nullable=False, index=True),
            sa.Column("from_status", sa.String(length=20), nullable=True),
            sa.Column("to_status", sa.String(length=20), nullable=True),
            sa.Column("actor_id", sa.String(), nullable=True),
            sa.Column("actor_name", sa.String(length=120), nullable=True),
            sa.Column("detail", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
        )


def downgrade() -> None:
    for table in (
        "workflow_events",
        "workflow_approvals",
        "workflow_node_runs",
        "workflow_runs",
        "workflow_versions",
        "workflow_definitions",
    ):
        if _has_table(table):
            op.drop_table(table)
