"""红方信息获取能力（0023）：统一结果记录表，先建结构、不接采集。

Revision ID: 0023_info_capability
Revises: 0022_range_registry
Create Date: 2026-12-25

变更内容（红方工作区「信息获取能力」模块的数据底座）：

- `info_capability_records`：**所有信息类别共用一条统一结果结构**。
  图片与媒体、联系人、账号与身份、密钥与凭据、文件与文档、设备、网络、
  网站、应用、安全、系统与运行、业务资料 —— 12 类共用这张表，
  按 `category` 区分，按 `payload`（JSON）保存各类别自己的字段。

  统一管理字段：
  信息类别 / 子类型 / 来源（REAL 真实 / SAMPLE 合成样本 / REDACTED 脱敏）/
  目标、项目、任务、设备、工具（可追溯）/ 获取状态 / 敏感度 / 风险等级 /
  授权依据与审批单 / 是否保存、保存位置、留存期限 / 证据编号 /
  审核状态与审核人（管理员允许留存或拒绝留存）/ 发现时间。

本迁移**只建结构**：不建采集器、不写任何初始数据、不做远程访问。
表建成后为空表，页面据此显示"已预留 + 0 条真实记录"，等采集能力实现后
直接写入同一张表即可展示，不需要重新设计页面。

升级幂等：表已存在则跳过；索引按名称判重。降级：删索引后删表。
"""
import sqlalchemy as sa
from alembic import op

revision = "0023_info_capability"
down_revision = "0022_range_registry"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_info_capability_records_record_ref", "info_capability_records", ["record_ref"], True),
    ("ix_info_capability_records_category", "info_capability_records", ["category"], False),
    ("ix_info_capability_records_status", "info_capability_records", ["status"], False),
    ("ix_info_capability_records_target_ref", "info_capability_records", ["target_ref"], False),
    ("ix_info_capability_records_project_id", "info_capability_records", ["project_id"], False),
    ("ix_info_capability_records_created_at", "info_capability_records", ["created_at"], False),
)


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table: str) -> set:
    try:
        return {c["name"] for c in sa.inspect(op.get_bind()).get_indexes(table)}
    except sa.exc.NoSuchTableError:  # pragma: no cover
        return set()


def upgrade() -> None:
    if "info_capability_records" not in _tables():
        op.create_table(
            "info_capability_records",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("record_ref", sa.String(length=32), nullable=False),
            sa.Column("category", sa.String(length=40), nullable=False),
            sa.Column("sub_type", sa.String(length=60), nullable=True),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("source_type", sa.String(length=16), nullable=False, server_default="SAMPLE"),
            sa.Column("source_label", sa.String(length=200), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("payload", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="IDENTIFIED"),
            sa.Column("sensitivity", sa.String(length=16), nullable=False, server_default="LOW"),
            sa.Column("risk_level", sa.String(length=16), nullable=True),
            sa.Column("target_ref", sa.String(length=32), nullable=True),
            sa.Column("project_id", sa.String(), nullable=True),
            sa.Column("task_id", sa.String(), nullable=True),
            sa.Column("device_ref", sa.String(length=64), nullable=True),
            sa.Column("tool_key", sa.String(length=100), nullable=True),
            sa.Column("authorization_ref", sa.String(length=200), nullable=True),
            sa.Column("approval_ref", sa.String(length=200), nullable=True),
            sa.Column("is_stored", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("storage_location", sa.String(length=500), nullable=True),
            sa.Column("retention_until", sa.DateTime(), nullable=True),
            sa.Column("evidence_id", sa.String(length=64), nullable=True),
            sa.Column("review_status", sa.String(length=16), nullable=False, server_default="NOT_REQUIRED"),
            sa.Column("reviewed_by", sa.String(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
            sa.Column("review_note", sa.Text(), nullable=True),
            sa.Column("discovered_at", sa.DateTime(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    for name, table, columns, unique in INDEXES:
        if table not in _tables():
            continue
        if name in _indexes(table):
            continue
        op.create_index(name, table, columns, unique=unique)


def downgrade() -> None:
    existing = _tables()
    if "info_capability_records" not in existing:
        return
    current = _indexes("info_capability_records")
    for name, table, _columns, _unique in INDEXES:
        if table == "info_capability_records" and name in current:
            op.drop_index(name, table_name=table)
    op.drop_table("info_capability_records")
