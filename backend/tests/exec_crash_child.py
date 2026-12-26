"""崩溃恢复测试用的真实子进程入口（不是产品代码）。

用途：在**独立 Python 进程**里跑真实的 tool_run 执行路径（含受监督子进程 + Job Object），
然后由测试用主进程强制杀死本进程（模拟服务异常退出/进程被 Kill），验证：

1. 本进程持有的 Job Object 句柄随之关闭，Job 内的真实子进程（及其后代）被操作系统回收，
   不会留下孤儿进程；
2. 数据库里那条 run 仍是 RUNNING（真实崩溃现场），随后 `recover_interrupted()` 能把它
   收口为 FAILED 并归还预留额度、写 `execution.recovered` 事件。

调用方式：`python -m backend.tests.exec_crash_child <run_id>`，环境变量由测试传入。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.services import tool_run as tool_run_service  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python -m backend.tests.exec_crash_child <run_id>", file=sys.stderr)
        return 2
    run_id = sys.argv[1]
    print(f"child ready run_id={run_id}", flush=True)
    # 真实执行路径：起受监督子进程、写进程台账；正常情况下这里会阻塞到探针跑完
    tool_run_service.execute_run(run_id)
    print("child execute_run returned", flush=True)
    # 走到这里说明执行已经结束；再挂一会，让测试有机会观察/杀进程
    time.sleep(300)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
