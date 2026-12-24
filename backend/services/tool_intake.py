"""攻方工具接入中心的静态分析（Tool Intake）

原则：
- **只读取文件字节**，绝不执行上传的脚本、绝不运行 shell 命令；
- 分析结论全部可复核：语言、入口、依赖、危险特征、SHA-256、行数；
- 风险特征命中会写进 `risk_flags`，管理员审批时必须看到；
- 健康检查只针对"已注册的内置 Runner 适配"，不冒充通用沙箱。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# 上传内容上限：256 KiB（工具清单/脚本片段足够，避免把大二进制塞进数据库）
MAX_IMPORT_BYTES = 256 * 1024

EXTENSION_LANGUAGE = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".ps1": "powershell",
    ".psm1": "powershell",
    ".sh": "shell",
    ".bash": "shell",
    ".go": "go",
    ".rb": "ruby",
    ".php": "php",
    ".jar": "java-archive",
    ".json": "manifest",
    ".yaml": "manifest",
    ".yml": "manifest",
}

# 危险特征：命中即进 risk_flags，审批必须人工确认
RISK_PATTERNS: List[tuple] = [
    (r"\bos\.system\s*\(", "执行系统命令（os.system）"),
    (r"\bsubprocess\.(run|Popen|call|check_output)\s*\(", "启动子进程（subprocess）"),
    (r"\bInvoke-Expression\b|\biex\b", "PowerShell 动态执行（Invoke-Expression/iex）"),
    (r"(curl|wget)[^|\n]*\|\s*(ba)?sh", "下载后直接管道执行"),
    (r"\bbase64\s*\.?b64decode\s*\(|\bFromBase64String\s*\(", "Base64 解码（可能用于隐藏载荷）"),
    (r"\beval\s*\(", "动态求值（eval）"),
    (r"rm\s+-rf\s+/|Remove-Item\s+-Recurse\s+-Force", "破坏性删除命令"),
    (r"\bchmod\s+777\b", "过度授权（chmod 777）"),
    (r"(password|passwd|secret|token)\s*=\s*['\"][^'\"]{4,}['\"]", "疑似硬编码凭据"),
    (r"\bsocket\.(socket|connect)\s*\(", "原始 socket 连接（可能做端口探测）"),
    (r"\bschtasks\b|New-Service|reg\s+add.*Run", "持久化相关命令"),
]

DEP_PATTERNS = [
    (r"^\s*import\s+([a-zA-Z0-9_\.]+)", "python"),
    (r"^\s*from\s+([a-zA-Z0-9_\.]+)\s+import", "python"),
    (r"require\(\s*['\"]([^'\"]+)['\"]\s*\)", "javascript"),
    (r"^\s*import\s+.*from\s+['\"]([^'\"]+)['\"]", "javascript"),
    (r"^\s*use\s+([a-zA-Z0-9_\\]+)", "php"),
]

ENTRYPOINT_PATTERNS = [
    (r"if\s+__name__\s*==\s*['\"]__main__['\"]", "python:__main__"),
    (r"^\s*function\s+main\s*\(", "javascript:main"),
    (r"^\s*param\s*\(", "powershell:param"),
    (r"^\s*#!/.*\b(bash|sh)\b", "shell:shebang"),
]


class IntakeError(ValueError):
    """接入参数/内容不合法"""


def decode_content(content_base64: Optional[str], source_path: Optional[str]) -> tuple[bytes, str]:
    """从 base64 或本地路径读取待接入内容（只读，不执行）。"""
    if content_base64:
        try:
            data = base64.b64decode(content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise IntakeError(f"content_base64 不是合法 Base64：{exc}") from exc
        if not data:
            raise IntakeError("上传内容为空")
        if len(data) > MAX_IMPORT_BYTES:
            raise IntakeError(f"上传内容超过 {MAX_IMPORT_BYTES} 字节上限")
        return data, ""
    if source_path:
        path = Path(source_path)
        if not path.is_file():
            raise IntakeError(f"source_path 不是已存在的文件：{source_path}")
        size = path.stat().st_size
        if size > MAX_IMPORT_BYTES:
            raise IntakeError(f"文件 {path.name} 超过 {MAX_IMPORT_BYTES} 字节上限（{size}）")
        return path.read_bytes(), str(path)
    raise IntakeError("必须提供 content_base64 或 source_path 之一")


def detect_language(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix in EXTENSION_LANGUAGE:
        return EXTENSION_LANGUAGE[suffix]
    head = data[:120].decode("utf-8", errors="replace")
    if head.startswith("#!"):
        line = head.splitlines()[0]
        if "python" in line:
            return "python"
        if "node" in line:
            return "javascript"
        if "pwsh" in line or "powershell" in line:
            return "powershell"
        if "bash" in line or "/sh" in line:
            return "shell"
    return "unknown"


def _text(data: bytes) -> Optional[str]:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def analyze_bytes(filename: str, data: bytes) -> Dict[str, Any]:
    """静态分析：语言、入口、依赖、风险特征、哈希、行数。"""
    text = _text(data)
    language = detect_language(filename, data)
    sha256 = hashlib.sha256(data).hexdigest()

    if text is None:
        return {
            "filename": filename,
            "language": language,
            "size_bytes": len(data),
            "sha256": sha256,
            "entrypoint": None,
            "dependencies": [],
            "risk_flags": [
                {"code": "binary_payload", "detail": "非 UTF-8 文本（二进制或编码未知），无法静态阅读，必须人工审查"}
            ],
            "line_count": None,
            "capability_tags": [],
            "notes": "二进制内容仅登记哈希与大小，不解析、不执行",
        }

    dependencies: List[str] = []
    for pattern, _lang in DEP_PATTERNS:
        for match in re.finditer(pattern, text, flags=re.MULTILINE):
            dep = match.group(1).strip()
            dep = dep.split(".")[0] if re.match(r"^[a-zA-Z0-9_\.]+$", dep) else dep
            if dep and dep not in dependencies and dep not in {"os", "sys", "json", "re", "time", "typing", "pathlib", "hashlib", "base64"}:
                dependencies.append(dep)

    entrypoint = None
    for pattern, label in ENTRYPOINT_PATTERNS:
        if re.search(pattern, text, flags=re.MULTILINE):
            entrypoint = label
            break

    risk_flags: List[Dict[str, str]] = []
    for pattern, description in RISK_PATTERNS:
        if re.search(pattern, text, flags=re.MULTILINE | re.IGNORECASE):
            risk_flags.append({"code": "pattern_hit", "detail": description})

    # 能力标签：按关键词粗分类，仅作检索提示，不是结论
    capability_tags: List[str] = []
    lowered = text.lower()
    for tag, words in (
        ("network", ("socket", "port", "nmap", "tcp", "udp")),
        ("web", ("http", "url", "requests", "dns", "subdomain")),
        ("crawler", ("crawl", "spider", "scrapy", "pagination")),
        ("mobile", ("adb", "apk", "ios", "xcode")),
        ("malware_sim", ("persistence", "startup", "exfil", "keylog")),
    ):
        if any(word in lowered for word in words):
            capability_tags.append(tag)

    return {
        "filename": filename,
        "language": language,
        "size_bytes": len(data),
        "sha256": sha256,
        "entrypoint": entrypoint,
        "dependencies": dependencies[:50],
        "risk_flags": risk_flags,
        "line_count": text.count("\n") + 1,
        "capability_tags": capability_tags,
        "notes": "静态分析结论，未经执行验证；审批通过后仍需在隔离环境做无害健康检查",
    }


def store_payload(import_id: str, filename: str, data: bytes, root: Optional[Path] = None) -> str:
    """把待审文件写到接入目录（只落盘，不执行），返回相对路径。"""
    # 允许用环境变量改落盘根目录（测试必须指到临时目录，避免污染仓库）
    default_root = Path(os.environ.get("TOOL_INTAKE_STORAGE_DIR", "")) if os.environ.get("TOOL_INTAKE_STORAGE_DIR") else None
    base = root or default_root or Path(__file__).resolve().parents[2] / "var" / "tool_imports"
    target_dir = base / import_id
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", filename) or "payload"
    target = target_dir / safe_name
    target.write_bytes(data)
    return str(target)


def adapter_health_check(plugin_key: Optional[str]) -> Dict[str, Any]:
    """对已注册 Runner 做适配健康检查：不看代码，检查注册表与预算约束是否可用。"""
    from backend.services.runners import get_runner, has_runner
    from backend.services.runners.base import HttpBudget

    checked_at = datetime.now(timezone.utc).isoformat()
    if not plugin_key:
        return {
            "status": "not_adaptable",
            "checked_at": checked_at,
            "reason": "未声明 plugin_key：脚本无法直接接入统一 Runner 接口，需要先写适配器",
        }
    if not has_runner(plugin_key):
        return {
            "status": "no_runner",
            "checked_at": checked_at,
            "reason": f"plugin_key={plugin_key} 在后端没有注册执行器，无法通过审批注册为可执行工具",
        }
    runner = get_runner(plugin_key)
    metadata = getattr(runner, "metadata", None)
    problems = []
    if metadata is None or not getattr(metadata, "runner_key", None):
        problems.append("runner 元数据缺少 runner_key")
    if metadata is not None and not getattr(metadata, "purpose", ""):
        problems.append("runner 元数据缺少 purpose")
    try:
        cap = HttpBudget.system_response_cap()
        if not isinstance(cap, int) or cap <= 0:
            problems.append("系统响应上限配置不可用")
    except Exception as exc:  # pragma: no cover - 配置损坏才会触发
        problems.append(f"预算配置读取失败：{exc}")
    return {
        "status": "adapter_ok" if not problems else "adapter_problem",
        "checked_at": checked_at,
        "plugin_key": plugin_key,
        "runner_name": getattr(metadata, "name", None),
        "runner_version": getattr(metadata, "version", None),
        "response_cap_bytes": HttpBudget.system_response_cap() if not problems else None,
        "problems": problems,
        "note": "本检查只验证适配与预算可用，不代表脚本已获准执行",
    }


def dumps(value: Any) -> str:  # pragma: no cover - 便于调试
    return json.dumps(value, ensure_ascii=False)
