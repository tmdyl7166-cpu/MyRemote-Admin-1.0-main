"""environment recognition

Revision ID: 0011_environment_recognition
Revises: 0010_capability_registry
Create Date: 2026-12-24

变更内容（A2 环境连接与识别）：
- test_environments 增加 recognition（JSON，识别结果快照）与 recognized_at（识别时间）；
- 只加列，不改既有列；升级幂等（列已存在则跳过）。

识别结果只承载被动观测（HTTP 响应头 / 页面标题 / TCP banner / 端口提示），
不写入任何凭据、密钥或攻击载荷。
"""
import sqlalchemy as sa
from alembic import op

revision = "0011_environment_recognition"
down_revision = "0010_capability_registry"
branch_labels = None
depends_on = None

TABLE = "test_environments"


def _columns(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    existing = _columns(TABLE)
    if not existing:
        return
    with op.batch_alter_table(TABLE) as batch:
        if "recognition" not in existing:
            batch.add_column(sa.Column("recognition", sa.JSON(), nullable=True))
        if "recognized_at" not in existing:
            batch.add_column(sa.Column("recognized_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    existing = _columns(TABLE)
    with op.batch_alter_table(TABLE) as batch:
        if "recognition" in existing:
            batch.drop_column("recognition")
        if "recognized_at" in existing:
            batch.drop_column("recognized_at")
