"""只读冒烟：对指定目录跑一次静态扫描并打印摘要（不写库、写任何文件）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
target = sys.argv[1] if len(sys.argv) > 1 else str(REPO)

from backend.services.project_profile import scanner  # noqa: E402

result = scanner.scan_source(target)
summary = {
    "status": result.get("status"),
    "error": result.get("error"),
    "source_path": result.get("source_path"),
    "file_total": result.get("file_total"),
    "languages": (result.get("languages") or [])[:5],
    "dep_files": [d.get("file") for d in (result.get("dependencies") or [])],
    "configs": (result.get("configs") or [])[:8],
    "entrypoints": (result.get("entrypoints") or [])[:5],
    "modules": (result.get("modules") or [])[:5],
    "risks": [(r.get("type"), r.get("count")) for r in (result.get("risks") or [])],
    "primary_kind": result.get("primary_kind"),
    "git": result.get("git"),
}
print(json.dumps(summary, ensure_ascii=False, indent=2, default=str)[:3000])
