"""P0 只读审计脚本（可复跑）：导出全部后端端点、静态权限推断、DB 读写推断、前端调用映射、数据库与监控盘点。

用法（仓库根目录）：
    $env:PYTHONPATH="."; .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\p0_audit.py

只读：不写业务库、不改代码、不启动服务。输出 `docs/status/evidence/developer-center-p0-audit.json`。
注意：权限列是**静态推断**（Depends 依赖名 + 函数体内 AST 调用），最终以真实 403 实测为准。
"""
from __future__ import annotations

import ast
import json
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.routing import APIRoute  # noqa: E402

from backend.main import app  # noqa: E402

OUT = ROOT / "docs" / "status"
OUT.mkdir(parents=True, exist_ok=True)
TMP = Path(tempfile.mkdtemp(prefix="p0_out_"))

AUTH_HINTS = ("require", "current_user", "get_current", "superuser", "admin", "observer",
              "device", "token", "scope", "permission", "guard")


def walk(container, prefix="", acc=None):
    """展开 include_router 的 _IncludedRouter（新版 FastAPI 用 original_router 持有子路由）。"""
    if acc is None:
        acc = []
    for r in getattr(container, "routes", []) or []:
        if isinstance(r, APIRoute):
            acc.append((prefix, r))
        elif hasattr(r, "original_router"):
            inc = getattr(getattr(r, "include_context", None), "prefix", "") or ""
            walk(r.original_router, prefix + inc, acc)
        elif hasattr(r, "routes"):
            walk(r, prefix, acc)
    return acc


def dep_names(dependant, acc=None, depth=0):
    if acc is None:
        acc = []
    if depth > 8:
        return acc
    for dep in getattr(dependant, "dependencies", []) or []:
        n = getattr(getattr(dep, "call", None), "__name__", None)
        if n:
            acc.append(n)
        dep_names(dep, acc, depth + 1)
    return acc


_ast_cache: dict[str, ast.Module] = {}
_src_cache: dict[str, str] = {}


def _parse(path: Path):
    key = str(path)
    if key not in _ast_cache:
        txt = path.read_text(encoding="utf-8", errors="ignore")
        _src_cache[key] = txt
        try:
            _ast_cache[key] = ast.parse(txt)
        except Exception:
            _ast_cache[key] = ast.Module(body=[], type_ignores=[])
    return _ast_cache[key]


def func_facts(path: Path, name: str):
    for node in ast.walk(_parse(path)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            args = [a.arg for a in node.args.args] + [a.arg for a in node.args.kwonlyargs]
            calls = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call):
                    f = sub.func
                    if isinstance(f, ast.Name):
                        calls.append(f.id)
                    elif isinstance(f, ast.Attribute):
                        calls.append(f.attr)
            body = ast.get_source_segment(_src_cache[str(path)], node) or ""
            return {"line": node.lineno, "args": args, "calls": calls, "body": body}
    return None


def classify(names, calls):
    low = " ".join(names).lower()
    call_low = " ".join(calls).lower()
    if "superuser" in low or "superuser" in call_low:
        return "superuser"
    if "current_user" in low:
        if "admin" in low or "require_admin" in call_low or "admin_only" in call_low:
            return "admin"
        return "user"
    if "admin" in low:
        return "admin"
    if "device" in low or "device" in call_low:
        return "device_token"
    if any(h in low for h in AUTH_HINTS):
        return "user"
    return "public"


routes = []
for _p, r in walk(app):
    ep = r.endpoint
    mod = getattr(ep, "__module__", "") or ""
    src = getattr(sys.modules.get(mod), "__file__", "") or ""
    rel = str(Path(src).relative_to(ROOT)).replace("\\", "/") if src and src.startswith(str(ROOT)) else mod
    facts = func_facts(Path(src), ep.__name__) if src and Path(src).exists() else None
    calls = facts["calls"] if facts else []
    deps = sorted(set(dep_names(r.dependant)))
    db = "—"
    if facts and "db" in facts["args"]:
        db = "写" if any(k in facts["body"] for k in ("db.commit", "db.add", "db.delete", "db.flush")) else "读"
    routes.append({
        "path": r.path,
        "methods": sorted(m for m in r.methods if m not in ("HEAD", "OPTIONS")),
        "name": ep.__name__,
        "module": mod,
        "file": rel,
        "line": facts["line"] if facts else None,
        "tags": list(r.tags or []),
        "auth": classify(deps, calls),
        "deps": deps,
        "db": db,
        "summary": (r.summary or (ep.__doc__ or "").strip().split("\n")[0]).strip()[:100],
        "frontend": [],
    })
routes.sort(key=lambda x: (x["file"] or "", x["path"] or ""))

router_text = (ROOT / "frontend/src/router/index.tsx").read_text(encoding="utf-8")
fe_pages = [{"path": m.group(1), "component": m.group(2)} for m in
            re.finditer(r'<Route\s+(?:index\s+)?path="([^"]*)"\s+element=\{<(\w+)', router_text)]

call_re = re.compile(r"""apiRequest(?:<[^>]*>)?\(\s*[`'"]([^`'"]+)[`'"]([\s\S]{0,240})""")
fe_calls = []
for f in sorted((ROOT / "frontend/src").rglob("*.ts*")):
    txt = f.read_text(encoding="utf-8", errors="ignore")
    for m in call_re.finditer(txt):
        raw, tail = m.group(1), m.group(2)
        mm = re.search(r"method:\s*['\"](\w+)['\"]", tail)
        fe_calls.append({
            "file": str(f.relative_to(ROOT)).replace("\\", "/"),
            "method": (mm.group(1) if mm else "GET").upper(),
            "raw": raw,
            "norm": re.sub(r"\$\{[^}]*\}", "{}", raw).split("?")[0].rstrip("/") or "/",
        })
fe_index = {}
for c in fe_calls:
    fe_index.setdefault((c["method"], c["norm"]), []).append(c["file"])


def norm_backend(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path).replace("/api/v1", "").rstrip("/") or "/"


for r in routes:
    nb = norm_backend(r["path"])
    for meth in r["methods"]:
        for key in ((meth, nb), (meth, nb + "/")):
            for h in fe_index.get(key, []):
                if h not in r["frontend"]:
                    r["frontend"].append(h)

con = sqlite3.connect(ROOT / "test_database.db")
cur = con.cursor()
rev = cur.execute("select version_num from alembic_version").fetchone()
tables = [row[0] for row in cur.execute(
    "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
counts = {}
for t in tables:
    try:
        counts[t] = cur.execute(f'select count(*) from "{t}"').fetchone()[0]
    except Exception as exc:  # noqa: BLE001
        counts[t] = f"ERR:{exc}"
con.close()

mon_txt = (ROOT / "development-monitor/server/api/routes.py").read_text(encoding="utf-8")
mon_routes = [{"method": m.group(1).upper(), "path": m.group(2)} for m in
              re.finditer(r'@\w+\.(get|post|put|delete|websocket)\("([^"]+)"', mon_txt)]

uda = ROOT / "UDA-Manager"
uda_files = [p for p in uda.rglob("*") if p.is_file()] if uda.exists() else []
refs = []
for f in list((ROOT / "backend").rglob("*.py")) + list((ROOT / "frontend/src").rglob("*.ts*")):
    if "venv" in f.parts:
        continue
    try:
        t = f.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        continue
    if "UDA" in t:
        refs.append(str(f.relative_to(ROOT)).replace("\\", "/"))

payload = {
    "route_count": len(routes),
    "unique_path_count": len({r["path"] for r in routes}),
    "auth_breakdown": {k: sum(1 for r in routes if r["auth"] == k) for k in sorted({r["auth"] for r in routes})},
    "module_breakdown": {},
    "routes": routes,
    "frontend_pages": fe_pages,
    "frontend_calls": fe_calls,
    "db": {"revision": rev[0] if rev else None, "table_count": len(tables), "counts": counts},
    "monitor_routes": mon_routes,
    "uda": {"file_count": len(uda_files), "refs": refs},
}
for r in routes:
    payload["module_breakdown"][r["file"]] = payload["module_breakdown"].get(r["file"], 0) + 1

target = OUT / "developer-center-p0-audit.json"
target.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

rows = ["| # | 方法 | 路径 | 代码位置 | 权限 | DB | 前端调用方 | 说明 |", "|---|---|---|---|---|---|---|---|"]
for i, r in enumerate(routes, 1):
    fe = "<br>".join(sorted({Path(x).name for x in r["frontend"]})) or "—"
    loc = f"`{r['file']}:{r['line']}`" if r["line"] else f"`{r['file']}`"
    rows.append(f"| {i} | {'/'.join(r['methods'])} | `{r['path']}` | {loc} | {r['auth']} | {r['db']} | {fe} | {r['summary'][:36].replace('|', '/')} |")
(TMP / "routes_table.md").write_text("\n".join(rows), encoding="utf-8")

print(json.dumps({
    "routes": len(routes),
    "unique_paths": payload["unique_path_count"],
    "auth": payload["auth_breakdown"],
    "db_ops": {k: sum(1 for r in routes if r["db"] == k) for k in ("读", "写", "—")},
    "with_frontend": sum(1 for r in routes if r["frontend"]),
    "frontend_pages": len(fe_pages),
    "frontend_calls": len(fe_calls),
    "monitor_routes": len(mon_routes),
    "uda_files": len(uda_files),
    "revision": payload["db"]["revision"],
    "tables": len(tables),
    "evidence": str(target),
}, ensure_ascii=False, indent=1))

