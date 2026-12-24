"""capability registry + tool intake

Revision ID: 0010_capability_registry
Revises: 0009_user_role
Create Date: 2026-12-24

变更内容（攻方能力统一接口 + 工具接入中心）：
- capability_catalog：统一能力目录（类别 / 攻击阶段 / 执行方式 / 真实 runner_key / 状态）；
- tool_imports：工具接入单（静态分析结论、审核状态、健康检查结果）；
- 种子数据只写"真实可执行"与"明确 planned"两类，不给未实现能力编造 runner。

升级 / 降级均幂等：表已存在时跳过；种子按 capability_key 插入或更新。
"""
import sqlalchemy as sa
from alembic import op

revision = "0010_capability_registry"
down_revision = "0009_user_role"
branch_labels = None
depends_on = None


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    tables = _tables()
    if "capability_catalog" not in tables:
        op.create_table(
            "capability_catalog",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("capability_key", sa.String(length=60), nullable=False, unique=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("category", sa.String(length=30), nullable=False),
            sa.Column("attack_stage", sa.String(length=40), nullable=False),
            sa.Column("kind", sa.String(length=30), nullable=False),
            sa.Column("risk_level", sa.String(length=20), nullable=False, server_default="medium"),
            sa.Column("runner_key", sa.String(length=60), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="planned"),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("input_contract", sa.JSON(), nullable=True),
            sa.Column("output_contract", sa.JSON(), nullable=True),
            sa.Column("evidence_types", sa.JSON(), nullable=True),
            sa.Column("requires_authorization", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_capability_catalog_key", "capability_catalog", ["capability_key"])

    if "tool_imports" not in tables:
        op.create_table(
            "tool_imports",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("import_id", sa.String(length=50), nullable=False, unique=True),
            sa.Column("filename", sa.String(), nullable=False),
            sa.Column("stored_path", sa.String(), nullable=True),
            sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sha256", sa.String(length=64), nullable=False),
            sa.Column("language", sa.String(length=30), nullable=True),
            sa.Column("entrypoint", sa.String(), nullable=True),
            sa.Column("dependencies", sa.JSON(), nullable=True),
            sa.Column("risk_flags", sa.JSON(), nullable=True),
            sa.Column("capability_tags", sa.JSON(), nullable=True),
            sa.Column("declared_plugin_key", sa.String(length=60), nullable=True),
            sa.Column("declared_category", sa.String(length=40), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending_review"),
            sa.Column("health_check", sa.JSON(), nullable=True),
            sa.Column("reviewer", sa.String(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_tool_imports_import_id", "tool_imports", ["import_id"])

    # 种子：3 条真实可用能力（映射已注册 Runner）+ 8 条明确 planned 的能力（无 runner）
    seed = [
        # (key, name, category, stage, kind, risk, runner_key, status, description)
        ("web.http_baseline", "Web 基础安全检查", "web", "recon", "isolated_validation", "low",
         "web_security_runner", "available", "对授权目标执行受预算约束的 HTTP 探测与响应检查"),
        ("identity.authz_matrix", "越权与访问控制验证", "identity", "privilege_escalation", "isolated_validation", "medium",
         "authz_runner", "available", "使用登记测试账号验证水平/垂直越权与访问控制边界"),
        ("data.integrity_probe", "数据一致性验证", "data", "collection", "isolated_validation", "medium",
         "data_integrity_runner", "available", "向隔离接收端发送带标记的合成数据并核对一致性"),
        ("network.port_surface", "端口与服务暴露面识别", "network", "recon", "static_check", "low",
         None, "planned", "TCP/UDP 端口发现、服务版本与操作系统指纹（待实现，不提供扫描执行）"),
        ("web.asset_enum", "域名与 Web 资产发现", "web", "recon", "static_check", "low",
         None, "planned", "DNS 记录、子域名、证书与目录资产（待实现）"),
        ("data.authorized_crawler", "授权数据采集", "data", "collection", "behavior_sim", "medium",
         None, "planned", "多任务并发采集、解析、去重与敏感信息识别（待实现）"),
        ("mobile.android_app_static", "Android 应用静态分析", "mobile", "recon", "static_check", "low",
         None, "planned", "APK 权限、组件导出与网络安全配置检查（待实现）"),
        ("mobile.ios_device_check", "iOS 设备与补丁检查", "mobile", "recon", "static_check", "low",
         None, "planned", "设备型号、系统版本、补丁状态与防护配置（待实现）"),
        ("malware.behavior_sim", "恶意软件行为模拟", "malware", "execution", "behavior_sim", "high",
         None, "planned", "合成数据目录下的文件访问、后台行为与外传检测模拟（待实现）"),
        ("vuln.public_threat_template", "公开威胁模拟模板", "vuln", "initial_access", "isolated_validation", "high",
         None, "planned", "公开漏洞/攻击链的静态检查或隔离靶场验证模板（待实现）"),
        ("chain.orchestration", "攻击链编排", "chain", "execution", "isolated_validation", "high",
         None, "planned", "多工具、多步骤、结果关联与证据留存（待实现）"),
    ]
    now_sql = "CURRENT_TIMESTAMP"
    for key, name, category, stage, kind, risk, runner, status, desc in seed:
        op.execute(
            sa.text(
                "INSERT INTO capability_catalog "
                "(id, capability_key, name, category, attack_stage, kind, risk_level, runner_key, status, description, requires_authorization, created_at) "
                "SELECT :id, :key, :name, :cat, :stage, :kind, :risk, :runner, :status, :desc, 1, " + now_sql + " "
                "WHERE NOT EXISTS (SELECT 1 FROM capability_catalog WHERE capability_key = :key)"
            ).bindparams(
                id=f"cap-{key}", key=key, name=name, cat=category, stage=stage,
                kind=kind, risk=risk, runner=runner, status=status, desc=desc,
            )
        )


def downgrade() -> None:
    tables = _tables()
    if "tool_imports" in tables:
        op.drop_table("tool_imports")
    if "capability_catalog" in tables:
        op.drop_table("capability_catalog")
