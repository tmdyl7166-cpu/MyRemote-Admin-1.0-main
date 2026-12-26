#!/usr/bin/env python3
"""LOCAL_AI P1 只读架构一致性检查（TASK-LOCAL-AI-P1-001，P1-18）。

设计说明：
- P0 审计脚本 scripts/audit/local_ai_p0_audit.py 采用顶层主流程（无 main guard），
  import 会重新执行 P0 全量扫描并覆盖 P0 证据；P1 检查因此**直接复用 P0 生成的
  脱敏证据 JSON** 做基线对照，不重复实现仓库/后端/前端/数据库扫描，也不修改 P0 证据。
- 本脚本只读文件与执行只读 git 查询；不写数据库、不改业务代码、不读取/输出任何
  Token/JWT/密码/Secret 明文；不删除/移动任何文件。
- 只写入检查输出 JSON（默认 docs/status/evidence/local_ai_p1_architecture_check.json，
  可用 --json/--output 指定）；同一工作区重复运行除 generated_at 外结构一致。
- 每项检查输出 PASS/FAIL；失败项提供 file + reason。总体 PASS 需全部检查通过。

用法（仓库根目录，Python 3.10+，仅标准库）：
  .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\local_ai_p1_architecture_check.py
  .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\local_ai_p1_architecture_check.py --json docs\\status\\evidence\\local_ai_p1_architecture_check.json
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "docs" / "status" / "evidence" / "local_ai_p1_architecture_check.json"
BASELINE_HEAD = "8831e4e773438fb69c04cc88c779551ddb940e2a"
P0_HEAD_SHORT = "8831e4e"

PRODUCT_EN = "Local AI Development & Research Platform"
PRODUCT_CN = "本地 AI 开发与专业研究平台"

ARCH_DOCS = [
    "docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md",
    "docs/architecture/LOCAL_AI_DOMAIN_MODEL.md",
    "docs/architecture/LOCAL_AI_DATABASE_DESIGN.md",
    "docs/architecture/LOCAL_AI_EVENT_CONTRACT.md",
    "docs/architecture/LOCAL_AI_PERMISSION_MATRIX.md",
    "docs/architecture/LOCAL_AI_API_CONTRACT.md",
    "docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md",
]
P1_STATUS_DOCS = [
    "docs/status/LOCAL_AI_P1_BASELINE.md",
    "docs/status/LOCAL_AI_P1_ACCEPTANCE.md",
    "docs/status/LOCAL_AI_P1_DECISION_LOG.md",
    "docs/status/LOCAL_AI_EXECUTION_TRACKER.md",
    "docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md",
    "docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md",
]
P0_DOCS = [
    "docs/status/LOCAL_AI_P0_REPOSITORY_AUDIT.md",
    "docs/status/LOCAL_AI_P0_MODULE_INVENTORY.md",
    "docs/status/LOCAL_AI_P0_MIGRATION_MATRIX.md",
    "docs/status/LOCAL_AI_P0_GAP_LIST.md",
    "docs/status/LOCAL_AI_P0_ACCEPTANCE.md",
]
P0_EVIDENCE = [
    "docs/status/evidence/local_ai_p0_backend_inventory.json",
    "docs/status/evidence/local_ai_p0_frontend_inventory.json",
    "docs/status/evidence/local_ai_p0_database_inventory.json",
    "docs/status/evidence/local_ai_p0_repo_hygiene.json",
    "docs/status/evidence/local_ai_p0_codebase_metrics.json",
    "docs/status/evidence/local_ai_p0_http_probe.json",
    "docs/status/evidence/local_ai_p0_module_inventory.json",
    "docs/status/evidence/local_ai_p0_migration_matrix.json",
    "docs/status/evidence/local_ai_p0_gap_list.json",
    "docs/status/evidence/local_ai_p0_summary.json",
]
P0_SCRIPTS = [
    "scripts/audit/local_ai_p0_audit.py",
    "scripts/audit/local_ai_p0_http_probe.py",
    "scripts/audit/local_ai_p0_assessment.py",
]
MAIN_DOCS = [
    "README.md",
    "docs/README.md",
    "docs/architecture/PROJECT_ARCHITECTURE.md",
    "docs/architecture/PROJECT_DESCRIPTION.md",
    "docs/planning/NEXT_DEVELOPMENT_ROADMAP.md",
    "docs/status/CURRENT_PROJECT_STATE.md",
    "docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md",
]
# 业务代码/历史不可变资产：P1 不得修改/删除（P0 证据 JSON 也保持不变）
BUSINESS_PATHS = [
    "backend",
    "frontend",
    "worker-agent",
    "clients",
    "migrations",
    "development-monitor",
    "UDA-Manager",
]
P0_IMMUTABLE_PATHS = P0_EVIDENCE + P0_SCRIPTS + [d for d in P0_DOCS if not d.endswith("LOCAL_AI_P0_GAP_LIST.md")]
BUSINESS_MD_DOCS = [
    "README.md",
    "docs/README.md",
    "docs/architecture/PROJECT_ARCHITECTURE.md",
    "docs/architecture/PROJECT_DESCRIPTION.md",
    "docs/planning/NEXT_DEVELOPMENT_ROADMAP.md",
    "docs/status/CURRENT_PROJECT_STATE.md",
    "docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md",
    "docs/architecture/DATABASE_SCHEMA.md",
    "docs/status/LOCAL_AI_P0_GAP_LIST.md",
] + ARCH_DOCS + P1_STATUS_DOCS + [
    "docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md",
    "docs/status/LOCAL_AI_EXECUTION_TRACKER.md",
]


def read_text(rel: str) -> str:
    path = ROOT / rel
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def read_json(rel: str):
    path = ROOT / rel
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def git(*args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["git", *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        return p.returncode, (p.stdout or "").strip()
    except Exception as exc:  # pragma: no cover
        return 1, str(exc)


def changed_vs_baseline(paths: list[str] | None = None) -> list[str]:
    args = ["diff", "--name-only", BASELINE_HEAD]
    if paths:
        args += ["--", *paths]
    code, out = git(*args)
    if code != 0:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def untracked_files() -> list[str]:
    code, out = git("ls-files", "--others", "--exclude-standard")
    if code != 0:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


class Check:
    def __init__(self, check_id: str, title: str):
        self.id = check_id
        self.title = title
        self.failures: list[dict] = []
        self.details: list[str] = []

    def fail(self, file: str, reason: str) -> None:
        self.failures.append({"file": file, "reason": reason})

    def require(self, condition: bool, file: str, reason: str) -> bool:
        if not condition:
            self.fail(file, reason)
        return bool(condition)

    def note(self, detail: str) -> None:
        self.details.append(detail)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "status": "PASS" if not self.failures else "FAIL",
            "failure_count": len(self.failures),
            "failures": self.failures,
            "details": self.details,
        }


def check_baseline_files(c: Check) -> None:
    required = (
        P0_DOCS
        + P0_EVIDENCE
        + P0_SCRIPTS
        + [
            "README.md",
            "docs/README.md",
            "backend/db/models.py",
            "backend/core/authz.py",
            "backend/core/rbac_catalog.py",
            "backend/core/config.py",
            "backend/services/workflow_engine.py",
            "backend/services/task_queue.py",
            "backend/services/worker_runtime.py",
            "backend/services/tool_state.py",
            "backend/services/tool_lifecycle.py",
            "backend/services/tool_run.py",
            "backend/services/execution_control.py",
            "backend/developer_center",
            "backend/services/project_profile",
            "frontend/src/config/navigation.tsx",
            "frontend/src/router/index.tsx",
            "docs/status/LOCAL_AI_P1_BASELINE.md",
        ]
    )
    for rel in required:
        c.require((ROOT / rel).exists(), rel, "P1 基线要求的关键文件/目录不存在")
    c.note(f"checked {len(required)} baseline paths")


def check_p0_complete(c: Check) -> None:
    for rel in P0_DOCS:
        path = ROOT / rel
        c.require(path.exists() and path.stat().st_size > 200, rel, "P0 文档缺失或为空")
    for rel in P0_EVIDENCE:
        data = read_json(rel)
        c.require(isinstance(data, dict) and len(data) > 0, rel, "P0 证据 JSON 缺失/为空/非合法 JSON")
    for rel in P0_SCRIPTS:
        c.require((ROOT / rel).exists(), rel, "P0 审计脚本缺失")
    c.note("10 P0 evidence JSON + 5 P0 docs + 3 P0 scripts")


def check_p0_evidence_unchanged(c: Check) -> None:
    changed = changed_vs_baseline(P0_IMMUTABLE_PATHS)
    for rel in changed:
        c.fail(rel, "P1 不应修改 P0 证据 JSON / P0 文档 / P0 脚本（P0 证据必须保持原样）")
    if not changed:
        c.note(f"P0 docs/evidence/scripts unchanged vs {P0_HEAD_SHORT}")
    else:
        c.note(f"changed P0 artifacts vs {P0_HEAD_SHORT}: {len(changed)}")


def check_mapping_preserved(c: Check) -> None:
    rel = "docs/status/evidence/local_ai_p0_migration_matrix.json"
    data = read_json(rel)
    if not isinstance(data, dict):
        c.fail(rel, "无法读取 P0 迁移矩阵 JSON")
        return
    rows = data.get("rows") or []
    counts = data.get("counts") or {}
    expected = {"KEEP": 4, "EXTEND": 16, "MIGRATE": 3, "ISOLATE": 12, "RETIRE": 1}
    c.require(len(rows) == 36, rel, f"P0 迁移矩阵 rows 应为 36，实际 {len(rows)}")
    c.require(data.get("row_count") in (36, None), rel, f"row_count 应为 36，实际 {data.get('row_count')}")
    for k, v in expected.items():
        c.require(counts.get(k) == v, rel, f"映射分类 {k} 应为 {v}，实际 {counts.get(k)}")
    c.require(all(r.get("module_key") for r in rows), rel, "映射行存在缺少 module_key 的条目")
    c.require(any(r.get("classification") == "ISOLATE" for r in rows), rel, "缺少 ISOLATE 映射行（旧专业业务应保留为 ISOLATE）")
    c.require(any(r.get("classification") == "RETIRE" for r in rows), rel, "缺少 RETIRE 映射行（13 个裸 SQL 候选退役不得丢失）")
    c.note(f"rows={len(rows)} counts={json.dumps(counts, ensure_ascii=False, sort_keys=True)}")
    # 文档中均应保留 36 项与分类数字口径
    for doc in ["docs/status/LOCAL_AI_P0_MIGRATION_MATRIX.md", "docs/architecture/PROJECT_ARCHITECTURE.md", "docs/architecture/LOCAL_AI_DATABASE_DESIGN.md", "docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md"]:
        txt = read_text(doc)
        c.require("36" in txt, doc, "未保留 P0 36 项映射口径")
        c.require("KEEP" in txt and "EXTEND" in txt and "MIGRATE" in txt and "ISOLATE" in txt and "RETIRE" in txt, doc, "未保留 P0 映射分类名")
    # docs README 要求包含映射文档
    idx = read_text("docs/README.md")
    c.require("LOCAL_AI_P0_MIGRATION_MATRIX.md" in idx, "docs/README.md", "文档索引未登记 P0 迁移映射文档")


def check_gap_list_p1_status(c: Check) -> None:
    rel = "docs/status/evidence/local_ai_p0_gap_list.json"
    data = read_json(rel)
    if not isinstance(data, dict):
        c.fail(rel, "无法读取 P0 缺口 JSON")
        return
    gaps = data.get("gaps") or []
    c.require(data.get("gap_count") == 20 and len(gaps) == 20, rel, f"P0 缺口应为 20 项，实际 gap_count={data.get('gap_count')} len={len(gaps)}")
    ids = {g.get("id") for g in gaps}
    for n in range(1, 21):
        c.require(f"G-{n:02d}" in ids, rel, f"P0 缺口列表缺少 G-{n:02d}")
    md_rel = "docs/status/LOCAL_AI_P0_GAP_LIST.md"
    md = read_text(md_rel)
    c.require("P1 处理状态" in md, md_rel, "未追加 P1 处理状态表")
    for n in range(1, 21):
        gid = f"G-{n:02d}"
        c.require(re.search(rf"^\|\s*{re.escape(gid)}\b", md, re.M) is not None, md_rel, f"P1 状态表缺少 {gid} 行")
    for token in ["CLOSED_IN_P1", "DECIDED_PENDING_CONFIRM", "DEFERRED_"]:
        c.require(token in md, md_rel, f"P1 状态表缺少状态口径 {token}")
    c.note("P0 gap JSON 20 items; P1 status table appended without touching P0 JSON")


def check_product_docs(c: Check) -> None:
    for rel in BUSINESS_MD_DOCS[:7]:
        txt = read_text(rel)
        c.require(PRODUCT_EN in txt, rel, f"核心产品文档未包含英文产品名 {PRODUCT_EN}")
        c.require(PRODUCT_CN in txt, rel, f"核心产品文档未包含中文产品名 {PRODUCT_CN}")
    readme = read_text("README.md")
    first = next((ln.strip() for ln in readme.splitlines() if ln.strip()), "")
    c.require(first == f"# {PRODUCT_EN}", "README.md", f"README 首行标题应为 # {PRODUCT_EN}，实际 {first!r}")
    c.require("夜灵 AI 全球攻防" not in readme, "README.md", "README 仍以旧红蓝产品名为主介绍")
    c.require("专业研究能力" in readme, "README.md", "README 未将旧红蓝业务归入专业研究能力")
    arch = read_text("docs/architecture/PROJECT_ARCHITECTURE.md")
    c.require(re.search(r"^#{1,2}\s*AI Red Team\b", arch, re.M) is None, "docs/architecture/PROJECT_ARCHITECTURE.md", "仍以旧 AI Red Team 作为文档主体标题")
    c.require(re.search(r"^#\s*AI Red Team 项目最终主体定义", arch, re.M) is None, "docs/architecture/PROJECT_ARCHITECTURE.md", "仍保留旧 AI Red Team 主体定义标题")
    c.require(first.startswith("#"), "README.md", "README 缺少一级标题")
    c.require("专业研究能力" in arch and "保留" in arch, "docs/architecture/PROJECT_ARCHITECTURE.md", "未说明旧专业业务保留归类")
    desc = read_text("docs/architecture/PROJECT_DESCRIPTION.md")
    c.require("专业研究能力" in desc and "不是" in desc, "docs/architecture/PROJECT_DESCRIPTION.md", "产品定位/边界说明不完整")
    c.note("product names unified in README/docs README/PROJECT_DESCRIPTION/PROJECT_ARCHITECTURE/ROADMAP/CURRENT_STATE/legacy frontend IA")


def _strip_code_fences(text: str) -> str:
    # 忽略 ``` 代码块中的链接样例
    out = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def _markdown_links(text: str) -> list[str]:
    text = _strip_code_fences(text)
    # 排除 inline code 中的 [] (...)
    text = re.sub(r"`[^`]*`", "", text)
    return re.findall(r"(?<!!)\[[^\]]*\]\(([^)]+)\)", text)


def check_links(c: Check) -> None:
    link_docs = sorted(set(BUSINESS_MD_DOCS + ["docs/status/LOCAL_AI_P0_GAP_LIST.md"]))
    total = 0
    for rel in link_docs:
        path = ROOT / rel
        if not path.exists():
            c.fail(rel, "文档不存在，无法检查链接")
            continue
        txt = path.read_text(encoding="utf-8", errors="ignore")
        for raw in _markdown_links(txt):
            target = raw.strip()
            if not target:
                continue
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1].strip()
            if re.match(r"^(https?:|mailto:|tel:|data:|javascript:)", target, re.I):
                continue
            if target.startswith("#"):
                continue
            target = target.split("#", 1)[0].split("?", 1)[0].strip()
            if not target:
                continue
            total += 1
            decoded = unquote(target)
            candidate = (path.parent / decoded).resolve()
            try:
                candidate.relative_to(ROOT.resolve())
            except Exception:
                c.fail(rel, f"链接越出仓库范围: {raw!r}")
                continue
            if not candidate.exists():
                c.fail(rel, f"失效链接: {raw!r} -> {str(candidate)}")
    c.note(f"checked {total} relative markdown links across {len(link_docs)} docs")


def check_docs_index(c: Check) -> None:
    idx_rel = "docs/README.md"
    idx = read_text(idx_rel)
    required_new = ARCH_DOCS + [
        "docs/status/LOCAL_AI_P1_BASELINE.md",
        "docs/status/LOCAL_AI_P1_ACCEPTANCE.md",
        "docs/status/LOCAL_AI_P1_DECISION_LOG.md",
        "docs/status/LOCAL_AI_EXECUTION_TRACKER.md",
        "docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md",
        "docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md",
        "docs/planning/NEXT_DEVELOPMENT_ROADMAP.md",
    ]
    for rel in required_new:
        name = Path(rel).name
        c.require(name in idx, idx_rel, f"文档索引未登记 {rel}")
        c.require((ROOT / rel).exists(), rel, "索引登记的新文档不存在")
    # 索引应包含所有 P0 文档与证据目录
    for name in ["LOCAL_AI_P0_REPOSITORY_AUDIT.md", "LOCAL_AI_P0_MODULE_INVENTORY.md", "LOCAL_AI_P0_MIGRATION_MATRIX.md", "LOCAL_AI_P0_GAP_LIST.md", "LOCAL_AI_P0_ACCEPTANCE.md", "evidence"]:
        c.require(name in idx, idx_rel, f"文档索引未包含 P0/证据入口 {name}")
    # 索引中的分类章节
    for cat in ["产品说明", "系统架构", "数据库架构", "前端架构", "后端架构", "模型与 Provider", "Agent", "DAG 工作流", "工具与能力", "知识库", "执行与监控", "阶段计划", "状态与验收", "历史归档"]:
        c.require(cat in idx, idx_rel, f"文档分类缺少: {cat}")
    c.note(f"docs/README registers {len(required_new)} P1/new docs and all P0 entries")


def check_old_red_blue_preserved(c: Check) -> None:
    b = read_json("docs/status/evidence/local_ai_p0_backend_inventory.json") or {}
    f = read_json("docs/status/evidence/local_ai_p0_frontend_inventory.json") or {}
    route_files = sorted({r.get("file") for r in (b.get("routes") or []) if r.get("file")})
    page_files = sorted({p.get("file") for p in (f.get("pages") or []) if p.get("file")})
    c.require(len(route_files) == 30, "docs/status/evidence/local_ai_p0_backend_inventory.json", f"P0 路由文件口径应为 30，实际 {len(route_files)}")
    c.require(len(page_files) == 61, "docs/status/evidence/local_ai_p0_frontend_inventory.json", f"P0 页面文件口径应为 61，实际 {len(page_files)}")
    for rel in route_files + page_files:
        c.require((ROOT / rel).exists(), rel, "旧后端路由文件/前端页面被删除或移动")
    key_legacy = [
        "backend/redteam", "backend/range", "backend/api/v1/redteam.py", "backend/api/v1/range.py",
        "backend/api/v1/capabilities.py", "backend/api/v1/tools.py", "backend/api/v1/workflows.py",
        "frontend/src/pages/RedteamOverviewPage.tsx", "frontend/src/pages/RangeOverviewPage.tsx",
        "frontend/src/pages/ToolRegistryPage.tsx", "frontend/src/pages/CapabilityCenterPage.tsx",
        "frontend/src/pages/BlueteamPage.tsx", "frontend/src/pages/AccessControlPage.tsx",
        "frontend/src/pages/ObserverPage.tsx", "frontend/src/config/navigation.tsx", "frontend/src/router/index.tsx",
    ]
    for rel in key_legacy:
        c.require((ROOT / rel).exists(), rel, "旧业务模块/前端导航/路由关键文件被删除")
    changed = changed_vs_baseline(BUSINESS_PATHS)
    for rel in changed:
        c.fail(rel, "P1 不得修改/删除旧业务模块、前端、数据库迁移或扩展目录（diff vs 8831e4e 应为空）")
    c.note(f"P0 inventory route files={len(route_files)}, pages={len(page_files)}; legacy key paths exist; business diff empty={not changed}")


def check_domains(c: Check) -> None:
    rel = "docs/architecture/LOCAL_AI_DOMAIN_MODEL.md"
    txt = read_text(rel)
    plat = read_text("docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md")
    domains = [
        ("D01", "Identity & Project"), ("D02", "Model"), ("D03", "Provider"), ("D04", "Agent"),
        ("D05", "Tool"), ("D06", "Capability"), ("D07", "Knowledge"), ("D08", "Workflow"),
        ("D09", "Execution"), ("D10", "Observability"), ("D11", "Evaluation"),
    ]
    for code, name in domains:
        c.require(re.search(rf"\b{code}\b", txt) is not None, rel, f"缺少领域编号 {code}")
        c.require(name in txt, rel, f"缺少领域名称 {name}")
        c.require(re.search(rf"\b{code}\b", plat) is not None, "docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md", f"平台架构缺少领域 {code}")
    # 领域职责/实体/依赖/生命周期
    for kw in ["职责", "实体", "生命周期", "依赖", "边界", "project_ref", "canonical_project_ref", "legacy_project_ref"]:
        c.require(kw in txt, rel, f"领域模型缺少关键内容: {kw}")
    # 职责段落数量（11 个领域章节，允许带编号前缀如 "## 2. D01 ..."）
    headings = [ln for ln in txt.splitlines() if re.match(r"^#{2,3}\s", ln)]
    domain_headings = [ln for ln in headings if re.search(r"\bD\d{2}\b", ln) and "总览" not in ln]
    c.require(len(domain_headings) >= 11, rel, f"领域模型应有至少 11 个领域章节，实际 {len(domain_headings)}")
    c.note("D01-D11 domains with entities/lifecycle/dependencies checked")


def check_logical_entities(c: Check) -> None:
    db_rel = "docs/architecture/LOCAL_AI_DATABASE_DESIGN.md"
    dom_rel = "docs/architecture/LOCAL_AI_DOMAIN_MODEL.md"
    blob = read_text(db_rel) + "\n" + read_text(dom_rel)
    entities = [
        "model_artifacts", "model_versions", "model_instances", "model_capabilities", "model_test_runs",
        "provider_definitions", "provider_configurations", "provider_model_bindings", "provider_health_checks", "provider_requests",
        "agent_definitions", "agent_versions", "agent_model_bindings", "agent_tool_bindings",
        "agent_knowledge_bindings", "agent_capability_bindings", "agent_executions", "agent_memory_records",
        "tool_definitions", "tool_versions", "tool_dependencies", "tool_permissions", "tool_invocations",
        "capability_profiles", "capability_versions", "capability_dependencies", "capability_verifications",
        "capability_invocations", "capability_metrics",
        "knowledge_bases", "knowledge_documents", "knowledge_document_versions", "knowledge_chunks",
        "knowledge_indexes", "knowledge_retrievals", "embedding_model_bindings",
        "evaluation_suites", "evaluation_cases", "evaluation_runs", "evaluation_results",
        "observability_events", "ai_execution_links",
        "tool_execution_runs", "attack_tools", "workflow_definitions", "workflow_versions",
        "task_queue", "workers", "execution_nodes", "execution_control_events",
    ]
    missing = [e for e in entities if e not in blob]
    for e in missing:
        c.fail(db_rel, f"逻辑实体/复用映射未在数据库或领域文档中归属: {e}")
    # 每个领域章节都有实体表
    for code in [f"D{n:02d}" for n in range(1, 12)]:
        c.require(re.search(rf"^###\s*3\.\d+\s+{code}\b", read_text(db_rel), flags=re.M) is not None, db_rel, f"数据库设计缺少 {code} 领域章节")
    c.note(f"checked {len(entities)} logical entities / reused tables in database + domain design")


def check_old_table_mapping(c: Check) -> None:
    rel = "docs/architecture/LOCAL_AI_DATABASE_DESIGN.md"
    txt = read_text(rel)
    for old in ["users", "roles", "permissions", "role_permissions", "user_roles", "project_memberships", "test_campaigns", "test_tasks", "attack_tools", "capability_catalog", "workflow_runs", "tool_execution_runs", "task_queue", "workers", "execution_nodes", "execution_control_events"]:
        c.require(old in txt, rel, f"现有旧表未在数据库设计 69 表归属/映射中出现: {old}")
    for kw in ["旧表", "映射", "legacy", "复用", "项目隔离", "版本管理", "存储类型"]:
        c.require(kw in txt, rel, f"数据库设计缺少关键内容: {kw}")
    # 36 项映射保留的 P0 映射文件存在（不重算）
    c.require(read_json("docs/status/evidence/local_ai_p0_migration_matrix.json") is not None, "docs/status/evidence/local_ai_p0_migration_matrix.json", "P0 映射 JSON 缺失")
    c.note("old tables mapped/assigned in DB design; P0 36-row matrix intact")


def check_test_tasks_purpose(c: Check) -> None:
    db_rel = "docs/architecture/LOCAL_AI_DATABASE_DESIGN.md"
    db = read_text(db_rel)
    arch = read_text("docs/architecture/PROJECT_ARCHITECTURE.md")
    readme = read_text("README.md")
    c.require("test_tasks" in db and ("旧业务" in db or "旧测试任务" in db or "不写入" in db or "不得" in db), db_rel, "数据库设计未说明 test_tasks 的旧业务/禁止混用语义")
    c.require("test_tasks" in arch and ("不写入" in arch or "旧业务" in arch), "docs/architecture/PROJECT_ARCHITECTURE.md", "架构未说明 AI 数据不写入 test_tasks")
    c.require("test_tasks" in readme and ("不写入" in readme or "旧业务" in readme), "README.md", "README 未声明 AI 数据不写入 test_tasks")
    changed = changed_vs_baseline(["backend/db/models.py"])
    for rel in changed:
        c.fail(rel, "P1 不得修改 backend/db/models.py")
    p0_db = read_json("docs/status/evidence/local_ai_p0_database_inventory.json") or {}
    tables = p0_db.get("actual_tables") or []
    if isinstance(tables, list) and tables:
        names = {t if isinstance(t, str) else t.get("name") for t in tables}
        c.require("test_tasks" in names, "docs/status/evidence/local_ai_p0_database_inventory.json", "P0 实际表清单缺少 test_tasks")
        planned = {"model_artifacts", "provider_definitions", "agent_definitions", "knowledge_bases", "evaluation_runs", "observability_events", "capability_profiles"}
        leaked = sorted(planned & names)
        c.require(not leaked, "docs/status/evidence/local_ai_p0_database_inventory.json", f"P1 不应提前创建 AI 新领域表: {leaked}")
    c.note("test_tasks remains legacy business table; models.py unchanged; no planned AI tables exist")


def check_event_contract(c: Check) -> None:
    rel = "docs/architecture/LOCAL_AI_EVENT_CONTRACT.md"
    txt = read_text(rel)
    fields = ["event_id", "event_type", "event_version", "occurred_at", "recorded_at", "project_ref", "trace_id", "span_id", "parent_span_id", "run_id", "node_run_id", "task_id", "worker_id", "actor_type", "actor_id", "resource_type", "resource_id", "status", "duration_ms", "error_code", "payload_summary", "source_system"]
    for f in fields:
        c.require(re.search(rf"\b{re.escape(f)}\b", txt) is not None, rel, f"Event Envelope 缺少字段 {f}")
    types = ["MODEL_REQUEST", "MODEL_RESPONSE", "PROVIDER_HEALTH_CHANGED", "AGENT_STARTED", "AGENT_STEP_COMPLETED", "AGENT_FAILED", "TOOL_INVOKED", "TOOL_COMPLETED", "TOOL_FAILED", "KNOWLEDGE_RETRIEVED", "WORKFLOW_STARTED", "WORKFLOW_NODE_STARTED", "WORKFLOW_NODE_COMPLETED", "WORKFLOW_NODE_FAILED", "WORKER_HEARTBEAT", "WORKER_TASK_CLAIMED", "WORKER_TASK_COMPLETED", "EXECUTION_CANCELLED", "APPROVAL_REQUESTED", "APPROVAL_DECIDED", "EVALUATION_COMPLETED"]
    for t in types:
        c.require(re.search(rf"\b{t}\b", txt) is not None, rel, f"事件类型清单缺少 {t}")
    for kw in ["trace_id", "span_id", "parent_span_id", "legacy_event_table", "legacy_event_id", "source_system", "脱敏", "development-monitor", "api_calls", "audit_log", "task_events", "workflow_events", "worker_events", "execution_control_events", "tool_state_events", "finding_events", "不实现", "P10"]:
        c.require(kw in txt, rel, f"事件合同缺少关键规则/兼容说明: {kw}")
    c.note(f"22 envelope fields + {len(types)} event types + legacy compatibility/redaction/trace rules checked")


def check_permissions(c: Check) -> None:
    rel = "docs/architecture/LOCAL_AI_PERMISSION_MATRIX.md"
    txt = read_text(rel)
    for kw in ["GLOBAL", "PROJECT", "PRIVATE", "SHARED"]:
        c.require(re.search(rf"\b{kw}\b", txt) is not None, rel, f"缺少作用域 {kw}")
    for r in ["MODEL", "PROVIDER", "AGENT", "TOOL", "CAPABILITY", "KNOWLEDGE_BASE", "WORKFLOW", "EXECUTION_ENVIRONMENT"]:
        c.require(re.search(rf"\b{r}\b", txt) is not None, rel, f"权限矩阵缺少资源类型 {r}")
    for op in ["READ", "CREATE", "UPDATE", "DELETE", "EXECUTE", "PUBLISH", "APPROVE", "ADMINISTER"]:
        c.require(re.search(rf"\b{op}\b", txt) is not None, rel, f"权限矩阵缺少操作 {op}")
    for kw in ["AuthzContext", "superadmin", "redteam", "blueteam", "observer", "Agent", "credential_ref", "Secret", "不新增", "审批", "依赖", "project_ref"]:
        c.require(kw in txt, rel, f"权限矩阵缺少关键规则: {kw}")
    # P1 不修改既有 RBAC/鉴权代码
    protected = ["backend/core/authz.py", "backend/core/rbac_catalog.py", "backend/db/models.py", "backend/services/tool_state.py", "backend/services/tool_lifecycle.py", "backend/services/tool_run.py", "backend/services/execution_control.py", "backend/services/workflow_engine.py", "backend/services/task_queue.py", "backend/services/worker_runtime.py"]
    changed = changed_vs_baseline(protected)
    for p in changed:
        c.fail(p, "P1 不得修改既有鉴权/RBAC/工具生命周期/工作流/执行/队列代码")
    c.note("4 scopes × 8 resources × 8 ops + RBAC reuse/agent/secret/dependency rules checked; protected backend files unchanged")


def check_api_contract(c: Check) -> None:
    rel = "docs/architecture/LOCAL_AI_API_CONTRACT.md"
    txt = read_text(rel)
    for kw in ["/api/v1/", "request_id", "trace_id", "分页", "错误码", "审计", "权限", "状态枚举", "版本兼容", "不实现", "假数据"]:
        c.require(kw in txt, rel, f"API 合同缺少规范项: {kw}")
    for ep in ["/api/v1/models", "/api/v1/providers", "/api/v1/agents", "/api/v1/tools", "/api/v1/capabilities", "/api/v1/knowledge-bases", "/api/v1/workflows", "/api/v1/executions", "/api/v1/evaluations"]:
        c.require(ep in txt, rel, f"API 合同缺少逻辑入口 {ep}")
    for endpoint in ["/api/v1/models", "/api/v1/providers", "/api/v1/agents", "/api/v1/knowledge-bases", "/api/v1/evaluations"]:
        line_ok = any(endpoint in ln and ("不存在" in ln or "PLANNED" in ln) for ln in txt.splitlines())
        c.require(line_ok, rel, f"API 合同未如实标注 {endpoint} 现状（不存在/PLANNED）")
    # 依据 P0 路由证据确认这些路径当前确实不存在（不重扫后端）
    b = read_json("docs/status/evidence/local_ai_p0_backend_inventory.json") or {}
    paths = {r.get("path", "") for r in (b.get("routes") or [])}
    for prefix in ["/api/v1/models", "/api/v1/providers", "/api/v1/agents", "/api/v1/knowledge-bases", "/api/v1/evaluations"]:
        hits = sorted(p for p in paths if p == prefix or p.startswith(prefix + "/"))
        c.require(not hits, "docs/status/evidence/local_ai_p0_backend_inventory.json", f"P0 后端路由证据发现不应存在的路径 {prefix}: {hits}")
    # 后端代码未变（P1 不注册新路由/假接口）
    changed = changed_vs_baseline(["backend"])
    for rel2 in changed:
        c.fail(rel2, "P1 不得修改 backend（不新增/不改 API）")
    c.note("API contract rules + 9 logical entries + existing/planned distinctions + backend unchanged checked")


def check_frontend_ia(c: Check) -> None:
    rel = "docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md"
    txt = read_text(rel)
    navs = ["AI 系统总览", "本地模型中心", "Agent 智能体中心", "DAG 工作流中心", "工具与能力中心", "知识库中心", "AI 开发工作台", "专业研究能力", "执行与实验环境", "能力评估中心", "系统管理中心"]
    for n in navs:
        c.require(n in txt, rel, f"目标一级导航缺少: {n}")
    for st in ["REAL_IMPLEMENTED", "PARTIAL", "INTERFACE_ONLY", "PREVIEW", "PLANNED", "UNAVAILABLE"]:
        c.require(re.search(rf"\b{st}\b", txt) is not None, rel, f"前端 IA 缺少状态口径 {st}")
    for kw in ["二级页面", "依赖 API", "后端领域", "权限", "计划阶段", "P2", "旧", "映射", "不删除"]:
        c.require(kw in txt, rel, f"前端 IA 缺少关键内容: {kw}")
    changed = changed_vs_baseline(["frontend"])
    for p in changed:
        c.fail(p, "P1 不得修改 frontend（导航/页面重构在 P2）")
    legacy_rel = "docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md"
    legacy = read_text(legacy_rel)
    c.require(PRODUCT_EN in legacy and PRODUCT_CN in legacy, legacy_rel, "旧前端 IA 文档未统一新定位")
    c.require("LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE" in legacy, legacy_rel, "旧前端 IA 未指向目标 IA（存在双权威风险）")
    c.note("11 top nav labels + 6 status enums + legacy->target mapping checked; frontend code unchanged")


def check_dev_monitor(c: Check) -> None:
    files = [
        "docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md",
        "docs/architecture/LOCAL_AI_EVENT_CONTRACT.md",
        "docs/architecture/PROJECT_ARCHITECTURE.md",
        "docs/status/LOCAL_AI_P1_DECISION_LOG.md",
    ]
    for rel in files:
        txt = read_text(rel)
        c.require("development-monitor" in txt, rel, "未包含 development-monitor 定位说明")
        c.require(("开发期" in txt) or ("辅助" in txt), rel, "未说明 development-monitor 为开发期辅助工具")
    blob = "\n".join(read_text(f) for f in files)
    for kw in ["不合并", "SQLite", "队列", "模型注册中心", "Observability"]:
        c.require(kw in blob, "docs/architecture/LOCAL_AI_PLATFORM_ARCHITECTURE.md", f"development-monitor 边界说明缺少: {kw}")
    c.note("development-monitor positioning (dev-time auxiliary, no SQLite merge / no duplicate queue or model registry) checked")


def check_unimplemented_not_ready(c: Check) -> None:
    # 事实层面：P0 后端证据里不存在 AI 核心路由；P0 数据库证据里不存在新领域表
    b = read_json("docs/status/evidence/local_ai_p0_backend_inventory.json") or {}
    paths = [r.get("path", "") for r in (b.get("routes") or [])]
    for prefix in ["/api/v1/models", "/api/v1/providers", "/api/v1/agents", "/api/v1/knowledge-bases", "/api/v1/evaluations"]:
        hits = [p for p in paths if p == prefix or p.startswith(prefix + "/")]
        c.require(not hits, "docs/status/evidence/local_ai_p0_backend_inventory.json", f"P0 证据显示 AI 路径已存在但文档应标 PLANNED: {prefix} {hits}")
    db = read_json("docs/status/evidence/local_ai_p0_database_inventory.json") or {}
    tables = db.get("actual_tables") or []
    names = {t if isinstance(t, str) else t.get("name") for t in tables}
    for tbl in ["model_artifacts", "model_versions", "provider_definitions", "provider_configurations", "agent_definitions", "agent_executions", "knowledge_bases", "knowledge_documents", "evaluation_suites", "evaluation_runs", "observability_events", "capability_profiles"]:
        c.require(tbl not in names, "docs/status/evidence/local_ai_p0_database_inventory.json", f"P0 实际数据库不应存在新领域表 {tbl}（P1 未实现/未迁移）")
    # 文档层面：核心状态与 README 明确标为未实现/PLANNED
    state = read_text("docs/status/CURRENT_PROJECT_STATE.md")
    readme = read_text("README.md")
    for label in ["本地模型中心", "Provider", "Agent", "知识库", "能力评估中心"]:
        c.require(label in state, "docs/status/CURRENT_PROJECT_STATE.md", f"当前状态未覆盖能力: {label}")
    c.require("NOT_EXIST" in state and "PLANNED" in state, "docs/status/CURRENT_PROJECT_STATE.md", "当前状态未区分 NOT_EXIST/PLANNED 与已实现")
    c.require("尚未真实实现" in readme and "NOT_EXIST" in readme, "README.md", "README 未明确尚未真实实现的 AI 核心能力")
    for kw in ["禁止", "空表", "模拟数据", "P3–P12"]:
        c.require(kw in read_text("docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md"), "docs/planning/LOCAL_AI_TRANSFORMATION_MASTER_PLAN.md", f"总计划缺少边界词: {kw}")
    c.note("no AI core routes/tables exist in P0 evidence; docs mark core AI capabilities PLANNED/NOT_EXIST; no fake implementation")


def check_p2_p12_not_started(c: Check) -> None:
    tracker = read_text("docs/status/LOCAL_AI_EXECUTION_TRACKER.md")
    for n in range(2, 13):
        pat = re.compile(rf"^\|\s*P{n}\s*\|[^\n]*\|\s*`?NOT_STARTED`?\s*\|", re.M)
        c.require(pat.search(tracker) is not None, "docs/status/LOCAL_AI_EXECUTION_TRACKER.md", f"阶段台账 P{n} 状态应为 NOT_STARTED")
    state = read_text("docs/status/CURRENT_PROJECT_STATE.md")
    for n in range(2, 13):
        pat = re.compile(rf"^\|\s*P{n}\s+[^|]*\|\s*`?NOT_STARTED`?\s*\|", re.M)
        c.require(pat.search(state) is not None, "docs/status/CURRENT_PROJECT_STATE.md", f"当前状态表 P{n} 应为 NOT_STARTED")
    roadmap = read_text("docs/planning/NEXT_DEVELOPMENT_ROADMAP.md")
    c.require(roadmap.count("`NOT_STARTED`") >= 11, "docs/planning/NEXT_DEVELOPMENT_ROADMAP.md", "路线未将 P2–P12 保持为 NOT_STARTED")
    # P1 状态只允许合法枚举
    m = re.search(r"LOCAL_AI_P1_ACCEPTANCE\.md", state)
    c.require(m is not None, "docs/status/CURRENT_PROJECT_STATE.md", "未引用 P1 验收报告")
    c.note("P2-P12 NOT_STARTED in tracker/current state/roadmap")


def check_db_design(c: Check) -> None:
    rel = "docs/architecture/LOCAL_AI_DATABASE_DESIGN.md"
    txt = read_text(rel)
    for kw in ["erDiagram", "project_ref", "canonical_project_ref", "legacy_project_ref", "project_ref_aliases", "版本管理", "存储类型", "upgrade", "downgrade", "备份", "回滚", "network_evidence", "方案 A", "ORM", "P1 不新增迁移", "不执行"]:
        c.require(kw in txt, rel, f"数据库设计缺少关键内容: {kw}")
    # 13 个裸 SQL 逐文件登记且文件保持原位
    sql_names = [
        "001_wallet_test_accounts.sql", "002_wallet_test_chains.sql", "003_wallet_contract_registry.sql",
        "004_wallet_test_cases.sql", "005_permit_test_cases.sql", "006_permit2_test_cases.sql",
        "007_wallet_signature_audits.sql", "008_tron_permission_snapshots.sql", "009_tron_permission_events.sql",
        "010_clipboard_test_events.sql", "011_message_integrity_events.sql", "012_wallet_security_reports.sql",
        "013_wallet_allowance_snapshots.sql",
    ]
    for s in sql_names:
        c.require(s in txt, rel, f"数据库设计未登记裸 SQL: {s}")
        c.require((ROOT / "migrations" / s).exists(), f"migrations/{s}", "13 个裸 SQL 不得被删除/移动（待用户确认）")
    changed_sql = changed_vs_baseline(["migrations"])
    for p in changed_sql:
        c.fail(p, "P1 不得执行/修改/移动 migrations 裸 SQL")
    # P1 零新增迁移/不改 ORM：复用 git 差异判断
    changed_backend = changed_vs_baseline(["backend"])
    for p in changed_backend:
        c.fail(p, "P1 不得新增迁移/修改 ORM/业务代码（backend diff 应为空）")
    c.note("DB design sections/ER/isolation/migration rollback/network_evidence/13 SQL list checked; zero migrations")


def check_security_runbook(c: Check) -> None:
    rel = "docs/status/LOCAL_AI_SECURITY_HYGIENE_RUNBOOK.md"
    txt = read_text(rel)
    for kw in ["风险报告", ".gitignore", "凭据轮换", "Git 索引清理", "待确认", "不执行", "SECRET_KEY", "非产品"]:
        c.require(kw in txt, rel, f"安全卫生手册缺少关键内容: {kw}")
    # 防泄漏：文档中不得出现 3 段 JWT 形态字符串（仅检查 P1 新增/改写文档，不读取 token 文件本身）
    jwt_re = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
    for doc in ARCH_DOCS + P1_STATUS_DOCS + ["README.md", "docs/README.md"]:
        t = read_text(doc)
        c.require(jwt_re.search(t) is None, doc, "疑似包含 JWT 形态明文（文档禁止写入 Token）")
    # 4 个敏感文件仍存在（未被删除/未读内容）
    for sensitive in ["p1c_session.json", "p1c_token.txt", "p2c_token.txt", "p2d_token.txt"]:
        c.require((ROOT / sensitive).exists(), sensitive, "P1 不得删除 token/session 文件（待用户确认后轮换/清理）")
    changed = changed_vs_baseline([p for p in BUSINESS_PATHS if p != "frontend"] + ["backend/core/config.py", "backend/scripts/smoke_live_api.py"])
    for p in changed:
        c.fail(p, "P1 不得修改代码/配置/密钥或执行不可逆清理")
    c.note("hygiene runbook content checked; no JWT pattern in P1 docs; sensitive files still present untouched; config/scripts unchanged")


def check_change_scope(c: Check) -> None:
    changed = set(changed_vs_baseline()) | set(untracked_files())
    allowed = []
    out_of_scope = []
    for p in sorted(changed):
        p_norm = p.replace("\\", "/")
        if p_norm == "README.md" or p_norm.startswith("docs/") or p_norm == "scripts/audit/local_ai_p1_architecture_check.py":
            allowed.append(p_norm)
        else:
            out_of_scope.append(p_norm)
    for p in out_of_scope:
        c.fail(p, "P1 改动范围越界：仅允许 README.md、docs/**、scripts/audit/local_ai_p1_architecture_check.py")
    c.note(f"P1 working-tree changes={len(allowed)} (docs/scripts/README only); out_of_scope={len(out_of_scope)}")


def check_acceptance_doc(c: Check) -> None:
    rel = "docs/status/LOCAL_AI_P1_ACCEPTANCE.md"
    txt = read_text(rel)
    c.require(bool(txt.strip()), rel, "P1 验收报告不存在或为空")
    for kw in ["执行摘要", "实际代码修改清单", "文档修改清单", "新增架构设计", "新旧领域映射", "数据模型设计", "事件模型设计", "权限模型设计", "API 合同", "前端信息架构", "P0 缺口处理结果", "未解决问题", "风险和待确认事项", "自动化架构检查结果", "测试结果", "P1 阶段状态"]:
        c.require(kw in txt, rel, f"P1 验收报告缺少必备章节: {kw}")
    # 只允许合法阶段状态；未全部通过不得 VERIFIED（本脚本只检查存在状态枚举，由验收人最终确认）
    c.require(re.search(r"(NOT_STARTED|IN_PROGRESS|BLOCKED|IMPLEMENTED|VERIFIED)", txt) is not None, rel, "验收报告未写 P1 阶段状态")
    c.note("P1 acceptance report sections checked")


def run() -> dict:
    checks: list[Check] = []
    specs = [
        ("baseline_files", "基线关键文件/目录存在", check_baseline_files),
        ("p0_docs_and_evidence_complete", "P0 文档/证据 JSON/脚本完整", check_p0_complete),
        ("p0_artifacts_unchanged", "P0 文档/证据 JSON/脚本未被 P1 修改", check_p0_evidence_unchanged),
        ("p0_migration_matrix_preserved", "P0 36 项迁移映射与分类统计保留", check_mapping_preserved),
        ("p0_gap_list_p1_status", "P0 20 项缺口与 P1 处理状态表", check_gap_list_p1_status),
        ("product_docs_unified", "产品定位在核心文档统一", check_product_docs),
        ("links_valid", "核心/P1 文档内部链接无失效", check_links),
        ("docs_index_registers_new_docs", "docs/README 登记全部新文档与分类", check_docs_index),
        ("old_red_blue_preserved", "旧红蓝/前端/业务文件未删除未改", check_old_red_blue_preserved),
        ("eleven_domains_defined", "11 个核心领域职责/实体/依赖完整", check_domains),
        ("logical_entities_assigned", "逻辑实体均有归属与复用映射", check_logical_entities),
        ("old_tables_mapped_to_new_entities", "旧表与新实体的归属/映射完整", check_old_table_mapping),
        ("test_tasks_old_purpose_preserved", "test_tasks 保持旧业务用途且无 AI 表混入", check_test_tasks_purpose),
        ("event_contract_complete", "统一事件合同（Envelope/trace/类型/兼容/脱敏）", check_event_contract),
        ("permission_matrix_complete", "权限矩阵覆盖 8 类 AI 资源与现有 RBAC 复用", check_permissions),
        ("api_contract_complete", "API 合同规范与现状/规划区分", check_api_contract),
        ("frontend_ia_complete", "前端 11 导航 IA 与状态口径", check_frontend_ia),
        ("development_monitor_positioned", "development-monitor 独立辅助定位", check_dev_monitor),
        ("unimplemented_not_claimed_implemented", "未实现的 P3–P10 能力未被伪装为已实现", check_unimplemented_not_ready),
        ("p2_p12_not_started", "P2–P12 阶段状态保持 NOT_STARTED", check_p2_p12_not_started),
        ("db_design_complete", "数据库设计/ER/隔离/迁移回滚/network_evidence/13 SQL", check_db_design),
        ("security_hygiene_runbook", "安全卫生手册无明文且不越界清理", check_security_runbook),
        ("p1_change_scope", "P1 改动仅限文档/脚本/README", check_change_scope),
        ("p1_acceptance_report", "P1 验收报告存在且章节完整", check_acceptance_doc),
    ]
    for cid, title, fn in specs:
        chk = Check(cid, title)
        try:
            fn(chk)
        except Exception as exc:  # 单项异常不终止整体，如实记 FAIL
            chk.fail("<check-exception>", f"{type(exc).__name__}: {exc}")
        checks.append(chk)

    failed = [c for c in checks if c.failures]
    # 基线信息（只读）
    code, head = git("rev-parse", "HEAD")
    code2, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    out = {
        "schema_version": 1,
        "task": "TASK-LOCAL-AI-P1-001",
        "phase": "P1",
        "check_name": "local_ai_p1_architecture_check",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repo": ROOT.name,
        "git": {
            "baseline_head": BASELINE_HEAD,
            "current_head": head if code == 0 else "UNKNOWN",
            "branch": branch if code2 == 0 else "UNKNOWN",
        },
        "mode": "read-only (no DB writes, no business-code changes, no secrets printed)",
        "reuse_p0_evidence": {
            "note": "P0 audit script executes top-level scan on import; P1 reuses P0 evidence JSON instead of re-running/re-implementing repository scans. P0 evidence files are required unchanged.",
            "p0_evidence_files": P0_EVIDENCE,
        },
        "overall": "PASS" if not failed else "FAIL",
        "summary": {
            "total_checks": len(checks),
            "passed": len(checks) - len(failed),
            "failed": len(failed),
            "failed_check_ids": [c.id for c in failed],
        },
        "checks": [c.as_dict() for c in checks],
    }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LOCAL_AI P1 read-only architecture consistency check")
    parser.add_argument("--json", "--output", dest="output", default=str(DEFAULT_OUT), help="output JSON path")
    parser.add_argument("--summary-only", action="store_true", help="only print summary to stdout")
    args = parser.parse_args(argv)

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = (ROOT / out_path).resolve()
    result = run()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "output": str(out_path),
        "overall": result["overall"],
        "total_checks": result["summary"]["total_checks"],
        "passed": result["summary"]["passed"],
        "failed": result["summary"]["failed"],
        "failed_check_ids": result["summary"]["failed_check_ids"],
    }
    if not args.summary_only:
        summary["failed_details"] = [
            {"id": c["id"], "failures": c["failures"]} for c in result["checks"] if c["failures"]
        ]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if result["overall"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())