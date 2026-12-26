"""LOCAL_AI P0 只读仓库审计（可重复执行，不修改业务库/不删除文件）。

用途：为 TASK-LOCAL-AI-P0-001 生成机器可读证据：
  docs/status/evidence/local_ai_p0_backend_inventory.json
  docs/status/evidence/local_ai_p0_frontend_inventory.json
  docs/status/evidence/local_ai_p0_database_inventory.json
  docs/status/evidence/local_ai_p0_repo_hygiene.json
  docs/status/evidence/local_ai_p0_codebase_metrics.json
  docs/status/evidence/local_ai_p0_summary.json

只读保证：
  - 先将仓库根 test_database.db 通过 sqlite backup 复制到临时目录，
    再把 DATABASE_URL / EVIDENCE_STORAGE_PATH 指向临时目录后才导入 backend.main；
  - 不写 test_database.db、不调用会改动数据结构的 API、不删除/移动任何文件；
  - 只输出审计 JSON 到 docs/status/evidence/。

用法（仓库根目录）：
  $env:PYTHONPATH="."; .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\local_ai_p0_audit.py
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "docs" / "status" / "evidence"
DB_PATH = ROOT / "test_database.db"
TMP_ROOT = Path(tempfile.mkdtemp(prefix="local_ai_p0_audit_"))
DB_COPY = TMP_ROOT / "test_database_copy.db"
EVIDENCE_TMP = TMP_ROOT / "evidence"
EVIDENCE_TMP.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT))


def rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except Exception:
        return str(path)


def write_json(name: str, payload: dict) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    target = OUT_DIR / name
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return target


def git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    return proc.stdout.strip()


def backup_database() -> None:
    """只读备份业务库到临时副本；源库以 mode=ro 打开。"""
    if not DB_PATH.exists():
        raise SystemExit(f"业务库不存在：{DB_PATH}")
    uri = DB_PATH.resolve().as_uri() + "?mode=ro"
    src = sqlite3.connect(uri, uri=True)
    dst = sqlite3.connect(str(DB_COPY))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


# ---------------------------------------------------------------------------
# 0. 备份数据库并把运行环境指向副本（必须在 import backend.main 之前）
# ---------------------------------------------------------------------------
backup_database()
os.environ["DATABASE_URL"] = f"sqlite:///{DB_COPY.as_posix()}"
os.environ["ENVIRONMENT"] = "test"
os.environ["DEVELOPER_CENTER_REGISTRY_ENABLED"] = "false"
os.environ["OBSERVABILITY_ENABLED"] = "false"
os.environ["LOCAL_WORKER_ENABLED"] = "false"
os.environ["EVIDENCE_STORAGE_PATH"] = str(EVIDENCE_TMP)
os.environ["SECRET_KEY"] = "local-ai-p0-audit-only-" + "x" * 40

from fastapi.routing import APIRoute  # noqa: E402

from backend.main import app  # noqa: E402
from backend.db.base import Base  # noqa: E402

GENERATED_AT = datetime.now(timezone.utc).isoformat()
HEAD = git("rev-parse", "--short", "HEAD")
BRANCH = git("rev-parse", "--abbrev-ref", "HEAD")
DIRTY = [line for line in git("status", "--porcelain").splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# 1. 后端路由审计（FastAPI 运行时路由 + AST + OpenAPI schema）
# ---------------------------------------------------------------------------
AUTH_HINTS = (
    "require", "current_user", "get_current", "superuser", "admin", "observer",
    "device", "token", "scope", "permission", "guard",
)

_ast_cache: dict[Path, ast.Module] = {}
_src_cache: dict[Path, str] = {}
_func_cache: dict[Path, dict[str, dict]] = {}


def parse_file(path: Path) -> ast.Module:
    key = path.resolve()
    if key not in _ast_cache:
        txt = path.read_text(encoding="utf-8", errors="ignore")
        _src_cache[key] = txt
        try:
            _ast_cache[key] = ast.parse(txt)
        except Exception:
            _ast_cache[key] = ast.Module(body=[], type_ignores=[])
    return _ast_cache[key]


def functions_of(path: Path) -> dict[str, dict]:
    key = path.resolve()
    if key in _func_cache:
        return _func_cache[key]
    src = _src_cache.get(key) or path.read_text(encoding="utf-8", errors="ignore")
    _src_cache[key] = src
    tree = parse_file(path)
    result: dict[str, dict] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args] + [a.arg for a in node.args.kwonlyargs]
            calls: list[str] = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call):
                    fn = sub.func
                    if isinstance(fn, ast.Name):
                        calls.append(fn.id)
                    elif isinstance(fn, ast.Attribute):
                        calls.append(fn.attr)
            body = ast.get_source_segment(src, node) or ""
            result.setdefault(node.name, {
                "line": node.lineno,
                "args": args,
                "calls": sorted(set(calls)),
                "body": body,
            })
    _func_cache[key] = result
    return result


def join_route_path(prefix: str, path: str) -> str:
    if not prefix:
        return path or "/"
    return "/" + (prefix.strip("/") + "/" + path.strip("/")).strip("/")


def walk_routes(container, prefix: str = "", acc: list | None = None):
    """展开 include_router（含新版 FastAPI 的 _IncludedRouter），并拼接完整路径前缀。

    当前 FastAPI 版本里 original_router.routes 的子路由已带路由器自身 prefix，
    include_context.prefix 是挂载前缀（/api/v1 等），因此完整路径 = 累计前缀 + 子路由 path。
    """
    if acc is None:
        acc = []
    for route in getattr(container, "routes", []) or []:
        if isinstance(route, APIRoute):
            acc.append((join_route_path(prefix, route.path), route))
        elif hasattr(route, "original_router"):
            ctx = getattr(route, "include_context", None)
            inc = getattr(ctx, "prefix", "") or ""
            walk_routes(route.original_router, join_route_path(prefix, inc) if inc else prefix, acc)
        elif hasattr(route, "routes"):
            walk_routes(route, prefix, acc)
    return acc


def dep_names(dependant, acc: list | None = None, depth: int = 0) -> list[str]:
    if acc is None:
        acc = []
    if depth > 8:
        return acc
    for dep in getattr(dependant, "dependencies", []) or []:
        name = getattr(getattr(dep, "call", None), "__name__", None)
        if name:
            acc.append(name)
        dep_names(dep, acc, depth + 1)
    return acc


PERMISSION_RE = re.compile(r"\.require\(\s*[\"']([a-zA-Z0-9_.]+)[\"']")


def static_permissions(body: str, deps: list[str], calls: list[str]) -> tuple[list[str], str]:
    codes = sorted(set(PERMISSION_RE.findall(body)))
    callset = set(calls) | set(deps)
    if "require_superadmin" in callset or "get_current_superuser" in callset:
        codes.append("SUPERUSER")
    elif "get_current_admin_user" in code_safe(deps, calls):
        codes.append("ADMIN")
    if "get_authz" in callset and not codes:
        codes.append("AUTHZ_CONTEXT")
    if "get_current_user" in callset and not codes:
        codes.append("AUTHENTICATED")
    if any("worker" in d.lower() for d in deps):
        codes.append("WORKER_TOKEN")
    low = " ".join(deps).lower()
    if "superuser" in low:
        level = "superuser"
    elif any(k in set(codes) for k in ("SUPERUSER",)):
        level = "superuser"
    elif any(k in set(codes) for k in ("ADMIN",)) or "admin" in low:
        level = "admin"
    elif "worker_token" in [c.lower() for c in codes]:
        level = "worker_token"
    elif codes or any(h in low for h in AUTH_HINTS):
        level = "user"
    else:
        level = "public"
    return sorted(set(codes)), level


def code_safe(deps: list[str], calls: list[str]) -> set[str]:
    return set(deps) | set(calls)


def norm_backend_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path).replace("/api/v1", "", 1).rstrip("/") or "/"


def schema_name(node: dict | None) -> str | None:
    if not isinstance(node, dict):
        return None
    if "$ref" in node:
        return node["$ref"].split("/")[-1]
    if node.get("type") == "array":
        inner = schema_name(node.get("items"))
        return f"array[{inner}]" if inner else "array"
    if "anyOf" in node and node["anyOf"]:
        names = [schema_name(x) for x in node["anyOf"] if schema_name(x)]
        return "|".join(sorted(set(names))) or None
    return node.get("type")


openapi = app.openapi()
openapi_ops: dict[tuple[str, str], dict] = {}
for p, item in (openapi.get("paths") or {}).items():
    for method, op in item.items():
        if method.lower() in {"get", "post", "put", "patch", "delete"}:
            openapi_ops[(p, method.upper())] = op

backend_routes: list[dict] = []
for full_path, route in walk_routes(app):
    ep = route.endpoint
    mod = getattr(ep, "__module__", "") or ""
    src = getattr(sys.modules.get(mod), "__file__", "") or ""
    src_path = Path(src) if src else None
    facts = None
    if src_path and src_path.exists():
        facts = functions_of(src_path).get(ep.__name__)
    calls = facts["calls"] if facts else []
    deps = sorted(set(dep_names(route.dependant)))
    body = facts["body"] if facts else ""
    codes, level = static_permissions(body, deps, calls)
    db_access = "—"
    if facts and "db" in facts["args"]:
        if any(k in body for k in ("db.commit", "db.add", "db.delete", "db.flush")):
            db_access = "写"
        else:
            db_access = "读"
    methods = sorted(m for m in route.methods if m not in ("HEAD", "OPTIONS"))
    for method in methods:
        op = openapi_ops.get((full_path, method), {})
        req_schema = None
        rb = op.get("requestBody", {}).get("content", {}) if isinstance(op, dict) else {}
        for ctype in ("application/json", "multipart/form-data", "application/x-www-form-urlencoded"):
            if ctype in rb:
                req_schema = schema_name(rb[ctype].get("schema"))
                break
        responses = op.get("responses", {}) if isinstance(op, dict) else {}
        resp_schema = None
        for code in ("200", "201", "202", "204"):
            if code in responses:
                resp_schema = schema_name(responses[code].get("content", {}).get("application/json", {}).get("schema"))
                break
        backend_routes.append({
            "method": method,
            "path": full_path,
            "operation": f"{method} {full_path}",
            "name": ep.__name__,
            "file": rel(src_path) if src_path else mod,
            "line": facts["line"] if facts else None,
            "tags": list(route.tags or []),
            "auth_level_static": level,
            "permission_codes_static": codes,
            "deps": deps,
            "db_access_static": db_access,
            "request_schema": req_schema,
            "response_schema": resp_schema,
            "summary": (route.summary or (ep.__doc__ or "").strip().split("\n")[0]).strip()[:140],
            "frontend_callers": [],
        })
backend_routes.sort(key=lambda x: (x["path"], x["method"]))
backend_op_set = {(r["method"], r["path"]) for r in backend_routes}


# ---------------------------------------------------------------------------
# 2. 前端审计：路由 / 导航 / API 调用 / 页面-服务映射 / 静态/mock 线索
# ---------------------------------------------------------------------------
SRC = ROOT / "frontend" / "src"
router_text = (SRC / "router" / "index.tsx").read_text(encoding="utf-8")

lazy_map: dict[str, str] = {}
for m in re.finditer(r"const\s+(\w+)\s*=\s*lazy\(\(\)\s*=>\s*import\(\s*['\"]([^'\"]+)['\"]\s*\)\)", router_text):
    lazy_map[m.group(1)] = m.group(2)

frontend_routes: list[dict] = []
for m in re.finditer(r'<Route\s+(?:index\s+)?path="([^"]*)"\s+element=\{<(\w+)', router_text):
    path, comp = m.group(1), m.group(2)
    full = path if path.startswith("/") else "/" + path
    frontend_routes.append({
        "path": full,
        "component": comp,
        "module": lazy_map.get(comp),
        "catch_all": path == "*",
    })

# 导航
nav_text = (SRC / "config" / "navigation.tsx").read_text(encoding="utf-8")
nav_items: list[dict] = []
for block in re.finditer(r"\{\s*key:\s*'([^']+)',\s*path:\s*'([^']+)',([\s\S]*?)\n  \}", nav_text):
    key, path, rest = block.group(1), block.group(2), block.group(3)
    get = lambda pat: (re.search(pat, rest) or [None, ""])[1] if re.search(pat, rest) else ""
    nav_items.append({
        "key": key,
        "path": path,
        "label_en": get(r"labelEn:\s*'([^']*)'"),
        "label_zh": get(r"labelZh:\s*'([^']*)'"),
        "group": get(r"group:\s*'([^']*)'"),
        "sub": get(r"sub:\s*'([^']*)'"),
        "description": get(r"description:\s*'([^']*)'"),
        "preview": bool(re.search(r"preview:\s*true", rest)),
    })

# API 调用提取（全部 frontend/src 下 ts/tsx，排除测试）
def parse_js_literal(src: str, idx: int) -> tuple[str, int]:
    """从引号位置解析 JS 字符串/模板字面量（支持嵌套反引号与 ${...}）。"""
    quote = src[idx]
    i = idx + 1
    out: list[str] = []
    if quote in "'\"":
        while i < len(src):
            ch = src[i]
            if ch == "\\":
                out.append(src[i:i + 2])
                i += 2
                continue
            if ch == quote:
                return "".join(out), i + 1
            out.append(ch)
            i += 1
        return "".join(out), i
    while i < len(src):
        ch = src[i]
        if ch == "\\":
            out.append(src[i:i + 2])
            i += 2
            continue
        if ch == "$" and i + 1 < len(src) and src[i + 1] == "{":
            j = i + 2
            depth = 1
            sub: list[str] = []
            while j < len(src) and depth > 0:
                c = src[j]
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                if c in "'\"`":
                    _, j2 = parse_js_literal(src, j)
                    sub.append(src[j:j2])
                    j = j2
                    continue
                if depth > 0:
                    sub.append(c)
                j += 1
            out.append("${" + "".join(sub) + "}")
            i = j
            continue
        if ch == "`":
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    return "".join(out), i


def normalize_api_template(raw: str) -> str:
    """把模板路径归一化为 FastAPI 路径形状：/workflows/${ref} -> /workflows/{}。"""
    parts: list[tuple[str, str]] = []
    i = 0
    lit = []
    while i < len(raw):
        if raw.startswith("${", i):
            if lit:
                parts.append(("lit", "".join(lit)))
                lit = []
            j = i + 2
            depth = 1
            while j < len(raw) and depth > 0:
                if raw[j] == "{":
                    depth += 1
                elif raw[j] == "}":
                    depth -= 1
                j += 1
            parts.append(("expr", raw[i:j]))
            i = j
        else:
            lit.append(raw[i])
            i += 1
    if lit:
        parts.append(("lit", "".join(lit)))
    out: list[str] = []
    for kind, val in parts:
        if kind == "lit":
            if "?" in val:
                out.append(val.split("?", 1)[0])
                break
            out.append(val)
        else:
            prev = "".join(out)
            if prev.endswith("/"):
                out.append("{}")
    norm = "".join(out).rstrip("/")
    norm = re.sub(r"/{2,}", "/", norm)
    return norm or "/"


frontend_calls: list[dict] = []
for f in sorted(list(SRC.rglob("*.ts")) + list(SRC.rglob("*.tsx"))):
    if "test" in f.parts or f.name.endswith(".test.ts") or f.name.endswith(".test.tsx"):
        continue
    txt = f.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r"\bapiRequest\b", txt):
        pos = m.end()
        while pos < len(txt) and txt[pos].isspace():
            pos += 1
        if pos < len(txt) and txt[pos] == "<":
            depth = 0
            while pos < len(txt):
                if txt[pos] == "<":
                    depth += 1
                elif txt[pos] == ">":
                    depth -= 1
                    if depth == 0:
                        pos += 1
                        break
                pos += 1
            while pos < len(txt) and txt[pos].isspace():
                pos += 1
        if pos >= len(txt) or txt[pos] != "(":
            continue
        pos += 1
        while pos < len(txt) and txt[pos].isspace():
            pos += 1
        if pos >= len(txt) or txt[pos] not in "'\"`":
            continue
        raw, end = parse_js_literal(txt, pos)
        # 只截取本次 apiRequest(...) 调用内的文本，避免把下一个调用的 method 误算到本次
        depth = 1
        scan = end
        while scan < len(txt) and depth > 0:
            ch = txt[scan]
            if ch in "'\"`":
                _, scan = parse_js_literal(txt, scan)
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            scan += 1
        call_tail = txt[end:scan]
        mm = re.search(r"method:\s*['\"](\w+)['\"]", call_tail)
        method = (mm.group(1) if mm else "GET").upper()
        line_no = txt[: m.start()].count("\n") + 1
        frontend_calls.append({
            "file": rel(f),
            "line": line_no,
            "method": method,
            "raw": raw,
            "norm": normalize_api_template(raw),
        })

frontend_index: dict[tuple[str, str], list[str]] = defaultdict(list)
for c in frontend_calls:
    frontend_index[(c["method"], c["norm"])].append(c["file"])

variant_keys = {(r["method"], norm_backend_path(r["path"])) for r in backend_routes}
variant_keys |= {(m, p.rstrip("/") + "/") for m, p in list(variant_keys)}
matched_front_calls = 0
for c in frontend_calls:
    if (c["method"], c["norm"]) in variant_keys or (c["method"], c["norm"].rstrip("/") + "/") in variant_keys:
        matched_front_calls += 1

backend_methods_by_norm: dict[str, set[str]] = defaultdict(set)
for r in backend_routes:
    backend_methods_by_norm[norm_backend_path(r["path"])].add(r["method"])

unmatched_calls: list[dict] = []
method_mismatches: list[dict] = []
for c in frontend_calls:
    key = (c["method"], c["norm"])
    alt = (c["method"], c["norm"].rstrip("/") + "/")
    if key in variant_keys or alt in variant_keys:
        continue
    available = sorted(backend_methods_by_norm.get(c["norm"], set()))
    item = {
        "file": c["file"], "line": c["line"], "method": c["method"], "norm": c["norm"], "raw": c["raw"],
        "backend_methods_on_same_path": available,
    }
    if available:
        method_mismatches.append(item)
    else:
        unmatched_calls.append(item)

for r in backend_routes:
    nb = norm_backend_path(r["path"])
    for key in ((r["method"], nb), (r["method"], nb + "/")):
        for h in frontend_index.get(key, []):
            if h not in r["frontend_callers"]:
                r["frontend_callers"].append(h)

service_files = {
    p.stem: p for p in (SRC / "services").glob("*.ts")
    if not p.name.endswith(".test.ts") and not p.name.endswith(".spec.ts")
}

# 页面 -> 服务/上下文/组件 -> API 调用（按相对 import 递归解析，最多 3 跳）
import posixpath
src_rel_files = {rel(p) for p in list(SRC.rglob("*.ts")) + list(SRC.rglob("*.tsx"))}
calls_by_file: dict[str, list[dict]] = defaultdict(list)
for c in frontend_calls:
    calls_by_file[c["file"]].append(c)
import_re = re.compile(r"from\s+['\"]([^'\"]+)['\"]")
ALLOWED_TRANSITIVE_DIRS = {"services", "contexts", "components", "utils", "hooks"}


def resolve_relative_import(from_rel: str, spec: str) -> str | None:
    if not spec.startswith("."):
        return None
    base = posixpath.normpath(posixpath.join(posixpath.dirname(from_rel), spec))
    for cand in (base + ".ts", base + ".tsx", base + "/index.ts", base + "/index.tsx"):
        if cand in src_rel_files:
            return cand
    return None


def collect_page_calls(page_rel: str, max_depth: int = 3) -> list[dict]:
    queue: list[tuple[str, int]] = [(page_rel, 0)]
    visited: set[str] = set()
    collected: list[dict] = []
    while queue:
        current, depth = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        collected.extend(calls_by_file.get(current, []))
        if depth >= max_depth:
            continue
        try:
            text = (ROOT / current).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for spec in import_re.findall(text):
            target = resolve_relative_import(current, spec)
            if not target:
                continue
            parts = target.split("/")
            if len(parts) < 4 or parts[2] not in ALLOWED_TRANSITIVE_DIRS and parts[2] != "pages":
                continue
            queue.append((target, depth + 1))
    return collected


pages: list[dict] = []
for p in sorted((SRC / "pages").glob("*.tsx")):
    txt = p.read_text(encoding="utf-8", errors="ignore")
    imported = sorted(set(re.findall(r"from\s+['\"]\.\./services/([A-Za-z0-9_]+)['\"]", txt)))
    imported_contexts = sorted(set(re.findall(r"from\s+['\"]\.\./contexts/([A-Za-z0-9_]+)['\"]", txt)))
    imported_components = sorted(set(re.findall(r"from\s+['\"]\.\./components/([A-Za-z0-9_]+)['\"]", txt)))
    direct_calls = [c for c in frontend_calls if c["file"] == rel(p)]
    via_services = [c for c in collect_page_calls(rel(p)) if c["file"] != rel(p)]
    all_calls = direct_calls + via_services
    mock_markers = sorted(set(re.findall(
        r"仅界面预览|演示数据|模拟数据|假数据|占位|mock|Mock|MOCK|TODO|未实现|未接入|未构建|未回传|not_implemented|NotImplemented",
        txt,
    )))
    pages.append({
        "file": rel(p),
        "name": p.stem,
        "lines": txt.count("\n") + 1,
        "imported_services": imported,
        "direct_api_calls": len(direct_calls),
        "api_calls_via_services": len(via_services),
        "api_endpoints": sorted({f"{c['method']} {c['norm']}" for c in all_calls}),
        "mock_or_preview_markers": mock_markers,
    })

page_names = {p["name"] for p in pages}
router_components = {r["component"] for r in frontend_routes}
router_modules = {r["module"] for r in frontend_routes if r["module"]}

# 未被引用的页面 / 组件 / 服务
all_src_text = {f: f.read_text(encoding="utf-8", errors="ignore") for f in list(SRC.rglob("*.ts")) + list(SRC.rglob("*.tsx"))}


def referenced_elsewhere(module_stem: str, own_rel: str) -> bool:
    for f, t in all_src_text.items():
        if rel(f) == own_rel:
            continue
        if re.search(rf"['\"][^'\"]*/{re.escape(module_stem)}['\"]", t):
            return True
    return False


unused_pages = [
    rel(p) for p in sorted((SRC / "pages").glob("*.tsx"))
    if p.stem not in router_components and not referenced_elsewhere(p.stem, rel(p))
]
unused_components = [
    rel(p) for p in sorted((SRC / "components").glob("*.tsx"))
    if not referenced_elsewhere(p.stem, rel(p))
]
unused_services = [
    rel(p) for p in sorted(service_files.values())
    if not referenced_elsewhere(p.stem, rel(p))
]

frontend_test_files = sorted(rel(p) for p in (SRC / "test").glob("*") if p.is_file())
frontend_test_cases = 0
for f in (SRC / "test").glob("*.test.ts*"):
    txt = f.read_text(encoding="utf-8", errors="ignore")
    frontend_test_cases += len(re.findall(r"\b(it|test)\s*\(", txt))

frontend_inventory = {
    "generated_at": GENERATED_AT,
    "git_head": HEAD,
    "route_count": len(frontend_routes),
    "routes": frontend_routes,
    "nav_count": len(nav_items),
    "nav_items": nav_items,
    "nav_preview_count": sum(1 for n in nav_items if n["preview"]),
    "api_call_count": len(frontend_calls),
    "api_calls_matched_backend": matched_front_calls,
    "api_calls_method_mismatch": method_mismatches,
    "api_calls_path_not_found": unmatched_calls,
    "calls_by_method": dict(sorted(Counter(c["method"] for c in frontend_calls).items())),
    "pages": pages,
    "page_count": len(pages),
    "pages_without_backend_call": [p["file"] for p in pages if not p["api_endpoints"]],
    "pages_with_mock_or_preview_markers": [
        {"file": p["file"], "markers": p["mock_or_preview_markers"]}
        for p in pages if p["mock_or_preview_markers"]
    ],
    "unused_pages": unused_pages,
    "unused_components": unused_components,
    "unused_services": unused_services,
    "frontend_test_files": frontend_test_files,
    "frontend_test_case_count": frontend_test_cases,
    "service_count": len(service_files),
}

backend_inventory = {
    "generated_at": GENERATED_AT,
    "git_head": HEAD,
    "operation_count": len(backend_routes),
    "unique_path_count": len({r["path"] for r in backend_routes}),
    "by_method": dict(sorted(Counter(r["method"] for r in backend_routes).items())),
    "by_auth_level_static": dict(sorted(Counter(r["auth_level_static"] for r in backend_routes).items())),
    "by_db_access_static": dict(sorted(Counter(r["db_access_static"] for r in backend_routes).items())),
    "by_module_file": dict(sorted(Counter(r["file"] for r in backend_routes).items())),
    "routes_with_frontend_caller": sum(1 for r in backend_routes if r["frontend_callers"]),
    "routes_without_frontend_caller": sum(1 for r in backend_routes if not r["frontend_callers"]),
    "routes": backend_routes,
    "openapi_operation_count": len(openapi_ops),
    "openapi_path_count": len(openapi.get("paths") or {}),
}
write_json("local_ai_p0_backend_inventory.json", backend_inventory)
write_json("local_ai_p0_frontend_inventory.json", frontend_inventory)


# ---------------------------------------------------------------------------
# 3. 数据库审计（针对临时副本）：实际表结构 / ORM 差异 / 迁移链 / 根目录裸 SQL
# ---------------------------------------------------------------------------
def inspect_database(copy_path: Path) -> dict:
    con = sqlite3.connect(str(copy_path))
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    tables = [
        r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    table_columns: dict[str, list[str]] = {}
    table_counts: dict[str, int] = {}
    table_indexes: dict[str, list[dict]] = {}
    table_fks: dict[str, list[dict]] = {}
    for t in tables:
        cols = [r["name"] for r in cur.execute(f'PRAGMA table_info("{t}")')]
        table_columns[t] = cols
        table_counts[t] = int(cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])
        idx = []
        for r in cur.execute(f'PRAGMA index_list("{t}")'):
            try:
                idx_cols = [c["name"] for c in cur.execute(f'PRAGMA index_info("{r["name"]}")')]
            except Exception:
                idx_cols = []
            idx.append({"name": r["name"], "unique": bool(r["unique"]), "origin": r["origin"], "columns": idx_cols})
        table_indexes[t] = idx
        table_fks[t] = [
            {"from": r["from"], "table": r["table"], "to": r["to"]}
            for r in cur.execute(f'PRAGMA foreign_key_list("{t}")')
        ]

    revision_row = cur.execute("SELECT version_num FROM alembic_version").fetchone()
    db_revision = revision_row[0] if revision_row else None

    def group_count(table: str, column: str) -> dict:
        if table not in table_columns or column not in table_columns[table]:
            return {}
        try:
            rows = cur.execute(f'SELECT "{column}", COUNT(*) FROM "{table}" GROUP BY "{column}"').fetchall()
            return {str(r[0]): int(r[1]) for r in rows}
        except Exception:
            return {}

    facts = {
        "revision": db_revision,
        "table_count": len(tables),
        "table_columns": table_columns,
        "actual_table_columns": table_columns,
        "table_indexes": table_indexes,
        "table_fks": table_fks,
        "table_counts": table_counts,
        "attack_tools_by_lifecycle_state": group_count("attack_tools", "lifecycle_state"),
        "attack_tools_by_status": group_count("attack_tools", "status"),
        "capability_catalog_by_status": group_count("capability_catalog", "status"),
        "users_count": table_counts.get("users"),
        "roles_count": table_counts.get("roles"),
        "permissions_count": table_counts.get("permissions"),
        "role_permissions_count": table_counts.get("role_permissions"),
        "project_memberships_count": table_counts.get("project_memberships"),
        "workflow_tables": {
            t: table_counts.get(t) for t in tables if t.startswith("workflow_") or t.startswith("execution_")
        },
    }
    con.close()
    return facts


db_facts_inspect = inspect_database(DB_COPY)

# ORM 模型 vs 实际表
orm_tables: dict[str, dict] = {}
for mapper in Base.registry.mappers:
    cls = mapper.class_
    table = mapper.local_table
    orm_tables[table.name] = {
        "model": cls.__name__,
        "columns": [c.name for c in table.columns],
    }

actual_tables = set(db_facts_inspect["table_columns"])
model_tables = set(orm_tables)
missing_in_db = sorted(model_tables - actual_tables)
extra_in_db = sorted(actual_tables - model_tables - {"alembic_version"})
column_mismatches: list[dict] = []
for t in sorted(model_tables & actual_tables):
    model_cols = set(orm_tables[t]["columns"])
    actual_cols = set(db_facts_inspect["table_columns"][t])
    if model_cols != actual_cols:
        column_mismatches.append({
            "table": t,
            "model": orm_tables[t]["model"],
            "only_in_model": sorted(model_cols - actual_cols),
            "only_in_db": sorted(actual_cols - model_cols),
        })

# 迁移链
versions_dir = ROOT / "backend" / "alembic" / "versions"
migrations: list[dict] = []
parse_errors: list[str] = []
for f in sorted(versions_dir.glob("*.py")):
    txt = f.read_text(encoding="utf-8", errors="ignore")
    rev_m = re.search(r"^revision(?:\s*:[^=]+)?\s*=\s*[\"']([^\"']+)[\"']", txt, re.M)
    down_m = re.search(r"^down_revision(?:\s*:[^=]+)?\s*=\s*([\s\S]{0,200}?)(?:\n[a-zA-Z_#])", txt, re.M)
    if not rev_m or not down_m:
        parse_errors.append(rel(f))
        continue
    raw_down = down_m.group(1).strip()
    try:
        down_val = ast.literal_eval(raw_down)
    except Exception:
        parse_errors.append(f"{rel(f)}:down={raw_down[:80]!r}")
        continue
    migrations.append({
        "file": rel(f),
        "revision": rev_m.group(1),
        "down_revision": down_val,
        "is_merge": isinstance(down_val, (list, tuple)),
    })

rev_map = {m["revision"]: m for m in migrations}
down_refs = set()
for m in migrations:
    d = m["down_revision"]
    if isinstance(d, (list, tuple)):
        down_refs.update(d)
    elif d:
        down_refs.add(d)
heads = sorted(set(rev_map) - down_refs)
roots = sorted(r for r, m in rev_map.items() if m["down_revision"] is None)
broken_links = sorted(
    d for r, m in rev_map.items()
    for d in ([m["down_revision"]] if isinstance(m["down_revision"], str) else (m["down_revision"] or []))
    if d and d not in rev_map
)

chain: list[dict] = []
cursor = heads[0] if len(heads) == 1 else None
visited: set[str] = set()
while cursor and cursor in rev_map and cursor not in visited:
    visited.add(cursor)
    m = rev_map[cursor]
    chain.append({"revision": m["revision"], "down_revision": m["down_revision"], "file": m["file"]})
    down = m["down_revision"]
    cursor = down if isinstance(down, str) else None
chain.reverse()

root_sql_dir = ROOT / "migrations"
root_sql: list[dict] = []
if root_sql_dir.exists():
    for f in sorted(root_sql_dir.glob("*.sql")):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        names = re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?([A-Za-z0-9_]+)", txt, re.I)
        root_sql.append({
            "file": rel(f),
            "tables_declared": names,
            "tables_present_in_db": [n for n in names if n in actual_tables],
        })

database_inventory = {
    "generated_at": GENERATED_AT,
    "source_db": rel(DB_PATH),
    "audited_copy": "temporary sqlite backup copy (deleted after run)",
    "revision": db_facts_inspect["revision"],
    "orm_table_count": len(model_tables),
    "actual_table_count": len(actual_tables),
    "actual_tables": sorted(actual_tables),
    "orm_models": orm_tables,
    "model_tables_missing_in_db": missing_in_db,
    "db_tables_without_orm_model": extra_in_db,
    "column_mismatches": column_mismatches,
    "actual_table_columns": db_facts_inspect["actual_table_columns"],
    "table_counts": db_facts_inspect["table_counts"],
    "table_indexes": db_facts_inspect["table_indexes"],
    "table_fks": db_facts_inspect["table_fks"],
    "migration_chain": {
        "file_count": len(migrations),
        "heads": heads,
        "roots": roots,
        "broken_links": broken_links,
        "parse_errors": parse_errors,
        "db_revision": db_facts_inspect["revision"],
        "db_matches_head": len(heads) == 1 and db_facts_inspect["revision"] == heads[0],
        "is_linear": len(heads) == 1 and len(roots) == 1 and len(chain) == len(migrations),
        "chain_from_root_to_head": chain,
    },
    "domain_facts": {
        "attack_tools_by_lifecycle_state": db_facts_inspect["attack_tools_by_lifecycle_state"],
        "attack_tools_by_status": db_facts_inspect["attack_tools_by_status"],
        "capability_catalog_by_status": db_facts_inspect["capability_catalog_by_status"],
        "users_count": db_facts_inspect["users_count"],
        "roles_count": db_facts_inspect["roles_count"],
        "permissions_count": db_facts_inspect["permissions_count"],
        "role_permissions_count": db_facts_inspect["role_permissions_count"],
        "project_memberships_count": db_facts_inspect["project_memberships_count"],
        "workflow_and_execution_tables": db_facts_inspect["workflow_tables"],
    },
    "legacy_root_sql_migrations": root_sql,
}
write_json("local_ai_p0_database_inventory.json", database_inventory)


# ---------------------------------------------------------------------------
# 4. 仓库卫生与凭据审计（只记录路径/位置/风险，不复制任何密文）
# ---------------------------------------------------------------------------
tracked_raw = subprocess.run(
    ["git", "-c", "core.quotepath=false", "ls-files", "-z"],
    cwd=str(ROOT), capture_output=True,
).stdout
tracked = [p for p in tracked_raw.decode("utf-8", "replace").split("\0") if p]

top_counts = Counter(p.split("/")[0] if "/" in p else "<root>" for p in tracked)

def categorize_tracked(paths: list[str]) -> dict:
    groups = {
        "node_modules": [p for p in paths if "/node_modules/" in p or p.endswith("/node_modules")],
        "build_dist": [p for p in paths if re.search(r"/(dist|build|out|\.next|\.vite)/", "/" + p)],
        "virtualenv": [p for p in paths if re.search(r"/(\.?venv|env)/", "/" + p)],
        "database_files": [p for p in paths if re.search(r"\.(db|sqlite3?)(-wal|-shm)?$", p)],
        "log_files": [p for p in paths if re.search(r"\.log(-\d+)?$", p)],
        "python_cache": [p for p in paths if "__pycache__" in p or p.endswith((".pyc", ".pyo"))],
        "editor_state": [p for p in paths if p.startswith((".pytest_cache/", ".vscode/", ".idea/")) or p.endswith(".tsbuildinfo")],
        "secret_like_names": [
            p for p in paths
            if "/node_modules/" not in p and "/dist/" not in p and not p.endswith(".env.example")
            and re.search(r"(?i)(^|/)(\.env($|\.)|[^/]*(token|secret|credential|passwd|password|session)[^/]*\.(txt|json|ya?ml|env|ini)|id_rsa|.*\.(pem|key|p12|pfx))$", p)
        ],
        "root_legacy_files": [
            p for p in paths
            if "/" not in p and p not in {".gitignore", ".gitattributes", "README.md", "LICENSE", "pytest.ini"}
        ],
    }
    return {
        k: {"count": len(v), "examples": v[:10]}
        for k, v in groups.items()
    }

large_tracked = []
for p in tracked:
    fp = ROOT / p
    try:
        size = fp.stat().st_size
    except Exception:
        continue
    if size >= 500_000:
        large_tracked.append({"path": p, "size_bytes": size})
large_tracked.sort(key=lambda x: -x["size_bytes"])

SECRET_PATTERNS = [
    ("jwt", "high", re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("private_key", "high", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws_access_key", "high", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github_token", "high", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("sk_token", "high", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("secret_assignment", "medium", re.compile(
        r"(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token)\b\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']"
    )),
]
SKIP_PREFIXES = ("development-monitor/frontend/node_modules/", "development-monitor/frontend/dist/")
SKIP_SUFFIXES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", ".tsbuildinfo")
secret_hits: list[dict] = []
files_scanned = 0
for p in tracked:
    if p.startswith(SKIP_PREFIXES) or p.endswith(SKIP_SUFFIXES):
        continue
    fp = ROOT / p
    try:
        if not fp.is_file() or fp.stat().st_size > 1_500_000:
            continue
        data = fp.read_bytes()
    except Exception:
        continue
    if b"\x00" in data:
        continue
    txt = data.decode("utf-8", "ignore")
    files_scanned += 1
    for line_no, line in enumerate(txt.splitlines(), 1):
        for name, risk, pat in SECRET_PATTERNS:
            if pat.search(line):
                secret_hits.append({
                    "path": p,
                    "line": line_no,
                    "category": name,
                    "risk": risk,
                    "in_test_path": "/tests/" in f"/{p}" or p.endswith(("_test.py", ".test.ts", ".test.tsx")),
                })
                break

# 文件名可疑且内容形态确认（不输出内容）
secret_file_shapes = []
for p in tracked:
    if "/node_modules/" in p or "/dist/" in p:
        continue
    if re.search(r"(?i)(^|/)(p\d+[a-z]?_(token|session)|[^/]*(token|session)[^/]*\.(txt|json))$", p):
        fp = ROOT / p
        try:
            txt = fp.read_text(encoding="utf-8", errors="ignore").strip()
        except Exception:
            continue
        secret_file_shapes.append({
            "path": p,
            "size": len(txt),
            "looks_like_jwt": txt.count(".") == 2 and txt.startswith("eyJ"),
            "json_keys": sorted(re.findall(r'"([a-zA-Z_]+)"\s*:', txt))[:12] if txt.startswith("{") else [],
        })


def dir_stats(path: Path) -> dict:
    if not path.exists():
        return {"exists": False}
    files = 0
    size = 0
    for root_dir, _dirs, names in os.walk(path):
        for n in names:
            files += 1
            try:
                size += (Path(root_dir) / n).stat().st_size
            except Exception:
                pass
    return {"exists": True, "files": files, "size_mb": round(size / 1024 / 1024, 2)}


root_logs = sorted(ROOT.glob("*.log"))
root_db_backups = sorted(ROOT.glob("test_database.db.bak-*"))
runtime_artifacts = {
    "root_database": {
        "path": "test_database.db",
        "exists": DB_PATH.exists(),
        "size_mb": round(DB_PATH.stat().st_size / 1024 / 1024, 2) if DB_PATH.exists() else 0,
    },
    "root_database_backups": {
        "count": len(root_db_backups),
        "size_mb": round(sum(p.stat().st_size for p in root_db_backups) / 1024 / 1024, 2),
        "example": root_db_backups[-1].name if root_db_backups else None,
    },
    "root_log_files": {
        "count": len(root_logs),
        "size_mb": round(sum(p.stat().st_size for p in root_logs) / 1024 / 1024, 2),
    },
    "backend_venv": dir_stats(ROOT / "backend" / "venv"),
    "frontend_node_modules": dir_stats(ROOT / "frontend" / "node_modules"),
    "frontend_dist": dir_stats(ROOT / "frontend" / "dist"),
    "development_monitor_node_modules": dir_stats(ROOT / "development-monitor" / "frontend" / "node_modules"),
    "development_monitor_venv": dir_stats(ROOT / "development-monitor" / ".venv"),
    "development_monitor_pytest_cache": dir_stats(ROOT / "development-monitor" / ".pytest_cache"),
    "var_dir": dir_stats(ROOT / "var"),
    "evidence_dir": dir_stats(ROOT / "evidence"),
    "root_pytest_cache": dir_stats(ROOT / ".pytest_cache"),
    "backend_env_exists": (ROOT / "backend" / ".env").exists(),
    "root_env_exists": (ROOT / ".env").exists(),
}

ignore_text = (ROOT / ".gitignore").read_text(encoding="utf-8", errors="ignore")
hygiene = {
    "generated_at": GENERATED_AT,
    "git": {"head": HEAD, "branch": BRANCH, "dirty_entries": len(DIRTY), "dirty_sample": DIRTY[:20]},
    "tracked_total": len(tracked),
    "tracked_by_top_level": dict(sorted(top_counts.items(), key=lambda kv: -kv[1])),
    "tracked_categories": categorize_tracked(tracked),
    "large_tracked_files": large_tracked[:30],
    "secret_scan": {
        "files_scanned": files_scanned,
        "hits": secret_hits[:300],
        "hit_count": len(secret_hits),
        "high_risk_hit_count": sum(1 for h in secret_hits if h["risk"] == "high"),
    },
    "secret_like_tracked_files_shape": secret_file_shapes,
    "runtime_artifacts": runtime_artifacts,
    "gitignore_notes": {
        "ignores_frontend_node_modules": "frontend/node_modules/" in ignore_text,
        "ignores_development_monitor_node_modules": "development-monitor" in ignore_text and "node_modules" in ignore_text,
        "ignores_db": "*.db" in ignore_text,
        "ignores_logs": "*.log" in ignore_text,
    },
}
write_json("local_ai_p0_repo_hygiene.json", hygiene)


# ---------------------------------------------------------------------------
# 5. 代码规模 / 测试 / 脚本清单
# ---------------------------------------------------------------------------
def code_stats(base: Path, suffixes: tuple[str, ...], exclude_parts: set[str]) -> dict:
    if not base.exists():
        return {"exists": False, "files": 0, "lines": 0}
    files = 0
    lines = 0
    for f in base.rglob("*"):
        if not f.is_file() or f.suffix not in suffixes:
            continue
        if any(part in exclude_parts for part in f.parts):
            continue
        files += 1
        try:
            lines += sum(1 for _ in f.open("r", encoding="utf-8", errors="ignore"))
        except Exception:
            pass
    return {"exists": True, "files": files, "lines": lines}


def count_py_tests(base: Path) -> dict:
    files = 0
    cases = 0
    if not base.exists():
        return {"files": 0, "cases": 0}
    for f in base.rglob("test_*.py"):
        files += 1
        try:
            tree = ast.parse(f.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                cases += 1
    return {"files": files, "cases": cases}


def first_doc_line(f: Path) -> str:
    try:
        txt = f.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    if f.suffix == ".py":
        try:
            tree = ast.parse(txt)
            return (ast.get_docstring(tree) or "").strip().splitlines()[0][:120]
        except Exception:
            pass
    for line in txt.splitlines():
        s = line.strip().lstrip("#/").strip()
        if s:
            return s[:120]
    return ""


script_entries = []
for base in [ROOT / "scripts", ROOT / "backend" / "scripts", ROOT / "worker-agent" / "scripts"]:
    if not base.exists():
        continue
    for f in sorted(base.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            script_entries.append({
                "path": rel(f),
                "size": f.stat().st_size,
                "summary": first_doc_line(f),
            })

dev_monitor_tests = count_py_tests(ROOT / "development-monitor" / "tests")

metrics = {
    "generated_at": GENERATED_AT,
    "git_head": HEAD,
    "backend_py": code_stats(ROOT / "backend", (".py",), {"venv", "__pycache__"}),
    "frontend_src": code_stats(SRC, (".ts", ".tsx", ".css"), set()),
    "worker_agent": code_stats(ROOT / "worker-agent", (".py",), {"__pycache__"}),
    "scripts_dir": code_stats(ROOT / "scripts", (".py", ".ps1", ".sh"), {"__pycache__"}),
    "development_monitor": code_stats(
        ROOT / "development-monitor", (".py", ".ts", ".tsx"),
        {"node_modules", ".venv", "dist", "__pycache__", ".pytest_cache"},
    ),
    "uda_manager": code_stats(ROOT / "UDA-Manager", (".py", ".ts", ".tsx", ".js", ".vue"), {"node_modules", "venv", "dist"}),
    "backend_tests": count_py_tests(ROOT / "backend" / "tests"),
    "development_monitor_tests": dev_monitor_tests,
    "frontend_tests": {"files": len(frontend_test_files), "cases": frontend_test_cases},
    "scripts_inventory": script_entries,
    "api_v1_files": len(list((ROOT / "backend" / "api" / "v1").glob("*.py"))),
    "service_files": len(list((ROOT / "backend" / "services").rglob("*.py"))),
    "alembic_migration_files": len(migrations),
    "frontend_page_files": len(list((SRC / "pages").glob("*.tsx"))),
    "frontend_service_files": len(service_files),
}
write_json("local_ai_p0_codebase_metrics.json", metrics)


# ---------------------------------------------------------------------------
# 6. 汇总
# ---------------------------------------------------------------------------
summary = {
    "generated_at": GENERATED_AT,
    "task": "TASK-LOCAL-AI-P0-001",
    "git": {"head": HEAD, "branch": BRANCH, "dirty_entries": len(DIRTY)},
    "backend": {
        "operations": backend_inventory["operation_count"],
        "unique_paths": backend_inventory["unique_path_count"],
        "by_auth_level_static": backend_inventory["by_auth_level_static"],
        "routes_with_frontend_caller": backend_inventory["routes_with_frontend_caller"],
        "routes_without_frontend_caller": backend_inventory["routes_without_frontend_caller"],
    },
    "frontend": {
        "routes": frontend_inventory["route_count"],
        "nav_items": frontend_inventory["nav_count"],
        "nav_preview_items": frontend_inventory["nav_preview_count"],
        "pages": frontend_inventory["page_count"],
        "pages_without_backend_call": len(frontend_inventory["pages_without_backend_call"]),
        "api_calls": frontend_inventory["api_call_count"],
        "api_calls_matched_backend": frontend_inventory["api_calls_matched_backend"],
        "unused_pages": frontend_inventory["unused_pages"],
        "unused_components": frontend_inventory["unused_components"],
        "unused_services": frontend_inventory["unused_services"],
    },
    "database": {
        "revision": database_inventory["revision"],
        "actual_tables": database_inventory["actual_table_count"],
        "orm_tables": database_inventory["orm_table_count"],
        "migration_files": database_inventory["migration_chain"]["file_count"],
        "chain_linear": database_inventory["migration_chain"]["is_linear"],
        "db_matches_head": database_inventory["migration_chain"]["db_matches_head"],
        "missing_in_db": database_inventory["model_tables_missing_in_db"],
        "extra_in_db": database_inventory["db_tables_without_orm_model"],
        "column_mismatches": len(database_inventory["column_mismatches"]),
    },
    "hygiene": {
        "tracked_total": hygiene["tracked_total"],
        "tracked_node_modules": hygiene["tracked_categories"]["node_modules"]["count"],
        "tracked_build_dist": hygiene["tracked_categories"]["build_dist"]["count"],
        "tracked_secret_like_names": hygiene["tracked_categories"]["secret_like_names"]["examples"],
        "secret_hits_total": hygiene["secret_scan"]["hit_count"],
        "secret_hits_high": hygiene["secret_scan"]["high_risk_hit_count"],
        "root_database_backups": runtime_artifacts["root_database_backups"]["count"],
        "root_log_files": runtime_artifacts["root_log_files"]["count"],
    },
    "evidence_files": sorted(
        p.name for p in OUT_DIR.glob("local_ai_p0_*.json")
    ) if OUT_DIR.exists() else [],
}
write_json("local_ai_p0_summary.json", summary)
print(json.dumps(summary, ensure_ascii=False, indent=1))

# 清理临时副本（业务库从未被写入）
try:
    shutil.rmtree(TMP_ROOT, ignore_errors=True)
except Exception:
    pass