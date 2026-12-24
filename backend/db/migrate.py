"""AI Red Team - Alembic 迁移入口

表结构只由 Alembic 迁移创建 / 修改；API 启动时只校验版本，不再自动建表。
用法（从仓库根目录执行）：
    python3 -m backend.db.migrate            # 升级到最新版本（SQLite 自动先备份）
    python3 -m backend.db.migrate current    # 查看数据库当前版本
    python3 -m backend.db.migrate head       # 查看代码中的 head 版本
    python3 -m backend.db.migrate verify     # 校验数据库是否已在 head（API 启动使用）
    python3 -m backend.db.migrate upgrade --no-backup   # 跳过 SQLite 备份
"""

import configparser
import logging
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

try:  # POSIX 文件锁；非 POSIX 平台退化为无锁（由部署流程保证单实例迁移）
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _BACKEND_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.core.config import settings  # noqa: E402

logger = logging.getLogger(__name__)


class MigrationError(RuntimeError):
    """数据库结构版本不满足应用要求（未迁移 / 落后 / 不一致）。"""


class MigrationLockError(MigrationError):
    """同一时刻已有其它进程在执行迁移。"""


def _load_alembic_config(path: Path) -> Config:
    """以 UTF-8 读取 alembic.ini。

    Alembic 的 ``Config(file_)`` 内部用 ``configparser.read(..., encoding="locale")``，
    在中文 Windows 上 locale 为 GBK，只要 alembic.ini 含非 ASCII 注释就会抛
    ``UnicodeDecodeError``。这里自行以 UTF-8 解析后注入 ``file_config``，
    避免整个后端测试套件与迁移入口在该环境下无法启动。
    """
    parser = configparser.ConfigParser()
    with path.open("r", encoding="utf-8") as fp:
        parser.read_file(fp, source=str(path))
    cfg = Config()
    cfg.file_config = parser
    cfg.config_file_name = str(path)
    return cfg


def build_alembic_config(database_url: str | None = None) -> Config:
    cfg = _load_alembic_config(_BACKEND_DIR / "alembic.ini")
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    url = database_url or settings.DATABASE_URL
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def head_revision(database_url: str | None = None) -> Optional[str]:
    """代码中 Alembic 迁移脚本的 head 版本号。"""
    cfg = build_alembic_config(database_url)
    return ScriptDirectory.from_config(cfg).get_current_head()


def current_revision(database_url: str | None = None) -> Optional[str]:
    """数据库中 alembic_version 记录的当前版本号（未迁移过的库返回 None）。"""
    url = database_url or settings.DATABASE_URL
    engine = create_engine(url, connect_args={"check_same_thread": False} if "sqlite" in url else {})
    try:
        with engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            return ctx.get_current_revision()
    finally:
        engine.dispose()


def _sqlite_path(database_url: str) -> Optional[Path]:
    """SQLite 数据库文件路径；非 SQLite 或内存库返回 None。"""
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite"):
        return None
    if not url.database or url.database == ":memory:":
        return None
    return Path(url.database).expanduser().resolve()


def create_sqlite_backup(database_url: str) -> Optional[Path]:
    """升级前用 SQLite 在线备份 API 生成一致性备份（<db>.bak-<时间戳>）。"""
    import sqlite3

    path = _sqlite_path(database_url)
    if path is None or not path.exists() or path.stat().st_size == 0:
        return None
    backup_path = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d%H%M%S')}")
    source = sqlite3.connect(path)
    try:
        target = sqlite3.connect(backup_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    return backup_path


@contextmanager
def migration_lock(database_url: str) -> Iterator[None]:
    """避免多个进程同时执行数据库迁移（SQLite 使用文件锁）。"""
    path = _sqlite_path(database_url)
    if path is None or fcntl is None:
        yield
        return
    lock_path = path.with_name(path.name + ".migrate.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, "w")
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise MigrationLockError(f"另一个进程正在执行数据库迁移（锁文件 {lock_path}）") from exc
        yield
    finally:
        try:
            fcntl.flock(handle, fcntl.LOCK_UN)
        except OSError:  # pragma: no cover
            pass
        handle.close()


def run_migrations(
    database_url: str | None = None,
    *,
    revision: str = "head",
    backup: bool = True,
) -> Optional[str]:
    """执行 alembic upgrade，返回升级后的版本号。

    仅当数据库已有版本记录且落后于目标版本时才生成 SQLite 备份；
    全新空库直接迁移，不产生无意义的备份文件。
    """
    url = database_url or settings.DATABASE_URL
    with migration_lock(url):
        target_head = head_revision(url)
        before = current_revision(url)
        backup_path = None
        if backup and before is not None and before != target_head:
            backup_path = create_sqlite_backup(url)
            if backup_path is not None:
                logger.info("数据库迁移前备份已生成: %s", backup_path)
        cfg = build_alembic_config(url)
        command.upgrade(cfg, revision)
        after = current_revision(url)
    if backup_path is not None:
        print(f"[migrate] 迁移前备份: {backup_path}")
    return after


def verify_database_revision(database_url: str | None = None) -> str:
    """校验数据库已通过 Alembic 迁移到 head；否则抛出 MigrationError。

    API 启动时调用：数据库结构必须由部署步骤先迁移，应用进程不得自动建表 / 改表。
    """
    url = database_url or settings.DATABASE_URL
    head = head_revision(url)
    if head is None:
        raise MigrationError("未找到任何 Alembic 迁移脚本")
    current = current_revision(url)
    if current is None:
        raise MigrationError(
            "数据库尚未执行 Alembic 迁移（缺少 alembic_version 记录）。"
            "请先执行: python3 -m backend.db.migrate"
        )
    if current != head:
        raise MigrationError(
            f"数据库结构版本不一致：当前 {current}，代码要求 {head}。"
            "请先执行: python3 -m backend.db.migrate"
        )
    return current


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    action = args[0] if args else "upgrade"
    if action == "current":
        print(current_revision() or "(no revision)")
        return 0
    if action == "head":
        print(head_revision() or "(no head)")
        return 0
    if action == "verify":
        try:
            rev = verify_database_revision()
        except MigrationError as exc:
            print(f"[migrate] {exc}", file=sys.stderr)
            return 1
        print(f"[migrate] database revision is at head: {rev}")
        return 0
    if action == "upgrade":
        backup = "--no-backup" not in args
        rev = run_migrations(backup=backup)
        print(f"[migrate] database upgraded to revision: {rev}")
        return 0
    print(f"[migrate] 未知操作: {action}（支持 upgrade / current / head / verify）", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
