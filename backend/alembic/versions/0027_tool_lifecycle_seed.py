"""工具台账补登 Syft / Grype（0027 / TASK-TOOL-001）

Revision ID: 0027_tool_lifecycle_seed
Revises: 0026_project_source_profiles
Create Date: 2026-12-25

TASK-TOOL-001 第一批安全工具（Nmap、OWASP ZAP、Syft、Grype）里，
`nmap` / `zaproxy` 已由 0014 登记，`syft` / `grype` 尚未登记。

本迁移只做一件事：**幂等**向 `attack_tools` 补登两条工具台账记录，
新分组 `group_key = "sca"`（软件成分与漏洞）。不新建表、不改任何既有列与语义；
状态一律初始化为 `not_installed`，真实状态由 `POST /api/v1/attack-tools/detect`
（`shutil.which` 真实探测）写入，不在迁移里伪造"已安装"。

降级：只删除 id 为 `tool-syft` / `tool-grype` 且 tool_key 匹配的两条种子行。
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0027_tool_lifecycle_seed"
down_revision = "0026_project_source_profiles"
branch_labels = None
depends_on = None

SEED = (
    {
        "key": "syft",
        "name": "Syft",
        "group": "sca",
        "phase": "软件成分",
        "mode": "cli",
        "purpose": "只读扫描项目目录或镜像，生成依赖组成清单（SBOM）",
        "results": "组件清单（名称、版本、类型）、SBOM 文件（syft-json）",
        "note": "只做静态读取，不执行仓库脚本、不安装依赖",
        "source": "TASK-TOOL-001 第一批安全工具",
        "bins": ["syft"],
    },
    {
        "key": "grype",
        "name": "Grype",
        "group": "sca",
        "phase": "依赖漏洞",
        "mode": "cli",
        "purpose": "对 Syft 生成的 SBOM 做依赖漏洞匹配，列出严重级别与修复版本",
        "results": "漏洞清单（CVE、严重级别、受影响包与版本、修复版本）",
        "note": "只读匹配本地漏洞库快照，不联网、不改动源码",
        "source": "TASK-TOOL-001 第一批安全工具",
        "bins": ["grype"],
    },
)


def _has_table(name: str) -> bool:
    return name in set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if not _has_table("attack_tools"):
        return
    for item in SEED:
        op.execute(
            sa.text(
                "INSERT INTO attack_tools "
                "(id, tool_key, name, group_key, phase, plain_purpose, plain_results, binary_candidates, exec_mode, "
                " status, safety_note, doc_source, created_at) "
                "SELECT :id, :key, :name, :group, :phase, :purpose, :results, :bins, :mode, 'not_installed', :note, :src, CURRENT_TIMESTAMP "
                "WHERE NOT EXISTS (SELECT 1 FROM attack_tools WHERE tool_key = :key)"
            ).bindparams(
                id=f"tool-{item['key']}",
                key=item["key"],
                name=item["name"],
                group=item["group"],
                phase=item["phase"],
                purpose=item["purpose"],
                results=item["results"],
                bins=json.dumps(item["bins"], ensure_ascii=False),
                mode=item["mode"],
                note=item["note"],
                src=item["source"],
            )
        )


def downgrade() -> None:
    if not _has_table("attack_tools"):
        return
    op.execute(
        sa.text(
            "DELETE FROM attack_tools WHERE id IN ('tool-syft', 'tool-grype') "
            "AND tool_key IN ('syft', 'grype')"
        )
    )