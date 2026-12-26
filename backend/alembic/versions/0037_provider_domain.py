"""Provider 领域表与 Provider 权限种子（TASK-LOCAL-AI-P4-001 / 0037）

新增 5 张 Provider 领域表 + 2 个 Provider 权限码，不修改既有业务表。

Revision ID: 0037_provider_domain
Revises: 0036_local_ai_models
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0037_provider_domain"
down_revision = "0036_local_ai_models"
branch_labels = None
depends_on = None


def _has_table(table: str) -> bool:
    return table in set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if not _has_table("provider_definitions"):
        op.create_table(
            "provider_definitions",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("provider_key", sa.String(length=64), nullable=False, unique=True, index=True),
            sa.Column("kind", sa.String(length=32), nullable=False),
            sa.Column("display_name", sa.String(length=128), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("adapter_key", sa.String(length=64), nullable=False),
            sa.Column("version", sa.String(length=32), nullable=False, server_default="1.0"),
            sa.Column("capabilities", sa.JSON(), nullable=True),
            sa.Column("builtin", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not _has_table("provider_configurations"):
        op.create_table(
            "provider_configurations",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("config_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("provider_key", sa.String(length=64), nullable=False, index=True),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("project_id", sa.String(), sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("base_url", sa.String(length=512), nullable=False),
            sa.Column("credential_ref", sa.String(length=128), nullable=True),
            sa.Column("timeout_ms", sa.Integer(), nullable=False, server_default="30000"),
            sa.Column("connect_timeout_ms", sa.Integer(), nullable=False, server_default="5000"),
            sa.Column("max_retries", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="DRAFT"),
            sa.Column("extra_config", sa.JSON(), nullable=True),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not _has_table("provider_model_bindings"):
        op.create_table(
            "provider_model_bindings",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("binding_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("config_ref", sa.String(length=48), nullable=False, index=True),
            sa.Column("provider_model_name", sa.String(length=256), nullable=False),
            sa.Column("model_alias", sa.String(length=128), nullable=False, index=True),
            sa.Column("model_version_ref", sa.String(length=48), nullable=True),
            sa.Column("purpose", sa.String(length=32), nullable=False, server_default="chat"),
            sa.Column("capabilities", sa.JSON(), nullable=True),
            sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("context_length", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not _has_table("provider_health_checks"):
        op.create_table(
            "provider_health_checks",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("check_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("config_ref", sa.String(length=48), nullable=False, index=True),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("error_code", sa.String(length=64), nullable=True),
            sa.Column("error_summary", sa.String(length=500), nullable=True),
            sa.Column("checked_at", sa.DateTime(), nullable=False, index=True),
        )

    if not _has_table("provider_requests"):
        op.create_table(
            "provider_requests",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("request_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("trace_id", sa.String(length=64), nullable=True, index=True),
            sa.Column("span_id", sa.String(length=64), nullable=True),
            sa.Column("project_id", sa.String(), sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("config_ref", sa.String(length=48), nullable=True, index=True),
            sa.Column("binding_ref", sa.String(length=48), nullable=True, index=True),
            sa.Column("model_version_ref", sa.String(length=48), nullable=True),
            sa.Column("request_kind", sa.String(length=32), nullable=False, server_default="chat"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="PENDING"),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("prompt_tokens", sa.Integer(), nullable=True),
            sa.Column("completion_tokens", sa.Integer(), nullable=True),
            sa.Column("total_tokens", sa.Integer(), nullable=True),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_code", sa.String(length=64), nullable=True),
            sa.Column("payload_summary", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
        )

    conn = op.get_bind()
    import uuid as _uuid
    for code, name in [("provider.read", "Provider 读取"), ("provider.manage", "Provider 管理")]:
        row = conn.execute(sa.text("SELECT id FROM permissions WHERE codename = :code"), {"code": code}).first()
        if row is None:
            pid = str(_uuid.uuid4())
            conn.execute(sa.text("INSERT INTO permissions (id, name, codename, description) VALUES (:id,:name,:code,:desc)"),
                         {"id": pid, "name": name, "code": code, "desc": name})

    # 内置 Provider 定义
    for pk, kind, dn, ak, caps in [("LOCAL_LLAMA_CPP","local","Local llama.cpp","llama_cpp",'{"chat":true,"streaming":true}'),
                                    ("OPENAI_COMPATIBLE","remote","OpenAI-compatible","openai_compatible",'{"chat":true,"embeddings":true,"streaming":true}')]:
        exists = conn.execute(sa.text("SELECT 1 FROM provider_definitions WHERE provider_key=:pk"), {"pk": pk}).first()
        if not exists:
            conn.execute(sa.text("INSERT INTO provider_definitions (id, provider_key, kind, display_name, adapter_key, version, capabilities, builtin, enabled, created_at, updated_at) VALUES (:id,:pk,:kind,:dn,:ak,:ver,:caps,1,1,:ca,:ua)"),
                         {"id": pk, "pk": pk, "kind": kind, "dn": dn, "ak": ak, "ver": "1.0", "caps": caps, "ca": "2026-01-01", "ua": "2026-01-01"})


def downgrade() -> None:
    conn = op.get_bind()
    for code in ("provider.read", "provider.manage"):
        row = conn.execute(sa.text("SELECT id FROM permissions WHERE codename = :code"), {"code": code}).first()
        if row:
            pid = row[0]
            conn.execute(sa.text("DELETE FROM role_permissions WHERE permission_id = :p"), {"p": pid})
            conn.execute(sa.text("DELETE FROM permissions WHERE id = :p"), {"p": pid})
    for t in ("provider_requests", "provider_health_checks", "provider_model_bindings", "provider_configurations", "provider_definitions"):
        if _has_table(t):
            op.drop_table(t)
