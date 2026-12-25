"""Grype 适配器（TASK-TOOL-001）

能力：读取 Syft 生成的 SBOM 文件（syft-json），做依赖漏洞匹配，输出去重后的漏洞清单。
安全约束：
- 只接受存在的本地 SBOM 文件（.json，大小 ≤ 100MB）；路径不由 HTTP 查询参数直接传入；
- 固定参数：`<binary> sbom:<path> -o json --quiet`，`shell=False` + 超时 + 输出上限；
- 只读匹配 **本地** 漏洞数据库快照（不联网更新数据库，不访问外部网络）。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    ToolAdapter,
    authorization_gate,
)
from backend.services.tool_result import normalize_severity

MAX_SBOM_BYTES = 100 * 1024 * 1024
SEVERITY_BUCKETS = ("critical", "high", "medium", "low", "info")


def validate_sbom_path(raw: Optional[str]) -> Path:
    text = (raw or "").strip()
    if not text:
        raise ValueError("未提供 Syft 生成的 SBOM 文件路径")
    if "://" in text:
        raise ValueError("SBOM 只接受本机文件路径，不接受 URL")
    path = Path(text)
    if not path.is_absolute():
        raise ValueError("SBOM 路径必须是绝对路径")
    if not path.exists():
        raise ValueError("SBOM 文件不存在")
    if not path.is_file():
        raise ValueError("SBOM 路径不是文件")
    if path.suffix.lower() != ".json":
        raise ValueError("SBOM 文件必须是 .json（syft-json 输出）")
    size = path.stat().st_size
    if size <= 0:
        raise ValueError("SBOM 文件为空")
    if size > MAX_SBOM_BYTES:
        raise ValueError(f"SBOM 文件过大（{size} 字节 > {MAX_SBOM_BYTES}）")
    return path.resolve()


class GrypeAdapter(ToolAdapter):
    tool_key = "grype"
    name = "Grype"
    adapter_version = "0.1.0"
    kind = "cli"
    requires_target = False
    binary_candidates = ["grype"]
    version_args = ["version"]
    capabilities = ["sca.dependency_vulnerability"]
    limitations = [
        "漏洞结论来自 Grype 本地漏洞数据库快照，不联网更新，不代表最新披露状态",
        "只匹配 SBOM 里列出的依赖组件；未进入 SBOM 的组件不在检查范围",
        "命中漏洞记录不代表一定可利用，需结合版本与运行时上下文人工确认",
    ]

    # ---- 阶段 4 / 5 ----

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        try:
            path = validate_sbom_path(ctx.sbom_path)
        except ValueError as exc:
            return AdapterCheck(ok=False, reasons=[f"SBOM 输入不可用: {exc}"])
        return AdapterCheck(ok=True, reasons=[], details={"sbom_path": str(path)})

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        return authorization_gate(ctx.environment, ctx.project, require_environment=False)

    # ---- 命令构造 ----

    def build_command(self, ctx: AdapterContext, binary: str) -> List[str]:
        path = validate_sbom_path(ctx.sbom_path)
        return [binary, f"sbom:{path}", "-o", "json", "--quiet"]

    # ---- 输出解析 ----

    def parse_output(self, proc: Dict[str, Any], ctx: AdapterContext) -> AdapterOutcome:
        limitations = list(self.limitations)
        raw: bytes = proc.get("stdout") or b""
        elapsed_ms = proc.get("elapsed_ms")
        if proc.get("timed_out") or proc.get("error"):
            return AdapterOutcome(
                status="failed",
                summary=f"Grype 依赖漏洞匹配失败：{proc.get('error') or '执行超时'}",
                error=proc.get("error") or "执行超时",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )
        if proc.get("truncated"):
            return AdapterOutcome(
                status="failed",
                summary="Grype 依赖漏洞匹配失败：输出超过上限被截断，无法解析完整结果",
                error="grype JSON 输出超过上限（已截断）",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except (ValueError, TypeError) as exc:
            return AdapterOutcome(
                status="failed",
                summary=f"Grype 输出解析失败：{exc}",
                error=f"grype json 解析失败: {exc}",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )

        matches = data.get("matches") if isinstance(data, dict) else None
        if not isinstance(matches, list):
            matches = []

        findings: List[Dict[str, Any]] = []
        seen = set()
        by_severity = {bucket: 0 for bucket in SEVERITY_BUCKETS}
        packages = set()
        for match in matches:
            if not isinstance(match, dict):
                continue
            vuln = match.get("vulnerability") if isinstance(match.get("vulnerability"), dict) else {}
            artifact = match.get("artifact") if isinstance(match.get("artifact"), dict) else {}
            vuln_id = str(vuln.get("id") or "").strip()
            pkg_name = str(artifact.get("name") or "").strip()
            pkg_version = str(artifact.get("version") or "").strip()
            key = (vuln_id, pkg_name, pkg_version)
            if key in seen:
                continue
            seen.add(key)
            severity = normalize_severity(vuln.get("severity"))
            by_severity[severity] += 1
            packages.add(f"{pkg_name}@{pkg_version}")
            fix = vuln.get("fix") if isinstance(vuln.get("fix"), dict) else {}
            fixed_versions = [str(v) for v in (fix.get("versions") or []) if str(v).strip()]
            findings.append(
                {
                    "kind": "dependency_vulnerability",
                    "severity": severity,
                    "summary": f"{vuln_id or '未知漏洞'} 影响 {pkg_name} {pkg_version}".strip(),
                    "detail": str(vuln.get("description") or "")[:600],
                    "vulnerability_id": vuln_id,
                    "package": pkg_name,
                    "version": pkg_version,
                    "fixed_versions": fixed_versions,
                    "artifact_type": artifact.get("type"),
                }
            )

        metrics = {
            "matches": len(matches),
            "unique_vulnerabilities": len(findings),
            "packages_affected": len(packages),
            "by_severity": by_severity,
            "elapsed_ms": elapsed_ms,
        }
        evidence = [
            {
                "data_type": "grype_vulnerabilities",
                "content": raw,
                "source": f"grype sbom:{ctx.sbom_path or ''}",
            }
        ]
        summary = (
            f"Grype 依赖漏洞匹配完成：去重后 {len(findings)} 条漏洞（"
            f"critical {by_severity['critical']} / high {by_severity['high']} / "
            f"medium {by_severity['medium']} / low {by_severity['low']}）"
        )
        return AdapterOutcome(
            status="executed",
            summary=summary,
            findings=findings,
            metrics=metrics,
            evidence=evidence,
            limitations=limitations,
            tool_version=None,
        )


def is_within(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath([str(path), str(root)]) == str(root)
    except ValueError:
        return False