"""父子进程 helper（TASK-EXECUTION-004）。

父进程先拉起一个子进程（同一个 helper：`sleep_probe.py`），打印 ``child_pid=<pid>``，
然后自己也休眠。用来验证：取消/超时终止的是**整棵进程树**，子进程不会变成孤儿。

参数：``seconds``（父进程休眠秒数）、``child_seconds``（子进程休眠秒数）。
两者都由 `services/process_control.py` 校验范围；不执行任意命令、不访问网络。
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path


def _wait_for_gate(timeout: float = 5.0) -> None:
    """等控制面把父进程加入 Job / 进程组后再拉子进程。

    否则"父进程先创建子进程、控制面后加入 Job"的窗口里，子进程会逃出 Job，
    强杀父进程后留下孤儿。控制面在 `start()` 里先设好 Job 再放开这个 gate。
    """
    gate = os.environ.get("EXEC_PROC_GATE")
    if not gate:
        return
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if os.path.exists(gate):
            return
        time.sleep(0.01)


def main(argv: list[str]) -> int:
    seconds = float(argv[1]) if len(argv) > 1 else 6.0
    child_seconds = float(argv[2]) if len(argv) > 2 else 30.0
    if not (0 <= seconds <= 600 and 0 <= child_seconds <= 600):
        print("seconds out of range", file=sys.stderr)
        return 2
    print(f"parent_pid={os.getpid()}", flush=True)
    _wait_for_gate()
    helper = Path(__file__).resolve().parent / "sleep_probe.py"
    child = subprocess.Popen(  # noqa: S603 - 固定 helper + 数值参数，shell=False
        [sys.executable, "-I", "-B", str(helper), f"{child_seconds:.3f}"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        shell=False,
        close_fds=True,
    )
    print(f"parent_pid={os.getpid()} child_pid={child.pid}", flush=True)
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        time.sleep(min(0.05, max(0.0, seconds - (time.monotonic() - started))))
    print("parent_done", flush=True)
    # 不主动收割子进程：如果父进程被强杀，子进程只能靠 Job/进程组被一起终止
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
