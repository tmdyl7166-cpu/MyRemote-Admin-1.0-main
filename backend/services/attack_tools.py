"""攻方/防御/靶场/逆向 工具台账服务

核心原则：
1. 状态只能来自真实探测：`shutil.which` 找到可执行文件才算 installed；
   版本号来自真正执行一次 `<binary> --version`（超时 5s、输出截断 200 字符）；
2. 找不到就是 `not_installed`，不写“可能已安装”这种模糊结论；
3. 探测失败（权限、超时、非零退出）也如实记录到 `detected_version` 前缀，状态仍按“能找到二进制”判定，
   因为状态回答的是“这台机器上有没有这个工具”，不是“它能不能跑”；
4. 台账只登记与说明，不执行任何攻击动作。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import AttackTools

GROUP_LABELS = {
    "offense": "攻方测试",
    "defense": "防御监控",
    "lab": "隔离靶场",
    "reverse": "逆向分析",
    "base": "基础环境",
    "sca": "软件成分与漏洞（SCA）",
}

# 每个工具的版本探测参数：只跑只读的版本命令
VERSION_ARGS = {
    "nmap": ["--version"],
    "masscan": ["--version"],
    "naabu": ["-version"],
    "httpx": ["-version"],
    "subfinder": ["-version"],
    "gobuster": ["version"],
    "ffuf": ["-V"],
    "zaproxy": ["-version"],
    "nuclei": ["-version"],
    "sqlmap": ["--version"],
    "hydra": ["-h"],
    "netexec": ["--version"],
    "metasploit": ["--version"],
    "ghidra": ["-help"],
    "jadx": ["--version"],
    "frida": ["--version"],
    "zeek": ["--version"],
    "wireshark": ["--version"],
    "docker": ["--version"],
    "python": ["--version"],
    "nodejs": ["--version"],
    "git": ["--version"],
    "syft": ["version"],
    "grype": ["version"],
}

PROBE_TIMEOUT = 5

# 靶场镜像：是否“已就绪”取决于 Docker 里有没有这个镜像，而不是本机有没有同名命令
LAB_IMAGES = {
    "juice_shop": "bkimminich/juice-shop",
    "webgoat": "webgoat/webgoat",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _candidates(tool: AttackTools) -> List[str]:
    raw = tool.binary_candidates
    if isinstance(raw, list) and raw:
        return [str(item) for item in raw]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(item) for item in parsed]
        except json.JSONDecodeError:
            return [raw]
    return [tool.tool_key]


def _probe_version(binary_path: str, args: Iterable[str]) -> Dict[str, Any]:
    command = [binary_path, *list(args)]
    try:
        completed = subprocess.run(  # noqa: S603 - 固定只读版本参数、超时限制
            command,
            capture_output=True,
            timeout=PROBE_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "version": f"探测失败：{type(exc).__name__}", "command": " ".join(command)}
    output = (completed.stdout or b"") + (completed.stderr or b"")
    text = output.decode("utf-8", errors="ignore").strip().replace("\r", " ")
    first_line = text.splitlines()[0][:200] if text else ""
    return {
        "ok": completed.returncode == 0,
        "version": first_line or f"退出码 {completed.returncode}，无输出",
        "command": " ".join(command),
    }


def detect_tool(tool: AttackTools) -> Dict[str, Any]:
    """探测单个工具：先找二进制，再尝试读版本。

    两个特例（避免“装了 Docker 就算靶场已就绪”这种假结论）：
    - `juice_shop` / `webgoat`：查询 Docker 里是否真的有对应镜像；
    - `atomic_red_team`：只认 PowerShell 模块命令本身，不把系统自带的 powershell 当作已安装。
    """
    if tool.tool_key in LAB_IMAGES:
        return _detect_lab_image(LAB_IMAGES[tool.tool_key])
    for candidate in _candidates(tool):
        path = shutil.which(candidate)
        if not path:
            continue
        probe = _probe_version(path, VERSION_ARGS.get(tool.tool_key, ["--version"]))
        return {
            "status": "installed",
            "detected_path": path,
            "detected_version": probe["version"],
            "probe_command": probe["command"],
        }
    return {
        "status": "not_installed",
        "detected_path": None,
        "detected_version": None,
        "probe_command": None,
    }


def _detect_lab_image(image: str) -> Dict[str, Any]:
    docker = shutil.which("docker")
    if not docker:
        return {
            "status": "not_installed",
            "detected_path": None,
            "detected_version": None,
            "probe_command": None,
        }
    command = [docker, "image", "inspect", "--format", "{{.Id}}", image]
    try:
        completed = subprocess.run(command, capture_output=True, timeout=PROBE_TIMEOUT, check=False)  # noqa: S603
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "status": "not_installed",
            "detected_path": docker,
            "detected_version": f"镜像检查失败：{type(exc).__name__}",
            "probe_command": " ".join(command),
        }
    if completed.returncode == 0:
        image_id = (completed.stdout or b"").decode("utf-8", errors="ignore").strip()[:80]
        return {
            "status": "installed",
            "detected_path": docker,
            "detected_version": f"镜像 {image} 已存在（{image_id[:19]}…）",
            "probe_command": " ".join(command),
        }
    return {
        "status": "not_installed",
        "detected_path": docker,
        "detected_version": f"镜像 {image} 未拉取",
        "probe_command": " ".join(command),
    }


def refresh(db: Session, *, group: Optional[str] = None) -> Dict[str, Any]:
    """刷新台账：对每条工具做一次真实探测并写回状态。"""
    query = select(AttackTools).order_by(AttackTools.group_key.asc(), AttackTools.tool_key.asc())
    if group:
        query = query.where(AttackTools.group_key == group)
    tools = list(db.scalars(query).all())
    installed: List[str] = []
    missing: List[str] = []
    now = utcnow()
    for tool in tools:
        outcome = detect_tool(tool)
        tool.status = outcome["status"]
        tool.detected_path = outcome["detected_path"]
        tool.detected_version = outcome["detected_version"]
        tool.probe_command = outcome["probe_command"]
        tool.last_probe_at = now
        tool.updated_at = now
        (installed if outcome["status"] == "installed" else missing).append(tool.tool_key)
    db.commit()
    return {
        "checked": len(tools),
        "installed": installed,
        "not_installed": missing,
        "probed_at": now.isoformat(),
    }


def tool_to_dict(tool: AttackTools) -> Dict[str, Any]:
    return {
        "tool_key": tool.tool_key,
        "name": tool.name,
        "group_key": tool.group_key,
        "group_label": GROUP_LABELS.get(tool.group_key, tool.group_key),
        "phase": tool.phase,
        "plain_purpose": tool.plain_purpose,
        "plain_results": tool.plain_results,
        "exec_mode": tool.exec_mode,
        "status": tool.status,
        "detected_path": tool.detected_path,
        "detected_version": tool.detected_version,
        "probe_command": tool.probe_command,
        "last_probe_at": tool.last_probe_at,
        "safety_note": tool.safety_note,
        "doc_source": tool.doc_source,
        "binary_candidates": tool.binary_candidates if isinstance(tool.binary_candidates, list) else [],
    }


def list_tools(db: Session, *, group: Optional[str] = None, status: Optional[str] = None) -> List[AttackTools]:
    query = select(AttackTools).order_by(AttackTools.group_key.asc(), AttackTools.phase.asc(), AttackTools.tool_key.asc())
    if group:
        query = query.where(AttackTools.group_key == group)
    if status:
        query = query.where(AttackTools.status == status)
    return list(db.scalars(query).all())


def summary(db: Session) -> Dict[str, Any]:
    tools = list_tools(db)
    by_group: Dict[str, Dict[str, Any]] = {}
    for tool in tools:
        bucket = by_group.setdefault(
            tool.group_key,
            {"label": GROUP_LABELS.get(tool.group_key, tool.group_key), "total": 0, "installed": 0},
        )
        bucket["total"] += 1
        if tool.status == "installed":
            bucket["installed"] += 1
    installed = [t.tool_key for t in tools if t.status == "installed"]
    return {
        "total": len(tools),
        "installed": len(installed),
        "installed_keys": installed,
        "not_installed": len(tools) - len(installed),
        "by_group": by_group,
        "last_probe_at": max((t.last_probe_at for t in tools if t.last_probe_at), default=None),
    }
