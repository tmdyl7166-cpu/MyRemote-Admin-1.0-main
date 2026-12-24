"""环境识别（A2）：对已登记环境做真实的系统 / 服务 / 依赖 / 能力识别。

设计口径：
- 只做**被动可观察**的识别：HTTP 响应头 / 页面标题、TCP 服务 banner 前 256 字节、端口提示表。
- 不做漏洞探测、不尝试登录、不发送任何利用载荷；不读取、不展示任何凭据。
- 识别结果只回答三个问题：这台/这个目标是什么、平台有哪些依赖是否就绪、当前环境能用哪些攻方能力。
- 能力可执行性必须同时满足：能力目录 status=available、runner 真实注册、目标类型在支持范围内。
  缺任何一条都如实写 `executable=false` 并给出原因，不允许"看起来能跑"。
"""

from __future__ import annotations

import re
import socket
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import (
    CapabilityCatalog,
    EnvironmentTargets,
    TestEnvironments,
)
from backend.services.environment_service import (
    docker_daemon_reachable,
    extract_host,
    target_base_url,
)

# 端口 → 常见服务（仅提示，不作为结论）
PORT_HINTS: Dict[int, str] = {
    22: "ssh",
    80: "http",
    443: "https",
    445: "smb",
    1433: "mssql",
    3306: "mysql",
    3389: "rdp",
    5432: "postgresql",
    5900: "vnc",
    6379: "redis",
    8000: "http-alt",
    8020: "http-alt",
    8080: "http-alt",
    8787: "http-alt",
}

# banner 特征 → 服务名
BANNER_PATTERNS: Tuple[Tuple[re.Pattern, str], ...] = (
    (re.compile(rb"^SSH-(\d\.\d)-(\S+)"), "ssh"),
    (re.compile(rb"^HTTP/1\.[01] \d{3}"), "http"),
    (re.compile(rb"^\+OK|^-ERR", re.IGNORECASE), "redis"),
    (re.compile(rb"^RFB \d{3}\.\d{3}"), "vnc"),
    (re.compile(rb"^\x00\x00\x00\xa4\xffSMB"), "smb"),
    (re.compile(rb"^220[ -]", re.IGNORECASE), "ftp/smtp"),
)

# 能力 → 支持的目标类型（与 runners 实际能力对齐；planned 能力也登记，但 executable 由目录状态决定）
CAPABILITY_TARGET_SUPPORT: Dict[str, Tuple[str, ...]] = {
    "web.http_baseline": ("web_service", "auth_service"),
    "identity.authz_matrix": ("auth_service", "web_service"),
    "data.integrity_probe": ("receiver_endpoint", "wallet_test_chain"),
    "web.asset_enum": ("web_service",),
    "network.port_surface": ("web_service", "auth_service", "receiver_endpoint", "wallet_test_chain"),
    "data.authorized_crawler": ("web_service",),
    "vuln.public_threat_template": ("web_service", "auth_service"),
    "chain.orchestration": ("web_service", "auth_service", "receiver_endpoint", "wallet_test_chain"),
}

TITLE_PATTERN = re.compile(r"<title[^>]*>(.{0,120}?)</title>", re.IGNORECASE | re.DOTALL)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _os_hint(server: Optional[str], banner: Optional[str]) -> Optional[str]:
    """从服务端标识给出操作系统**提示**（不是结论）。"""
    text = f"{server or ''} {banner or ''}".lower()
    if not text.strip():
        return None
    if any(k in text for k in ("microsoft-iis", "win32", "windows", "microsoft-httpapi")):
        return "Windows（由服务端标识推断）"
    if any(k in text for k in ("ubuntu", "debian", "centos", "linux", "nginx", "apache")):
        return "Linux/类 Unix（由服务端标识推断）"
    if "openssh" in text:
        return "OpenSSH 主机（系统类型未定）"
    return None


def fingerprint_tcp(host: str, port: int, timeout: float = 2.0) -> Dict[str, Any]:
    """TCP 连接 + 读取最多 256 字节 banner（服务主动发送时才有）。"""
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(min(timeout, 1.5))
            banner = b""
            try:
                banner = sock.recv(256)
            except (socket.timeout, OSError):
                banner = b""
    except OSError as exc:
        return {
            "reachable": False,
            "service": None,
            "banner": None,
            "detail": f"TCP 连接失败: {exc.__class__.__name__}",
        }
    service = None
    for pattern, name in BANNER_PATTERNS:
        if banner and pattern.search(banner):
            service = name
            break
    return {
        "reachable": True,
        "service": service or PORT_HINTS.get(port),
        "banner": banner.decode("latin-1", errors="replace").strip()[:120] or None,
        "detail": "TCP 连接成功",
    }


def fingerprint_http(target: EnvironmentTargets, timeout: float = 3.0) -> Dict[str, Any]:
    """受限 GET：只看响应头与标题，不跟随跳转、不走系统代理。"""
    url = target_base_url(target)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            resp = client.get(url)
        body = resp.text[:16384] if resp.content else ""
        title_match = TITLE_PATTERN.search(body)
        return {
            "reachable": True,
            "url": url,
            "status_code": resp.status_code,
            "server": resp.headers.get("server"),
            "powered_by": resp.headers.get("x-powered-by"),
            "content_type": (resp.headers.get("content-type") or "").split(";")[0] or None,
            "title": title_match.group(1).strip() if title_match else None,
            "detail": "HTTP 响应头已读取",
        }
    except Exception as exc:  # noqa: BLE001 - 任何网络异常都收敛为不可达
        return {
            "reachable": False,
            "url": url,
            "status_code": None,
            "server": None,
            "powered_by": None,
            "content_type": None,
            "title": None,
            "detail": f"HTTP 指纹读取失败: {exc.__class__.__name__}",
        }


def identify_target(target: EnvironmentTargets, timeout: float = 3.0) -> Dict[str, Any]:
    """识别单个目标：HTTP 指纹（Web 类）或 TCP banner（其他）。"""
    host = extract_host(target.address) or ""
    entry: Dict[str, Any] = {
        "target_id": target.target_id,
        "name": target.name,
        "target_type": target.target_type,
        "address": target.address,
        "port": target.port,
        "verified_ips": list(target.verified_ips or []),
        "reachable": False,
        "transport": None,
        "service": None,
        "banner": None,
        "http": None,
        "os_hint": None,
        "notes": [],
    }
    if target.target_type in ("web_service", "auth_service", "receiver_endpoint"):
        http = fingerprint_http(target, timeout=timeout)
        entry["http"] = http
        entry["transport"] = "http"
        entry["reachable"] = bool(http["reachable"])
        if http["reachable"]:
            entry["service"] = "http"
            entry["notes"].append(f"HTTP {http['status_code']}")
        else:
            entry["notes"].append(http["detail"])
    else:
        tcp = fingerprint_tcp(host, target.port or 80, timeout=timeout)
        entry["transport"] = "tcp"
        entry["reachable"] = bool(tcp["reachable"])
        entry["service"] = tcp["service"]
        entry["banner"] = tcp["banner"]
        entry["notes"].append(tcp["detail"])
        if tcp["banner"]:
            entry["notes"].append(f"banner: {tcp['banner'][:60]}")
    entry["os_hint"] = _os_hint(
        (entry["http"] or {}).get("server") if entry["http"] else None,
        entry["banner"],
    )
    if not entry["os_hint"] and entry["reachable"]:
        entry["notes"].append("服务端未暴露可推断系统的标识")
    return entry


def _runner_available(runner_key: Optional[str]) -> bool:
    if not runner_key:
        return False
    try:
        from backend.services.runners import has_runner

        return bool(has_runner(runner_key))
    except Exception:  # noqa: BLE001 - 注册表异常不应让识别整体失败
        return False


def _capability_matrix(capabilities: Iterable[CapabilityCatalog], targets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for cap in capabilities:
        supported = CAPABILITY_TARGET_SUPPORT.get(cap.capability_key, ())
        matched = [t["target_id"] for t in targets if t["target_type"] in supported and t["reachable"]]
        runner_ok = _runner_available(cap.runner_key)
        if cap.status != "available":
            executable = False
            reason = f"能力目录状态为 {cap.status}，尚无执行器"
        elif not runner_ok:
            executable = False
            reason = f"runner {cap.runner_key} 未注册"
        elif not supported:
            executable = False
            reason = "未登记该能力支持的目标类型"
        elif not matched:
            executable = False
            reason = f"当前环境没有可达的 {list(supported)} 类型目标"
        else:
            executable = True
            reason = f"可对 {len(matched)} 个已识别目标执行"
        rows.append(
            {
                "capability_key": cap.capability_key,
                "name": cap.name,
                "status": cap.status,
                "runner_key": cap.runner_key,
                "runner_available": runner_ok,
                "supported_target_types": list(supported),
                "matched_targets": matched,
                "executable": executable,
                "reason": reason,
            }
        )
    return rows


def _dependencies(db: Session, env: TestEnvironments, targets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []
    reachable = [t for t in targets if t["reachable"]]
    checks.append(
        {
            "name": "target_reachability",
            "ok": bool(reachable) and len(reachable) == len(targets),
            "detail": f"可达 {len(reachable)}/{len(targets)} 个目标",
        }
    )
    config = env.config if isinstance(env.config, dict) else {}
    execution_node = str(config.get("execution_node") or "local-restricted")
    if execution_node == "docker":
        ok, detail = docker_daemon_reachable()
        checks.append({"name": "docker_daemon", "ok": bool(ok), "detail": detail})
    else:
        checks.append(
            {
                "name": "execution_node",
                "ok": True,
                "detail": f"执行节点 {execution_node}（无需 Docker）",
            }
        )
    checks.append(
        {
            "name": "isolation_evidence",
            "ok": bool(env.isolation_verified),
            "detail": "已有隔离验证证据" if env.isolation_verified else "尚未通过隔离检查",
        }
    )
    auth_targets = [t for t in targets if t["target_type"] == "auth_service"]
    if auth_targets:
        from backend.services.credentials import environment_credential

        bound = environment_credential(db, env)
        checks.append(
            {
                "name": "credential_binding",
                "ok": bound is not None,
                "detail": "环境已绑定凭据引用" if bound is not None else "存在认证类目标但环境未绑定凭据（认证类能力将无法执行）",
            }
        )
    return checks


def recognize_environment(db: Session, env: TestEnvironments) -> Dict[str, Any]:
    """执行一次完整识别并落库到 test_environments.recognition。"""
    targets = db.scalars(
        select(EnvironmentTargets)
        .where(EnvironmentTargets.environment_id == env.id, EnvironmentTargets.enabled.is_(True))
        .order_by(EnvironmentTargets.created_at.asc())
    ).all()
    identified = [identify_target(t) for t in targets]
    capabilities = db.scalars(select(CapabilityCatalog).order_by(CapabilityCatalog.capability_key)).all()
    matrix = _capability_matrix(capabilities, identified)
    dependencies = _dependencies(db, env, identified)

    services = sorted({t["service"] for t in identified if t["service"]})
    os_hints = sorted({t["os_hint"] for t in identified if t["os_hint"]})
    warnings: List[str] = []
    unreachable = [t["target_id"] for t in identified if not t["reachable"]]
    if unreachable:
        warnings.append(f"以下目标不可达，相关能力不会被判定为可执行：{unreachable}")
    if not identified:
        warnings.append("环境未登记任何启用目标，识别结果为空")
    planned = [row["capability_key"] for row in matrix if row["status"] != "available"]
    if planned:
        warnings.append(f"{len(planned)} 项能力仍为 planned，仅登记不执行：{planned}")
    if not env.isolation_verified:
        warnings.append("环境尚未通过隔离检查：识别可做，但任务执行仍会被策略拒绝")

    report = {
        "environment_id": env.environment_id,
        "environment_name": env.name,
        "env_type": env.env_type,
        "isolation_level": env.isolation_level,
        "generated_at": _utcnow().isoformat(),
        "target_count": len(identified),
        "targets": identified,
        "services": services,
        "os_hints": os_hints,
        "capabilities": matrix,
        "executable_capabilities": [row["capability_key"] for row in matrix if row["executable"]],
        "dependencies": dependencies,
        "warnings": warnings,
        "method": "被动识别：HTTP 响应头/标题 + TCP banner(≤256B) + 端口提示；未发送任何攻击载荷",
    }
    env.recognition = report
    env.recognized_at = _utcnow()
    db.add(env)
    return report
