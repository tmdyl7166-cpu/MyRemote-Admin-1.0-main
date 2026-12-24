"""AI Red Team - 数据库会话与建表管理

表结构的创建 / 变更只由 Alembic 迁移负责（见 backend/db/migrate.py）：
- 本模块不再提供 create_all() / drop_all()，避免掩盖迁移遗漏；
- API 启动时通过 verify_database_revision() 校验数据库是否已迁移到 head。
"""

from backend.db.base import Base, SessionLocal, engine, get_db  # noqa: F401
# 导入所有模型，确保它们注册到 Base.metadata
from backend.db import models  # noqa: F401

