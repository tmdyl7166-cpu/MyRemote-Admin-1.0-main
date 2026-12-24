"""本地采集 Agent 入口。

启动方式（仓库根）：
    python development-monitor/agent/run.py

行为：
- 启动前先 probe 监控服务 /api/health，连不上直接退出（不假装在监控）；
- 文件监听 + Git 轮询并行运行，Ctrl+C 优雅退出并上报 agent_offline。
"""

import argparse
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from agent.client import MonitorClient  # type: ignore
    from agent.file_watcher import FileWatcher  # type: ignore
    from agent.git_monitor import GitMonitor  # type: ignore
    from server import config  # type: ignore
else:
    from .client import MonitorClient
    from .file_watcher import FileWatcher
    from .git_monitor import GitMonitor
    from server import config


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Live Development Monitor 本地采集 Agent")
    parser.add_argument("--server", default=None, help="监控服务地址，默认 http://127.0.0.1:8787")
    parser.add_argument("--root", default=str(config.REPO_ROOT), help="监听的项目根目录")
    parser.add_argument("--git-interval", type=float, default=15.0, help="Git 轮询间隔（秒）")
    parser.add_argument("--heartbeat", type=float, default=300.0, help="心跳间隔（秒），0 表示关闭")
    parser.add_argument("--no-watch", action="store_true", help="禁用文件监听")
    parser.add_argument("--no-git", action="store_true", help="禁用 Git 采集")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    client = MonitorClient(base_url=args.server)
    health = client.health()
    if not health:
        print(f"[agent] 监控服务不可用（{client.base_url}）。请先启动：python development-monitor/run_server.py")
        return 2
    print(f"[agent] 已连接 {client.base_url}，监听目录 {root}")

    client.event(
        category="system",
        type="agent_online",
        title="采集 Agent 已启动",
        message=f"监听 {root}",
        severity="success",
        source="agent",
        payload={"root": str(root), "watch": not args.no_watch, "git": not args.no_git},
    )

    def emit(event_type: str, title: str, message: str, payload: dict, severity: str = "info") -> None:
        client.event(
            category="file",
            type=event_type,
            title=title,
            message=message,
            severity=severity,
            source="file-watcher",
            payload=payload,
        )

    watcher: Optional[FileWatcher] = None
    if not args.no_watch:
        watcher = FileWatcher(root, emit).start()
        print("[agent] 文件监听已启动")

    git_mon: Optional[GitMonitor] = None
    if not args.no_git:
        git_mon = GitMonitor(root, client, args.git_interval).start()
        snap = git_mon.last
        print("[agent] Git 采集已启动")

    stop = threading.Event()

    def _heartbeat() -> None:
        while not stop.wait(args.heartbeat):
            if stop.is_set():
                break
            client.event(
                category="system",
                type="agent_heartbeat",
                title="Agent 心跳",
                message=f"已上报 {client.sent} 条，失败 {client.failures} 条",
                severity="debug",
                source="agent",
                payload={"sent": client.sent, "failures": client.failures},
            )

    if args.heartbeat and args.heartbeat > 0:
        threading.Thread(target=_heartbeat, name="heartbeat", daemon=True).start()

    def _shutdown(signum=None, frame=None) -> None:
        stop.set()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while not stop.is_set():
            time.sleep(0.5)
    finally:
        if watcher:
            watcher.stop()
        if git_mon:
            git_mon.stop()
        client.event(
            category="system",
            type="agent_offline",
            title="采集 Agent 已停止",
            message=f"累计上报 {client.sent} 条，失败 {client.failures} 条",
            severity="warning",
            source="agent",
            payload={"sent": client.sent, "failures": client.failures},
        )
        print("[agent] 已退出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
