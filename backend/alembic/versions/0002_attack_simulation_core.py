"""attack simulation core: environments / scenarios / tools / policy / tasks / events

Revision ID: 0002_attack_simulation_core
Revises: 0001_baseline_core
Create Date: 2026-12-20

说明：
- 新增表：environment_targets / environment_checks / attack_scenarios / test_tools /
  policy_evaluations / task_approvals / task_events / task_executions；
- 为既有 test_environments 与 test_tasks 追加列（SQLite 使用 batch 模式，保留原有数据）；
- 全部操作均先检查表/列是否存在，兼容现有开发库重复执行。
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_attack_simulation_core"
down_revision = "0001_baseline_core"
branch_labels = None
depends_on = None


def _existing_tables():
    return set(inspect(op.get_bind()).get_table_names())


def _columns(table_name):
    return {c["name"] for c in inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    existing = _existing_tables()

    if "environment_targets" not in existing:
        op.create_table(
            "environment_targets",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("target_id", sa.String(50), nullable=False, unique=True),
            sa.Column("environment_id", sa.String(), sa.ForeignKey("test_environments.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("target_type", sa.String(30), nullable=False),
            sa.Column("address", sa.String(255), nullable=False),
            sa.Column("port", sa.Integer(), nullable=True),
            sa.Column("path", sa.String(255), nullable=True),
            sa.Column("protocol", sa.String(10), nullable=True, server_default="http"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "environment_checks" not in existing:
        op.create_table(
            "environment_checks",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("check_id", sa.String(50), nullable=False, unique=True),
            sa.Column("environment_id", sa.String(), sa.ForeignKey("test_environments.id", ondelete="CASCADE"), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("checks", sa.JSON(), nullable=True),
            sa.Column("results", sa.JSON(), nullable=True),
            sa.Column("checked_by", sa.String(), nullable=True),
            sa.Column("checked_at", sa.DateTime(), nullable=False),
        )
    if "attack_scenarios" not in existing:
        op.create_table(
            "attack_scenarios",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("scenario_id", sa.String(50), nullable=False, unique=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("category", sa.String(50), nullable=False),
            sa.Column("version", sa.String(20), nullable=False, server_default="1.0"),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("execution_conditions", sa.JSON(), nullable=True),
            sa.Column("allowed_tools", sa.JSON(), nullable=True),
            sa.Column("authorization_requirement", sa.String(30), nullable=False, server_default="task-approval"),
            sa.Column("expected_result", sa.Text(), nullable=True),
            sa.Column("evidence_requirements", sa.JSON(), nullable=True),
            sa.Column("risk_level", sa.String(20), nullable=False, server_default="low"),
            sa.Column("status", sa.String(20), nullable=False, server_default="active"),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
    if "test_tools" not in existing:
        op.create_table(
            "test_tools",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("tool_id", sa.String(50), nullable=False, unique=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("category", sa.String(50), nullable=True),
            sa.Column("purpose", sa.Text(), nullable=True),
            sa.Column("version", sa.String(20), nullable=False),
            sa.Column("plugin_key", sa.String(50), nullable=False, unique=True),
            sa.Column("runtime", sa.String(50), nullable=True),
            sa.Column("environment_requirements", sa.JSON(), nullable=True),
            sa.Column("authorization_requirement", sa.String(30), nullable=False, server_default="task-approval"),
            sa.Column("resource_limits", sa.JSON(), nullable=True),
            sa.Column("timeout_seconds", sa.Integer(), nullable=True, server_default="10"),
            sa.Column("execution_status", sa.String(20), nullable=False, server_default="available"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("risk_level", sa.String(20), nullable=False, server_default="low"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
    if "policy_evaluations" not in existing:
        op.create_table(
            "policy_evaluations",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("evaluation_id", sa.String(50), nullable=False, unique=True),
            sa.Column("task_id", sa.String(), nullable=True),
            sa.Column("campaign_id", sa.String(), nullable=True),
            sa.Column("stage", sa.String(20), nullable=False),
            sa.Column("decision", sa.String(20), nullable=False),
            sa.Column("checks", sa.JSON(), nullable=True),
            sa.Column("reasons", sa.JSON(), nullable=True),
            sa.Column("evaluated_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "task_approvals" not in existing:
        op.create_table(
            "task_approvals",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("approval_id", sa.String(50), nullable=False, unique=True),
            sa.Column("task_id", sa.String(), sa.ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("action", sa.String(20), nullable=False),
            sa.Column("actor_id", sa.String(), nullable=False),
            sa.Column("comment", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "task_events" not in existing:
        op.create_table(
            "task_events",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("event_id", sa.String(50), nullable=False, unique=True),
            sa.Column("task_id", sa.String(), nullable=True),
            sa.Column("campaign_id", sa.String(), nullable=True),
            sa.Column("event_category", sa.String(50), nullable=True),
            sa.Column("event_type", sa.String(50), nullable=True),
            sa.Column("source", sa.String(50), nullable=True),
            sa.Column("action", sa.String(100), nullable=True),
            sa.Column("status", sa.String(20), nullable=True),
            sa.Column("message", sa.Text(), nullable=True),
            sa.Column("payload", sa.JSON(), nullable=True),
            sa.Column("evidence_ids", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "task_executions" not in existing:
        op.create_table(
            "task_executions",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("execution_id", sa.String(50), nullable=False, unique=True),
            sa.Column("task_id", sa.String(), sa.ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("runner_key", sa.String(50), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("output_summary", sa.Text(), nullable=True),
            sa.Column("output", sa.JSON(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    # --- 既有表追加列（batch 模式兼容 SQLite，保留既有数据） ---
    env_cols = _columns("test_environments")
    env_new_columns = [
        ("authorization_status", sa.Column("authorization_status", sa.String(20), nullable=True, server_default="pending")),
        ("authorized_by", sa.Column("authorized_by", sa.String(), nullable=True)),
        ("authorization_reference", sa.Column("authorization_reference", sa.String(100), nullable=True)),
        ("authorization_expires_at", sa.Column("authorization_expires_at", sa.DateTime(), nullable=True)),
        ("isolation_verified", sa.Column("isolation_verified", sa.Boolean(), nullable=True, server_default=sa.false())),
        ("last_check_status", sa.Column("last_check_status", sa.String(20), nullable=True)),
        ("last_check_at", sa.Column("last_check_at", sa.DateTime(), nullable=True)),
    ]
    with op.batch_alter_table("test_environments") as batch:
        for name, column in env_new_columns:
            if name not in env_cols:
                batch.add_column(column)

    task_cols = _columns("test_tasks")
    task_new_columns = [
        ("environment_id", sa.Column("environment_id", sa.String(), nullable=True)),
        ("scenario_id", sa.Column("scenario_id", sa.String(), nullable=True)),
        ("tool_id", sa.Column("tool_id", sa.String(), nullable=True)),
        ("target", sa.Column("target", sa.String(255), nullable=True)),
        ("created_by", sa.Column("created_by", sa.String(), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(), nullable=True)),
        ("submitted_at", sa.Column("submitted_at", sa.DateTime(), nullable=True)),
        ("paused_at", sa.Column("paused_at", sa.DateTime(), nullable=True)),
        ("reject_reason", sa.Column("reject_reason", sa.Text(), nullable=True)),
        ("policy_decision", sa.Column("policy_decision", sa.String(20), nullable=True)),
    ]
    with op.batch_alter_table("test_tasks") as batch:
        for name, column in task_new_columns:
            if name not in task_cols:
                batch.add_column(column)


def downgrade() -> None:
    task_cols = _columns("test_tasks")
    task_new = ["environment_id", "scenario_id", "tool_id", "target", "created_by", "updated_at",
                "submitted_at", "paused_at", "reject_reason", "policy_decision"]
    with op.batch_alter_table("test_tasks") as batch:
        for name in task_new:
            if name in task_cols:
                batch.drop_column(name)

    env_cols = _columns("test_environments")
    env_new = ["authorization_status", "authorized_by", "authorization_reference", "authorization_expires_at",
               "isolation_verified", "last_check_status", "last_check_at"]
    with op.batch_alter_table("test_environments") as batch:
        for name in env_new:
            if name in env_cols:
                batch.drop_column(name)

    existing = _existing_tables()
    for table in ["task_executions", "task_events", "task_approvals", "policy_evaluations",
                  "test_tools", "attack_scenarios", "environment_checks", "environment_targets"]:
        if table in existing:
            op.drop_table(table)