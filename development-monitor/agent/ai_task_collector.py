"""AI 任务事件上报 CLI。

这是"AI 正在做什么"的唯一可信来源：文件监听只能证明文件变了，
只有开发 AI 主动调用本 CLI 上报 start / update / block / complete，才算真实任务状态。

用法（在仓库根执行）：
    python development-monitor/agent/ai_task_collector.py start --name "Phase 1.4 E2E" --phase "Monitor Phase 1" --desc "验证任务创建/审批/证据归档"
    python development-monitor/agent/ai_task_collector.py update --desc "正在跑 Playwright"
    python development-monitor/agent/ai_task_collector.py block --reason "后端 8787 端口被占用"
    python development-monitor/agent/ai_task_collector.py complete --verification "11 项验收全部通过，报告见 reports/"
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

if __package__ in (None, ""):  # 允许以脚本方式直接运行
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from agent.client import MonitorClient  # type: ignore
    from server import config  # type: ignore
else:
    from .client import MonitorClient
    from server import config

STATE_FILE = config.DM_DIR / "database" / ".ai_task_current.json"


def _read_state() -> Dict[str, Any]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _write_state(state: Dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def new_task_id(name: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    digest = hashlib.sha1(f"{name}{stamp}".encode("utf-8")).hexdigest()[:6]
    return f"TASK-{stamp}-{digest}"


def start(client: MonitorClient, name: str, phase: str = "", description: str = "") -> Optional[Dict[str, Any]]:
    task_id = new_task_id(name)
    result = client.ai_task(name=name, status="running", phase=phase, description=description, task_id=task_id)
    if result:
        _write_state({"task_id": task_id, "name": name, "phase": phase, "started_at": datetime.now().isoformat(timespec="seconds")})
    return result


def update(client: MonitorClient, description: str = "", phase: str = "") -> Optional[Dict[str, Any]]:
    state = _read_state()
    task_id = state.get("task_id")
    if not task_id:
        print("[ai_task] 没有正在进行的任务，请先执行 start")
        return None
    return client.ai_task(
        name=state.get("name", "未命名任务"),
        status="running",
        phase=phase or state.get("phase", ""),
        description=description,
        task_id=task_id,
    )


def block(client: MonitorClient, reason: str) -> Optional[Dict[str, Any]]:
    state = _read_state()
    task_id = state.get("task_id")
    if not task_id:
        print("[ai_task] 没有正在进行的任务，请先执行 start")
        return None
    return client.ai_task(
        name=state.get("name", "未命名任务"),
        status="blocked",
        phase=state.get("phase", ""),
        blocked_reason=reason,
        task_id=task_id,
    )


def complete(
    client: MonitorClient, verification: str, status: str = "completed", description: str = ""
) -> Optional[Dict[str, Any]]:
    state = _read_state()
    task_id = state.get("task_id")
    if not task_id:
        print("[ai_task] 没有正在进行的任务，请先执行 start")
        return None
    result = client.ai_task(
        name=state.get("name", "未命名任务"),
        status=status,
        phase=state.get("phase", ""),
        description=description,
        verification=verification,
        task_id=task_id,
    )
    if result:
        _write_state({})
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="上报 AI 开发任务状态到 Live Development Monitor")
    parser.add_argument("--server", default=None, help="监控服务地址，默认 http://127.0.0.1:8787")
    sub = parser.add_subparsers(dest="command", required=True)

    p_start = sub.add_parser("start", help="开始一个新任务")
    p_start.add_argument("--name", required=True)
    p_start.add_argument("--phase", default="")
    p_start.add_argument("--desc", default="")

    p_update = sub.add_parser("update", help="更新当前任务进度")
    p_update.add_argument("--desc", default="")
    p_update.add_argument("--phase", default="")

    p_block = sub.add_parser("block", help="标记当前任务阻塞")
    p_block.add_argument("--reason", required=True)

    p_done = sub.add_parser("complete", help="标记当前任务完成")
    p_done.add_argument("--verification", required=True)
    p_done.add_argument("--desc", default="")

    p_fail = sub.add_parser("fail", help="标记当前任务失败")
    p_fail.add_argument("--reason", required=True)

    return parser


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    client = MonitorClient(base_url=args.server)
    if args.command == "start":
        result = start(client, args.name, args.phase, args.desc)
    elif args.command == "update":
        result = update(client, args.desc, args.phase)
    elif args.command == "block":
        result = block(client, args.reason)
    elif args.command == "complete":
        result = complete(client, args.verification, "completed", args.desc)
    elif args.command == "fail":
        result = complete(client, args.reason, "failed")
    else:  # pragma: no cover
        return 2
    if not result:
        return 1
    print(json.dumps(result.get("task", result), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
