"""user role: admin / observer

Revision ID: 0009_user_role
Revises: 0008_credentials
Create Date: 2026-12-24

变更内容（角色模型）：
- users 增加 role 列（admin / observer），默认 observer；
- 既有 is_superuser=1 的账号回填为 admin，避免升级后管理员被降级。

升级 / 降级均幂等：列已存在时跳过。
"""
import sqlalchemy as sa
from alembic import op

revision = "0009_user_role"
down_revision = "0008_credentials"
branch_labels = None
depends_on = None


def _columns(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    if "users" in sa.inspect(op.get_bind()).get_table_names() and "role" not in _columns("users"):
        op.add_column(
            "users",
            sa.Column("role", sa.String(length=20), nullable=False, server_default="observer"),
        )
    # 历史超级管理员升级后仍是管理员
    op.execute("UPDATE users SET role = 'admin' WHERE is_superuser = 1")


def downgrade() -> None:
    if "role" in _columns("users"):
        with op.batch_alter_table("users") as batch:
            batch.drop_column("role")
