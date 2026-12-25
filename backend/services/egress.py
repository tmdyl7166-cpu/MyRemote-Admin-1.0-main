"""攻击方出口网络配置（代理 / 代理池 API / 出口 IP 查询 / 证书）。

真实行为约定：
1. 数据库只存引用与路径 —— `auth_ref` 是环境变量名（或 `env:NAME`），代理密码、
   池 API Key 一律在运行时从环境变量取值，**不落库、不回显**；
2. `endpoint` 返回给前端前会剥掉 userinfo，避免把凭据带出去；
3. 每个配置都能做一次**真实连通测试**：成功就是成功，失败就把异常原样写回；
4. 代理模式下无法做"对端 IP 与固定解析地址一致"的校验，这是代理的固有性质，
   因此代理配置必须显式 `waiver_acknowledged=true` 才能启用，测试结果里固定写
   `pinning_waived=true`，不允许静默放弃校验。
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse, urlunparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import EgressProfiles

PROFILE_KINDS: Tuple[str, ...] = ("proxy", "proxy_pool_api", "ip_lookup", "certificate")
KIND_LABELS = {
    "proxy": "出口代理",
    "proxy_pool_api": "代理池 API",
    "ip_lookup": "出口 IP 查询",
    "certificate": "证书 / 自签 CA",
}
DEFAULT_TIMEOUT = 8.0
MAX_TEST_BODY = 64 * 1024
IP_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


class EgressError(RuntimeError):
    """配置不可用（缺引用、路径不存在、值非法）。"""


# --------------------------------------------------------------------------- 读配置


def sanitize_endpoint(value: Optional[str]) -> Optional[str]:
    """剥掉 URL 里的 userinfo，只留协议/主机/端口/路径。"""
    if not value:
        return value
    if "://" not in value:
        return value
    parsed = urlparse(value)
    if not parsed.username and not parsed.password:
        return value
    netloc = parsed.hostname or ""
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=netloc))


def resolve_auth(auth_ref: Optional[str]) -> Optional[str]:
    """按引用取密钥：`env:NAME` 或 `NAME` 指向环境变量；空则没有密钥。"""
    if not auth_ref:
        return None
    name = auth_ref.strip()
    if name.lower().startswith("env:"):
        name = name[4:].strip()
    value = os.environ.get(name)
    return value or None


def resolve_proxy_url(profile: EgressProfiles) -> str:
    """把 endpoint + 环境变量里的凭据拼成 httpx 可用的代理 URL。"""
    endpoint = (profile.endpoint or "").strip()
    if not endpoint:
        raise EgressError("代理配置缺少 endpoint（形如 http://127.0.0.1:8080）")
    if "://" not in endpoint:
        endpoint = f"http://{endpoint}"
    secret = resolve_auth(profile.auth_ref)
    if not secret:
        if profile.auth_ref:
            raise EgressError(
                f"auth_ref 指向的环境变量 {profile.auth_ref} 未设置，代理凭据取不到"
            )
        return endpoint
    if "@" in endpoint.split("://", 1)[1]:
        return endpoint
    parsed = urlparse(endpoint)
    netloc = f"{secret}@{parsed.hostname}"
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=netloc))


def resolve_verify(profile: EgressProfiles) -> Any:
    """返回 httpx 的 verify 参数：自签 CA 路径 / 布尔值。"""
    if not profile.verify_tls:
        return False
    if profile.ca_bundle_path:
        path = profile.ca_bundle_path
        if not os.path.exists(path):
            raise EgressError(f"CA 证书文件不存在：{path}")
        return path
    return True


def resolve_client_cert(profile: EgressProfiles) -> Any:
    """客户端证书（双向 TLS）：只接受真实存在的证书与私钥路径。"""
    if not profile.client_cert_path:
        return None
    if not os.path.exists(profile.client_cert_path):
        raise EgressError(f"客户端证书文件不存在：{profile.client_cert_path}")
    if profile.client_key_path and not os.path.exists(profile.client_key_path):
        raise EgressError(f"客户端私钥文件不存在：{profile.client_key_path}")
    if profile.client_key_path:
        return (profile.client_cert_path, profile.client_key_path)
    return profile.client_cert_path


def build_client(profile: Optional[EgressProfiles], *, timeout: float = DEFAULT_TIMEOUT) -> httpx.Client:
    """按配置构造 httpx 客户端；没有配置就是普通直连客户端。"""
    kwargs: Dict[str, Any] = {
        "timeout": timeout,
        "follow_redirects": False,
        "trust_env": False,
    }
    if profile is not None:
        if profile.kind == "proxy":
            kwargs["proxy"] = resolve_proxy_url(profile)
        kwargs["verify"] = resolve_verify(profile)
        cert = resolve_client_cert(profile)
        if cert:
            kwargs["cert"] = cert
    else:
        kwargs["verify"] = True
    return httpx.Client(**kwargs)


# --------------------------------------------------------------------------- 真实请求


def fetch(
    profile: Optional[EgressProfiles],
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_TEST_BODY,
) -> Dict[str, Any]:
    """通过指定出口配置做一次真实 GET；返回结构化结果，不抛异常。"""
    started = time.monotonic()
    result: Dict[str, Any] = {
        "url": url,
        "ok": False,
        "status_code": None,
        "elapsed_ms": 0,
        "body_bytes": 0,
        "body_excerpt": None,
        "error": None,
        "pinning_waived": bool(profile is not None and profile.kind == "proxy"),
        "egress_profile": getattr(profile, "profile_id", None),
    }
    try:
        with build_client(profile, timeout=timeout) as client:
            with client.stream("GET", url) as response:
                chunks = []
                total = 0
                for chunk in response.iter_bytes(chunk_size=4096):
                    total += len(chunk)
                    if total > max_bytes:
                        raise EgressError(f"响应超过 {max_bytes} 字节上限，已中止")
                    chunks.append(chunk)
                body = b"".join(chunks)
                result.update(
                    {
                        "ok": 200 <= response.status_code < 400,
                        "status_code": response.status_code,
                        "body_bytes": len(body),
                        "body_excerpt": body.decode("utf-8", errors="replace")[:400],
                        "server": response.headers.get("server"),
                    }
                )
    except EgressError as exc:
        result["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001 - 真实网络/证书故障原样上报
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["elapsed_ms"] = int((time.monotonic() - started) * 1000)
    return result


def ip_lookup(db: Session, proxy_profile: Optional[EgressProfiles]) -> Dict[str, Any]:
    """用当前出口查一次公网 IP（需要先配置 ip_lookup）；失败就说失败。"""
    row = active_profile(db, "ip_lookup")
    if row is None or not row.endpoint:
        return {"configured": False, "ip": None, "detail": "尚未配置出口 IP 查询（如 https://api.ipify.org?format=json）"}
    outcome = fetch(row, row.endpoint, timeout=6.0, max_bytes=8 * 1024)
    if not outcome["ok"]:
        return {"configured": True, "ip": None, "detail": outcome["error"] or "查询失败"}
    text = outcome.get("body_excerpt") or ""
    ip = None
    try:
        payload = json.loads(text)
        for key in ("ip", "origin", "query", "address"):
            if isinstance(payload, dict) and payload.get(key):
                ip = str(payload[key]).split(",")[0].strip()
                break
    except json.JSONDecodeError:
        match = IP_PATTERN.search(text)
        ip = match.group(0) if match else None
    return {"configured": True, "ip": ip, "detail": "ok" if ip else "返回内容里没解析出 IP"}


# --------------------------------------------------------------------------- 查询 / 校验


def active_profile(db: Session, kind: str, project_id: Optional[str] = None) -> Optional[EgressProfiles]:
    """取当前生效的某类出口配置。

    `project_id` 为 None 时保持迁移前的行为（全局唯一启用项），
    这样爬虫/内容匹配这些没有项目上下文的执行链路不受影响；
    传入 project_id 时优先该项目自己的出口，找不到再回落到全局出口。
    """
    if project_id is None:
        return db.scalar(
            select(EgressProfiles).where(
                EgressProfiles.kind == kind, EgressProfiles.is_active.is_(True)
            )
        )
    scoped = db.scalar(
        select(EgressProfiles).where(
            EgressProfiles.kind == kind,
            EgressProfiles.is_active.is_(True),
            EgressProfiles.project_id == project_id,
        )
    )
    if scoped is not None:
        return scoped
    return db.scalar(
        select(EgressProfiles).where(
            EgressProfiles.kind == kind,
            EgressProfiles.is_active.is_(True),
            EgressProfiles.project_id.is_(None),
        )
    )


def active_proxy(db: Session, project_id: Optional[str] = None) -> Optional[EgressProfiles]:
    return active_profile(db, "proxy", project_id)


def active_certificate(db: Session, project_id: Optional[str] = None) -> Optional[EgressProfiles]:
    return active_profile(db, "certificate", project_id)


def effective_egress(db: Session, project_id: Optional[str] = None) -> Optional[EgressProfiles]:
    """实际参与请求的配置：代理优先（证书配置同时随代理生效）。"""
    return active_proxy(db, project_id) or active_certificate(db, project_id)


def validate_endpoint(kind: str, endpoint: Optional[str]) -> None:
    """建配置时的静态校验，避免明显错误的地址进库。"""
    if kind == "certificate":
        return
    if not endpoint:
        raise EgressError("该类型必须填写 endpoint")
    parsed = urlparse(endpoint if "://" in endpoint else f"http://{endpoint}")
    if parsed.scheme not in ("http", "https"):
        raise EgressError("endpoint 只支持 http/https")
    if not parsed.hostname:
        raise EgressError("endpoint 缺少主机名")
    if kind == "proxy":
        port = parsed.port
        if not port:
            fallback = 443 if parsed.scheme == "https" else 8080
            raise EgressError(f"代理 endpoint 必须带端口（例如 http://127.0.0.1:{fallback}）")


def profile_to_dict(row: EgressProfiles) -> Dict[str, Any]:
    """给前端的视图：不含任何密钥，endpoint 去掉 userinfo。"""
    return {
        "profile_id": row.profile_id,
        "project_id": row.project_id,
        "name": row.name,
        "kind": row.kind,
        "kind_label": KIND_LABELS.get(row.kind, row.kind),
        "endpoint": sanitize_endpoint(row.endpoint),
        "auth_ref": row.auth_ref,
        "auth_configured": bool(resolve_auth(row.auth_ref)) if row.auth_ref else False,
        "ca_bundle_path": row.ca_bundle_path,
        "client_cert_path": row.client_cert_path,
        "client_key_path": row.client_key_path,
        "verify_tls": bool(row.verify_tls),
        "waiver_acknowledged": bool(row.waiver_acknowledged),
        "is_active": bool(row.is_active),
        "status": row.status,
        "notes": row.notes,
        "last_test_at": row.last_test_at.isoformat() if row.last_test_at else None,
        "last_test_result": row.last_test_result,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def test_profile(db: Session, row: EgressProfiles, target_url: str) -> Dict[str, Any]:
    """真实测试一条出口配置，并把结论写回该行。"""
    from datetime import datetime, timezone

    if row.kind == "ip_lookup":
        outcome = fetch(row, target_url or row.endpoint or "", timeout=6.0, max_bytes=8 * 1024)
        result = {
            "ok": bool(outcome["ok"]),
            "kind": row.kind,
            "target": target_url or row.endpoint,
            "status_code": outcome.get("status_code"),
            "elapsed_ms": outcome.get("elapsed_ms"),
            "detail": "查询接口可用" if outcome["ok"] else (outcome.get("error") or "失败"),
            "body_excerpt": outcome.get("body_excerpt"),
            "pinning_waived": False,
        }
    elif row.kind == "proxy_pool_api":
        outcome = fetch(row, target_url or row.endpoint or "", timeout=8.0, max_bytes=32 * 1024)
        text = outcome.get("body_excerpt") or ""
        ips = sorted(set(IP_PATTERN.findall(text)))
        result = {
            "ok": bool(outcome["ok"] and ips),
            "kind": row.kind,
            "target": target_url or row.endpoint,
            "status_code": outcome.get("status_code"),
            "elapsed_ms": outcome.get("elapsed_ms"),
            "detail": (
                f"取到 {len(ips)} 个代理 IP：{', '.join(ips[:5])}"
                if ips
                else (outcome.get("error") or "接口有响应但没解析出 IP")
            ),
            "proxies_found": len(ips),
            "sample": ips[:5],
            "pinning_waived": False,
        }
    elif row.kind == "certificate":
        target = target_url or "https://127.0.0.1:8443/"
        outcome = fetch(row, target, timeout=8.0, max_bytes=8 * 1024)
        tls_error = outcome.get("error") or ""
        result = {
            "ok": bool(outcome["ok"]),
            "kind": row.kind,
            "target": target,
            "status_code": outcome.get("status_code"),
            "elapsed_ms": outcome.get("elapsed_ms"),
            "detail": (
                "TLS 握手与证书校验通过"
                if outcome["ok"]
                else (tls_error or "请求失败")
            ),
            "ca_bundle_path": row.ca_bundle_path,
            "client_cert_path": row.client_cert_path,
            "pinning_waived": False,
        }
    else:  # proxy
        target = target_url or "http://127.0.0.1:8020/"
        outcome = fetch(row, target, timeout=10.0, max_bytes=16 * 1024)
        exit_info = ip_lookup(db, row) if outcome["ok"] else {"configured": False, "ip": None}
        result = {
            "ok": bool(outcome["ok"]),
            "kind": row.kind,
            "target": target,
            "status_code": outcome.get("status_code"),
            "elapsed_ms": outcome.get("elapsed_ms"),
            "detail": (
                "经代理访问成功" if outcome["ok"] else (outcome.get("error") or "代理不可用")
            ),
            "exit_ip": exit_info.get("ip"),
            "exit_ip_detail": exit_info.get("detail"),
            "server": outcome.get("server"),
            "pinning_waived": True,
            "waiver_note": "代理模式下无法校验对端 IP 是否等于目标固定解析地址；该豁免已在结果中记录",
        }

    row.status = "passed" if result["ok"] else "failed"
    row.last_test_at = datetime.now(timezone.utc)
    row.last_test_result = result
    db.add(row)
    db.commit()
    db.refresh(row)
    return result


def deactivate_others(db: Session, row: EgressProfiles) -> None:
    """同一个作用域（全局或同一个项目）内同 kind 只保留一个启用项。

    项目专属出口不会互相抢全局出口：把 A 项目的代理设为生效，
    不会关掉 B 项目的代理，也不会关掉全局代理。
    """
    query = select(EgressProfiles).where(
        EgressProfiles.kind == row.kind, EgressProfiles.id != row.id
    )
    if row.project_id is None:
        query = query.where(EgressProfiles.project_id.is_(None))
    else:
        query = query.where(EgressProfiles.project_id == row.project_id)
    others = db.scalars(query).all()
    for other in others:
        if other.is_active:
            other.is_active = False
            db.add(other)
    db.commit()


def summary(db: Session, project_ids: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """出口配置统计。

    `project_ids=None` 时统计全部（全局管理员视角）；
    否则只统计这些项目 + 全局公共配置，用于项目成员看到的真实数量。
    """
    query = select(EgressProfiles)
    if project_ids is not None:
        ids = list(project_ids)
        allowed = EgressProfiles.project_id.is_(None)
        if ids:
            allowed = allowed | EgressProfiles.project_id.in_(ids)
        query = query.where(allowed)
    rows = db.scalars(query).all()
    proxy = active_proxy(db)
    cert = active_certificate(db)
    ip_row = active_profile(db, "ip_lookup")
    return {
        "total": len(rows),
        "active_proxy": profile_to_dict(proxy) if proxy else None,
        "active_certificate": profile_to_dict(cert) if cert else None,
        "ip_lookup_configured": bool(ip_row and ip_row.endpoint),
        "kinds": [
            {"kind": kind, "label": KIND_LABELS[kind], "count": len([r for r in rows if r.kind == kind])}
            for kind in PROFILE_KINDS
        ],
    }
