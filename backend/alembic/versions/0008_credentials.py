"""credentials: reference-only secret registry + environment credential binding

Revision ID: 0008_credentials
Revises: 0007_task_steps
Create Date: 2026-12-24

变更内容（环境连接中心 / 凭据引用中心）：
- 新增 credentials 表：只保存"到哪里取秘密"的引用（凭据管理器目标名 / 环境变量名 / 文件路径 /
  外部说明），加上可选的管理员提供 SHA-256 指纹用于轮换比对，绝不保存密钥、口令、Token 明文；
- test_environments 新增 credential_ref 列（存 credentials.id），用于把环境与凭据引用绑定。

升级 / 降级均幂等：表、索引或列已存在时跳过。
"""
import sqlalchemy as sa
from alembic import op

revision = "0008_credentials"
down_revision = "0007_task_steps"
branch_labels = None
depends_on = None


def _table_names() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table)}


def _columns(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    if "credentials" not in _table_names():
        op.create_table(
            "credentials",
            sa.Column("id", sa.String(), primary_key=True, nullable=False),
            sa.Column("credential_id", sa.String(length=50), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("kind", sa.String(length=30), nullable=False),
            sa.Column("provider", sa.String(length=40), nullable=False),
            sa.Column("reference", sa.String(length=255), nullable=False),
            sa.Column("username", sa.String(length=100), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("secret_fingerprint", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column("rotated_at", sa.DateTime(), nullable=True),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("last_used_by", sa.String(), nullable=True),
        )

    indexes = _indexes("credentials")
    if "ix_credentials_credential_id" not in indexes:
        op.create_index("ix_credentials_credential_id", "credentials", ["credential_id"], unique=True)
    if "ix_credentials_project_id" not in indexes:
        op.create_index("ix_credentials_project_id", "credentials", ["project_id"], unique=False)

    if "test_environments" in _table_names() and "credential_ref" not in _columns("test_environments"):
        op.add_column("test_environments", sa.Column("credential_ref", sa.String(), nullable=True))


def downgrade() -> None:
    if "test_environments" in _table_names() and "credential_ref" in _columns("test_environments"):
        with op.batch_alter_table("test_environments") as batch:
            batch.drop_column("credential_ref")
    if "credentials" in _table_names():
        op.drop_table("credentials")
