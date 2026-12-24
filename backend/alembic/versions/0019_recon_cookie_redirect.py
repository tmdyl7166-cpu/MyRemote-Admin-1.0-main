"""0019：武器库扩充 —— 新增两条只读侦察能力（Cookie 安全属性 / 跳转与 HSTS）。

口径：
- 两条都是单次 GET、只解析响应头，不登录、不携带 Cookie、不跟随跳转；
- 只登记能力与探针映射，不引入任何漏洞利用代码；
- 幂等：已存在的能力行跳过，重复升级不报错。
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019_recon_cookie_redirect"
down_revision: Union[str, None] = "0018_redteam_lab"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CAPS = [
    (
        "web.cookie_attributes",
        "Cookie 安全属性检查",
        "web",
        "recon",
        "static_check",
        "low",
        "cookie_attributes",
        "读一次响应的 Set-Cookie，检查 Secure / HttpOnly / SameSite 是否设置",
        "每个 Cookie 的名称与属性命中情况、缺失项清单；不读取 Cookie 值、不登录",
        "会话安全的基础体检，适合放在安全响应头检查之后",
    ),
    (
        "web.redirect_behavior",
        "跳转与 HSTS 检查",
        "web",
        "recon",
        "static_check",
        "low",
        "redirect_behavior",
        "不跟随重定向地请求一次，看是否强制 HTTPS、有没有 HSTS",
        "状态码、跳转目标、HSTS 值、是否明文跳明文",
        "判断传输层是否被正确强制，适合放在证书检查之后",
    ),
]


def upgrade() -> None:
    for key, name, cat, stage, kind, risk, probe, purpose, results, hint in CAPS:
        op.execute(
            sa.text(
                "INSERT INTO capability_catalog "
                "(id, capability_key, name, category, attack_stage, kind, risk_level, runner_key, status, description, "
                " requires_authorization, plain_purpose, plain_results, plan_hint, probe_key, created_at) "
                "SELECT :id, :key, :name, :cat, :stage, :kind, :risk, NULL, 'available', :desc, 1, :p, :r, :h, :probe, CURRENT_TIMESTAMP "
                "WHERE NOT EXISTS (SELECT 1 FROM capability_catalog WHERE capability_key = :key)"
            ).bindparams(
                id=f"cap-{key}",
                key=key,
                name=name,
                cat=cat,
                stage=stage,
                kind=kind,
                risk=risk,
                desc=purpose,
                p=purpose,
                r=results,
                h=hint,
                probe=probe,
            )
        )


def downgrade() -> None:
    for key, *_rest in CAPS:
        op.execute(
            sa.text("DELETE FROM capability_catalog WHERE capability_key = :key").bindparams(key=key)
        )
