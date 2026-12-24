"""baseline: existing core schema (users / roles / permissions / campaigns / tasks / environments / evidence)

Revision ID: 0001_baseline_core
Revises:
Create Date: 2026-12-20

说明：
- 本迁移对应 Phase 2 之前已存在于开发库中的核心表结构；
- 所有建表操作都先检查表是否已存在（幂等），因此可直接在现有 SQLite 开发库上执行，
  不会覆盖、删除或修改既有数据；
- downgrade 故意为空操作：基线表属于既有数据，禁止通过降级删除。
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0001_baseline_core"
down_revision = None
branch_labels = None
depends_on = None


def _existing_tables():
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    existing = _existing_tables()

    if "users" not in existing:
        op.create_table(
            "users",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("username", sa.String(), nullable=False, unique=True),
            sa.Column("email", sa.String(), nullable=False, unique=True),
            sa.Column("password_hash", sa.String(), nullable=False),
            sa.Column("is_superuser", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("date_joined", sa.DateTime(), nullable=False),
            sa.Column("last_login", sa.DateTime(), nullable=True),
        )
    if "roles" not in existing:
        op.create_table(
            "roles",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False, unique=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("is_system_role", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    if "permissions" not in existing:
        op.create_table(
            "permissions",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False, unique=True),
            sa.Column("codename", sa.String(), nullable=False, unique=True),
            sa.Column("description", sa.Text(), nullable=True),
        )
    if "user_roles" not in existing:
        op.create_table(
            "user_roles",
            sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("role_id", sa.String(), sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("assigned_at", sa.DateTime(), nullable=False),
        )
    if "test_campaigns" not in existing:
        op.create_table(
            "test_campaigns",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("campaign_id", sa.String(50), nullable=False, unique=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("scope", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
            sa.Column("start_date", sa.DateTime(), nullable=True),
            sa.Column("end_date", sa.DateTime(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "test_tasks" not in existing:
        op.create_table(
            "test_tasks",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("task_id", sa.String(50), nullable=False, unique=True),
            sa.Column("campaign_id", sa.String(), sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=True),
            sa.Column("name", sa.String(), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("platform", sa.String(20), nullable=True),
            sa.Column("scope", sa.JSON(), nullable=True),
            sa.Column("technique", sa.String(100), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("ai_agent_id", sa.String(), nullable=True),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("approved_by", sa.String(), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.Column("evidence_requirements", sa.JSON(), nullable=True),
            sa.Column("priority", sa.Integer(), nullable=True, server_default="5"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "test_environments" not in existing:
        op.create_table(
            "test_environments",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("environment_id", sa.String(50), nullable=False, unique=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("env_type", sa.String(30), nullable=False),
            sa.Column("isolation_level", sa.String(30), nullable=True),
            sa.Column("project_id", sa.String(), sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="inactive"),
            sa.Column("config", sa.JSON(), nullable=True),
            sa.Column("network_cidr", sa.String(64), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
    if "evidence_records" not in existing:
        op.create_table(
            "evidence_records",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("evidence_id", sa.String(50), nullable=False, unique=True),
            sa.Column("task_id", sa.String(), sa.ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=True),
            sa.Column("event_id", sa.String(50), nullable=False),
            sa.Column("marker_id", sa.String(50), nullable=True),
            sa.Column("file_hash", sa.String(64), nullable=False),
            sa.Column("file_size", sa.Integer(), nullable=True),
            sa.Column("data_type", sa.String(50), nullable=False),
            sa.Column("access_status", sa.String(20), nullable=True, server_default="none"),
            sa.Column("transfer_status", sa.String(20), nullable=True, server_default="none"),
            sa.Column("received_at", sa.DateTime(), nullable=True),
            sa.Column("original_hash_at_capture", sa.String(64), nullable=False),
            sa.Column("hash_verification_status", sa.String(20), nullable=True, server_default="pending"),
            sa.Column("source_platform", sa.String(20), nullable=False),
            sa.Column("source_device_id", sa.String(), nullable=False),
            sa.Column("captured_at", sa.DateTime(), nullable=True),
            sa.Column("captured_by", sa.String(50), nullable=False),
            sa.Column("storage_location", sa.String(100), nullable=False),
            sa.Column("storage_path", sa.String(255), nullable=False),
        )
    if "network_evidence" not in existing:
        op.create_table(
            "network_evidence",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("evidence_id", sa.String(50), nullable=True, unique=True),
            sa.Column("task_id", sa.String(), sa.ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=True),
            sa.Column("event_id", sa.String(50), nullable=False),
            sa.Column("request_method", sa.String(10), nullable=False),
            sa.Column("request_url", sa.Text(), nullable=False),
            sa.Column("request_headers", sa.JSON(), nullable=True),
            sa.Column("request_body_hash", sa.String(64), nullable=True),
            sa.Column("response_status_code", sa.Integer(), nullable=True),
            sa.Column("response_headers", sa.JSON(), nullable=True),
            sa.Column("response_body_hash", sa.String(64), nullable=True),
            sa.Column("received_at", sa.DateTime(), nullable=True),
            sa.Column("received_data_hash", sa.String(64), nullable=True),
            sa.Column("hash_match", sa.Boolean(), nullable=True, server_default=sa.false()),
            sa.Column("direction", sa.String(20), nullable=True, server_default="outbound"),
            sa.Column("destination_ip", sa.Text(), nullable=True),
            sa.Column("destination_domain", sa.String(255), nullable=True),
        )


def downgrade() -> None:
    # 基线表是既有业务数据，禁止通过 downgrade 删除；仅保护性空操作。
    pass