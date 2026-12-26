"""工具适配器基类（TASK-TOOL-001 / 第一批安全工具）

适配器的职责边界（与用户批准范围一致）：
- 只读、受限、可审计：命令行由白名单固定参数 + 经过校验的入参拼成**列表**，
  以 ``subprocess.run(..., shell=False)`` 执行，带强制超时和输出上限；
- **不**执行仓库里的任何脚本、**不**安装依赖、**不**触发构建 / 测试 / 部署；
- 安装检测以真实 ``shutil.which`` + 版本命令为准，找不到就是 ``not_installed``；
- 环境检测（兼容性）与授权检查复用平台既有口径（隔离验证证据、目标范围与固定解析地址、
  环境/项目授权有效期），不另造一套判定。

注意：本模块**不是** HTTP 执行入口。适配器只被生命周期评估与任务执行链内部调用，
不对外暴露"每个工具一个执行 API"。
"""

from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

PROBE_TIMEOUT_SECONDS = 5
DEFAULT_MAX_OUTPUT_BYTES = 1024 * 1024


@dataclass
class AdapterContext:
    """一次兼容性 / 授权 / 执行评估的上下文（全部字段可为空）。"""

    environment: Any = None
    target: Any = None
    project: Any = None
    project_profile: Any = None
    repo_path: Optional[str] = None
    sbom_path: Optional[str] = None
    ports: Optional[str] = None
    timeout_seconds: int = 30
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES
    # TASK-TOOL-001：内置 Python 适配器（http / dns / tls / host_audit）的入参
    params: Dict[str, Any] = field(default_factory=dict)
    # TASK-EXECUTION-004：受监督子进程钩子（由 `services/tool_run.py` 注入），
    # 只有拿到钩子的适配器才能启动真实进程；没有钩子必须如实拒绝，不许退回 run_subprocess。
    process_hook: Optional[Any] = None
    # 本次执行的真实剩余时限（秒，由预算/超时取最小值算出）
    deadline_seconds: Optional[float] = None
    # 入队前的预检上下文：此时还没有注入进程钩子，适配器不能用"没有钩子"自我拦截
    precheck: bool = False


@dataclass
class AdapterCheck:
    """兼容性 / 授权检查结果。"""

    ok: bool
    reasons: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": bool(self.ok), "reasons": list(self.reasons), "details": dict(self.details)}


@dataclass
class AdapterOutcome:
    """适配器执行结果（由生命周期 / 执行器再包成统一 tool_result 契约）。"""

    status: str  # executed | failed | blocked
    summary: str
    findings: List[Dict[str, Any]] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    evidence: List[Dict[str, Any]] = field(default_factory=list)  # {"data_type","content": bytes,"source"}
    limitations: List[str] = field(default_factory=list)
    error: Optional[str] = None
    tool_version: Optional[str] = None
    command: Optional[List[str]] = None


def utcnow_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def run_subprocess(
    cmd: List[str],
    *,
    timeout: int = 30,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
) -> Dict[str, Any]:
    """受限 subprocess：列表参数、shell=False、强制超时、输出截断。

    返回 dict：``ok / returncode / stdout(bytes) / stderr(bytes) / timed_out /
    truncated / elapsed_ms / error``。
    """
    started = time.monotonic()
    try:
        proc = subprocess.run(  # noqa: S603 - 由适配器构造的固定参数列表，shell=False
            list(cmd),
            capture_output=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "returncode": None,
            "stdout": b"",
            "stderr": b"",
            "timed_out": True,
            "truncated": False,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "error": f"命令超时（>{timeout}s），已强制终止",
        }
    except OSError as exc:
        return {
            "ok": False,
            "returncode": None,
            "stdout": b"",
            "stderr": b"",
            "timed_out": False,
            "truncated": False,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "error": f"无法启动进程: {exc.__class__.__name__}: {exc}",
        }
    raw_out = proc.stdout or b""
    raw_err = proc.stderr or b""
    truncated = len(raw_out) > max_output_bytes
    stdout = raw_out[:max_output_bytes]
    stderr = raw_err[: min(max_output_bytes, 64 * 1024)]
    error = None
    if proc.returncode != 0:
        text = stderr.decode("utf-8", errors="replace").strip() or stdout.decode("utf-8", errors="replace").strip()
        first = text.splitlines()[0][:300] if text else f"退出码 {proc.returncode}"
        error = f"退出码 {proc.returncode}: {first}"
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "timed_out": False,
        "truncated": truncated,
        "elapsed_ms": int((time.monotonic() - started) * 1000),
        "error": error,
    }


class ToolAdapter:
    """适配器基类。子类需给出 tool_key / binary_candidates / 兼容性 / 命令构造 / 解析。"""

    tool_key: str = ""
    name: str = ""
    adapter_version: str = "0.1.0"
    kind: str = "cli"  # cli | service
    requires_target: bool = False
    binary_candidates: List[str] = []
    version_args: List[str] = ["--version"]
    capabilities: List[str] = []
    limitations: List[str] = []

    # ---- 安装检测（真实探测） ----

    def resolve_binary(self) -> Optional[str]:
        for candidate in self.binary_candidates:
            path = shutil.which(candidate)
            if path:
                return path
        return None

    def probe_version(self, binary_path: str) -> Dict[str, Any]:
        command = [binary_path, *self.version_args]
        proc = run_subprocess(command, timeout=PROBE_TIMEOUT_SECONDS, max_output_bytes=4096)
        text = (proc["stdout"] + proc["stderr"]).decode("utf-8", errors="replace").strip()
        first_line = text.splitlines()[0][:160] if text else ""
        return {
            "version": first_line or (f"退出码 {proc['returncode']}" if proc["returncode"] is not None else "未知"),
            "command": " ".join(command),
            "ok": bool(proc["ok"]),
        }

    def detect_installation(self) -> Dict[str, Any]:
        path = self.resolve_binary()
        if not path:
            return {
                "status": "not_installed",
                "path": None,
                "version": None,
                "probe_command": None,
                "detail": f"执行节点 PATH 中未找到 {' / '.join(self.binary_candidates) or self.tool_key}",
            }
        probe = self.probe_version(path)
        return {
            "status": "installed",
            "path": path,
            "version": probe["version"],
            "probe_command": probe["command"],
            "detail": f"已找到可执行文件 {path}",
        }

    # ---- 环境检测 / 授权检查（子类实现；基类给一个默认：必须提供环境与目标） ----

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        reasons: List[str] = []
        if ctx.environment is None:
            reasons.append("未提供环境上下文，无法判定兼容性")
        if self.requires_target and ctx.target is None:
            reasons.append("未提供已登记目标（target）")
        return AdapterCheck(ok=not reasons, reasons=reasons)

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        reasons: List[str] = []
        if ctx.environment is None:
            reasons.append("未提供环境上下文，无法判定授权")
        return AdapterCheck(ok=not reasons, reasons=reasons)

    # ---- 命令构造（子类实现；必须做入参校验并抛 ValueError） ----

    def build_command(self, ctx: AdapterContext, binary: str) -> List[str]:  # pragma: no cover - 抽象
        raise NotImplementedError

    # ---- 输出解析（子类实现） ----

    def parse_output(self, proc: Dict[str, Any], ctx: AdapterContext) -> AdapterOutcome:  # pragma: no cover
        raise NotImplementedError

    # ---- 执行：检测 → 兼容 → 授权 → 命令 → 受限 subprocess → 解析 ----

    def run(self, ctx: AdapterContext) -> AdapterOutcome:
        install = self.detect_installation()
        if install["status"] != "installed":
            return AdapterOutcome(
                status="blocked",
                summary=f"{self.name} 未安装：{install['detail']}",
                error=install["detail"],
                limitations=list(self.limitations),
            )
        compat = self.compatibility(ctx)
        if not compat.ok:
            return AdapterOutcome(
                status="blocked",
                summary=f"{self.name} 环境检测未通过：{'；'.join(compat.reasons)}",
                error="；".join(compat.reasons),
                limitations=list(self.limitations),
                tool_version=install.get("version"),
            )
        authz = self.authorization(ctx)
        if not authz.ok:
            return AdapterOutcome(
                status="blocked",
                summary=f"{self.name} 授权检查未通过：{'；'.join(authz.reasons)}",
                error="；".join(authz.reasons),
                limitations=list(self.limitations),
                tool_version=install.get("version"),
            )
        try:
            cmd = self.build_command(ctx, install["path"])
        except ValueError as exc:
            return AdapterOutcome(
                status="blocked",
                summary=f"{self.name} 参数校验未通过：{exc}",
                error=str(exc),
                limitations=list(self.limitations),
                tool_version=install.get("version"),
            )
        timeout = max(5, min(int(ctx.timeout_seconds or 30), 300))
        proc = run_subprocess(cmd, timeout=timeout, max_output_bytes=ctx.max_output_bytes)
        outcome = self.parse_output(proc, ctx)
        outcome.tool_version = outcome.tool_version or install.get("version")
        outcome.command = cmd
        return outcome


class PythonAdapter(ToolAdapter):
    """内置 Python 适配器基类（无外部二进制）。

    与 CLI 适配器的区别：
    - 没有"可执行文件"，安装检测直接看运行时（Python）是否可用，并如实标注 ``builtin``；
    - 不做 subprocess，而是由子类实现 ``observe(ctx)`` 做**真实网络 / 文件读取**；
    - 超时由子类在 socket / urllib 层设置，UI 上仍显示工具超时预算。

    仍然遵守同一套门禁顺序：环境（隔离）→ 授权 → 参数校验 → 真实观测 → 统一结果。
    """

    kind: str = "builtin"
    install_method: str = "builtin"
    requires_target: bool = True
    binary_candidates: List[str] = []

    def resolve_binary(self) -> Optional[str]:
        import sys

        return sys.executable

    def probe_version(self, binary_path: str) -> Dict[str, Any]:
        import sys

        return {"version": f"python {sys.version.split()[0]}", "command": "builtin", "ok": True}

    def detect_installation(self) -> Dict[str, Any]:
        import sys

        return {
            "status": "installed",
            "path": sys.executable,
            "version": f"python {sys.version.split()[0]}",
            "probe_command": "builtin",
            "detail": "内置 Python 适配器，随控制面进程提供（无需外部二进制）",
        }

    def build_command(self, ctx: AdapterContext, binary: str) -> List[str]:  # pragma: no cover - 不使用
        raise NotImplementedError("内置 Python 适配器不构造命令行")

    def observe(self, ctx: AdapterContext) -> AdapterOutcome:  # pragma: no cover - 抽象
        raise NotImplementedError

    def run(self, ctx: AdapterContext) -> AdapterOutcome:
        install = self.detect_installation()
        compat = self.compatibility(ctx)
        if not compat.ok:
            return AdapterOutcome(
                status="blocked",
                summary=f"{self.name} 环境检测未通过：{'；'.join(compat.reasons)}",
                error="；".join(compat.reasons),
                limitations=list(self.limitations),
                tool_version=install.get("version"),
            )
        authz = self.authorization(ctx)
        if not authz.ok:
            return AdapterOutcome(
                status="blocked",
                summary=f"{self.name} 授权检查未通过：{'；'.join(authz.reasons)}",
                error="；".join(authz.reasons),
                limitations=list(self.limitations),
                tool_version=install.get("version"),
            )
        try:
            outcome = self.observe(ctx)
        except ValueError as exc:
            return AdapterOutcome(
                status="blocked",
                summary=f"{self.name} 参数校验未通过：{exc}",
                error=str(exc),
                limitations=list(self.limitations),
                tool_version=install.get("version"),
            )
        outcome.tool_version = outcome.tool_version or install.get("version")
        return outcome


# --- 共用门禁：环境隔离 / 目标范围 / 授权（复用平台既有口径，不另造判定） ------------
def environment_isolation_reasons(env: Any) -> List[str]:
    """阶段 4「环境检测」：隔离级别 + 隔离验证证据（与 policy_engine 执行隔离检查同口径）。"""
    from backend.services.environment_service import ALLOWED_ISOLATION_LEVELS

    reasons: List[str] = []
    if (getattr(env, "isolation_level", "") or "") not in ALLOWED_ISOLATION_LEVELS:
        reasons.append(
            f"环境隔离级别 {getattr(env, 'isolation_level', None)!r} 不满足执行要求（需 {' / '.join(ALLOWED_ISOLATION_LEVELS)}）"
        )
    evidence = env.isolation_evidence if isinstance(getattr(env, "isolation_evidence", None), dict) else None
    if not getattr(env, "isolation_verified", False) or not evidence or evidence.get("passed") is not True:
        reasons.append("环境尚未通过隔离验证（缺少通过的隔离验证证据）")
    return reasons


def target_scope_reasons(env: Any, target: Any) -> List[str]:
    """阶段 4「环境检测」：目标启用 + 授权网段 + 固定解析地址（防 DNS 漂移）。"""
    from backend.services.environment_service import check_target_in_scope, check_target_pinning

    reasons: List[str] = []
    if not getattr(target, "enabled", False):
        reasons.append("目标已停用（enabled = false）")
    in_scope, scope_detail, _ = check_target_in_scope(target, env.network_cidr)
    if not in_scope:
        reasons.append(f"目标不在授权网络范围: {scope_detail}")
    pinned_ok, pinned_detail, _ = check_target_pinning(target, env.network_cidr)
    if not pinned_ok:
        reasons.append(f"目标固定解析地址校验失败: {pinned_detail}")
    return reasons


def authorization_gate(env: Any, project: Any, *, require_environment: bool = True) -> AdapterCheck:
    """阶段 5「授权检查」：复用 policy_engine 的项目授权 / 环境授权判定（含有效期）。"""
    from backend.services.policy_engine import (
        _environment_authorization_check,
        _project_authorization_check,
    )

    reasons: List[str] = []
    details: Dict[str, Any] = {}
    if env is not None:
        env_check = _environment_authorization_check(env)
        details["environment_authorization"] = env_check.detail
        if not env_check.passed:
            reasons.append(env_check.detail)
    elif require_environment:
        reasons.append("未提供环境上下文，无法校验环境授权")
    if project is not None:
        project_check = _project_authorization_check(project)
        details["project_authorization"] = project_check.detail
        if not project_check.passed:
            reasons.append(project_check.detail)
    else:
        reasons.append("未提供项目上下文，无法校验项目授权")
    return AdapterCheck(ok=not reasons, reasons=reasons, details=details)