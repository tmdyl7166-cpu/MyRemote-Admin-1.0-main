#!/usr/bin/env python3
"""P2 前端信息架构只读审计脚本（TASK-LOCAL-AI-P2-001）。

用途：
- 读取 P2 统一导航/页面能力/旧路由映射/状态配置（通过 Node 导入纯 TS 配置）；
- 对照 P0 只读证据（不修改、不覆盖 P0/P1 证据）；
- 核对页面组件文件、旧路由覆盖、权限声明、PLANNED 操作边界、迁移/后端/数据库未变更；
- 生成机器可读证据 JSON（默认 docs/status/evidence/local_ai_p2_frontend_audit.json）。

本脚本只读业务与权威证据文件；只写 --json 指定的 P2 证据文件。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
P0_FRONTEND = ROOT / "docs/status/evidence/local_ai_p0_frontend_inventory.json"
P0_MATRIX = ROOT / "docs/status/evidence/local_ai_p0_migration_matrix.json"
P1_ARCH = ROOT / "docs/status/evidence/local_ai_p1_architecture_check.json"
DEFAULT_JSON = ROOT / "docs/status/evidence/local_ai_p2_frontend_audit.json"
P1_DB_SHA256 = "6F9F161239AC061695F09F985D36514F876B26588465CD6EECE6A341DF10E1B3"
DB_PATH = ROOT / "test_database.db"

NODE_EXPORT = r"""
import { PAGE_CAPABILITIES, PROTECTED_PAGE_CAPABILITIES, findPageCapability } from './src/config/pageCapabilities.ts';
import { PRIMARY_NAV_DATA, flattenNavItems, secondaryNavItems } from './src/config/navigationData.ts';
import { LEGACY_ROUTES, RETAINED_LEGACY_PATHS, PUBLIC_PATHS } from './src/config/legacyRoutes.ts';
import { RESEARCH_CATEGORIES } from './src/config/researchCategories.ts';
import { FEATURE_STATUSES, UNIFIED_STATUSES, FEATURE_STATUS_META, UNIFIED_STATUS_META, mapBackendStatus } from './src/config/status.ts';
const data = {
  pageCapabilities: PAGE_CAPABILITIES,
  protectedCapabilities: PROTECTED_PAGE_CAPABILITIES.length,
  primaryNav: PRIMARY_NAV_DATA,
  flattenNav: flattenNavItems(),
  secondaryNav: PRIMARY_NAV_DATA.flatMap((m) => m.children || []),
  legacyRoutes: LEGACY_ROUTES,
  retainedLegacyPaths: RETAINED_LEGACY_PATHS,
  publicPaths: PUBLIC_PATHS,
  researchCategories: RESEARCH_CATEGORIES,
  featureStatuses: FEATURE_STATUSES,
  unifiedStatuses: UNIFIED_STATUSES,
  featureStatusMeta: FEATURE_STATUS_META,
  unifiedStatusMeta: UNIFIED_STATUS_META,
  statusSamples: {
    queued: mapBackendStatus('QUEUED'),
    succeeded: mapBackendStatus('succeeded'),
    dead_letter: mapBackendStatus('dead_letter'),
    heartbeat_timeout: mapBackendStatus('heartbeat_timeout'),
    unknown: mapBackendStatus('unknown_xyz'),
  },
};
console.log(JSON.stringify(data));
"""


def run(cmd: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr[:2000]}")
    return proc.stdout


def git_lines(*args: str) -> list[str]:
    out = run(["git", *args])
    return [line for line in out.splitlines() if line.strip()]


def route_pattern_to_regex(pattern: str) -> re.Pattern[str]:
    parts = []
    for seg in pattern.strip("/").split("/"):
        if not seg:
            continue
        if seg.startswith(":") and len(seg) > 1:
            parts.append(r"[^/]+")
        elif seg.startswith("*"):
            parts.append(r".*")
        else:
            parts.append(re.escape(seg))
    return re.compile("^/" + "/".join(parts) + "/?$")


def matches(path: str, pattern: str) -> bool:
    if pattern in ("*", "/*"):
        return True
    return bool(route_pattern_to_regex(pattern).match(path))


def sample_path(pattern: str) -> str:
    return re.sub(r":[A-Za-z0-9_]+", "sample", pattern)


def sha256_file(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def main() -> int:
    parser = argparse.ArgumentParser(description="P2 frontend IA read-only audit")
    parser.add_argument("--json", default=str(DEFAULT_JSON), help="output JSON evidence path")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    config_raw = run(["node", "--experimental-strip-types", "--input-type=module", "-e", NODE_EXPORT], cwd=FRONTEND)
    cfg = json.loads(config_raw)
    capabilities: list[dict] = cfg["pageCapabilities"]
    protected_count = int(cfg["protectedCapabilities"])
    primary_nav: list[dict] = cfg["primaryNav"]
    secondary_nav: list[dict] = cfg["secondaryNav"]
    legacy_routes: list[dict] = cfg["legacyRoutes"]
    retained: list[dict] = cfg["retainedLegacyPaths"]
    public_paths: list[str] = cfg["publicPaths"]
    research_categories: list[dict] = cfg["researchCategories"]
    feature_statuses: set[str] = set(cfg["featureStatuses"])
    unified_statuses: set[str] = set(cfg["unifiedStatuses"])

    p0 = json.loads(P0_FRONTEND.read_text(encoding="utf-8"))
    p0_matrix = json.loads(P0_MATRIX.read_text(encoding="utf-8"))
    p1_arch = json.loads(P1_ARCH.read_text(encoding="utf-8"))

    page_files = sorted(p.stem for p in (FRONTEND / "src/pages").glob("*.tsx"))
    component_exists = {name: (FRONTEND / "src/pages" / f"{name}.tsx").exists() for name in page_files}
    component_exists["PlannedModulePage"] = (FRONTEND / "src/components/PlannedModulePage.tsx").exists()

    # ---- Navigation ----
    duplicate_secondary_routes = [r for r, c in Counter(item["route"] for item in secondary_nav).items() if c > 1]
    nav_capability_failures = []
    for item in cfg["flattenNav"]:
        if not any(cap["route"] == item["route"] for cap in capabilities):
            nav_capability_failures.append({"id": item["id"], "route": item["route"]})
    modules_summary = []
    for module in primary_nav:
        modules_summary.append(
            {
                "id": module["id"],
                "code": module.get("code"),
                "label": module["label"],
                "route": module["route"],
                "iconKey": module.get("iconKey"),
                "feature_status": module["feature_status"],
                "permission": module["permission"],
                "children_count": len(module.get("children", [])),
                "children": [
                    {
                        "id": child["id"],
                        "label": child["label"],
                        "route": child["route"],
                        "feature_status": child["feature_status"],
                        "permission": child["permission"],
                        "legacy_route": child.get("legacy_route"),
                    }
                    for child in module.get("children", [])
                ],
            }
        )

    # ---- Page capability registry ----
    duplicate_ids = [i for i, c in Counter(p["id"] for p in capabilities).items() if c > 1]
    duplicate_routes = [r for r, c in Counter(p["route"] for p in capabilities).items() if c > 1]
    invalid_statuses = [p["id"] for p in capabilities if p["featureStatus"] not in feature_statuses]
    missing_components = [
        {"id": p["id"], "component": p["component"]}
        for p in capabilities
        if not component_exists.get(p["component"], False)
    ]
    registered_components = {p["component"] for p in capabilities}
    orphan_page_files = [f for f in page_files if f not in registered_components]
    planned_pages = [p for p in capabilities if p["featureStatus"] == "PLANNED"]
    interface_pages = [p for p in capabilities if p["featureStatus"] == "INTERFACE_ONLY"]
    real_pages = [p for p in capabilities if p["featureStatus"] == "REAL_IMPLEMENTED"]
    partial_pages = [p for p in capabilities if p["featureStatus"] == "PARTIAL"]
    planned_with_ops = [p["id"] for p in planned_pages if p.get("allowOperations")]
    planned_with_backend = [p["id"] for p in planned_pages if p.get("backendApis")]
    planned_non_stub = [p["id"] for p in planned_pages if p["component"] != "PlannedModulePage"]
    interface_with_ops = [p["id"] for p in interface_pages if p.get("allowOperations")]
    interface_backend_exceptions = [
        {"id": p["id"], "component": p["component"], "backendApis": p.get("backendApis", [])}
        for p in interface_pages
        if p.get("backendApis")
    ]
    interface_non_get_backend = [
        p["id"] for p in interface_pages if any(not api.startswith("GET ") for api in p.get("backendApis", []))
    ]
    invalid_permission_fields = [p["id"] for p in capabilities if not p.get("permission")]
    admin_pages = [p for p in capabilities if p.get("adminOnly") or p.get("permission") == "admin"]
    admin_nav_items = [item for item in cfg["flattenNav"] if item.get("permission") == "admin"]
    module_counts = Counter(p["moduleId"] for p in capabilities)
    primary_module_ids = {m["id"] for m in primary_nav}
    unknown_module_refs = [
        p["id"] for p in capabilities if not p.get("publicPage") and p["moduleId"] not in primary_module_ids
    ]
    missing_fields = [
        p["id"]
        for p in capabilities
        if not p.get("businessDescription")
        or not p.get("emptyState")
        or not isinstance(p.get("dataSources"), list)
        or not isinstance(p.get("backendApis"), list)
        or not isinstance(p.get("plannedApis"), list)
        or not isinstance(p.get("dependencies"), list)
    ]
    public_pages = [p["route"] for p in capabilities if p.get("publicPage")]

    # ---- Legacy route compatibility ----
    p0_all_routes = [r["path"] for r in p0.get("routes", [])]
    p0_protected_routes = sorted(
        {
            r["path"]
            for r in p0.get("routes", [])
            if r.get("path") not in ("/login", "*", "/*") and not r.get("catch_all")
        }
    )
    legacy_froms = [m["from"] for m in legacy_routes]
    duplicate_legacy_froms = [f for f, c in Counter(legacy_froms).items() if c > 1]
    retained_paths = [r["path"] for r in retained]
    covered = set(legacy_froms) | set(retained_paths)
    missing_legacy = sorted(set(p0_protected_routes) - covered)
    extra_legacy = sorted(covered - set(p0_protected_routes))
    legacy_targets = []
    unregistered_targets = []
    redirect_chains = []
    for mapping in legacy_routes:
        target = mapping["to"]
        sample = sample_path(target)
        matched_cap = next((p for p in capabilities if matches(sample, p["route"])), None)
        legacy_targets.append(
            {
                "from": mapping["from"],
                "to": target,
                "component": mapping.get("component"),
                "targetPageId": matched_cap["id"] if matched_cap else None,
                "targetComponent": matched_cap["component"] if matched_cap else None,
            }
        )
        if not matched_cap:
            unregistered_targets.append(mapping)
        if any(matches(sample, src) for src in legacy_froms):
            redirect_chains.append(mapping)
        if mapping["from"] == mapping["to"]:
            redirect_chains.append(mapping)
    retained_checks = []
    for item in retained:
        cap = next((p for p in capabilities if p["route"] == item["path"]), None)
        retained_checks.append(
            {
                "path": item["path"],
                "newRoute": item["newRoute"],
                "retainedComponent": cap["component"] if cap else None,
                "newRouteComponent": next((p["component"] for p in capabilities if p["route"] == item["newRoute"]), None),
            }
        )
    legacy_component_mismatch = []
    for mapping in legacy_routes:
        sample = sample_path(mapping["from"])
        cap = next((p for p in capabilities if matches(sample, p["route"])), None)
        target_cap = next((p for p in capabilities if matches(sample_path(mapping["to"]), p["route"])), None)
        # 旧路由能力登记标题可不同，但目标页面应登记；旧页面组件若存在则记录供迁移报告核对
        legacy_component_mismatch.append(
            {
                "from": mapping["from"],
                "legacyComponent": mapping.get("component"),
                "legacyRegisteredComponent": cap["component"] if cap else None,
                "targetComponent": target_cap["component"] if target_cap else None,
            }
        )

    # ---- API mapping stats ----
    all_backend_apis: set[str] = set()
    all_planned_apis: set[str] = set()
    api_by_module: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"backend": [], "planned": []})
    for p in capabilities:
        for api in p.get("backendApis", []):
            all_backend_apis.add(api)
            api_by_module[p["moduleId"]]["backend"].append(api)
        for api in p.get("plannedApis", []):
            all_planned_apis.add(api)
            api_by_module[p["moduleId"]]["planned"].append(api)

    # ---- Git / DB / boundary checks ----
    head = run(["git", "rev-parse", "HEAD"]).strip()
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).strip()
    status_lines = git_lines("status", "--short")
    protected_dirs = ["backend", "worker-agent", "clients", "migrations"]
    backend_diff = git_lines("diff", "--name-only", "HEAD", "--", *protected_dirs)
    frontend_changed = git_lines("diff", "--name-only", "HEAD", "--", "frontend")
    frontend_untracked = [line for line in status_lines if line.startswith("?? frontend/")]
    evidence_diff = git_lines(
        "diff",
        "--name-only",
        "HEAD",
        "--",
        "docs/status/evidence/local_ai_p0_frontend_inventory.json",
        "docs/status/evidence/local_ai_p0_backend_inventory.json",
        "docs/status/evidence/local_ai_p0_database_inventory.json",
        "docs/status/evidence/local_ai_p0_migration_matrix.json",
        "docs/status/evidence/local_ai_p0_gap_list.json",
        "docs/status/evidence/local_ai_p1_architecture_check.json",
    )
    migrations_untracked = [line for line in status_lines if "alembic/versions" in line or "migrations/" in line]
    db_sha = sha256_file(DB_PATH)
    db_unchanged = db_sha == P1_DB_SHA256 if db_sha else None
    p0_pages_count = int(p0.get("page_count", 0))
    p0_route_count = int(p0.get("route_count", 0))
    p1_check_total = int(p1_arch.get("summary", {}).get("total", len(p1_arch.get("checks", [])))) if isinstance(p1_arch, dict) else 0
    p1_passed = int(p1_arch.get("summary", {}).get("passed", 0)) if isinstance(p1_arch, dict) else 0

    checks: list[dict] = []

    def check(cid: str, name: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "name": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    check("P2-C01", "12 个一级导航全部存在", len(primary_nav) == 12, f"primary={len(primary_nav)}")
    check(
        "P2-C02",
        "二级导航唯一且全部指向已登记页面能力",
        not duplicate_secondary_routes and not nav_capability_failures and len(secondary_nav) >= 100,
        f"secondary={len(secondary_nav)}, duplicates={len(duplicate_secondary_routes)}, failures={len(nav_capability_failures)}",
    )
    check(
        "P2-C03",
        "页面能力 ID 与路由模板无重复",
        not duplicate_ids and not duplicate_routes,
        f"capabilities={len(capabilities)}, duplicate_ids={len(duplicate_ids)}, duplicate_routes={len(duplicate_routes)}",
    )
    check(
        "P2-C04",
        "所有页面能力引用的组件真实存在",
        not missing_components,
        f"missing_components={missing_components}",
    )
    check(
        "P2-C05",
        "不存在未登记的页面文件",
        not orphan_page_files,
        f"page_files={len(page_files)}, orphan={orphan_page_files}",
    )
    check(
        "P2-C06",
        "P0 全部 65 个唯一受保护旧路由被兼容映射覆盖",
        not missing_legacy and len(p0_protected_routes) == 65,
        f"p0_protected={len(p0_protected_routes)}, legacy={len(legacy_routes)}, retained={len(retained)}, missing={missing_legacy}, extra={extra_legacy}",
    )
    check(
        "P2-C07",
        "旧路由目标全部已登记、无自指/链式重定向循环",
        not unregistered_targets and not redirect_chains and not duplicate_legacy_froms,
        f"unregistered={len(unregistered_targets)}, chains={len(redirect_chains)}, duplicate_from={len(duplicate_legacy_froms)}",
    )
    check(
        "P2-C08",
        "PLANNED 页面不声明可用操作和真实后端 API，且全部使用统一规划页",
        not planned_with_ops and not planned_with_backend and not planned_non_stub,
        f"planned={len(planned_pages)}, allowOperations={planned_with_ops}, backendApis={planned_with_backend}, nonStub={planned_non_stub}",
    )
    check(
        "P2-C09",
        "INTERFACE_ONLY 页面不声明可用操作；任何既有只读接口声明均为 GET",
        not interface_with_ops and not interface_non_get_backend,
        f"interface_only={len(interface_pages)}, allowOperations={interface_with_ops}, exceptions={len(interface_backend_exceptions)}, nonGet={interface_non_get_backend}",
    )
    check(
        "P2-C10",
        "所有页面能力状态枚举合法、字段完整、模块归属有效",
        not invalid_statuses and not missing_fields and not unknown_module_refs and not invalid_permission_fields,
        f"invalid_statuses={invalid_statuses}, missing_fields={missing_fields}, unknown_modules={unknown_module_refs}, invalid_permissions={invalid_permission_fields}",
    )
    check(
        "P2-C11",
        "管理员专属页面均有明确权限声明，公开页面仅 /login",
        len(admin_pages) > 0 and all(p.get("permission") == "admin" or p.get("adminOnly") for p in admin_pages) and public_pages == ["/login"],
        f"admin_pages={len(admin_pages)}, admin_nav_items={len(admin_nav_items)}, public_pages={public_pages}",
    )
    check(
        "P2-C12",
        "专业研究 9 个分类入口全部注册到 research 模块",
        len(research_categories) == 9
        and all(any(p["route"] == f"/research/{c['key']}" and p["moduleId"] == "research" for p in capabilities) for c in research_categories),
        f"categories={len(research_categories)}",
    )
    check(
        "P2-C13",
        "后端/Worker/客户端/迁移目录相对 HEAD 无非授权修改",
        not backend_diff,
        f"diff={backend_diff}",
    )
    check(
        "P2-C14",
        "Alembic/迁移目录无新增或修改",
        not migrations_untracked and not any(d.startswith("migrations/") or "alembic" in d for d in backend_diff),
        f"status_entries={migrations_untracked}",
    )
    check(
        "P2-C15",
        "P0/P1 权威证据 JSON 未被改写",
        not evidence_diff,
        f"diff={evidence_diff}",
    )
    check(
        "P2-C16",
        "主数据库文件 SHA-256 与 P1 基线一致（无数据库变化）",
        bool(db_unchanged),
        f"db_sha256={db_sha}, expected={P1_DB_SHA256}, unchanged={db_unchanged}",
    )
    check(
        "P2-C17",
        "统一状态映射样例符合约定（不改写后端原始值）",
        cfg["statusSamples"]
        == {
            "queued": "RUNNING",
            "succeeded": "READY",
            "dead_letter": "FAILED",
            "heartbeat_timeout": "DEGRADED",
            "unknown": None,
        },
        f"samples={cfg['statusSamples']}",
    )
    check(
        "P2-C18",
        "P0 基线数字只读对照保留（不覆盖 P0 证据）",
        p0_route_count == 68 and p0_pages_count == 61 and len(p0_protected_routes) == 65,
        f"p0_routes={p0_route_count}, p0_pages={p0_pages_count}, p0_protected={len(p0_protected_routes)}, p1_check={p1_passed}/{p1_check_total}",
    )

    passed = sum(1 for c in checks if c["status"] == "PASS")
    failed = len(checks) - passed
    evidence = {
        "task": "TASK-LOCAL-AI-P2-001",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "phase": "P2",
        "baseline": {
            "git_head": head,
            "git_branch": branch,
            "git_status_short": status_lines,
            "git_status_count": len(status_lines),
            "p0_frontend_inventory": {
                "route_count": p0_route_count,
                "page_count": p0_pages_count,
                "protected_unique_routes": len(p0_protected_routes),
                "nav_count": p0.get("nav_count"),
                "api_call_count": p0.get("api_call_count"),
                "git_head": p0.get("git_head"),
            },
            "p0_migration_matrix_rows": len(p0_matrix.get("rows", p0_matrix)) if isinstance(p0_matrix, (dict, list)) else None,
            "p1_architecture_check": {"passed": p1_passed, "total": p1_check_total},
            "main_db_sha256": db_sha,
            "p1_db_sha256": P1_DB_SHA256,
            "db_unchanged_vs_p1": db_unchanged,
        },
        "navigation": {
            "primary_count": len(primary_nav),
            "secondary_count": len(secondary_nav),
            "modules": modules_summary,
            "duplicate_secondary_routes": duplicate_secondary_routes,
            "nav_capability_failures": nav_capability_failures,
        },
        "routes": {
            "page_capabilities_total": len(capabilities),
            "protected_capabilities": protected_count,
            "public_pages": public_pages,
            "duplicate_ids": duplicate_ids,
            "duplicate_routes": duplicate_routes,
            "missing_component_files": missing_components,
            "orphan_page_files": orphan_page_files,
            "page_files_count": len(page_files),
            "unknown_module_refs": unknown_module_refs,
            "invalid_statuses": invalid_statuses,
            "missing_fields": missing_fields,
        },
        "page_capabilities": {
            "by_status": dict(Counter(p["featureStatus"] for p in capabilities)),
            "by_module": dict(module_counts),
            "planned_count": len(planned_pages),
            "interface_only_count": len(interface_pages),
            "real_implemented_count": len(real_pages),
            "partial_count": len(partial_pages),
            "planned_with_ops": planned_with_ops,
            "planned_with_backend": planned_with_backend,
            "planned_non_stub": planned_non_stub,
            "interface_with_ops": interface_with_ops,
            "interface_backend_exceptions": interface_backend_exceptions,
            "pages": [
                {
                    "id": p["id"],
                    "route": p["route"],
                    "moduleId": p["moduleId"],
                    "moduleLabel": p["moduleLabel"],
                    "title": p["title"],
                    "featureStatus": p["featureStatus"],
                    "component": p["component"],
                    "permission": p["permission"],
                    "adminOnly": p["adminOnly"],
                    "allowOperations": p["allowOperations"],
                    "projectScoped": p["projectScoped"],
                    "navVisible": p["navVisible"],
                    "backendApis": p["backendApis"],
                    "plannedApis": p["plannedApis"],
                    "dependencies": p["dependencies"],
                    "legacyRoutes": p.get("legacyRoutes", []),
                }
                for p in capabilities
            ],
        },
        "legacy_routes": {
            "legacy_mappings_count": len(legacy_routes),
            "retained_legacy_paths_count": len(retained),
            "p0_protected_unique_routes": p0_protected_routes,
            "covered_count": len(covered & set(p0_protected_routes)),
            "missing_from_legacy": missing_legacy,
            "extra_legacy_not_in_p0": extra_legacy,
            "duplicate_from": duplicate_legacy_froms,
            "unregistered_targets": unregistered_targets,
            "redirect_chains": redirect_chains,
            "retained_checks": retained_checks,
            "mappings": legacy_targets,
            "component_mapping": legacy_component_mismatch,
        },
        "permissions": {
            "admin_pages": [
                {
                    "id": p["id"],
                    "route": p["route"],
                    "title": p["title"],
                    "permission": p["permission"],
                    "adminOnly": p["adminOnly"],
                }
                for p in admin_pages
            ],
            "admin_nav_items": [
                {"id": item["id"], "label": item["label"], "route": item["route"], "parent": item.get("parent")}
                for item in admin_nav_items
            ],
            "public_pages": public_pages,
        },
        "api_mapping": {
            "pages_with_backend_apis": sum(1 for p in capabilities if p.get("backendApis")),
            "pages_with_planned_apis": sum(1 for p in capabilities if p.get("plannedApis")),
            "unique_backend_apis": len(all_backend_apis),
            "unique_planned_apis": len(all_planned_apis),
            "by_module": dict(api_by_module),
            "pages_declaring_missing_models_providers_agents_knowledge": [
                {
                    "id": p["id"],
                    "route": p["route"],
                    "featureStatus": p["featureStatus"],
                    "backendApis": p.get("backendApis", []),
                    "plannedApis": p.get("plannedApis", []),
                }
                for p in capabilities
                if p["moduleId"] in ("models", "providers", "agents", "knowledge", "evaluations")
            ],
        },
        "research": {
            "categories": [
                {"key": c["key"], "label": c["label"], "route": c["route"], "featureStatus": c["featureStatus"], "phase": c.get("phase")}
                for c in research_categories
            ]
        },
        "boundaries": {
            "protected_dirs_diff_vs_head": backend_diff,
            "frontend_tracked_changed": frontend_changed,
            "frontend_untracked": frontend_untracked,
            "evidence_diff_vs_head": evidence_diff,
            "migrations_untracked": migrations_untracked,
        },
        "checks": checks,
        "summary": {"total": len(checks), "passed": passed, "failed": failed, "status": "PASS" if failed == 0 else "FAIL"},
    }

    out_path = Path(args.json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not args.quiet:
        print(f"P2 frontend audit: {passed}/{len(checks)} PASS, {failed} FAIL")
        for c in checks:
            print(f"  [{c['status']}] {c['id']} {c['name']} :: {c['detail']}")
        print(f"evidence -> {out_path}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())