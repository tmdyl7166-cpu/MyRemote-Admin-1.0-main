"""远程靶场登记与连通检查（只做"这个地址现在通不通"，不做远程执行）。

边界（与平台既有口径一致）：
- 目标必须先登记，登记时校验地址格式（只允许 http/https 域名或 IP，禁止任意协议/内网穿透字符串）；
- 连通检查是**真实网络调用**：DNS 解析 → TCP 连接 → （https 时）TLS 握手 → HTTP 请求；
  任何一段失败都如实写入 `range_checks` 并把目标状态置为 UNREACHABLE，不猜测成功；
- 连通 ≠ 已授权，授权 ≠ 在线：`authorize()` 单独复用 `approval_policy.evaluate()`；
- 不做端口扫描、不发攻击载荷、不代理由一个域名转发到任意内网地址。
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from backend.db.models import RangeChecks, RangeTargets, TestCampaigns
from backend.platform import approval_policy

TARGET_TYPES = {
    "virtual_machine": "虚拟机目标",
    "website": "Web 网站目标",
    "domain": "域名目标",
    "ip": "IP 地址目标",
    "api": "API 测试目标",
    "multi_device": "多设备靶场",
    "multi_node": "多节点靶场",
}

CONNECTION_STATUS = {
    "UNCHECKED": "未检测",
    "REACHABLE": "可达",
    "UNREACHABLE": "不可达",
    "DEGRADED": "部分可用",
}

DEFENSE_LOG_STATUS = {
    "NOT_CONNECTED": "未接入",
    "CONNECTED": "已接入",
}

DEFAULT_TIMEOUT = 6.0


class RangeError(ValueError):
    """参数或状态不合法（由 API 层转 400/409）。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> datetime:
    """库内统一存 UTC naive 时间，避免 SQLite 与时区感知对象混用。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse_dt(value: Any) -> Optional[datetime]:
    """把前端传来的 ISO 字符串转成 UTC naive datetime；空值返回 None。"""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RangeError("expires_at_invalid", f"时间格式无法解析：{value}") from exc
    return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _new_ref(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


def parse_address(address: str) -> Dict[str, Any]:
    """把用户填的地址解析成 scheme / host / port / path。

    只接受三种写法：`https://host[:port][/path]`、`http://host[:port][/path]`、裸域名或 IP。
    其它协议（ftp://、file://、socket://）一律拒绝，避免把靶场入口变成任意协议代理。
    """
    raw = (address or "").strip()
    if not raw:
        raise RangeError("address_empty", "目标地址不能为空")
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise RangeError("address_scheme", f"只允许 http/https，收到 {scheme or '空'}")
    host = parsed.hostname
    if not host:
        raise RangeError("address_host", "地址里没有可解析的主机名")
    port = parsed.port or (443 if scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"

    is_ip = False
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        if "." not in host and host != "localhost":
            raise RangeError("address_host", "域名必须带点（例如 lab.example.com），否则不是有效目标")

    return {"scheme": scheme, "host": host, "port": port, "path": path, "is_ip": is_ip}


def target_to_dict(target: RangeTargets, *, checks: Optional[List[RangeChecks]] = None) -> Dict[str, Any]:
    scope = target.authorization_scope or {}
    latest = (checks or [None])[0] if checks else None
    return {
        "target_ref": target.target_ref,
        "name": target.name,
        "project_id": target.project_id,
        "target_type": target.target_type,
        "target_type_label": TARGET_TYPES.get(target.target_type, target.target_type),
        "address": target.address,
        "port": target.port,
        "environment_note": target.environment_note,
        "owner": target.owner,
        "expires_at": _iso(target.expires_at),
        "connection_mode": target.connection_mode,
        "connection_status": target.connection_status,
        "connection_status_label": CONNECTION_STATUS.get(target.connection_status, target.connection_status),
        "defense_log_status": target.defense_log_status,
        "defense_log_status_label": DEFENSE_LOG_STATUS.get(target.defense_log_status, target.defense_log_status),
        "is_active": bool(target.is_active),
        "last_checked_at": _iso(target.last_checked_at),
        "created_at": _iso(target.created_at),
        "updated_at": _iso(target.updated_at),
        "authorization_scope": {
            "status": scope.get("status"),
            "reference": scope.get("reference"),
            "authorized_by": scope.get("authorized_by"),
            "expires_at": scope.get("expires_at"),
            "targets": scope.get("targets") or [],
            "allowed_tests": scope.get("allowed_tests") or [],
            "allowed_windows": scope.get("allowed_windows") or [],
            "notes": scope.get("notes"),
        },
        "latest_check": _check_to_dict(latest) if latest else None,
    }


def _check_to_dict(check: RangeChecks) -> Dict[str, Any]:
    return {
        "check_ref": check.check_ref,
        "status": check.status,
        "dns": check.dns,
        "tcp": check.tcp,
        "tls": check.tls,
        "http": check.http,
        "duration_ms": check.duration_ms,
        "error": check.error,
        "created_at": _iso(check.created_at),
        "created_by": check.created_by,
    }


def get_target(db: Session, target_ref: str) -> RangeTargets:
    target = db.query(RangeTargets).filter(RangeTargets.target_ref == target_ref).first()
    if not target:
        raise RangeError("target_not_found", f"靶场目标 {target_ref} 不存在")
    return target


def create_target(db: Session, payload: Dict[str, Any], *, actor: Optional[str]) -> RangeTargets:
    name = (payload.get("name") or "").strip()
    if not name:
        raise RangeError("name_empty", "目标名称不能为空")
    target_type = payload.get("target_type") or "website"
    if target_type not in TARGET_TYPES:
        raise RangeError("target_type", f"未知目标类型 {target_type}")
    parsed = parse_address(payload.get("address") or "")

    project_id = payload.get("project_id")
    if project_id:
        campaign = (
            db.query(TestCampaigns)
            .filter((TestCampaigns.campaign_id == project_id) | (TestCampaigns.id == project_id))
            .first()
        )
        if not campaign:
            raise RangeError("project_not_found", f"项目 {project_id} 不存在，不能把目标挂到不存在的项目上")
        project_id = campaign.id

    scope = payload.get("authorization_scope") or {}
    if scope and not isinstance(scope, dict):
        raise RangeError("scope_invalid", "authorization_scope 必须是对象")

    target = RangeTargets(
        id=str(uuid.uuid4()),
        target_ref=_new_ref("RNG"),
        name=name,
        project_id=project_id,
        target_type=target_type,
        address=payload.get("address").strip(),
        port=parsed["port"],
        environment_note=payload.get("environment_note"),
        owner=payload.get("owner") or actor,
        expires_at=_parse_dt(payload.get("expires_at")),
        authorization_scope=scope or None,
        connection_mode=payload.get("connection_mode") or ("https" if parsed["scheme"] == "https" else "http"),
        connection_status="UNCHECKED",
        defense_log_status="NOT_CONNECTED",
        is_active=False,
        created_by=actor,
        created_at=_now(),
    )
    db.add(target)
    db.commit()
    db.refresh(target)
    return target


def update_target(db: Session, target_ref: str, payload: Dict[str, Any], *, actor: Optional[str]) -> RangeTargets:
    target = get_target(db, target_ref)
    if "name" in payload and payload["name"]:
        target.name = payload["name"].strip()
    if payload.get("address"):
        parsed = parse_address(payload["address"])
        target.address = payload["address"].strip()
        target.port = parsed["port"]
        # 地址变了，之前的连通结论作废
        target.connection_status = "UNCHECKED"
        target.last_checked_at = None
    if "target_type" in payload and payload["target_type"]:
        if payload["target_type"] not in TARGET_TYPES:
            raise RangeError("target_type", f"未知目标类型 {payload['target_type']}")
        target.target_type = payload["target_type"]
    if "environment_note" in payload:
        target.environment_note = payload["environment_note"]
    if "owner" in payload:
        target.owner = payload["owner"]
    if "expires_at" in payload:
        target.expires_at = _parse_dt(payload["expires_at"])
    if "authorization_scope" in payload and isinstance(payload["authorization_scope"], dict):
        target.authorization_scope = payload["authorization_scope"]
    if "defense_log_status" in payload and payload["defense_log_status"] in DEFENSE_LOG_STATUS:
        target.defense_log_status = payload["defense_log_status"]
    target.updated_at = _now()
    db.commit()
    db.refresh(target)
    return target


def activate_target(db: Session, target_ref: str, *, actor: Optional[str]) -> RangeTargets:
    """切换当前靶场目标：全局只允许一个 active，其余一并置 false。"""
    target = get_target(db, target_ref)
    db.query(RangeTargets).filter(RangeTargets.id != target.id, RangeTargets.is_active.is_(True)).update(
        {"is_active": False, "updated_at": _now()}, synchronize_session=False
    )
    target.is_active = True
    target.updated_at = _now()
    db.commit()
    db.refresh(target)
    return target


def _check_dns(host: str, is_ip: bool) -> Dict[str, Any]:
    started = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, None)
        addresses = sorted({info[4][0] for info in infos})
        return {
            "ok": True,
            "host": host,
            "addresses": addresses,
            "is_ip_literal": is_ip,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }
    except socket.gaierror as exc:
        return {"ok": False, "host": host, "error": f"DNS 解析失败：{exc}", "duration_ms": round((time.perf_counter() - started) * 1000, 1)}


def _check_tcp(host: str, port: int) -> Dict[str, Any]:
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=DEFAULT_TIMEOUT):
            return {"ok": True, "host": host, "port": port, "duration_ms": round((time.perf_counter() - started) * 1000, 1)}
    except OSError as exc:
        return {
            "ok": False,
            "host": host,
            "port": port,
            "error": f"TCP 连接失败：{exc}",
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }


def _check_tls(host: str, port: int) -> Dict[str, Any]:
    started = time.perf_counter()
    context = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=DEFAULT_TIMEOUT) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert() or {}
                return {
                    "ok": True,
                    "protocol": tls.version(),
                    "subject": str(cert.get("subject")),
                    "issuer": str(cert.get("issuer")),
                    "not_after": cert.get("notAfter"),
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                }
    except (ssl.SSLError, OSError) as exc:
        return {"ok": False, "error": f"TLS 失败：{exc}", "duration_ms": round((time.perf_counter() - started) * 1000, 1)}


def _check_http(scheme: str, host: str, port: int, path: str) -> Dict[str, Any]:
    started = time.perf_counter()
    headers = {"User-Agent": "MyRemote-Admin-RangeCheck/1.0 (+authorized connectivity check)"}
    try:
        if scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=DEFAULT_TIMEOUT)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=DEFAULT_TIMEOUT)
        conn.request("GET", path, headers=headers)
        resp = conn.getresponse()
        body = resp.read(2048)
        result = {
            "ok": 100 <= resp.status < 500,
            "status_code": resp.status,
            "reason": resp.reason,
            "server": resp.getheader("server"),
            "content_type": resp.getheader("content-type"),
            "body_bytes_sampled": len(body),
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }
        conn.close()
        return result
    except (OSError, http.client.HTTPException) as exc:
        return {"ok": False, "error": f"HTTP 请求失败：{exc}", "duration_ms": round((time.perf_counter() - started) * 1000, 1)}


def run_check(db: Session, target_ref: str, *, actor: Optional[str]) -> Tuple[RangeChecks, RangeTargets]:
    """真实执行一次连通检查并落库：DNS → TCP → TLS（https）→ HTTP。"""
    target = get_target(db, target_ref)
    parsed = parse_address(target.address)
    started = time.perf_counter()

    dns = _check_dns(parsed["host"], parsed["is_ip"])
    tcp = _check_tcp(parsed["host"], parsed["port"]) if dns["ok"] else {"ok": False, "skipped": "DNS 失败，未尝试 TCP"}
    tls = _check_tls(parsed["host"], parsed["port"]) if (tcp.get("ok") and parsed["scheme"] == "https") else (
        {"ok": None, "skipped": "非 https 或 TCP 不通"} if not tcp.get("ok") else {"ok": None, "skipped": "http 目标不做 TLS"}
    )
    http_result = _check_http(parsed["scheme"], parsed["host"], parsed["port"], parsed["path"]) if tcp.get("ok") else {
        "ok": False,
        "skipped": "TCP 不通，未发起 HTTP 请求",
    }

    stages = {"dns": dns, "tcp": tcp, "tls": tls, "http": http_result}
    if http_result.get("ok"):
        status = "REACHABLE"
    elif tcp.get("ok"):
        status = "DEGRADED"
    else:
        status = "UNREACHABLE"

    error = None
    for key in ("dns", "tcp", "tls", "http"):
        if stages[key].get("ok") is False and stages[key].get("error"):
            error = stages[key]["error"]
            break

    check = RangeChecks(
        id=str(uuid.uuid4()),
        check_ref=_new_ref("CHK"),
        target_id=target.id,
        status=status,
        dns=dns,
        tcp=tcp,
        tls=tls,
        http=http_result,
        duration_ms=int((time.perf_counter() - started) * 1000),
        error=error,
        created_by=actor,
        created_at=_now(),
    )
    db.add(check)
    target.connection_status = status
    target.last_checked_at = check.created_at
    target.updated_at = _now()
    db.commit()
    db.refresh(check)
    db.refresh(target)
    return check, target


def list_checks(db: Session, target_ref: str, *, limit: int = 20) -> List[RangeChecks]:
    target = get_target(db, target_ref)
    return (
        db.query(RangeChecks)
        .filter(RangeChecks.target_id == target.id)
        .order_by(RangeChecks.created_at.desc())
        .limit(limit)
        .all()
    )


def authorize(db: Session, target_ref: str, *, data_categories: Optional[List[str]] = None) -> Dict[str, Any]:
    """对某个靶场目标跑一次授权判定：项目授权 + 目标范围 + 通用策略三者都要看。"""
    target = get_target(db, target_ref)
    parsed = parse_address(target.address)
    scope = target.authorization_scope or {}
    campaign = db.query(TestCampaigns).filter(TestCampaigns.id == target.project_id).first() if target.project_id else None

    policy_result = approval_policy.evaluate(
        db,
        project_id=campaign.campaign_id if campaign else None,
        targets=[parsed["host"]],
        data_categories=data_categories or ["system_info"],
        is_new_subject=False,
    )

    scope_targets = [str(item) for item in (scope.get("targets") or [])]
    scope_hit = parsed["host"] in scope_targets if scope_targets else False
    target_level = "NO_SCOPE" if not scope else ("IN_SCOPE" if scope_hit else "OUT_OF_SCOPE")

    return {
        "target_ref": target.target_ref,
        "host": parsed["host"],
        "target_level": target_level,
        "target_scope_targets": scope_targets,
        "target_scope_status": scope.get("status"),
        "project_authorization": policy_result["evidence"],
        "policy_decision": policy_result["decision"],
        "policy_reason": policy_result["reason"],
        "matched_rules": policy_result["matched_rules"],
        "conclusion": (
            "可执行（项目授权与目标范围都成立）"
            if target_level == "IN_SCOPE" and policy_result["decision"] == "AUTO_APPROVE"
            else "需人工审核"
            if policy_result["decision"] == "MANUAL_REVIEW"
            else "拒绝执行"
            if policy_result["decision"] == "DENY"
            else "目标范围未登记，不能执行"
        ),
        "note": "连通检查不代表已授权；授权通过也不代表目标在线。两者分别判定。",
        "writes_performed": False,
        "generated_at": _now().isoformat(),
    }


def build_overview(db: Session, campaign_ids: Optional[Set[str]] = None) -> Dict[str, Any]:
    """靶场总览。`campaign_ids=None` 表示全局（超级管理员），否则只统计这些项目下的目标。"""
    query = db.query(RangeTargets)
    if campaign_ids is not None:
        query = query.filter(RangeTargets.project_id.in_(campaign_ids))
    targets = query.order_by(RangeTargets.created_at.desc()).all()
    by_type: Dict[str, int] = {}
    by_status: Dict[str, int] = {}
    for target in targets:
        by_type[target.target_type] = by_type.get(target.target_type, 0) + 1
        by_status[target.connection_status] = by_status.get(target.connection_status, 0) + 1

    check_query = db.query(RangeChecks)
    if campaign_ids is not None:
        check_query = check_query.filter(
            RangeChecks.target_id.in_([t.id for t in targets])
        )
    recent_checks = check_query.order_by(RangeChecks.created_at.desc()).limit(10).all()
    active = next((t for t in targets if t.is_active), None)

    return {
        "total": len(targets),
        "active_target": target_to_dict(active) if active else None,
        "by_type": by_type,
        "by_type_label": {TARGET_TYPES.get(k, k): v for k, v in by_type.items()},
        "by_connection_status": by_status,
        "by_connection_status_label": {CONNECTION_STATUS.get(k, k): v for k, v in by_status.items()},
        "defense_log_connected": sum(1 for t in targets if t.defense_log_status == "CONNECTED"),
        "defense_log_not_connected": sum(1 for t in targets if t.defense_log_status != "CONNECTED"),
        "targets": [target_to_dict(t) for t in targets],
        "recent_checks": [
            {**_check_to_dict(c), "target_ref": next((t.target_ref for t in targets if t.id == c.target_id), None)}
            for c in recent_checks
        ],
        "gaps": [
            "执行节点：尚未登记任何独立执行节点，任务仍在控制中心进程内执行",
            "防御日志：蓝方日志回传组件未接入，defense_log_status 全为未接入",
            "测试成果与报告：靶场维度的成果分析页与独立报告尚未建立（现有 reports 是任务维度）",
        ],
        "note": "靶场只提供登记与连通/授权判定；不代替红方测试业务与蓝方防御业务。",
        "generated_at": _now().isoformat(),
    }


def observer_summary(db: Session, campaign_ids: Optional[Set[str]] = None) -> Dict[str, Any]:
    """观察方自然语言摘要：每个句子都由真实计数拼出，没有数据就说没有。"""
    target_query = db.query(RangeTargets)
    campaign_query = db.query(TestCampaigns)
    if campaign_ids is not None:
        target_query = target_query.filter(RangeTargets.project_id.in_(campaign_ids))
        campaign_query = campaign_query.filter(TestCampaigns.id.in_(campaign_ids))
    targets = target_query.all()
    campaigns = campaign_query.all()
    check_query = db.query(RangeChecks)
    if campaign_ids is not None:
        check_query = check_query.filter(RangeChecks.target_id.in_([t.id for t in targets]))
    checks = check_query.all()
    sentences: List[str] = []

    if not targets:
        sentences.append("当前没有登记任何远程靶场目标，因此没有靶场维度的观察结论。")
    else:
        reachable = sum(1 for t in targets if t.connection_status == "REACHABLE")
        sentences.append(
            f"当前共登记 {len(targets)} 个靶场目标，其中 {reachable} 个最近一次连通检查为可达。"
        )
        active = next((t for t in targets if t.is_active), None)
        if active:
            sentences.append(f"当前切换中的目标是「{active.name}」（{active.address}）。")
        else:
            sentences.append("当前没有切换中的靶场目标。")
        connected_logs = sum(1 for t in targets if t.defense_log_status == "CONNECTED")
        sentences.append(
            f"防御日志接入情况：{connected_logs} 个目标已接入，{len(targets) - connected_logs} 个未接入（未接入代表蓝方视角没有真实日志，不代表没有发生访问）。"
        )

    sentences.append(f"已执行 {len(checks)} 次靶场连通检查，结果全部保存在检查记录里，可逐条追溯。")
    sentences.append(f"项目共 {len(campaigns)} 个，项目授权与目标范围的判定分别进行，二者都成立才允许执行。")
    sentences.append("本摘要由后端按真实记录生成，前端不写死任何数字。")

    return {
        "sentences": sentences,
        "counts": {
            "targets": len(targets),
            "reachable": sum(1 for t in targets if t.connection_status == "REACHABLE"),
            "checks": len(checks),
            "projects": len(campaigns),
            "defense_log_connected": sum(1 for t in targets if t.defense_log_status == "CONNECTED"),
        },
        "generated_at": _now().isoformat(),
    }
