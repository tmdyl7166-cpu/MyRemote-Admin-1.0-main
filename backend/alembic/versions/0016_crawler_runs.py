"""crawler runs

Revision ID: 0016_crawler_runs
Revises: 0015_egress_and_content_match
Create Date: 2026-12-24

变更内容（爬虫功能目录 `backend/services/crawler/` 的持久化）：

- crawl_runs  一次采集任务的完整记录：入口、关键词（可选）、页数/深度/间隔/robots 开关、
               robots.txt 判定、页面清单、被拦下的 URL、图片清单、关键词命中、覆盖率、
               `results_hash`（结果指纹）与失败原因。

不存页面正文、不存图片二进制：只留可复核的结构化摘要与 URL。

升级幂等：表已存在则跳过；索引按名称判重。
降级：删表（先删索引）。
"""
import sqlalchemy as sa
from alembic import op

revision = "0016_crawler_runs"
down_revision = "0015_egress_and_content_match"
branch_labels = None
depends_on = None


NEW_TABLES = ("crawl_runs",)

INDEXES = (
    ("ix_crawl_runs_run_id", "crawl_runs", ["run_id"], True),
    ("ix_crawl_runs_status", "crawl_runs", ["status"], False),
    ("ix_crawl_runs_created_at", "crawl_runs", ["created_at"], False),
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

    if "crawl_runs" not in existing:
        op.create_table(
            "crawl_runs",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("run_id", sa.String(length=50), nullable=False),
            sa.Column("environment_id", sa.String(), nullable=True),
            sa.Column("environment_ref", sa.String(length=50), nullable=True),
            sa.Column("seed_url", sa.String(length=500), nullable=False),
            sa.Column("keyword", sa.String(length=200), nullable=True),
            sa.Column("max_pages", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("max_depth", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("delay_ms", sa.Integer(), nullable=False, server_default="500"),
            sa.Column("respect_robots", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PLANNED"),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("robots", sa.JSON(), nullable=True),
            sa.Column("pages", sa.JSON(), nullable=True),
            sa.Column("skipped", sa.JSON(), nullable=True),
            sa.Column("assets", sa.JSON(), nullable=True),
            sa.Column("hits", sa.JSON(), nullable=True),
            sa.Column("coverage", sa.JSON(), nullable=True),
            sa.Column("results_hash", sa.String(length=64), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
        )

    current = _indexes("crawl_runs")
    for name, table, columns, unique in INDEXES:
        if name in current:
            continue
        op.create_index(name, table, columns, unique=unique)


def downgrade() -> None:
    existing = _tables()
    if "crawl_runs" not in existing:
        return
    current = _indexes("crawl_runs")
    for name, table, _columns, _unique in INDEXES:
        if name in current:
            op.drop_index(name, table_name=table)
    op.drop_table("crawl_runs")
