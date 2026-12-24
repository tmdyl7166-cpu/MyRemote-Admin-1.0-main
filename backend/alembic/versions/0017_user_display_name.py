"""user display name

Revision ID: 0017_user_display_name
Revises: 0016_crawler_runs
Create Date: 2026-12-24

变更内容：

- users.display_name  界面展示用名称（如「夜灵」），可空；登录仍使用 username。
  单独加列而不复用 email/username，避免把"展示名"和"登录凭据"混在一起。

升级幂等：列已存在则跳过。
降级：SQLite 走 batch 模式删列。
"""
import sqlalchemy as sa
from alembic import op

revision = "0017_user_display_name"
down_revision = "0016_crawler_runs"
branch_labels = None
depends_on = None

TABLE = "users"
COLUMN = "display_name"


def _columns(table: str) -> set:
    try:
        return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
    except sa.exc.NoSuchTableError:  # pragma: no cover
        return set()


def upgrade() -> None:
    if COLUMN in _columns(TABLE):
        return
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(sa.Column(COLUMN, sa.String(length=100), nullable=True))


def downgrade() -> None:
    if COLUMN not in _columns(TABLE):
        return
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_column(COLUMN)
