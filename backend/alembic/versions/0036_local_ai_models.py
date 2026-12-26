"""本地模型中心领域表与模型权限种子（TASK-LOCAL-AI-P3-001 / 0036）

仅新增 5 张模型领域表与 3 个模型权限码，不修改既有业务表，不触碰 network_evidence。

Revision ID: 0036_local_ai_models
Revises: 0035_execution_control
"""
from __future__ import annotations

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0036_local_ai_models"
down_revision = "0035_execution_control"
branch_labels = None
depends_on = None

TABLES = (
    "model_test_runs",
    "model_capabilities",
    "model_instances",
    "model_versions",
    "model_artifacts",
)

MODEL_PERMISSIONS = (
    ("model.read", "模型读取", "查看自己有权访问的模型制品、版本、实例、能力与测试记录"),
    ("model.manage", "模型管理", "扫描模型存储目录、登记/更新/注销模型与文件校验（平台级管理操作）"),
    ("model.execute", "模型执行", "在已授权项目内创建模型实例、加载/停止实例与发起真实推理测试"),
)

ROLE_MODEL_PERMISSIONS = {
    "superadmin": ("model.read", "model.manage", "model.execute"),
    "redteam": ("model.read", "model.execute"),
    "blueteam": ("model.read",),
    "observer": ("model.read",),
}


def _has_table(table: str) -> bool:
    return table in set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if not _has_table("model_artifacts"):
        op.create_table(
            "model_artifacts",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("artifact_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("family", sa.String(length=64), nullable=True),
            sa.Column("source", sa.String(length=255), nullable=True),
            sa.Column("format", sa.String(length=16), nullable=False, server_default="GGUF"),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="REGISTERED", index=True),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("artifact_ref", name="uq_model_artifact_ref"),
            sa.Index("ix_model_artifacts_project_status", "project_id", "status"),
        )

    if not _has_table("model_versions"):
        op.create_table(
            "model_versions",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("version_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column(
                "artifact_id",
                sa.String(),
                sa.ForeignKey("model_artifacts.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("version", sa.String(length=64), nullable=False),
            sa.Column("format", sa.String(length=16), nullable=False, server_default="GGUF"),
            sa.Column("storage_ref", sa.String(length=512), nullable=False),
            sa.Column("file_size", sa.BigInteger(), nullable=False),
            sa.Column("sha256", sa.String(length=64), nullable=False, index=True),
            sa.Column("architecture", sa.String(length=64), nullable=True),
            sa.Column("quantization", sa.String(length=64), nullable=True),
            sa.Column("context_length", sa.Integer(), nullable=True),
            sa.Column("source", sa.String(length=255), nullable=True),
            sa.Column("model_metadata", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="REGISTERED", index=True),
            sa.Column("file_status", sa.String(length=24), nullable=False, server_default="VALID"),
            sa.Column("validated_at", sa.DateTime(), nullable=True),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("version_ref", name="uq_model_version_ref"),
            sa.UniqueConstraint("artifact_id", "version", name="uq_model_version_artifact_version"),
        )

    if not _has_table("model_instances"):
        op.create_table(
            "model_instances",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("instance_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column(
                "version_id",
                sa.String(),
                sa.ForeignKey("model_versions.id", ondelete="RESTRICT"),
                nullable=False,
                index=True,
            ),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("runtime", sa.String(length=32), nullable=False, server_default="llama.cpp"),
            sa.Column("host", sa.String(length=64), nullable=True),
            sa.Column("port", sa.Integer(), nullable=True),
            sa.Column("process_id", sa.Integer(), nullable=True),
            sa.Column("process_identity", sa.String(length=128), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="STOPPED", index=True),
            sa.Column("runtime_config", sa.JSON(), nullable=True),
            sa.Column("resource_summary", sa.JSON(), nullable=True),
            sa.Column("error_code", sa.String(length=64), nullable=True),
            sa.Column("error_message", sa.String(length=500), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("stopped_at", sa.DateTime(), nullable=True),
            sa.Column("last_health_check", sa.DateTime(), nullable=True),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("instance_ref", name="uq_model_instance_ref"),
        )

    if not _has_table("model_capabilities"):
        op.create_table(
            "model_capabilities",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "version_id",
                sa.String(),
                sa.ForeignKey("model_versions.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("capability_key", sa.String(length=64), nullable=False),
            sa.Column("capability_value", sa.JSON(), nullable=True),
            sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("verification_ref", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("version_id", "capability_key", name="uq_model_capability_version_key"),
        )

    if not _has_table("model_test_runs"):
        op.create_table(
            "model_test_runs",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("test_run_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column(
                "version_id",
                sa.String(),
                sa.ForeignKey("model_versions.id", ondelete="RESTRICT"),
                nullable=False,
                index=True,
            ),
            sa.Column(
                "instance_id",
                sa.String(),
                sa.ForeignKey("model_instances.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("trace_id", sa.String(length=64), nullable=True, index=True),
            sa.Column("test_type", sa.String(length=32), nullable=False, server_default="chat_completion"),
            sa.Column("status", sa.String(length=16), nullable=False, index=True),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("first_token_latency_ms", sa.Integer(), nullable=True),
            sa.Column("tokens_per_second", sa.Float(), nullable=True),
            sa.Column("prompt_tokens", sa.Integer(), nullable=True),
            sa.Column("completion_tokens", sa.Integer(), nullable=True),
            sa.Column("memory_usage", sa.JSON(), nullable=True),
            sa.Column("result_summary", sa.JSON(), nullable=True),
            sa.Column("error_code", sa.String(length=64), nullable=True),
            sa.Column("error_message", sa.String(length=500), nullable=True),
            sa.Column("evidence_ref", sa.String(length=64), nullable=True),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("test_run_ref", name="uq_model_test_run_ref"),
        )

    _seed_model_permissions()


def downgrade() -> None:
    _remove_model_permissions()
    for table in TABLES:
        if _has_table(table):
            op.drop_table(table)


def _seed_model_permissions() -> None:
    conn = op.get_bind()
    permission_ids: dict[str, str] = {}
    for code, display_name, description in MODEL_PERMISSIONS:
        row = conn.execute(
            sa.text("SELECT id FROM permissions WHERE codename = :code"), {"code": code}
        ).first()
        if row is None:
            permission_id = str(uuid.uuid4())
            conn.execute(
                sa.text(
                    "INSERT INTO permissions (id, name, codename, description) "
                    "VALUES (:id, :name, :code, :description)"
                ),
                {"id": permission_id, "name": display_name, "code": code, "description": description},
            )
        else:
            permission_id = row[0]
            conn.execute(
                sa.text(
                    "UPDATE permissions SET name = :name, description = :description WHERE id = :id"
                ),
                {"id": permission_id, "name": display_name, "description": description},
            )
        permission_ids[code] = permission_id

    for role_code, codes in ROLE_MODEL_PERMISSIONS.items():
        role_row = conn.execute(
            sa.text("SELECT id FROM roles WHERE code = :code"), {"code": role_code}
        ).first()
        if role_row is None:
            continue
        role_id = role_row[0]
        for code in codes:
            permission_id = permission_ids.get(code)
            if not permission_id:
                continue
            exists = conn.execute(
                sa.text("SELECT 1 FROM role_permissions WHERE role_id = :r AND permission_id = :p"),
                {"r": role_id, "p": permission_id},
            ).first()
            if exists:
                continue
            conn.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id, granted_at) "
                    "VALUES (:r, :p, CURRENT_TIMESTAMP)"
                ),
                {"r": role_id, "p": permission_id},
            )


def _remove_model_permissions() -> None:
    conn = op.get_bind()
    for code, _name, _description in MODEL_PERMISSIONS:
        row = conn.execute(
            sa.text("SELECT id FROM permissions WHERE codename = :code"), {"code": code}
        ).first()
        if row is None:
            continue
        permission_id = row[0]
        conn.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :p"), {"p": permission_id}
        )
        conn.execute(sa.text("DELETE FROM permissions WHERE id = :p"), {"p": permission_id})