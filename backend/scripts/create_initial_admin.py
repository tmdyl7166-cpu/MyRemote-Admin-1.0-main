"""AI Red Team - 初始超级管理员创建脚本（幂等）

行为：
1. 先校验数据库已通过 Alembic 迁移到 head（本脚本不建表 / 不改表）；
2. 若 users 表已有任何用户，直接跳过（不重复创建）；
3. 否则根据配置创建初始超级管理员，并分配 superadmin 角色。

运行（从仓库根目录）：
    python3 -m backend.scripts.create_initial_admin

安全说明：
- 密码以 bcrypt 哈希存储，明文不落库、不打印到日志；
- 默认开发凭据仅用于本地首次启动，不得用于公开/生产部署；
- 首次登录后应立即通过 POST /api/v1/auth/change-password 修改密码。
"""

import sys
from pathlib import Path

# 允许直接运行本文件时也能定位到仓库根目录
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.core.config import settings
from backend.core.security import hash_password
from backend.db.base import SessionLocal
from backend.db.migrate import MigrationError, verify_database_revision
from backend.db.models import Users, Roles, UserRoles


WEAK_PASSWORDS = {"admin123", "admin", "password", "123456", "changeme"}


def create_initial_admin() -> int:
    try:
        verify_database_revision()
    except MigrationError as exc:
        print(
            f"[init] {exc} —— 请先执行 `python3 -m backend.db.migrate` 完成迁移。",
            file=sys.stderr,
        )
        return 1

    db = SessionLocal()
    try:
        if db.query(Users).count() > 0:
            print("[init] users already exist; skipping initial admin creation")
            return 0

        username = settings.FIRST_SUPERUSER_USERNAME
        password = settings.FIRST_SUPERUSER_PASSWORD

        if not password:
            print(
                "[init] FIRST_SUPERUSER_PASSWORD is not set; configure it in backend/.env before creating the initial admin.",
                file=sys.stderr,
            )
            return 1
        if len(password) < 8:
            print(
                "[init] FIRST_SUPERUSER_PASSWORD is too short (min 8 characters).",
                file=sys.stderr,
            )
            return 1

        admin = Users(
            username=username,
            email=f"{username}@example.com",
            password_hash=hash_password(password),
            is_superuser=True,
            is_active=True,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)

        role = db.query(Roles).filter(Roles.name == "superadmin").first()
        if not role:
            role = Roles(
                name="superadmin",
                description="super administrator role (all permissions)",
                is_system_role=True,
            )
            db.add(role)
            db.commit()
            db.refresh(role)

        db.add(UserRoles(user_id=admin.id, role_id=role.id))
        db.commit()

        print(f"[init] created initial superuser: {username}")
        if password.lower() in WEAK_PASSWORDS or len(password) < 12:
            print(
                "[WARN] weak bootstrap credential in use. "
                "DO NOT use in public/production deployments. "
                "Change the password after first login via POST /api/v1/auth/change-password."
            )
        return 0
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print(f"[init] failed to create initial admin: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(create_initial_admin())
