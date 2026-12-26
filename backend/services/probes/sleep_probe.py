"""受控休眠 helper（TASK-EXECUTION-004）。

只做一件事：按给定秒数休眠并逐 0.05s 打印一行心跳，用来验证
"取消 / 超时"到底是真终止了进程，还是只改了数据库状态。

约束：
- 不访问网络、不读写用户文件、不调用任何外部命令；
- 参数只有一个秒数（由 `services/process_control.py` 校验范围）；
- 退出码：正常结束 0。

用法：``python -I -B sleep_probe.py 3.5``
"""

from __future__ import annotations

import sys
import time


def main(argv: list[str]) -> int:
    seconds = float(argv[1]) if len(argv) > 1 else 5.0
    if seconds < 0 or seconds > 600:
        print(f"seconds out of range: {seconds}", file=sys.stderr)
        return 2
    pid = __import__("os").getpid()
    print(f"pid={pid} seconds={seconds:.3f}", flush=True)
    started = time.monotonic()
    tick = 0
    while time.monotonic() - started < seconds:
        time.sleep(min(0.05, max(0.0, seconds - (time.monotonic() - started))))
        tick += 1
        if tick % 20 == 0:  # 约每秒一行，避免输出过多
            print(f"tick={tick} elapsed={time.monotonic() - started:.2f}", flush=True)
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
