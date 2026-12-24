"""egress profiles + content match jobs

Revision ID: 0015_egress_and_content_match
Revises: 0014_attack_tools_and_plans
Create Date: 2026-12-24

变更内容（出口网络配置 + 内容匹配）：

- egress_profiles   攻击方出口配置：代理 / 代理池 API / 出口 IP 查询 / 证书。
                    只存"引用与路径"（auth_ref、ca_bundle_path、client_cert_path、
                    client_key_path），**不存**代理密码、API Key 或私钥内容。
- content_jobs      "上传一张图片 / 输入一个名称 → 在指定范围真实抓取并比对"的任务记录。
- content_matches   命中明细（图片相似度 / 文本片段），带来源 URL，可逐条复核。

升级幂等：表已存在则跳过；索引按名称判重。
降级：删表（先删索引）。
"""
import sqlalchemy as sa
from alembic import op

revision = "0015_egress_and_content_match"
down_revision = "0014_attack_tools_and_plans"
branch_labels = None
depends_on = None


NEW_TABLES = (
    "egress_profiles",
    "content_jobs",
    "content_matches",
)

INDEXES = (
    ("ix_egress_profiles_profile_id", "egress_profiles", ["profile_id"], True),
    ("ix_egress_profiles_kind", "egress_profiles", ["kind"], False),
    ("ix_egress_profiles_is_active", "egress_profiles", ["is_active"], False),
    ("ix_egress_profiles_created_at", "egress_profiles", ["created_at"], False),
    ("ix_content_jobs_job_id", "content_jobs", ["job_id"], True),
    ("ix_content_jobs_mode", "content_jobs", ["mode"], False),
    ("ix_content_jobs_status", "content_jobs", ["status"], False),
    ("ix_content_jobs_created_at", "content_jobs", ["created_at"], False),
    ("ix_content_matches_match_id", "content_matches", ["match_id"], True),
    ("ix_content_matches_job_id", "content_matches", ["job_id"], False),
    ("ix_content_matches_created_at", "content_matches", ["created_at"], False),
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

    if "egress_profiles" not in existing:
        op.create_table(
            "egress_profiles",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("profile_id", sa.String(length=50), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("kind", sa.String(length=30), nullable=False),
            sa.Column("endpoint", sa.String(length=500), nullable=True),
            sa.Column("auth_ref", sa.String(length=200), nullable=True),
            sa.Column("ca_bundle_path", sa.String(length=500), nullable=True),
            sa.Column("client_cert_path", sa.String(length=500), nullable=True),
            sa.Column("client_key_path", sa.String(length=500), nullable=True),
            sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("waiver_acknowledged", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="unverified"),
            sa.Column("last_test_at", sa.DateTime(), nullable=True),
            sa.Column("last_test_result", sa.JSON(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    if "content_jobs" not in existing:
        op.create_table(
            "content_jobs",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("job_id", sa.String(length=50), nullable=False),
            sa.Column("mode", sa.String(length=20), nullable=False),
            sa.Column("query_text", sa.String(length=500), nullable=True),
            sa.Column("scope", sa.String(length=500), nullable=True),
            sa.Column("region", sa.String(length=200), nullable=True),
            sa.Column("threshold", sa.Float(), nullable=True),
            sa.Column("environment_id", sa.String(), nullable=True),
            sa.Column("environment_ref", sa.String(length=50), nullable=True),
            sa.Column("image_sha256", sa.String(length=64), nullable=True),
            sa.Column("image_hash", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PLANNED"),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("coverage", sa.JSON(), nullable=True),
            sa.Column("results", sa.JSON(), nullable=True),
            sa.Column("results_hash", sa.String(length=64), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
        )

    if "content_matches" not in existing:
        op.create_table(
            "content_matches",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("match_id", sa.String(length=50), nullable=False),
            sa.Column("job_id", sa.String(length=50), nullable=False),
            sa.Column("match_type", sa.String(length=20), nullable=False),
            sa.Column("source_url", sa.String(length=1000), nullable=True),
            sa.Column("image_url", sa.String(length=1000), nullable=True),
            sa.Column("similarity", sa.Float(), nullable=True),
            sa.Column("snippet", sa.Text(), nullable=True),
            sa.Column("width", sa.Integer(), nullable=True),
            sa.Column("height", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    for name, table, columns, unique in INDEXES:
        if table not in _tables():
            continue
        if name in _indexes(table):
            continue
        op.create_index(name, table, columns, unique=unique)


def downgrade() -> None:
    for name, table, _columns, _unique in reversed(INDEXES):
        if table in _tables() and name in _indexes(table):
            op.drop_index(name, table_name=table)
    for table in reversed(NEW_TABLES):
        if table in _tables():
            op.drop_table(table)
