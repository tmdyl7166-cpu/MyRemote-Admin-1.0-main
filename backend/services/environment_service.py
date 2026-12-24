"""AI Red Team - 测试环境校验与连通性检查服务

原则：
- 登记环境 != 已成功隔离：创建环境后状态为 pending_check，必须通过真实检查才会变为 active；
- 仅填写 isolation_level=strict/isolated 不能证明隔离成功：必须产出可验证的隔离证据
  （docker 执行节点已启用且守护进程可达；或 local-restricted 节点网段与全部目标均为回环地址），
  没有证据时 isolation_verified 保持 False；
- 允许测试的网络范围仅限私有网段 / 回环地址，拒绝公网与其他范围；
- 测试目标必须属于环境登记目标，解析后的 IP 必须落在允许网段内；
- 检查通过时固定目标解析地址（verified_ips），执行前复核以发现 DNS / 地址漂移。
"""

import ipaddress
import os
import socket
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import EnvironmentChecks, EnvironmentTargets, TestEnvironments

# 允许的测试网络范围：RFC1918 私有网段 + 本地回环
ALLOWED_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
]

ALLOWED_ISOLATION_LEVELS = {"strict", "isolated"}
ALLOWED_ENV_TYPES = {"container", "isolated_network", "vm", "local"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def validate_network_cidr(cidr: Optional[str]) -> Tuple[bool, str]:
    if not cidr:
        return False, "未配置允许测试的网络范围"
    try:
        net = ipaddress.ip_network(cidr, strict=False)
    except ValueError:
        return False, f"网络范围格式非法: {cidr}"
    if not any(net.subnet_of(allowed) for allowed in ALLOWED_NETWORKS):
        return False, f"网络范围 {cidr} 不属于允许的私有/回环测试网段"
    return True, "ok"


def is_loopback_network(cidr: Optional[str]) -> bool:
    """网络范围是否完全落在本地回环地址段（127.0.0.0/8）。"""
    if not cidr:
        return False
    try:
        net = ipaddress.ip_network(cidr, strict=False)
    except ValueError:
        return False
    return net.subnet_of(ipaddress.ip_network("127.0.0.0/8"))


def extract_host(address: str) -> Optional[str]:
    value = (address or "").strip()
    if not value:
        return None
    if "://" in value:
        return urlparse(value).hostname
    return value.split("/")[0].split(":")[0] or None


def resolve_host_ips(host: str) -> List[str]:
    if not host:
        return []
    try:
        ipaddress.ip_address(host)
        return [host]
    except ValueError:
        pass
    if host == "localhost":
        return ["127.0.0.1"]
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError, OSError, ValueError):
        # 非法主机名（例如 ".0.0.1"）在 idna 编码阶段抛 UnicodeError，
        # 解析失败一律按“没解析到地址”返回，不把异常抛给上层调用。
        return []
    ips = []
    for info in infos:
        ip = info[4][0]
        if ip not in ips:
            ips.append(ip)
    return ips


def check_target_in_scope(target: EnvironmentTargets, network_cidr: Optional[str]) -> Tuple[bool, str, List[str]]:
    """校验目标地址解析结果是否全部落在环境允许网段内。"""
    ok, detail = validate_network_cidr(network_cidr)
    if not ok:
        return False, detail, []
    net = ipaddress.ip_network(network_cidr, strict=False)
    host = extract_host(target.address)
    if not host:
        return False, "目标地址为空或无法解析", []
    ips = resolve_host_ips(host)
    if not ips:
        return False, f"无法解析目标主机: {host}", []
    outside = [ip for ip in ips if ipaddress.ip_address(ip) not in net]
    if outside:
        return False, f"目标 {host} 解析地址 {outside} 不在允许网段 {network_cidr} 内", ips
    return True, "ok", ips


def check_target_pinning(target: EnvironmentTargets, network_cidr: Optional[str]) -> Tuple[bool, str, List[str]]:
    """执行前复核目标解析地址是否仍与检查通过时固定的 IP 一致（防 DNS / 地址漂移）。"""
    in_scope, scope_detail, ips = check_target_in_scope(target, network_cidr)
    if not in_scope:
        return False, scope_detail, ips
    pinned = target.verified_ips if isinstance(target.verified_ips, list) else []
    if not pinned:
        return False, "目标尚未完成环境检查并固定解析地址（verified_ips 为空）", ips
    pinned_set = sorted({str(ip) for ip in pinned})
    current_set = sorted({str(ip) for ip in ips})
    if pinned_set != current_set:
        return False, f"目标解析地址发生变化：检查时固定 {pinned_set}，当前 {current_set}", ips
    return True, "ok", ips


def docker_daemon_reachable(timeout: float = 1.0) -> Tuple[bool, str]:
    """探测 Docker 守护进程套接字是否可达（用于 docker 执行节点的隔离证据）。"""
    path = settings.DOCKER_SOCKET_PATH
    if not path or not os.path.exists(path):
        return False, f"Docker 守护进程套接字不存在: {path}"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(path)
    except OSError as exc:
        return False, f"Docker 守护进程套接字不可达: {exc.__class__.__name__}"
    return True, f"Docker 守护进程套接字可达: {path}"


def verify_isolation(
    env: TestEnvironments,
    targets: List[EnvironmentTargets],
    resolved: Dict[str, List[str]],
    now: datetime,
) -> Tuple[bool, str, Dict[str, Any]]:
    """基于真实探测结果生成隔离验证证据。

    - docker 执行节点：必须已启用隔离执行，且 Docker 守护进程套接字可达；
    - local-restricted 执行节点：环境网段与全部启用目标解析地址必须都是回环地址；
    - 其它情况（含未登记的 execution_node）一律视为未验证。

    返回值：(是否通过, 说明, 证据)。证据会随检查记录与环境记录一起落库。
    """
    config = env.config if isinstance(env.config, dict) else {}
    execution_node = str(config.get("execution_node") or "local-restricted")
    evidence: Dict[str, Any] = {
        "execution_node": execution_node,
        "isolation_level": env.isolation_level,
        "network_cidr": env.network_cidr,
        "verified_at": now.isoformat(),
    }

    if execution_node == "docker":
        evidence["docker_enabled"] = bool(settings.ENABLE_ISOLATED_EXECUTION)
        if not settings.ENABLE_ISOLATED_EXECUTION:
            return False, "执行节点为 docker，但当前未启用隔离执行（ENABLE_ISOLATED_EXECUTION=false）", evidence
        reachable, detail = docker_daemon_reachable()
        evidence["docker_socket"] = settings.DOCKER_SOCKET_PATH
        evidence["docker_reachable"] = reachable
        if not reachable:
            return False, detail, evidence
        return True, "docker 执行节点已启用隔离执行且守护进程可达", evidence

    if execution_node == "local-restricted":
        loopback_only = is_loopback_network(env.network_cidr)
        pinned_targets = [
            {"target_id": t.target_id, "resolved_ips": list(resolved.get(t.target_id, []))}
            for t in targets
        ]
        all_loopback = bool(pinned_targets) and all(
            item["resolved_ips"] and all(ipaddress.ip_address(ip).is_loopback for ip in item["resolved_ips"])
            for item in pinned_targets
        )
        evidence["loopback_only_scope"] = loopback_only
        evidence["pinned_targets"] = pinned_targets
        if not loopback_only:
            return (
                False,
                f"local-restricted 执行节点仅支持回环网段，当前网段 {env.network_cidr} 无法在本节点验证隔离",
                evidence,
            )
        if not all_loopback:
            return False, "local-restricted 执行节点要求全部启用目标解析为回环地址", evidence
        return True, "local-restricted 隔离证据：网段与全部启用目标均为回环地址，解析地址已固定", evidence

    return False, f"未知执行节点类型 {execution_node}，无法验证隔离", evidence


def target_base_url(target: EnvironmentTargets) -> str:
    address = (target.address or "").strip()
    if address.startswith("http://") or address.startswith("https://"):
        return address.rstrip("/")
    protocol = (target.protocol or "http").strip() or "http"
    port = f":{target.port}" if target.port else ""
    path = (target.path or "").strip()
    if path and not path.startswith("/"):
        path = "/" + path
    return f"{protocol}://{address}{port}{path}".rstrip("/")


def _probe_target(target: EnvironmentTargets, timeout: float) -> Dict[str, Any]:
    """真实连通性探测：HTTP 服务使用受限 GET，其他目标使用 TCP 连接。"""
    host = extract_host(target.address)
    if target.target_type in ("web_service", "auth_service", "receiver_endpoint"):
        url = target_base_url(target)
        try:
            with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
                resp = client.get(url)
            return {
                "target_id": target.target_id,
                "reachable": True,
                "probe": "http_get",
                "url": url,
                "status_code": resp.status_code,
                "detail": "HTTP 服务可达",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "target_id": target.target_id,
                "reachable": False,
                "probe": "http_get",
                "url": url,
                "status_code": None,
                "detail": f"HTTP 探测失败: {exc.__class__.__name__}",
            }
    port = target.port or 80
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
        return {
            "target_id": target.target_id,
            "reachable": True,
            "probe": "tcp_connect",
            "address": f"{host}:{port}",
            "detail": "TCP 连接成功",
        }
    except OSError as exc:
        return {
            "target_id": target.target_id,
            "reachable": False,
            "probe": "tcp_connect",
            "address": f"{host}:{port}",
            "detail": f"TCP 连接失败: {exc.__class__.__name__}",
        }


def run_environment_check(db: Session, env: TestEnvironments, user) -> EnvironmentChecks:
    """执行真实环境检查，每项检查独立记录（通过 / 失败 + 说明）。

    检查项：环境授权、隔离级别（仅声明）、环境类型、允许网段、目标登记、
    目标 DNS 解析、目标网段范围、目标连通性、隔离验证证据。
    只有全部检查通过（含隔离验证证据）才会将环境置为 active 且 isolation_verified=True；
    通过时同时固定每个目标的解析地址（verified_ips），供执行阶段复核地址漂移。
    """
    now = utcnow()
    checks: List[Dict[str, Any]] = []

    # 1) 授权状态
    auth_ok = (env.authorization_status or "") == "authorized"
    if auth_ok and env.authorization_expires_at is not None:
        expires = env.authorization_expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        auth_ok = expires > now
    checks.append({
        "name": "environment_authorization",
        "passed": auth_ok,
        "detail": "环境授权有效" if auth_ok else "环境未授权或授权已过期",
    })

    # 2) 隔离级别与类型（仅声明校验，隔离是否真正成立由 isolation_verification 证明）
    isolation_ok = (env.isolation_level or "") in ALLOWED_ISOLATION_LEVELS
    checks.append({
        "name": "isolation_level",
        "passed": isolation_ok,
        "detail": f"隔离级别声明 {env.isolation_level}" if isolation_ok else "隔离级别必须为 strict 或 isolated",
    })
    type_ok = (env.env_type or "") in ALLOWED_ENV_TYPES
    checks.append({
        "name": "environment_type",
        "passed": type_ok,
        "detail": f"环境类型 {env.env_type}" if type_ok else "环境类型不在允许范围",
    })

    # 3) 允许测试的网络范围
    cidr_ok, cidr_detail = validate_network_cidr(env.network_cidr)
    checks.append({"name": "network_cidr", "passed": cidr_ok, "detail": cidr_detail})

    # 4) 已登记目标
    targets = (
        db.query(EnvironmentTargets)
        .filter(EnvironmentTargets.environment_id == env.id, EnvironmentTargets.enabled.is_(True))
        .all()
    )
    checks.append({
        "name": "targets_registered",
        "passed": len(targets) > 0,
        "detail": f"已登记启用目标 {len(targets)} 个" if targets else "环境未登记任何启用的测试目标",
    })

    results: List[Dict[str, Any]] = []
    resolved: Dict[str, List[str]] = {}
    scope_all_ok = True
    dns_all_ok = bool(targets)
    unresolved: List[str] = []
    for target in targets:
        in_scope, scope_detail, ips = check_target_in_scope(target, env.network_cidr)
        if not in_scope:
            scope_all_ok = False
        if not ips:
            dns_all_ok = False
            unresolved.append(target.target_id)
        resolved[target.target_id] = list(ips)
        probe = _probe_target(target, timeout=min(settings.EXECUTION_REQUEST_TIMEOUT, 5))
        probe["in_scope"] = in_scope
        probe["scope_detail"] = scope_detail
        probe["resolved_ips"] = ips
        results.append(probe)
    checks.append({
        "name": "targets_dns_resolution",
        "passed": dns_all_ok,
        "detail": "全部目标解析成功" if dns_all_ok else f"以下目标无法解析: {unresolved or '无启用目标'}",
    })
    checks.append({
        "name": "targets_in_network_scope",
        "passed": scope_all_ok and bool(targets),
        "detail": "全部目标均在允许网段内" if scope_all_ok and targets else "存在不在允许网段内或无法解析的目标",
    })
    reachable_all = bool(targets) and all(r["reachable"] for r in results)
    checks.append({
        "name": "targets_reachable",
        "passed": reachable_all,
        "detail": "全部目标可达" if reachable_all else "存在不可达目标",
    })

    # 5) 隔离验证证据（仅声明 strict/isolated 不构成证据）
    iso_ok, iso_detail, iso_evidence = verify_isolation(env, targets, resolved, now)
    iso_evidence["isolation_passed"] = bool(iso_ok)
    checks.append({"name": "isolation_verification", "passed": iso_ok, "detail": iso_detail})

    passed = all(c["passed"] for c in checks)
    # 证据的 passed 代表“本次环境检查整体通过”，执行前策略要求其为 True
    iso_evidence["checks_passed"] = bool(passed)
    iso_evidence["passed"] = bool(iso_ok and passed)
    check = EnvironmentChecks(
        id=str(uuid.uuid4()),
        check_id=f"CHK-{uuid.uuid4().hex[:10].upper()}",
        environment_id=env.id,
        status="passed" if passed else "failed",
        checks=checks,
        results=results,
        checked_by=user.id,
        checked_at=now,
    )
    db.add(check)

    # 通过时固定目标解析地址；未通过时清除旧快照，避免执行阶段沿用过期固定值
    for target in targets:
        if passed:
            target.verified_ips = list(resolved.get(target.target_id, []))
            target.verified_at = now
        else:
            target.verified_ips = None
            target.verified_at = None
        db.add(target)

    env.last_check_status = check.status
    env.last_check_at = now
    env.isolation_verified = bool(passed)
    env.isolation_evidence = iso_evidence
    env.isolation_verified_at = now if passed else None
    env.status = "active" if passed else "check_failed"
    env.updated_at = now
    db.add(env)
    return check
