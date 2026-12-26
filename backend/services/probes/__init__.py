"""受控子进程 helper 包（TASK-EXECUTION-004）。

只包含两个固定脚本，由 `backend/services/process_control.py` 的可信命令白名单调用：
- `sleep_probe.py`：单进程受控休眠 + 心跳；
- `tree_probe.py`：父进程再拉起一层子进程（验证整棵进程树被终止）。

它们不接受任意命令行，也不访问网络或用户数据。
"""
