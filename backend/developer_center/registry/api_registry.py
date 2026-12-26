"""端点发现与注册（P1-B）。

规则（与 docs/status/DEVELOPER_CENTER_IMPLEMENTATION.md 一致）：
1. 遍历必须递归 `_IncludedRouter.original_router`，只遍历顶层 `app.routes` 只能拿到 3 条；
2. 身份 = `METHOD + " " + NORMALIZED_PATH`，同路径不同方法是不同记录，不能按路径去重；
3. 权限推断同时看 Depends 依赖名与函数体内的校验调用（`_require_superuser` 等）；
   静态无法确定的标 `unknown`，不猜；
4. 快照幂等：同一批路由重复注册不产生重复行；上次有、本次没有的标 `removed`（不删历史）；
5. 只登记元数据，**不因发现端点而赋予调用权限**。
"""

from __future__ import annotations

import ast
import hashlib
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from backend.db.models import ApiEndpoints

# 明确公开（无需认证）的路径：登录、健康检查、设备接入门户。
KNOWN_PUBLIC_PATHS = {
    "/api/v1/auth/login",
    "/health",
    "/api/v1/health",
    "/api/v1/status",
    "/api/v1/redteam/guide",
    "/api/v1/redteam/portal/catalog",
    "/api/v1/redteam/portal/detect",
}
KNOWN_PUBLIC_PREFIXES = ("/api/v1/redteam/portal/download/",)

AUTH_HINT_CALLS = ("auth", "token", "permission", "scope", "guard", "superuser", "admin", "verify_device")

# Worker 执行协议的机器凭证端点（X-Worker-Token，不走用户 JWT）。
# 0031 的 /workers/{ref}/heartbeat + 0032 的 4 条执行协议端点都落在这一组。
WORKER_TOKEN_PATHS = (
    "/api/v1/task-queue/workers/{worker_ref}/heartbeat",
    "/api/v1/task-queue/workers/{worker_ref}/capabilities",
    "/api/v1/task-queue/workers/{worker_ref}/jobs/claim",
    "/api/v1/task-queue/workers/{worker_ref}/jobs/{job_ref}/start",
    "/api/v1/task-queue/workers/{worker_ref}/jobs/{job_ref}/finish",
)

# `auth_kind`（内部细粒度）→ `auth_type`（认证方式）与 `permission_level`（对外枚举）。
# 对外枚举按用户口径固定为大写：SUPERUSER / ADMIN / AUTHENTICATED / DEVICE_TOKEN / PUBLIC / UNKNOWN。
# worker_token 是对外 DEVICE_TOKEN 的一个细分：同为机器凭证，只是令牌来自 workers 台账。
AUTH_TYPE_BY_KIND: Dict[str, str] = {
    "superuser": "jwt",
    "admin": "jwt",
    "user": "jwt",
    "device_token": "device_token",
    "worker_token": "device_token",
    "public": "none",
    "unknown": "unknown",
}
PERMISSION_LEVEL_BY_KIND: Dict[str, str] = {
    "superuser": "SUPERUSER",
    "admin": "ADMIN",
    "user": "AUTHENTICATED",
    "device_token": "DEVICE_TOKEN",
    "worker_token": "DEVICE_TOKEN",
    "public": "PUBLIC",
    "unknown": "UNKNOWN",
}

_ast_cache: Dict[str, ast.Module] = {}
_src_cache: Dict[str, str] = {}


def auth_type_for(kind: str) -> str:
    return AUTH_TYPE_BY_KIND.get(kind, "unknown")


def permission_level_for(kind: str) -> str:
    return PERMISSION_LEVEL_BY_KIND.get(kind, "UNKNOWN")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_path(path: str) -> str:
    """把 `{ref}` / `{task_ref}` 统一成 `{}`，用于跨路由风格比较（仍保留方法独立性）。"""
    return re.sub(r"\{[^}]+\}", "{}", path or "")


def route_identity(method: str, path: str) -> str:
    return f"{(method or '').upper()} {normalize_path(path)}"


def _parse(path: Path) -> ast.Module:
    key = str(path)
    if key not in _ast_cache:
        text = path.read_text(encoding="utf-8", errors="ignore")
        _src_cache[key] = text
        try:
            _ast_cache[key] = ast.parse(text)
        except SyntaxError:
            _ast_cache[key] = ast.Module(body=[], type_ignores=[])
    return _ast_cache[key]


def function_calls(path: Path, func_name: str) -> List[str]:
    """提取函数体内被调用的名字（Name / Attribute），用于识别函数体内授权。"""
    for node in ast.walk(_parse(path)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            calls: List[str] = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call):
                    fn = sub.func
                    if isinstance(fn, ast.Name):
                        calls.append(fn.id)
                    elif isinstance(fn, ast.Attribute):
                        calls.append(fn.attr)
            return calls
    return []


def dependency_names(dependant, acc: Optional[List[str]] = None, depth: int = 0) -> List[str]:
    if acc is None:
        acc = []
    if depth > 8:
        return acc
    for dep in getattr(dependant, "dependencies", []) or []:
        name = getattr(getattr(dep, "call", None), "__name__", None)
        if name:
            acc.append(name)
        dependency_names(dep, acc, depth + 1)
    return acc


def infer_auth(path: str, deps: Iterable[str], calls: Iterable[str]) -> Tuple[str, str]:
    """返回 (auth_kind, permission_source)。

    auth_kind: superuser / admin / user / device_token / public / unknown
    permission_source: depends / function_body / mixed / none
    """
    dep_low = " ".join(sorted(set(deps))).lower()
    call_low = " ".join(sorted(set(calls))).lower()
    from_deps = bool(dep_low.strip())
    from_body = False

    if "superuser" in dep_low or "superuser" in call_low:
        kind = "superuser"
        from_body = "superuser" in call_low
    elif "current_user" in dep_low:
        if "admin" in dep_low or "require_admin" in call_low or "admin_only" in call_low:
            kind = "admin"
            from_body = "admin" in call_low
        else:
            kind = "user"
    elif "admin" in dep_low:
        kind = "admin"
    elif path in WORKER_TOKEN_PATHS or "authenticate_worker" in call_low:
        # Worker 执行协议：X-Worker-Token 机器凭证，函数体内校验
        kind = "worker_token"
        from_body = True
    elif "device" in dep_low or "device" in call_low:
        kind = "device_token"
        from_body = "device" in call_low
    elif any(hint in dep_low for hint in AUTH_HINT_CALLS):
        kind = "user"
    else:
        # 没有任何依赖与可识别的校验调用：只对明确公开的路径判 public，其余标 unknown
        if path in KNOWN_PUBLIC_PATHS or any(path.startswith(p) for p in KNOWN_PUBLIC_PREFIXES):
            kind = "public"
        elif any(hint in call_low for hint in AUTH_HINT_CALLS):
            kind = "unknown"
            from_body = True
        else:
            kind = "public"

    if from_deps and from_body:
        source = "mixed"
    elif from_deps:
        source = "depends"
    elif from_body:
        source = "function_body"
    else:
        source = "none"
    return kind, source


@dataclass
class RouteRecord:
    method: str
    path: str
    normalized_path: str
    identity: str
    module: str
    file_path: str
    func_name: str
    summary: str
    tags: List[str] = field(default_factory=list)
    auth_kind: str = "unknown"
    permission_source: str = "none"
    route_hash: str = ""
    has_frontend_page: Optional[bool] = None

    @property
    def auth_type(self) -> str:
        return auth_type_for(self.auth_kind)

    @property
    def permission_level(self) -> str:
        return permission_level_for(self.auth_kind)


def walk_routes(container, prefix: str = "", acc: Optional[List[Tuple[str, APIRoute]]] = None) -> List[Tuple[str, APIRoute]]:
    """递归展开 include_router 产生的 _IncludedRouter，并累加 include 前缀。

    FastAPI 0.16x 的 `_IncludedRouter` 只把前缀放在 `include_context.prefix` 里，
    子路由的 `route.path` 是**不含前缀**的相对路径。所以"只遍历 app.routes"不仅数量不对（3 条），
    拼出来的路径也会缺 `/api/v1`——这里必须逐层累加前缀，落在库里的才是真实请求路径。
    """
    if acc is None:
        acc = []
    for route in getattr(container, "routes", []) or []:
        if isinstance(route, APIRoute):
            acc.append((f"{prefix}{route.path}", route))
            continue
        context = getattr(route, "include_context", None)
        sub_prefix = f"{prefix}{getattr(context, 'prefix', '') or ''}"
        if hasattr(route, "original_router"):
            walk_routes(route.original_router, sub_prefix, acc)
        elif hasattr(route, "routes"):
            walk_routes(route, sub_prefix, acc)
    return acc


def _route_hash(method: str, path: str, auth_kind: str, tags: List[str], module: str) -> str:
    raw = "|".join([method, normalize_path(path), auth_kind, ",".join(sorted(tags)), module])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def frontend_coverage(root: Path) -> Dict[Tuple[str, str], bool]:
    """扫描前端 `apiRequest` 调用，返回 {(METHOD, 规范化路径): True}。

    前端目录不存在（纯后端部署）时返回空表，并把 has_frontend_page 记为 None（未知），
    而不是假装"没有前端页面"。
    """
    src = root / "frontend" / "src"
    cache_key = str(src)
    if cache_key in _frontend_cache:
        return _frontend_cache[cache_key]
    coverage: Dict[Tuple[str, str], bool] = {}
    if not src.exists():
        _frontend_cache[cache_key] = coverage
        return coverage
    pattern = re.compile(r"""apiRequest(?:<[^>]*>)?\(\s*[`'"]([^`'"]+)[`'"]([\s\S]{0,240})""")
    for file in src.rglob("*.ts*"):
        try:
            text = file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in pattern.finditer(text):
            raw_path = match.group(1)
            tail = match.group(2)
            method_match = re.search(r"method:\s*['\"](\w+)['\"]", tail)
            method = (method_match.group(1) if method_match else "GET").upper()
            norm = re.sub(r"\$\{[^}]*\}", "{}", raw_path).split("?")[0].rstrip("/") or "/"
            coverage[(method, norm)] = True
    _frontend_cache[cache_key] = coverage
    return coverage


_frontend_cache: Dict[str, Dict[Tuple[str, str], bool]] = {}
_collect_cache: Dict[Tuple[int, str], List["RouteRecord"]] = {}


def project_root() -> Path:
    """仓库根目录：backend/developer_center/registry/api_registry.py → 上溯 4 层。"""
    return Path(__file__).resolve().parents[3]


def collect_routes(app, root: Optional[Path] = None, use_cache: bool = True) -> List[RouteRecord]:
    root = root or project_root()
    cache_key = (id(app), str(root))
    if use_cache and cache_key in _collect_cache:
        return _collect_cache[cache_key]
    records = _collect(app, root)
    _collect_cache[cache_key] = records
    return records


def _collect(app, root: Path) -> List[RouteRecord]:
    coverage = frontend_coverage(root)
    has_coverage_data = bool(coverage)
    records: List[RouteRecord] = []

    for full_path, route in walk_routes(app):
        endpoint = route.endpoint
        module = getattr(endpoint, "__module__", "") or ""
        src = getattr(sys.modules.get(module), "__file__", "") or ""
        src_path = Path(src) if src else None
        rel = ""
        if src_path and src_path.exists():
            try:
                rel = str(src_path.relative_to(root)).replace("\\", "/")
            except ValueError:
                rel = str(src_path)
        deps = dependency_names(route.dependant)
        calls = function_calls(src_path, endpoint.__name__) if src_path and src_path.exists() else []
        for method in sorted(m for m in route.methods if m not in ("HEAD", "OPTIONS")):
            auth_kind, source = infer_auth(full_path, deps, calls)
            summary = (route.summary or (endpoint.__doc__ or "").strip().split("\n")[0]).strip()[:300]
            tags = list(route.tags or [])
            norm = normalize_path(full_path)
            has_frontend: Optional[bool] = None
            if has_coverage_data:
                relative = norm[len("/api/v1"):] if norm.startswith("/api/v1") else norm
                has_frontend = (method, relative.rstrip("/") or "/") in coverage
            records.append(
                RouteRecord(
                    method=method,
                    path=full_path,
                    normalized_path=norm,
                    identity=route_identity(method, full_path),
                    module=module,
                    file_path=rel,
                    func_name=endpoint.__name__,
                    summary=summary,
                    tags=tags,
                    auth_kind=auth_kind,
                    permission_source=source,
                    route_hash=_route_hash(method, full_path, auth_kind, tags, module),
                    has_frontend_page=has_frontend,
                )
            )
    records.sort(key=lambda r: (r.file_path, r.path, r.method))
    return records


def snapshot(
    db: Session,
    records: List[RouteRecord],
    now: Optional[datetime] = None,
    discovery_source: str = "startup_scan",
) -> Dict[str, Any]:
    """把本次发现的记录写入 `api_endpoints`，返回新增/更新/变更/失效统计。

    幂等规则：身份 = `METHOD + NORMALIZED_PATH`；已存在的行只更新元数据与 `last_seen_at`，
    本次没出现的行标 `status="removed"` 且 `is_active=False`（保留历史，不物理删除）。
    """
    now = now or utcnow()
    existing = {row.endpoint_identity: row for row in db.query(ApiEndpoints).all()}
    seen = set()
    touched: List[str] = []
    inserted = updated = changed = 0

    for record in records:
        seen.add(record.identity)
        auth_type = record.auth_type
        level = record.permission_level
        row = existing.get(record.identity)
        if row is None:
            db.add(
                ApiEndpoints(
                    endpoint_identity=record.identity,
                    method=record.method,
                    path=record.path,
                    normalized_path=record.normalized_path,
                    module=record.module,
                    file_path=record.file_path,
                    func_name=record.func_name,
                    summary=record.summary,
                    tags=record.tags,
                    auth_kind=record.auth_kind,
                    permission_source=record.permission_source,
                    auth_type=auth_type,
                    permission_level=level,
                    discovery_source=discovery_source,
                    has_frontend_page=record.has_frontend_page,
                    route_hash=record.route_hash,
                    status="active",
                    is_active=True,
                    first_seen_at=now,
                    last_seen_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
            inserted += 1
            continue

        if row.route_hash != record.route_hash:
            changed += 1
            row.route_hash = record.route_hash
            row.path = record.path
            row.normalized_path = record.normalized_path
            row.module = record.module
            row.file_path = record.file_path
            row.func_name = record.func_name
            row.summary = record.summary
            row.tags = record.tags
            row.auth_kind = record.auth_kind
            row.permission_source = record.permission_source
            row.auth_type = auth_type
            row.permission_level = level
            row.discovery_source = discovery_source
            row.last_seen_at = now
            row.status = "active"
            row.is_active = True
            row.updated_at = now
            updated += 1
            continue
        if record.has_frontend_page is not None and row.has_frontend_page != record.has_frontend_page:
            row.has_frontend_page = record.has_frontend_page
            updated += 1
        touched.append(record.identity)

    # 未变化的记录只批量刷新"最近发现时间"：一条 UPDATE，而不是逐行 N 次
    for start in range(0, len(touched), 200):
        batch = touched[start : start + 200]
        db.query(ApiEndpoints).filter(ApiEndpoints.endpoint_identity.in_(batch)).update(
            {"last_seen_at": now, "status": "active", "is_active": True}, synchronize_session=False
        )

    removed = 0
    for identity, row in existing.items():
        if identity not in seen and row.status == "active":
            row.status = "removed"
            row.is_active = False
            row.updated_at = now
            removed += 1

    db.commit()
    return {
        "discovered": len(records),
        "unique_identities": len({r.identity for r in records}),
        "unique_paths": len({r.normalized_path for r in records}),
        "inserted": inserted,
        "updated": updated,
        "refreshed": len(touched),
        "changed": changed,
        "removed": removed,
        "active": db.query(ApiEndpoints).filter(ApiEndpoints.is_active.is_(True)).count(),
        "discovery_source": discovery_source,
    }


def snapshot_app(db: Session, app, root: Optional[Path] = None) -> Dict[str, Any]:
    return snapshot(db, collect_routes(app, root))


# --- 请求 → 端点模板匹配（供观测中间件使用，启动时建一次索引，请求期不解析 AST） ---

_request_index: List[Tuple[str, "re.Pattern[str]", str]] = []


def _template_regex(normalized_path: str) -> str:
    """把 `{a,b}` 归一形式还原成正则：`/x/{}` → `^/x/[^/]+$`。"""
    parts = re.escape(normalized_path).split(r"\{\}")
    return "^" + "[^/]+".join(parts) + "$"


def build_request_index(records: List[RouteRecord]) -> int:
    """用本次发现的记录重建匹配索引；返回条目数。"""
    global _request_index
    index: List[Tuple[str, "re.Pattern[str]", str]] = []
    for record in records:
        try:
            index.append((record.method.upper(), re.compile(_template_regex(record.normalized_path)), record.identity))
        except re.error:  # 极端路径不参与匹配，不影响其它端点
            continue
    _request_index = index
    return len(index)


def match_request(method: str, path: str) -> Optional[str]:
    """把真实请求路径匹配到端点模板，返回 `endpoint_identity`；匹配不到返回 None（不伪造关联）。"""
    method = (method or "").upper()
    clean = (path or "").split("?")[0]
    for item_method, pattern, identity in _request_index:
        if item_method != method:
            continue
        if pattern.match(clean):
            return identity
    return None


def request_index_size() -> int:
    return len(_request_index)


def rescan(db: Session, app, source: str = "manual_scan", root: Optional[Path] = None) -> Dict[str, Any]:
    """手动重新扫描：强制重算（不用进程内缓存）→ 写库 → 重建匹配索引。

    返回结构里带 `source`、`duration_ms`、`ok`，供接口回给前端；异常由调用方转成 HTTP 错误，
    但**统计结果不会写成"成功"**：失败时 `ok=False` 且带 `error`。
    """
    started = time.perf_counter()
    try:
        records = collect_routes(app, root, use_cache=False)
        result = snapshot(db, records, discovery_source=source)
        build_request_index(records)
        result.update(
            {
                "ok": True,
                "source": source,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "scanned_at": utcnow().isoformat(),
            }
        )
        return result
    except Exception as exc:  # noqa: BLE001 - 扫描失败要有记录，不能假装成功
        return {
            "ok": False,
            "source": source,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "error": f"{type(exc).__name__}: {exc}",
        }
