r"""生成 docs/api 所需真实数据：路由清单、表清单、前端服务→接口、页面→服务。

只读：不写数据库、不改配置。
用法（仓库根目录执行）：$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py
输出：docs/api/api_inventory_snapshot.json（供 scripts/audit/gen_api_docs.py 使用）
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.main import app  # noqa: E402

FRONT = ROOT / "frontend" / "src"
DB = ROOT / "test_database.db"

# ---------- 1. 后端路由（以启动时的 OpenAPI 为准，FastAPI 0.168 的 include_router 是惰性对象） ----------
spec = app.openapi()
routes = []
for path, ops in spec.get("paths", {}).items():
    for method, op in ops.items():
        if method.lower() not in {"get", "post", "put", "patch", "delete"}:
            continue
        routes.append(
            {
                "path": path,
                "method": method.upper(),
                "name": op.get("summary") or op.get("operationId") or "",
                "operation_id": op.get("operationId", ""),
                "tags": list(op.get("tags") or []),
                "security": bool(op.get("security")),
                "deprecated": bool(op.get("deprecated")),
            }
        )
routes.sort(key=lambda item: (item["path"], item["method"]))

openapi_paths = len(spec.get("paths", {}))
operation_count = len(routes)

# ---------- 2. 数据库表 ----------
tables = []
if DB.exists():
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        names = [
            row[0]
            for row in conn.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"
            )
        ]
        for name in names:
            count = conn.execute(f'select count(*) from "{name}"').fetchone()[0]
            tables.append({"name": name, "rows": count})
    finally:
        conn.close()

# ---------- 3. 前端 services → 接口 ----------
METHOD_RE = re.compile(r"method:\s*'([A-Z]+)'")
PATH_RE = re.compile(r"[`'\"](\/[A-Za-z0-9_\-/${}().:]*)")
FUNC_RE = re.compile(r"export\s+(?:async\s+)?function\s+(\w+)")

service_funcs: dict[str, list[dict]] = {}
for file in sorted((FRONT / "services").glob("*.ts")):
    text = file.read_text(encoding="utf-8")
    chunks = re.split(r"(?=export\s+(?:async\s+)?function\s+\w+)", text)
    entries = []
    for chunk in chunks:
        match = FUNC_RE.search(chunk)
        if not match:
            continue
        name = match.group(1)
        paths = [p for p in PATH_RE.findall(chunk) if not p.startswith("//")]
        if not paths:
            continue
        methods = METHOD_RE.findall(chunk)
        entries.append(
            {
                "func": name,
                "path": paths[0],
                "method": methods[0] if methods else "GET",
            }
        )
    if entries:
        service_funcs[file.stem] = entries

# ---------- 4. 页面 → 服务函数 ----------
IMPORT_RE = re.compile(r"import\s+(?:type\s+)?\{([^}]*)\}\s+from\s+'\.\./services/([A-Za-z0-9_\-]+)'", re.S)
pages: dict[str, list[dict]] = {}
for file in sorted((FRONT / "pages").glob("*.tsx")):
    text = file.read_text(encoding="utf-8")
    used = []
    for names, service in IMPORT_RE.findall(text):
        for raw in names.split(","):
            name = raw.strip().split(" as ")[0].strip()
            if not name:
                continue
            entry = next((e for e in service_funcs.get(service, []) if e["func"] == name), None)
            if entry:
                used.append({**entry, "service": service})
    if used:
        pages[file.stem] = used

payload = {
    "openapi_paths": openapi_paths,
    "operation_count": operation_count,
    "route_count": len(routes),
    "routes": routes,
    "tables": tables,
    "table_count": len(tables),
    "service_funcs": service_funcs,
    "pages": pages,
}
out = ROOT / "docs" / "api" / "api_inventory_snapshot.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"routes={len(routes)} openapi_paths={openapi_paths} operations={operation_count} tables={len(tables)} pages={len(pages)}")
print(f"written {out}")

