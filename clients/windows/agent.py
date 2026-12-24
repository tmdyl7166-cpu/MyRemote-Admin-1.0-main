"""夜灵设备测试代理（Windows / 任意装了 Python 3.10+ 的机器）。

用途：把「登记 → 心跳 → 授权 → 领取任务 → 生成合成样本 → 回传」整条链在你的
**自己的设备**上真实跑通。它只做三件事：

1. 定时向服务端报心跳（服务端不反向连你）；
2. 领取待执行任务；
3. 按任务类型**在本地生成合成样本**（假照片条目 / 虚构联系人 / 假文件条目），
   然后回传。它不读相册、不读通讯录、不遍历磁盘 —— 这些能力一行都没实现。

用法（在拿到设备令牌之后）：

    python agent.py --base-url http://127.0.0.1:8000 --device-ref LD-XXXXXXXX --token <令牌>

    # 只跑一轮（验收用）
    python agent.py ... --once

    # 或者用环境变量
    set YELING_BASE_URL=http://127.0.0.1:8000
    set YELING_DEVICE_REF=LD-XXXXXXXX
    set YELING_DEVICE_TOKEN=<令牌>
    python agent.py --once
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List


def _post(url: str, payload: Dict[str, Any], token: str | None = None) -> Dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("X-Device-Token", token)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8") or "{}")


def _sample(kind: str, task_ref: str) -> Dict[str, Any]:
    """在设备本地生成合成样本（与服务端模块同构，但确实是本机算出来的）。"""
    if kind == "photo_sample":
        items: List[Dict[str, Any]] = [
            {
                "name": f"synthetic-photo-{index:02d}.png",
                "width": 1280 if index % 2 else 1080,
                "height": 720 if index % 2 else 1440,
                "sha256_prefix": hashlib.sha256(f"{task_ref}:{index}".encode()).hexdigest()[:16],
                "watermark": "合成样本 · 不含真实照片",
            }
            for index in (1, 2, 3)
        ]
        return {"kind": kind, "synthetic": True, "generated_on": "device", "items": items}
    if kind == "contact_sample":
        items = [
            {
                "display_name": f"样本联系人 {index:02d}",
                "phone": f"000-0000-{index:04d}",
                "email": f"sample{index:02d}@example.invalid",
                "note": "虚构数据 · 不可用于真实联系",
                "sha256_prefix": hashlib.sha256(f"{task_ref}:c{index}".encode()).hexdigest()[:12],
            }
            for index in (1, 2, 3)
        ]
        return {"kind": kind, "synthetic": True, "generated_on": "device", "items": items}
    if kind == "file_sample":
        items = [
            {
                "name": name,
                "size_bytes": 1024 * (index + 1) * 7,
                "sha256_prefix": hashlib.sha256(f"{task_ref}:f{index}".encode()).hexdigest()[:16],
                "contains_real_content": False,
                "note": "合成条目 · 不含文件正文",
            }
            for index, name in enumerate(["sample-report.pdf", "sample-dataset.csv", "sample-notes.txt"])
        ]
        return {"kind": kind, "synthetic": True, "generated_on": "device", "items": items}
    raise ValueError(f"未知任务类型：{kind}")


def run_once(base_url: str, device_ref: str, token: str) -> int:
    root = base_url.rstrip("/")
    heartbeat = _post(
        f"{root}/api/v1/redteam/devices/{device_ref}/heartbeat",
        {
            "model": platform.node() or "unknown",
            "os_version": f"{platform.system()} {platform.release()}",
            "agent_version": "agent-1.0",
        },
        token,
    )
    print(f"[heartbeat] {heartbeat.get('status')} last={heartbeat.get('last_heartbeat')}")

    pulled = _post(f"{root}/api/v1/redteam/devices/{device_ref}/tasks/pull", {}, token)
    tasks = pulled.get("items") or []
    print(f"[pull] {len(tasks)} 个待执行任务")
    done = 0
    for task in tasks:
        task_ref = task["task_ref"]
        try:
            result = _sample(task["kind"], task_ref)
            finished = _post(
                f"{root}/api/v1/redteam/devices/{device_ref}/tasks/{task_ref}/complete",
                {"result": result},
                token,
            )
            print(f"[done] {task_ref} {task['kind']} -> {finished.get('status')}")
            done += 1
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            print(f"[rejected] {task_ref} HTTP {exc.code} {detail}")
    return done


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="夜灵设备测试代理（合成样本，不含真实数据读取）")
    parser.add_argument("--base-url", default=os.getenv("YELING_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--device-ref", default=os.getenv("YELING_DEVICE_REF", ""))
    parser.add_argument("--token", default=os.getenv("YELING_DEVICE_TOKEN", ""))
    parser.add_argument("--interval", type=int, default=30, help="心跳与拉取间隔秒数")
    parser.add_argument("--once", action="store_true", help="只跑一轮后退出")
    args = parser.parse_args(argv)

    if not args.device_ref or not args.token:
        print("缺少 --device-ref / --token（或 YELING_DEVICE_REF / YELING_DEVICE_TOKEN）", file=sys.stderr)
        return 2

    while True:
        try:
            run_once(args.base_url, args.device_ref, args.token)
        except urllib.error.HTTPError as exc:
            print(f"[http-error] {exc.code} {exc.read().decode('utf-8', 'replace')}", file=sys.stderr)
            if args.once:
                return 1
        except Exception as exc:  # noqa: BLE001 - 网络故障如实打印
            print(f"[error] {type(exc).__name__}: {exc}", file=sys.stderr)
            if args.once:
                return 1
        if args.once:
            return 0
        time.sleep(max(5, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
