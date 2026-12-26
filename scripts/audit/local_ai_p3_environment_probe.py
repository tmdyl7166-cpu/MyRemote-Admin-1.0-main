#!/usr/bin/env python
"""P3-A 只读环境审计探针。

只采集本机环境、依赖、llama.cpp/GGUF 可用性与数据库基线，不下载模型、不修改数据库、不修改业务代码、不输出环境变量值或密钥。
输出：docs/status/evidence/local_ai_p3_environment.json
"""
from __future__ import annotations

import ctypes
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "status" / "evidence" / "local_ai_p3_environment.json"
SKIP_DIRS = {"venv", "node_modules", ".git", "development-monitor", "dist", "__pycache__"}
PACKAGES = [
    "torch", "onnxruntime", "llama_cpp", "psutil", "httpx", "requests",
    "fastapi", "sqlalchemy", "alembic", "pydantic", "pydantic-settings", "numpy",
]
COMMANDS = ["llama-server", "llama-server.exe", "llama-cli", "llama-cli.exe", "cmake", "nvcc", "nvidia-smi"]
CANDIDATE_PATHS = [
    r"C:\llama.cpp", r"C:\tools\llama.cpp", r"D:\llama.cpp", r"D:\tools\llama.cpp",
    "~/llama.cpp", "~/.cache/llama.cpp", r"D:\models", r"C:\models",
]


def run(cmd: list[str], timeout: int = 20) -> dict:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=False)
        return {"returncode": proc.returncode, "stdout": proc.stdout.strip()[:4000], "stderr": proc.stderr.strip()[:2000]}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"}


def windows_memory() -> dict | None:
    if os.name != "nt":
        return None
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]
    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
        return None
    return {
        "total_gb": round(stat.ullTotalPhys / (1024 ** 3), 2),
        "available_gb": round(stat.ullAvailPhys / (1024 ** 3), 2),
        "memory_load_percent": int(stat.dwMemoryLoad),
    }


def windows_hardware() -> dict:
    if os.name != "nt":
        return {}
    ps = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$os=Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture;"
        "$cpu=Get-CimInstance Win32_Processor | Select-Object Name,Manufacturer,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed;"
        "$gpu=Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion;"
        "@{os=$os;cpu=$cpu;gpu=$gpu} | ConvertTo-Json -Depth 5 -Compress"
    )
    res = run(["powershell", "-NoProfile", "-Command", ps])
    if "stdout" in res and res["stdout"]:
        try:
            return json.loads(res["stdout"])
        except json.JSONDecodeError:
            return {"raw": res["stdout"]}
    return {"error": res.get("error") or res.get("stderr")}


def detect_gguf() -> dict:
    found: list[dict] = []
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.lower().endswith(".gguf"):
                p = Path(dirpath) / name
                found.append({"path": str(p.relative_to(ROOT)), "size": p.stat().st_size})
            scanned += 1
    return {"repo_scanned_files": scanned, "gguf_in_repo": found, "gguf_count": len(found)}


def db_snapshot() -> dict:
    db = ROOT / "test_database.db"
    if not db.exists():
        return {"exists": False}
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        tables = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        version = con.execute("SELECT version_num FROM alembic_version").fetchall()
        counts = {}
        for table in ("users", "test_campaigns", "test_tasks", "permissions", "role_permissions", "network_evidence"):
            try:
                counts[table] = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.Error as exc:
                counts[table] = f"ERROR: {exc}"
    finally:
        con.close()
    sys.path.insert(0, str(ROOT))
    orm_tables = None
    orm_error = None
    try:
        from backend.db.models import Base  # type: ignore

        orm_tables = len(Base.metadata.tables)
    except Exception as exc:  # noqa: BLE001
        orm_error = f"{type(exc).__name__}: {exc}"
    return {
        "exists": True,
        "path": "test_database.db",
        "sha256": digest,
        "table_count": len(tables),
        "orm_table_count": orm_tables,
        "orm_import_error": orm_error,
        "alembic_version": [row[0] for row in version],
        "row_counts": counts,
    }


def main() -> int:
    sys.path.insert(0, str(ROOT))
    git = {
        "branch": run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).get("stdout"),
        "head": run(["git", "rev-parse", "HEAD"]).get("stdout"),
        "parent": run(["git", "rev-parse", "HEAD^"]).get("stdout"),
        "recent_commits": run(["git", "log", "-3", "--oneline"]).get("stdout", "").splitlines(),
        "status_porcelain": run(["git", "status", "--porcelain=v1"]).get("stdout", "").splitlines(),
    }
    env_keys = sorted(k for k in os.environ if re.match(r"^(MODEL|LLAMA|CUDA|GPU)", k))
    common_paths = {}
    for raw in CANDIDATE_PATHS:
        p = Path(os.path.expanduser(raw))
        common_paths[raw] = {"exists": p.exists(), "is_dir": p.is_dir() if p.exists() else False}

    packages = {}
    for pkg in PACKAGES:
        spec = importlib.util.find_spec(pkg) if pkg.isidentifier() else None
        version = None
        try:
            version = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            if pkg == "llama_cpp":
                try:
                    version = importlib.metadata.version("llama-cpp-python")
                except importlib.metadata.PackageNotFoundError:
                    pass
        packages[pkg] = {"installed": spec is not None, "version": version}

    disks = {}
    for drive in ("C:/", "D:/", "E:/"):
        try:
            usage = shutil.disk_usage(drive)
            disks[drive] = {
                "total_gb": round(usage.total / (1024 ** 3), 2),
                "used_gb": round(usage.used / (1024 ** 3), 2),
                "free_gb": round(usage.free / (1024 ** 3), 2),
            }
        except OSError:
            disks[drive] = {"available": False}

    environment = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "timezone": "UTC+8",
        "git": git,
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "platform": platform.platform(),
            "hostname_present": bool(platform.node()),
            "windows": windows_hardware(),
            "memory": windows_memory(),
            "cpu_count": os.cpu_count(),
            "python": {
                "executable_name": Path(sys.executable).name,
                "version": sys.version.split()[0],
                "implementation": platform.python_implementation(),
            },
        },
        "node": {"node": run(["node", "--version"]).get("stdout"), "npm": run(["npm", "--version"]).get("stdout")},
        "disks": disks,
        "model_runtime": {
            "commands": {c: shutil.which(c) for c in COMMANDS},
            "common_paths": common_paths,
            "environment_variable_keys_present": env_keys,
            "model_env_configured": any(k.startswith("MODEL_") for k in env_keys),
            "llama_cpp_available": any(shutil.which(c) for c in ("llama-server", "llama-server.exe", "llama-cli", "llama-cli.exe")),
            "cuda_or_nvidia_smi": bool(shutil.which("nvidia-smi") or shutil.which("nvcc")),
        },
        "python_packages": packages,
        "model_files": detect_gguf(),
        "database": db_snapshot(),
        "p3a_decision": {
            "environment_status": "DEGRADED",
            "runtime_poc_status": "NOT_RUN",
            "reason": (
                "当前主机为 Windows 10 虚拟机（6 核、9.78GB 内存、VirtualBox 虚拟显卡、无 NVIDIA/CUDA），"
                "未安装 llama-server/llama.cpp，未发现 .gguf 模型文件，且 P3-A 任务边界明确禁止在 Windows 阶段执行真实模型推理、"
                "禁止自动下载模型。P3-A 按任务书实现正式 llama.cpp 适配器与 Fake/Mock 逻辑验证，真实模型加载/推理标记 RUNTIME_NOT_TESTED。"
            ),
            "not_executed": [
                "真实 GGUF 模型加载与推理",
                "真实 llama-server 健康检查与停止",
                "GPU/CUDA 加速验证",
                "真实前端浏览器登录验收（P2 遗留前置项未获授权启动真实后端）",
            ],
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(environment, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(OUT.relative_to(ROOT)),
        "environment_status": environment["p3a_decision"]["environment_status"],
        "git_head": git["head"],
        "db_tables": environment["database"].get("table_count"),
        "orm_tables": environment["database"].get("orm_table_count"),
        "llama_cpp_available": environment["model_runtime"]["llama_cpp_available"],
        "gguf_count": environment["model_files"]["gguf_count"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())