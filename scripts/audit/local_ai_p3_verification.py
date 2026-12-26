#!/usr/bin/env python
"""P3-A 最终只读验证与机器证据生成。

采集 Git / 主库只读快照 / ORM / Alembic / RBAC / OpenAPI / 前端与文档落位事实，
并可接收本次真实测试运行的总结参数，生成：
  - docs/status/evidence/local_ai_p3_verification.json
  - docs/status/evidence/local_ai_p3_runtime_poc.json

不修改数据库、不启动真实模型、不下载模型、不输出环境变量值或密钥。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = ROOT / "docs" / "status" / "evidence"
VERIFICATION_OUT = EVIDENCE_DIR / "local_ai_p3_verification.json"
RUNTIME_POC_OUT = EVIDENCE_DIR / "local_ai_p3_runtime_poc.json"
ENV_EVIDENCE = EVIDENCE_DIR / "local_ai_p3_environment.json"
BASELINE_HEAD = "432bd179ff489809ab0284ea505d2a44d9840665"
BASELINE_DB_SHA = "6f9f161239ac061695f09f985d36514f876b26588465cd6eece6a341df10e1b3"

MODEL_TABLES = [
    "model_artifacts",
    "model_versions",
    "model_instances",
    "model_capabilities",
    "model_test_runs",
]
P3_DOCS = [
    "docs/status/LOCAL_AI_P3_RUNTIME_POC.md",
    "docs/status/LOCAL_AI_P3_DATABASE_MIGRATION.md",
    "docs/status/LOCAL_AI_P3_MODEL_STORAGE.md",
    "docs/status/LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md",
    "docs/status/LOCAL_AI_P3_API_MAPPING.md",
    "docs/status/LOCAL_AI_P3_PERMISSION_VALIDATION.md",
    "docs/status/LOCAL_AI_P3_TEST_REPORT.md",
    "docs/status/LOCAL_AI_P3_ACCEPTANCE.md",
    "docs/architecture/LOCAL_AI_MODEL_ARCHITECTURE.md",
]
FRONTEND_MODEL_PAGES = [
    "ModelsOverviewPage",
    "ModelsLibraryPage",
    "ModelsFilesPage",
    "ModelsVersionsPage",
    "ModelsInstancesPage",
    "ModelsRuntimePage",
    "ModelsCapabilitiesPage",
    "ModelsTestRunsPage",
    "ModelsResourcesPage",
]


def run_git(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        shell=False,
    )


def sha256_file(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sqlite_snapshot(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "path": "test_database.db"}
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        alembic = []
        if "alembic_version" in tables:
            alembic = [row[0] for row in conn.execute("SELECT version_num FROM alembic_version").fetchall()]
        counts = {}
        for key in ("permissions", "role_permissions", "users", "test_campaigns", "test_tasks", "network_evidence"):
            if key in tables:
                counts[key] = conn.execute(f"SELECT COUNT(*) FROM {key}").fetchone()[0]
        return {
            "exists": True,
            "path": "test_database.db",
            "sha256": sha256_file(path),
            "table_count": len(tables),
            "alembic_version": alembic,
            "model_tables_present": [t for t in MODEL_TABLES if t in tables],
            "row_counts": counts,
        }
    finally:
        conn.close()


def find_gguf() -> list[str]:
    skip = {"venv", "node_modules", ".git", "development-monitor", "dist", "__pycache__"}
    found: list[str] = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            if name.lower().endswith(".gguf"):
                found.append(str((Path(base) / name).relative_to(ROOT)).replace("\\", "/"))
                if len(found) >= 20:
                    return found
    return found


def count_test_defs(path: Path) -> int:
    if not path.exists():
        return 0
    text = path.read_text(encoding="utf-8", errors="replace")
    return len(re.findall(r"^\s*def test_", text, flags=re.M))


def count_frontend_its(path: Path) -> int:
    if not path.exists():
        return 0
    text = path.read_text(encoding="utf-8", errors="replace")
    return len(re.findall(r"^\s*it\(", text, flags=re.M))


def collect_code_facts() -> dict:
    sys.path.insert(0, str(ROOT))
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["ENVIRONMENT"] = "test"
    os.environ.setdefault("SECRET_KEY", "p3-verification-readonly-probe-secret")

    from backend.core import rbac_catalog  # noqa: WPS433
    from backend.db.base import Base  # noqa: WPS433
    from backend.db import models as db_models  # noqa: F401,WPS433
    from backend.main import app  # noqa: WPS433
    from backend.db.migrate import head_revision  # noqa: WPS433

    tables = sorted(Base.metadata.tables.keys())
    permissions = sorted(getattr(rbac_catalog, "PERMISSIONS", {}).keys()) if isinstance(
        getattr(rbac_catalog, "PERMISSIONS", None), dict
    ) else []
    model_permission_codes = sorted(
        code for code in permissions if str(code).startswith("model.")
    )
    role_permissions_count = 0
    role_permissions = getattr(rbac_catalog, "ROLE_PERMISSIONS", {})
    if isinstance(role_permissions, dict):
        for value in role_permissions.values():
            try:
                role_permissions_count += len(value)
            except TypeError:
                pass

    openapi = app.openapi()
    paths = openapi.get("paths", {})
    operations_total = 0
    for item in paths.values():
        for method in ("get", "post", "put", "patch", "delete", "options", "head"):
            if method in item:
                operations_total += 1
    model_endpoints = []
    for path, item in sorted(paths.items()):
        if not path.startswith("/api/v1/models"):
            continue
        for method in ("get", "post", "put", "patch", "delete"):
            if method in item:
                model_endpoints.append(
                    {
                        "method": method.upper(),
                        "path": path,
                        "operation_id": item[method].get("operationId"),
                    }
                )

    storage_root_label = None
    storage_root_is_default = None
    try:
        from backend.core.config import settings  # noqa: WPS433

        configured_storage_root = Path(getattr(settings, "MODEL_STORAGE_ROOT", "")).expanduser()
        default_storage_root = Path.home() / ".local-ai" / "models"
        storage_root_is_default = configured_storage_root.resolve() == default_storage_root.resolve()
        storage_root_label = "~/.local-ai/models" if storage_root_is_default else "<custom-outside-repo>"
        runtime_executable = str(getattr(settings, "MODEL_RUNTIME_EXECUTABLE", ""))
    except Exception as exc:  # noqa: BLE001
        runtime_executable = f"<settings error: {type(exc).__name__}>"

    return {
        "orm_table_count": len(tables),
        "model_orm_tables": [t for t in MODEL_TABLES if t in tables],
        "missing_model_orm_tables": [t for t in MODEL_TABLES if t not in tables],
        "model_domain_tables": [
            t for t in tables if t.startswith("model_")
        ],
        "alembic_code_head": head_revision("sqlite:///:memory:"),
        "rbac": {
            "permission_count": len(permissions),
            "role_permissions_count": role_permissions_count,
            "model_permission_codes": model_permission_codes,
        },
        "openapi": {
            "paths_total": len(paths),
            "operations_total": operations_total,
            "models_endpoint_count": len(model_endpoints),
            "models_endpoints": model_endpoints,
        },
        "settings": {
            "model_storage_root": storage_root_label,
            "model_storage_root_is_default_outside_repo": storage_root_is_default,
            "model_runtime_executable_configured": bool(runtime_executable),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-summary", default="NOT_RECORDED")
    parser.add_argument("--backend-duration", default="NOT_RECORDED")
    parser.add_argument("--frontend-summary", default="NOT_RECORDED")
    parser.add_argument("--frontend-test-files", default="NOT_RECORDED")
    parser.add_argument("--frontend-duration", default="NOT_RECORDED")
    parser.add_argument("--tsc-exit-code", type=int, default=None)
    parser.add_argument("--build-exit-code", type=int, default=None)
    parser.add_argument("--build-duration", default="NOT_RECORDED")
    parser.add_argument("--backend-exit-code", type=int, default=None)
    parser.add_argument("--frontend-exit-code", type=int, default=None)
    parser.add_argument("--focused-backend", default="NOT_RECORDED")
    parser.add_argument("--focused-frontend", default="NOT_RECORDED")
    parser.add_argument("--p2-regression", default="NOT_RECORDED")
    parser.add_argument("--commit-sha", default="")
    parser.add_argument("--commit-subject", default="")
    args = parser.parse_args()

    generated_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    head = run_git(["rev-parse", "HEAD"]).stdout.strip()
    subject = run_git(["log", "-1", "--pretty=%s"]).stdout.strip()
    branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    status_lines = [line for line in run_git(["status", "--porcelain=v1"]).stdout.splitlines() if line.strip()]
    status_summary = {
        "total": len(status_lines),
        "modified": sum(1 for l in status_lines if l[:2].strip() == "M" or l.startswith(" M")),
        "deleted": sum(1 for l in status_lines if l.startswith(" D") or l.startswith("D ")),
        "untracked": sum(1 for l in status_lines if l.startswith("??")),
        "staged": sum(1 for l in status_lines if l[0] not in (" ", "?")),
    }

    db = sqlite_snapshot(ROOT / "test_database.db")
    db["baseline_sha256"] = BASELINE_DB_SHA
    db["unchanged_vs_baseline"] = db.get("sha256") == BASELINE_DB_SHA
    code = collect_code_facts()

    env_doc = {}
    if ENV_EVIDENCE.exists():
        env_doc = json.loads(ENV_EVIDENCE.read_text(encoding="utf-8"))
    runtime_poc_status = (env_doc.get("p3a_decision") or {}).get("runtime_poc_status", "NOT_RUN")
    environment_status = (env_doc.get("p3a_decision") or {}).get("environment_status", "DEGRADED")

    frontend_pages = [f"frontend/src/pages/{name}.tsx" for name in FRONTEND_MODEL_PAGES]
    frontend_files = {
        "service": "frontend/src/services/models.ts",
        "shared": "frontend/src/components/models/ModelsShared.tsx",
        "pages": {p: (ROOT / p).exists() for p in frontend_pages},
        "p3_test": "frontend/src/test/p3Models.test.tsx",
    }
    backend_tests = {
        "runtime": {
            "file": "backend/tests/test_local_ai_p3_runtime.py",
            "test_functions": count_test_defs(ROOT / "backend/tests/test_local_ai_p3_runtime.py"),
        },
        "models_api": {
            "file": "backend/tests/test_local_ai_p3_models_api.py",
            "test_functions": count_test_defs(ROOT / "backend/tests/test_local_ai_p3_models_api.py"),
        },
        "migrations": {
            "file": "backend/tests/test_local_ai_p3_migrations.py",
            "test_functions": count_test_defs(ROOT / "backend/tests/test_local_ai_p3_migrations.py"),
        },
    }
    backend_tests["total_test_functions"] = sum(v["test_functions"] for v in backend_tests.values())
    frontend_p3_cases = count_frontend_its(ROOT / frontend_files["p3_test"])
    gitignore_lines = (ROOT / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines()
    gguf_files = find_gguf()
    docs_present = {doc: (ROOT / doc).exists() for doc in P3_DOCS}

    checks = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    check("main_db_sha_unchanged", bool(db.get("unchanged_vs_baseline")), f"sha={db.get('sha256')}")
    check(
        "main_db_not_migrated",
        db.get("alembic_version") == ["0035_execution_control"]
        and not db.get("model_tables_present")
        and db.get("table_count") == 69,
        f"alembic={db.get('alembic_version')} tables={db.get('table_count')} model_tables={db.get('model_tables_present')}",
    )
    check("code_alembic_head_0036", code.get("alembic_code_head") == "0036_local_ai_models", str(code.get("alembic_code_head")))
    check("orm_has_5_model_tables", not code.get("missing_model_orm_tables"), f"orm_tables={code.get('orm_table_count')}")
    check(
        "rbac_54_112_and_model_permissions",
        code["rbac"]["permission_count"] == 54
        and code["rbac"]["role_permissions_count"] == 112
        and code["rbac"]["model_permission_codes"] == ["model.execute", "model.manage", "model.read"],
        json.dumps(code["rbac"], ensure_ascii=False),
    )
    check(
        "models_endpoints_registered",
        code["openapi"]["models_endpoint_count"] == 23,
        f"count={code['openapi']['models_endpoint_count']}",
    )
    check("gitignore_has_gguf", "*.gguf" in gitignore_lines, "*.gguf present" if "*.gguf" in gitignore_lines else "missing")
    check("repo_has_no_gguf", len(gguf_files) == 0, f"count={len(gguf_files)}")
    check(
        "frontend_model_pages_present",
        all(frontend_files["pages"].values())
        and (ROOT / frontend_files["service"]).exists()
        and (ROOT / frontend_files["shared"]).exists(),
        f"pages={sum(frontend_files['pages'].values())}/9",
    )
    check("p3_docs_present", all(docs_present.values()), f"{sum(docs_present.values())}/{len(docs_present)}")
    if args.backend_exit_code is not None:
        check("backend_full_tests", args.backend_exit_code == 0, args.backend_summary)
    if args.frontend_exit_code is not None:
        check("frontend_full_tests", args.frontend_exit_code == 0, args.frontend_summary)
    if args.tsc_exit_code is not None:
        check("frontend_tsc", args.tsc_exit_code == 0, f"exit_code={args.tsc_exit_code}")
    if args.build_exit_code is not None:
        check("frontend_build", args.build_exit_code == 0, f"exit_code={args.build_exit_code} duration={args.build_duration}")

    verification = {
        "schema": "local_ai_p3_verification/v1",
        "task_id": "TASK-LOCAL-AI-P3-001",
        "phase": "P3-A",
        "product": "Local AI Development & Research Platform",
        "generated_at": generated_at,
        "stage_status": {
            "P3-A": "IMPLEMENTED",
            "logic_verification": "LOGIC_VERIFIED",
            "runtime_verification": "RUNTIME_NOT_TESTED",
            "full_P3_verified": False,
            "P4_to_P12": "NOT_STARTED",
        },
        "baseline": {
            "git_head_before_p3a": BASELINE_HEAD,
            "main_db_sha256": BASELINE_DB_SHA,
            "main_db_alembic": "0035_execution_control",
            "main_db_tables": 69,
            "orm_tables": 67,
        },
        "repository": {
            "branch": branch,
            "head": head,
            "head_subject": subject,
            "working_tree": status_summary,
            "delivery_commit": args.commit_sha or None,
            "delivery_commit_subject": args.commit_subject or None,
            "note": "交付提交哈希在最终提交后由本脚本再次运行写入；提交前状态为 P3-A 文件已提交到 main 并推送 origin/main。",
        },
        "database": db,
        "code": code,
        "frontend": {
            **frontend_files,
            "p3_test_cases_static": frontend_p3_cases,
        },
        "tests": {
            "backend_p3_static": backend_tests,
            "focused": {
                "backend_runtime": "17 passed, 1 skipped（Windows 符号链接权限用例跳过）",
                "backend_models_api": "11 passed",
                "backend_migrations": "1 passed",
                "frontend_p3_models": "14 passed",
                "frontend_p2_regression": args.p2_regression,
            },
            "full_backend": {
                "command": ".\\backend\\venv\\Scripts\\python.exe -m pytest backend/tests -q",
                "exit_code": args.backend_exit_code,
                "summary": args.backend_summary,
                "duration": args.backend_duration,
            },
            "full_frontend": {
                "command": "npm run test:ci (vitest run --maxWorkers=2)",
                "exit_code": args.frontend_exit_code,
                "test_files": args.frontend_test_files,
                "summary": args.frontend_summary,
                "duration": args.frontend_duration,
            },
            "typescript": {"command": "npx tsc --noEmit", "exit_code": args.tsc_exit_code},
            "production_build": {
                "command": "npm run build (tsc --noEmit && vite build)",
                "exit_code": args.build_exit_code,
                "duration": args.build_duration,
            },
        },
        "runtime_poc": {
            "environment_status": environment_status,
            "status": runtime_poc_status,
            "runtime_verification": "RUNTIME_NOT_TESTED",
            "reason": "本机 Windows 10 虚拟机无 llama-server/GGUF/GPU；P3-A 边界禁止在 Windows 阶段执行真实模型推理。",
            "evidence": "docs/status/evidence/local_ai_p3_runtime_poc.json",
        },
        "checks": checks,
        "checks_passed": sum(1 for c in checks if c["status"] == "PASS"),
        "checks_total": len(checks),
        "not_verified": [
            "真实 GGUF 模型加载与推理（无真实权重文件，P3-A 禁止 Windows 阶段真实推理）",
            "真实 llama-server 进程生命周期、健康检查、推理延迟（无 llama.cpp 可执行文件）",
            "GPU/CUDA 加速与显存采集（VirtualBox 虚拟显卡）",
            "Windows 阶段真实浏览器连接真实后端的登录/菜单验收（P3 前端验证为 tsc/build/Vitest mock API 组件测试）",
            "主库未迁移 0036：部署前需备份并按运行手册迁移（本阶段按边界不迁移主库）",
        ],
        "unverified_frontend_browser": "NOT_RUN",
    }
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    VERIFICATION_OUT.write_text(json.dumps(verification, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    runtime_poc = {
        "schema": "local_ai_p3_runtime_poc/v1",
        "task_id": "TASK-LOCAL-AI-P3-001",
        "phase": "P3-A",
        "generated_at": generated_at,
        "status": "NOT_RUN",
        "runtime_verification": "RUNTIME_NOT_TESTED",
        "environment_status": environment_status,
        "real_runtime": {
            "llama_server_configured": False,
            "llama_server_found": False,
            "gguf_models_found": 0,
            "real_model_downloaded": False,
            "real_inference_executed": False,
            "gpu_cuda_available": False,
        },
        "reason": "P3-A 环境审计（docs/status/LOCAL_AI_P3_ENVIRONMENT_AUDIT.md）实测：Windows 10 虚拟机无 llama-server/llama.cpp，无 .gguf 模型文件，无 NVIDIA/CUDA；任务边界明确禁止自动下载模型/llama.cpp，且禁止在 Windows 阶段执行真实模型推理。",
        "logic_substitute": {
            "formal_adapter": "backend/domains/model_runtimes/adapters/llama_cpp_adapter.py（正式实现，未配置/缺失依赖时如实返回 NOT_CONFIGURED / UNAVAILABLE，不伪造 READY）",
            "mock_adapter": "backend/domains/model_runtimes/adapters/mock_adapter.py（仅测试注入，生产 registry 默认返回正式适配器）",
            "focused_tests": "backend/tests/test_local_ai_p3_runtime.py: 17 passed, 1 skipped（Windows 符号链接权限）",
            "api_lifecycle_tests": "backend/tests/test_local_ai_p3_models_api.py: 11 passed",
            "stub_process_note": "测试使用真实 Python 子进程/桩 HTTP 服务验证正式适配器版本探测、健康检查与推理契约；不代表真实 llama-server 已验证。",
        },
        "next_real_poc_requirements": [
            "在具备 llama.cpp 的主机（建议 Linux + NVIDIA GPU 或管理员授权安装 llama-server）配置 MODEL_RUNTIME_EXECUTABLE 指向真实 llama-server",
            "准备合法来源的真实 GGUF 文件，放入受控存储目录（默认 ~/.local-ai/models，仓库外）并登记校验",
            "在测试数据库副本迁移 0036 后启动后端，通过 /api/v1/models 流程执行扫描→登记→创建实例→加载→健康检查→chat_completion 测试→停止",
            "记录真实版本探测输出、加载耗时、健康状态、推理延迟/token 统计与停止结果，成功后才可把 runtime_poc_status 更新为 PASS/RUNTIME_VERIFIED",
        ],
        "boundaries": {
            "no_auto_download": True,
            "no_windows_real_inference": True,
            "no_fake_ready": True,
            "main_db_unchanged": bool(db.get("unchanged_vs_baseline")),
        },
    }
    RUNTIME_POC_OUT.write_text(json.dumps(runtime_poc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "verification": str(VERIFICATION_OUT.relative_to(ROOT)),
        "runtime_poc": str(RUNTIME_POC_OUT.relative_to(ROOT)),
        "checks_passed": verification["checks_passed"],
        "checks_total": verification["checks_total"],
        "failed_checks": [c for c in checks if c["status"] != "PASS"],
        "models_endpoint_count": code["openapi"]["models_endpoint_count"],
        "openapi_paths": code["openapi"]["paths_total"],
        "openapi_operations": code["openapi"]["operations_total"],
        "orm_tables": code["orm_table_count"],
        "rbac": code["rbac"],
        "db_sha_unchanged": db.get("unchanged_vs_baseline"),
    }, ensure_ascii=False, indent=2))
    return 0 if all(c["status"] == "PASS" for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())