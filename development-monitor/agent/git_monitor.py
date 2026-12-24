"""Git 只读采集：只执行 rev-parse / log / status，绝不 add / commit / checkout / reset。"""

import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


def _git(root: Path, *args: str, timeout: int = 10) -> Tuple[Optional[subprocess.CompletedProcess], Optional[str]]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc, None
    except FileNotFoundError:
        return None, "本机未安装 git 或 git 不在 PATH 中"
    except subprocess.TimeoutExpired:
        return None, "git 命令超时"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def collect(root: Path) -> Dict[str, Any]:
    root = Path(root)
    snapshot: Dict[str, Any] = {
        "is_repo": False,
        "branch": "",
        "commit_short": "",
        "commit_subject": "",
        "commit_time": "",
        "dirty_count": 0,
        "dirty_files": [],
        "detail": "",
        "captured_at": _now(),
    }
    proc, err = _git(root, "rev-parse", "--is-inside-work-tree")
    if proc is None:
        snapshot["detail"] = err or "git 不可用"
        return snapshot
    if proc.returncode != 0 or proc.stdout.strip() != "true":
        snapshot["detail"] = "未检测到 Git 仓库（工作区缺少 .git 目录）"
        return snapshot
    snapshot["is_repo"] = True

    proc, _ = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    branch = proc.stdout.strip() if proc and proc.returncode == 0 else ""
    if not branch or branch == "HEAD":
        proc2, _ = _git(root, "symbolic-ref", "--short", "HEAD")
        branch = proc2.stdout.strip() if proc2 and proc2.returncode == 0 else "(detached)"
    snapshot["branch"] = branch

    proc, _ = _git(root, "log", "-1", "--format=%h%x1f%s%x1f%cI")
    if proc and proc.returncode == 0 and proc.stdout.strip():
        parts = proc.stdout.strip().split("\x1f")
        snapshot["commit_short"] = parts[0] if parts else ""
        snapshot["commit_subject"] = parts[1] if len(parts) > 1 else ""
        snapshot["commit_time"] = parts[2] if len(parts) > 2 else ""
    else:
        snapshot["detail"] = "仓库尚无任何提交"

    proc, _ = _git(root, "status", "--porcelain")
    if proc and proc.returncode == 0:
        files = []
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1]
            files.append(path.strip('"'))
        snapshot["dirty_files"] = files[:300]
        snapshot["dirty_count"] = len(files)
    return snapshot


class GitMonitor:
    """周期性采集并上报快照。commit 变化事件由服务端比对后生成，避免重复。"""

    def __init__(self, root: Path, client, interval: float = 15.0):
        self.root = Path(root)
        self.client = client
        self.interval = max(2.0, interval)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.last: Optional[Dict[str, Any]] = None

    def tick(self) -> Dict[str, Any]:
        snapshot = collect(self.root)
        self.last = snapshot
        self.client.git(snapshot)
        return snapshot

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.tick()
            self._stop.wait(self.interval)

    def start(self) -> "GitMonitor":
        self._thread = threading.Thread(target=self._loop, name="git-monitor", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
