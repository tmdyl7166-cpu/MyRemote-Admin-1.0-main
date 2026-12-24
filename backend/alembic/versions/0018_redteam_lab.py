"""redteam device lab + platform limits + user permissions

Revision ID: 0018_redteam_lab
Revises: 0017_user_display_name
Create Date: 2026-12-24

变更内容：

1. `lab_devices`   同意优先的设备测试登记（OS 家族 / 型号 / 版本 / 在线状态 / 授权范围 / 设备令牌哈希）
2. `lab_consents`  授权授予与撤销的历史记录（谁、何时、哪一项、原因）
3. `lab_tasks`     设备测试任务（仅合成样本：photo_sample / contact_sample / file_sample，执行前校验授权未撤销）
4. `lab_events`    设备事件流（注册 / 心跳 / 授权 / 任务 / 结果），供实时监控页读取
5. `platform_limits` 平台级限制开关，超级管理员可设置/解除，读写走同一张表
6. `users.permissions` 模块权限（JSON 数组），配合 role=operator 使用

口径：本迁移只建"用户显式授权 + 合成样本"的测试能力表；不建任何隐蔽采集、
载荷投递或绕过系统权限所需的结构。设备令牌只存 sha256。

升级幂等：表/列已存在则跳过；索引按名称判重。
降级：删表（先删索引）、删列。
"""
import sqlalchemy as sa
from alembic import op

revision = "0018_redteam_lab"
down_revision = "0017_user_display_name"
branch_labels = None
depends_on = None

NEW_TABLES = ("lab_consents", "lab_tasks", "lab_events", "lab_devices", "platform_limits")

INDEXES = (
    ("ix_lab_devices_device_ref", "lab_devices", ["device_ref"], True),
    ("ix_lab_devices_os_family", "lab_devices", ["os_family"], False),
    ("ix_lab_devices_status", "lab_devices", ["status"], False),
    ("ix_lab_devices_created_at", "lab_devices", ["created_at"], False),
    ("ix_lab_consents_device_id", "lab_consents", ["device_id"], False),
    ("ix_lab_consents_created_at", "lab_consents", ["created_at"], False),
    ("ix_lab_tasks_task_ref", "lab_tasks", ["task_ref"], True),
    ("ix_lab_tasks_device_id", "lab_tasks", ["device_id"], False),
    ("ix_lab_tasks_status", "lab_tasks", ["status"], False),
    ("ix_lab_tasks_created_at", "lab_tasks", ["created_at"], False),
    ("ix_lab_events_device_id", "lab_events", ["device_id"], False),
    ("ix_lab_events_event_type", "lab_events", ["event_type"], False),
    ("ix_lab_events_created_at", "lab_events", ["created_at"], False),
)


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table: str) -> set:
    try:
        return {c["name"] for c in sa.inspect(op.get_bind()).get_indexes(table)}
    except sa.exc.NoSuchTableError:  # pragma: no cover
        return set()


def _columns(table: str) -> set:
    try:
        return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
    except sa.exc.NoSuchTableError:  # pragma: no cover
        return set()


def upgrade() -> None:
    existing = _tables()

    if "lab_devices" not in existing:
        op.create_table(
            "lab_devices",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("device_ref", sa.String(length=20), nullable=False),
            sa.Column("os_family", sa.String(length=20), nullable=False),
            sa.Column("model", sa.String(length=120), nullable=True),
            sa.Column("os_version", sa.String(length=60), nullable=True),
            sa.Column("agent_version", sa.String(length=40), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
            sa.Column("scopes", sa.JSON(), nullable=True),
            sa.Column("device_token_hash", sa.String(length=128), nullable=False),
            sa.Column("owner", sa.String(length=100), nullable=True),
            sa.Column("environment_id", sa.String(), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("last_heartbeat", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    if "lab_consents" not in existing:
        op.create_table(
            "lab_consents",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("device_id", sa.String(), sa.ForeignKey("lab_devices.id"), nullable=False),
            sa.Column("scope", sa.String(length=40), nullable=False),
            sa.Column("action", sa.String(length=20), nullable=False),
            sa.Column("actor", sa.String(length=100), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    if "lab_tasks" not in existing:
        op.create_table(
            "lab_tasks",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("task_ref", sa.String(length=20), nullable=False),
            sa.Column("device_id", sa.String(), sa.ForeignKey("lab_devices.id"), nullable=False),
            sa.Column("kind", sa.String(length=30), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="QUEUED"),
            sa.Column("payload", sa.JSON(), nullable=True),
            sa.Column("result", sa.JSON(), nullable=True),
            sa.Column("reject_reason", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
        )

    if "lab_events" not in existing:
        op.create_table(
            "lab_events",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("device_id", sa.String(), sa.ForeignKey("lab_devices.id"), nullable=True),
            sa.Column("event_type", sa.String(length=40), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    if "platform_limits" not in existing:
        op.create_table(
            "platform_limits",
            sa.Column("key", sa.String(length=60), primary_key=True),
            sa.Column("value", sa.JSON(), nullable=False),
            sa.Column("label", sa.String(length=120), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("group_key", sa.String(length=40), nullable=False, server_default="general"),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    current = _indexes("lab_devices")
    for name, table, columns, unique in INDEXES:
        if name in current:
            continue
        op.create_index(name, table, columns, unique=unique)

    # users.permissions（模块权限）
    if "permissions" not in _columns("users"):
        with op.batch_alter_table("users") as batch:
            batch.add_column(sa.Column("permissions", sa.JSON(), nullable=True))


def downgrade() -> None:
    if "permissions" in _columns("users"):
        with op.batch_alter_table("users") as batch:
            batch.drop_column("permissions")

    existing = _tables()
    for table in ("lab_events", "lab_consents", "lab_tasks", "lab_devices", "platform_limits"):
        if table not in existing:
            continue
        current = _indexes(table)
        for name, tname, _columns_, _unique in INDEXES:
            if tname == table and name in current:
                op.drop_index(name, table_name=table)
        op.drop_table(table)
