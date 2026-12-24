"""文件变更监听（watchdog）。

注意：文件变化只能证明"有改动"，不能证明"功能已完成"。完成度由 AI 任务事件 + 验收矩阵决定。
"""

import fnmatch
import os
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from server import config


def _rel(root: Path, path: str) -> str:
    try:
        return Path(path).resolve().relative_to(root).as_posix()
    except (ValueError, OSError):
        return Path(path).name


def should_ignore(root: Path, rel: str) -> bool:
    if not rel:
        return True
    if rel in config.IGNORE_RELATIVE_EXACT:
        return True
    parts = rel.split("/")
    if any(part in config.IGNORE_DIRS for part in parts[:-1]):
        return True
    name = parts[-1]
    if name in config.IGNORE_DIRS:
        return True
    if name.endswith(config.IGNORE_SUFFIXES):
        return True
    if any(name.startswith(p) for p in config.IGNORE_NAME_PREFIXES):
        return True
    if fnmatch.fnmatch(name, "*.bak-*"):
        return True
    if fnmatch.fnmatch(name, "*.db-wal") or fnmatch.fnmatch(name, "*.db-shm"):
        return True
    return False


class FileWatcher:
    EVENT_MAP = {
        "created": ("file_created", "info", "新增文件"),
        "modified": ("file_modified", "info", "修改文件"),
        "deleted": ("file_deleted", "warning", "删除文件"),
        "moved": ("file_moved", "info", "移动文件"),
    }

    def __init__(
        self,
        root: Path,
        emit: Callable[[str, str, str, dict], None],
        debounce: float = 0.4,
    ):
        self.root = Path(root).resolve()
        self.emit = emit
        self.debounce = debounce
        self._last: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._observer: Optional[Observer] = None
        self.started_at: Optional[float] = None
        self.events_sent = 0

    # ------------------------------------------------------------- 事件处理
    def handle(self, action: str, src: str, dest: Optional[str] = None) -> Optional[str]:
        rel = _rel(self.root, src)
        if should_ignore(self.root, rel):
            return None
        now = time.monotonic()
        key = f"{action}:{rel}"
        with self._lock:
            last = self._last.get(key, 0.0)
            if action == "modified" and now - last < self.debounce:
                return None
            self._last[key] = now
        event_type, severity, label = self.EVENT_MAP.get(action, ("file_modified", "info", "文件变化"))
        payload = {"path": rel, "action": action}
        if dest:
            payload["dest"] = _rel(self.root, dest)
        try:
            stat = os.stat(src)
            payload["size"] = stat.st_size
        except OSError:
            pass
        suffix = Path(rel).suffix
        if suffix:
            payload["ext"] = suffix
        message = f"{rel}" + (f" -> {payload['dest']}" if dest else "")
        self.emit(event_type, f"{label} {rel}", message, payload, severity)
        self.events_sent += 1
        return message

    # ----------------------------------------------------------------- 生命周期
    def start(self) -> "FileWatcher":
        inner = self

        class _Handler(FileSystemEventHandler):
            def on_created(self, event):  # noqa: D102
                if not event.is_directory:
                    inner.handle("created", event.src_path)

            def on_modified(self, event):  # noqa: D102
                if not event.is_directory:
                    inner.handle("modified", event.src_path)

            def on_deleted(self, event):  # noqa: D102
                if not event.is_directory:
                    inner.handle("deleted", event.src_path)

            def on_moved(self, event):  # noqa: D102
                if not event.is_directory:
                    inner.handle("moved", event.src_path, getattr(event, "dest_path", None))

        self._observer = Observer()
        self._observer.schedule(_Handler(), str(self.root), recursive=True)
        self._observer.daemon = True
        self._observer.start()
        self.started_at = time.time()
        return self

    def stop(self) -> None:
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=3)
            self._observer = None
