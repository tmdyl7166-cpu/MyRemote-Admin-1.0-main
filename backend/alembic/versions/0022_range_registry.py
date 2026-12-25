"""远程靶场登记（0022）：目标档案 + 连接检查记录。

Revision ID: 0022_range_registry
Revises: 0021_developer_center_alignment
Create Date: 2026-12-25

变更内容（远程靶场管理中心的数据底座，前端第一阶段）：

- `range_targets`：一个远程靶场目标的完整档案
  目标编号 / 名称 / 所属项目 / 类型（虚拟机、网站、域名、IP、API、多设备、多节点）/
  地址与端口 / 环境说明 / 责任人 / 有效期 / 授权范围 JSON / 连接方式 /
  连接状态 / 防御日志接入状态 / 是否为当前切换目标 / 最近检查时间。
- `range_checks`：一次目标连通检查的真实结果
  DNS 解析、TCP 连接、TLS 证书、HTTP 响应与耗时；失败就记录失败原因。

不做的事：不建执行任务表（复用现有 tasks/test_tasks）、不建远程执行逻辑、
不把检查结果当成"已授权"或"测试已执行"。检查只回答"这个地址现在通不通"。

升级幂等：表已存在则跳过；索引按名称判重。降级：删表（先删索引）。
"""
import sqlalchemy as sa
from alembic import op

revision = "0022_range_registry"
down_revision = "0021_developer_center_alignment"
branch_labels = None
depends_on = None

NEW_TABLES = ("range_targets", "range_checks")

INDEXES = (
    ("ix_range_targets_target_ref", "range_targets", ["target_ref"], True),
    ("ix_range_targets_project_id", "range_targets", ["project_id"], False),
    ("ix_range_targets_target_type", "range_targets", ["target_type"], False),
    ("ix_range_targets_connection_status", "range_targets", ["connection_status"], False),
    ("ix_range_targets_created_at", "range_targets", ["created_at"], False),
    ("ix_range_checks_check_ref", "range_checks", ["check_ref"], True),
    ("ix_range_checks_target_id", "range_checks", ["target_id"], False),
    ("ix_range_checks_created_at", "range_checks", ["created_at"], False),
)


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table: str) -> set:
    try:
        return {c["name"] for c in sa.inspect(op.get_bind()).get_indexes(table)}
    except sa.exc.NoSuchTableError:  # pragma: no cover
        return set()


def upgrade() -> None:
    existing = _tables()

    if "range_targets" not in existing:
        op.create_table(
            "range_targets",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("target_ref", sa.String(length=32), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("project_id", sa.String(), nullable=True),
            sa.Column("target_type", sa.String(length=32), nullable=False),
            sa.Column("address", sa.String(length=500), nullable=False),
            sa.Column("port", sa.Integer(), nullable=True),
            sa.Column("environment_note", sa.Text(), nullable=True),
            sa.Column("owner", sa.String(length=100), nullable=True),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("authorization_scope", sa.JSON(), nullable=True),
            sa.Column("connection_mode", sa.String(length=40), nullable=True),
            sa.Column("connection_status", sa.String(length=20), nullable=False, server_default="UNCHECKED"),
            sa.Column("defense_log_status", sa.String(length=20), nullable=False, server_default="NOT_CONNECTED"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("last_checked_at", sa.DateTime(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    if "range_checks" not in existing:
        op.create_table(
            "range_checks",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("check_ref", sa.String(length=32), nullable=False),
            sa.Column("target_id", sa.String(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="FAILED"),
            sa.Column("dns", sa.JSON(), nullable=True),
            sa.Column("tcp", sa.JSON(), nullable=True),
            sa.Column("tls", sa.JSON(), nullable=True),
            sa.Column("http", sa.JSON(), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    for name, table, columns, unique in INDEXES:
        if table not in _tables():
            continue
        if name in _indexes(table):
            continue
        op.create_index(name, table, columns, unique=unique)


def downgrade() -> None:
    existing = _tables()
    for table in ("range_checks", "range_targets"):
        if table not in existing:
            continue
        current = _indexes(table)
        for name, tbl, _columns, _unique in INDEXES:
            if tbl == table and name in current:
                op.drop_index(name, table_name=tbl)
        op.drop_table(table)
