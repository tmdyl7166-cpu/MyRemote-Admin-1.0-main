"""Syft 适配器（TASK-TOOL-001）

能力：只读读取项目源码目录，生成依赖组成清单（SBOM，syft-json）。
安全约束：
- 只接受本机绝对目录路径，且必须是项目档案 `project_profiles.repo_path` 已登记的路径
  （或调用方显式给出的、经过 `validate_repo_path` 的路径）；
- 固定参数：`<binary> dir:<path> -o syft-json --quiet`，`shell=False` + 超时 + 输出上限；
- **不**执行仓库内任何脚本、**不**安装依赖、**不**联网、不触发构建。
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any, Dict, List, Optional

from backend.services.project_profile.git_reader import validate_repo_path
from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    ToolAdapter,
    authorization_gate,
)

MAX_FINDING_PACKAGES = 200


class SyftAdapter(ToolAdapter):
    tool_key = "syft"
    name = "Syft"
    adapter_version = "0.1.0"
    kind = "cli"
    requires_target = False
    binary_candidates = ["syft"]
    version_args = ["version"]
    capabilities = ["sca.sbom"]
    limitations = [
        "只对源码目录做静态读取生成 SBOM；不执行仓库脚本、不安装依赖、不访问网络",
        "findings 最多列出前 200 个组件，完整 SBOM 见证据文件（syft_sbom）",
        "生成的是依赖组成清单，不代表其中一定有漏洞（漏洞匹配由 Grype 完成）",
    ]

    # ---- 路径解析 ----

    @staticmethod
    def resolve_repo_path(ctx: AdapterContext) -> str:
        raw = ctx.repo_path or getattr(ctx.project_profile, "repo_path", None)
        path = validate_repo_path(raw)
        return str(path)

    # ---- 阶段 4 / 5 ----

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        try:
            path = self.resolve_repo_path(ctx)
        except ValueError as exc:
            return AdapterCheck(ok=False, reasons=[f"源码目录不可用: {exc}"])
        return AdapterCheck(ok=True, reasons=[], details={"repo_path": path})

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        # 源码目录扫描不依赖环境授权与隔离级别，只要求项目授权有效
        return authorization_gate(ctx.environment, ctx.project, require_environment=False)

    # ---- 命令构造 ----

    def build_command(self, ctx: AdapterContext, binary: str) -> List[str]:
        path = self.resolve_repo_path(ctx)
        return [binary, f"dir:{path}", "-o", "syft-json", "--quiet"]

    # ---- 输出解析 ----

    def parse_output(self, proc: Dict[str, Any], ctx: AdapterContext) -> AdapterOutcome:
        limitations = list(self.limitations)
        raw: bytes = proc.get("stdout") or b""
        elapsed_ms = proc.get("elapsed_ms")
        if proc.get("timed_out") or proc.get("error"):
            return AdapterOutcome(
                status="failed",
                summary=f"Syft 依赖清单生成失败：{proc.get('error') or '执行超时'}",
                error=proc.get("error") or "执行超时",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )
        if proc.get("truncated"):
            return AdapterOutcome(
                status="failed",
                summary="Syft 依赖清单生成失败：输出超过上限被截断，无法解析完整 SBOM",
                error="SBOM 输出超过输出上限（已截断）",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except (ValueError, TypeError) as exc:
            return AdapterOutcome(
                status="failed",
                summary=f"Syft 输出解析失败：{exc}",
                error=f"syft-json 解析失败: {exc}",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )

        artifacts = data.get("artifacts") if isinstance(data, dict) else None
        if not isinstance(artifacts, list):
            artifacts = []
        type_counter: Counter = Counter()
        findings: List[Dict[str, Any]] = []
        for art in artifacts:
            if not isinstance(art, dict):
                continue
            name = str(art.get("name") or "").strip()
            version = str(art.get("version") or "").strip()
            typ = str(art.get("type") or "unknown")
            type_counter[typ] += 1
            if len(findings) < MAX_FINDING_PACKAGES:
                findings.append(
                    {
                        "kind": "sbom_package",
                        "severity": "info",
                        "summary": f"{name} {version}".strip() or "(未命名组件)",
                        "detail": f"type={typ} purl={art.get('purl') or ''}",
                        "package": name,
                        "version": version,
                        "type": typ,
                    }
                )

        distro = data.get("distro") if isinstance(data, dict) else None
        metrics: Dict[str, Any] = {
            "artifacts": len(artifacts),
            "artifact_types": dict(type_counter),
            "elapsed_ms": elapsed_ms,
            "findings_truncated": max(0, len(artifacts) - len(findings)),
        }
        if isinstance(distro, dict) and distro.get("name"):
            metrics["distro"] = f"{distro.get('name')} {distro.get('version') or ''}".strip()
        evidence = [
            {
                "data_type": "syft_sbom",
                "content": raw,
                "source": f"syft dir:{self.resolve_repo_path(ctx) if (ctx.repo_path or getattr(ctx.project_profile, 'repo_path', None)) else ''}",
            }
        ]
        return AdapterOutcome(
            status="executed",
            summary=f"Syft 依赖清单生成完成：识别 {len(artifacts)} 个组件（{len(type_counter)} 种类型）",
            findings=findings,
            metrics=metrics,
            evidence=evidence,
            limitations=limitations,
        )