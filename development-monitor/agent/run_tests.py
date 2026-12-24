"""一键运行真实测试套件并上报到监控服务。

内置套件预设（cwd / 解释器 / 命令均固定，避免跑错目录导致张冠李戴）：
    python agent/run_tests.py --suite monitor    # development-monitor 自身 pytest（默认）
    python agent/run_tests.py --suite backend    # 仓库根 + backend/venv 跑 backend/tests
    python agent/run_tests.py --suite frontend   # frontend 目录跑 npm run test:ci
    python agent/run_tests.py --suite all        # 依次跑上面三个

自定义套件仍可用 --cwd / --command 覆盖，或直接用底层 run_suite。
"""

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from agent.client import MonitorClient  # type: ignore
    from agent.test_collector import run_suite  # type: ignore
    from server import config  # type: ignore
else:
    from .client import MonitorClient
    from .test_collector import run_suite
    from server import config


def _backend_python() -> str:
    """优先用 backend 自己的 venv 解释器，缺失时回退当前解释器。"""
    candidate = config.REPO_ROOT / "backend" / "venv" / "Scripts" / "python.exe"
    if candidate.exists():
        return str(candidate)
    return sys.executable


def suite_preset(name: str):
    """返回 (suite, cwd, command)；未知名称返回 None。"""
    key = name.lower()
    if key in ("monitor", "pytest", "default"):
        return ("monitor", config.DM_DIR, f'"{sys.executable}" -m pytest -q')
    if key == "backend":
        py = _backend_python()
        return ("backend", config.REPO_ROOT, f'"{py}" -m pytest backend\\tests -q')
    if key == "frontend":
        return ("frontend", config.REPO_ROOT / "frontend", "npm run test:ci")
    return None


def run_one(suite: str, cwd: Path, command: str, args, client) -> dict:
    result = run_suite(
        suite=suite,
        command=command,
        cwd=cwd,
        client=client,
        report_dir=config.DM_DIR / "reports",
        timeout=args.timeout,
    )
    result["cwd"] = str(cwd)
    result["command"] = command
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="运行测试套件并把真实结果上报到 Live Development Monitor")
    parser.add_argument("--server", default=None)
    parser.add_argument("--suite", default="monitor", help="monitor | backend | frontend | all，或配合 --command 自定义")
    parser.add_argument("--command", default=None, help="不填则用内置预设命令")
    parser.add_argument("--cwd", default=None, help="不填则用内置预设目录")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args(argv)

    client = MonitorClient(base_url=args.server)

    if args.command:
        cwd = Path(args.cwd).resolve() if args.cwd else config.DM_DIR
        result = run_one(args.suite, cwd, args.command, args, client)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "passed" else 1

    key = args.suite.lower()
    if key == "all":
        results = []
        for preset_name in ("backend", "frontend", "monitor"):
            suite, cwd, command = suite_preset(preset_name)
            results.append(run_one(suite, Path(cwd), command, args, client))
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0 if all(r["status"] == "passed" for r in results) else 1

    preset = suite_preset(key)
    if preset is None:
        parser.error(f"未知套件 {args.suite}；请用 monitor/backend/frontend/all，或用 --command 自定义")
    suite, cwd, command = preset
    result = run_one(suite, Path(cwd), command, args, client)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
