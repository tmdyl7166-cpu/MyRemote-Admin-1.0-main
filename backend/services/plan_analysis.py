"""目标 → 方案分析 → 执行 → 结果

用户只输入一段内容（域名 / URL / IP / 网段 / 地区），系统负责：
1. 判断这是哪类输入，抽出真正要测的主机；
2. 给出一份“人话方案”：每一步做什么、能拿到什么结果、现在能不能执行、缺什么工具；
3. 对可执行步骤真实执行（进程内探针，不依赖外部二进制），把每一步的真实结果写回；
4. 不可执行的步骤（例如网段测绘需要 Nmap、地区检索需要外部数据源）如实标记为 blocked，
   并写明缺什么——绝不用“未发现异常”掩盖“根本没跑”。

安全闸门与能力调用保持一致：环境必须 active + authorized + isolated/strict + 隔离已验证；
目标必须在环境的 `environment_targets` 里登记；不满足就整步 blocked，并说明原因。
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import AnalysisRuns, EnvironmentTargets, TestEnvironments, Users
from backend.services import capabilities as caps
from backend.services import recon_probes
from backend.services.environment_service import extract_host, resolve_host_ips

INPUT_TYPES = ("url", "domain", "ip", "cidr", "region")

INPUT_GUIDE = [
    {
        "input_type": "domain",
        "label": "域名",
        "example": "example.com",
        "plain": "输入一个域名，方案会先解析它落在哪个 IP，再看证书与网站安全设置",
    },
    {
        "input_type": "url",
        "label": "网址",
        "example": "http://127.0.0.1:8020/",
        "plain": "输入一个完整网址，方案会对这个入口做连通、响应头与公开文件检查",
    },
    {
        "input_type": "ip",
        "label": "IP 或 IP:端口",
        "example": "127.0.0.1 或 127.0.0.1:8020",
        "plain": "输入单个 IP，方案先看固定端口表里哪些端口能连上",
    },
    {
        "input_type": "cidr",
        "label": "网段",
        "example": "192.168.1.0/24",
        "plain": "网段级测绘需要 Nmap 等工具，本机未安装时只给方案、不执行",
    },
    {
        "input_type": "region",
        "label": "地区",
        "example": "菲律宾 马尼拉",
        "plain": "地区级资产检索需要外部测绘数据源，未接入时只给方案与合规提示，不执行",
    },
]

REGION_HINT_PATTERN = re.compile(r"(省|市|区|县|国|地区|州|Manila|Philippines|China|Singapore)", re.IGNORECASE)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- 输入识别


def detect_input_type(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return "unknown"
    if "://" in raw:
        return "url"
    if "/" in raw:
        try:
            ipaddress.ip_network(raw, strict=False)
            return "cidr"
        except ValueError:
            return "unknown"
    host = raw.split(":")[0] if raw.count(":") == 1 else raw
    try:
        ipaddress.ip_address(host)
        return "ip"
    except ValueError:
        pass
    if REGION_HINT_PATTERN.search(raw) and not _looks_like_domain(raw):
        return "region"
    if _looks_like_domain(raw):
        return "domain"
    return "region"


def _looks_like_domain(value: str) -> bool:
    host = value.split(":")[0]
    if host.lower() == "localhost":
        return True
    return bool(re.fullmatch(r"(?=.{1,253}$)([A-Za-z0-9_-]{1,63}\.)+[A-Za-z]{2,24}", host))


def _valid_host(host: str) -> bool:
    """主机名合法性：每段非空且 ≤63 字符、总长 ≤253。空段（如 `.0.0.1`）直接判非法。"""
    if not host or len(host) > 253:
        return False
    if _is_ip(host):
        return True
    labels = host.split(".")
    if any(not label or len(label) > 63 for label in labels):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9._-]+", host))


@dataclass
class NormalizedInput:
    input_type: str
    raw: str
    host: Optional[str] = None
    scheme: Optional[str] = None
    port: Optional[int] = None
    url: Optional[str] = None
    cidr: Optional[str] = None


def normalize(raw: str, input_type: Optional[str] = None) -> NormalizedInput:
    value = (raw or "").strip()
    kind = input_type if input_type in INPUT_TYPES else detect_input_type(value)
    if kind == "url":
        parsed = urlsplit(value if "://" in value else f"http://{value}")
        host = parsed.hostname
        if not host or not _valid_host(host):
            return NormalizedInput("unknown", value)
        try:
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
        except ValueError:
            return NormalizedInput("unknown", value)
        return NormalizedInput(kind, value, host=host, scheme=parsed.scheme, port=port,
                               url=f"{parsed.scheme}://{parsed.netloc}{parsed.path or '/'}")
    if kind == "domain":
        host = value.split(":")[0]
        if not _valid_host(host):
            return NormalizedInput("unknown", value)
        return NormalizedInput(kind, value, host=host, scheme="https", port=443, url=f"https://{host}/")
    if kind == "ip":
        host = value.split(":")[0]
        port = None
        if value.count(":") == 1:
            try:
                port = int(value.split(":", 1)[1])
            except ValueError:
                port = None
        scheme = "https" if port == 443 else "http"
        url = f"{scheme}://{host}{f':{port}' if port else ''}/"
        return NormalizedInput(kind, value, host=host, scheme=scheme, port=port, url=url)
    if kind == "cidr":
        return NormalizedInput(kind, value, cidr=value)
    return NormalizedInput(kind or "region", value)


# --------------------------------------------------------------------------- 方案构建


def _step(
    no: int,
    capability_key: str,
    title: str,
    plain_purpose: str,
    plain_results: str,
    *,
    executable: bool,
    blocked_reason: Optional[str] = None,
    requires_tools: Optional[List[str]] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "step_no": no,
        "capability_key": capability_key,
        "title": title,
        "plain_purpose": plain_purpose,
        "plain_results": plain_results,
        "executable": executable,
        "blocked_reason": blocked_reason,
        "requires_tools": requires_tools or [],
        "note": note,
    }


def build_plan(
    db: Session,
    raw_value: str,
    *,
    input_type: Optional[str] = None,
    environment: Optional[TestEnvironments] = None,
) -> Dict[str, Any]:
    """生成方案（不执行任何网络动作）。"""
    normalized = normalize(raw_value, input_type)
    if normalized.input_type not in INPUT_TYPES:
        return {
            "input_type": "unknown",
            "input_value": raw_value,
            "summary": "无法识别输入类型，请填写域名、网址、IP 或网段",
            "steps": [],
            "environment": None,
            "executable_steps": 0,
        }
    gate = _gate(db, environment, normalized)

    steps: List[Dict[str, Any]] = []
    if normalized.input_type in ("url", "domain"):
        target_gate, target_reason = gate["target"], gate["target_reason"]
        if normalized.host and not _is_ip(normalized.host):
            steps.append(
                _step(1, "recon.dns_profile", "先把域名落到具体地址",
                      f"查一下 {normalized.host} 现在解析到哪些 IP、有没有反向解析记录",
                      "A/AAAA 地址清单、反向解析主机名；解析失败会给出失败原因",
                      executable=gate["env_ok"], blocked_reason=None if gate["env_ok"] else gate["env_reason"],
                      note="解析是只读动作，不改动任何东西")
            )
        if normalized.scheme == "https":
            steps.append(
                _step(len(steps) + 1, "recon.tls_certificate", "看证书与加密配置",
                      f"和目标 {normalized.host}:443 握手一次，读证书是谁签的、什么时候到期",
                      "证书主体、签发者、有效期、覆盖域名、协商到的 TLS 版本",
                      executable=gate["env_ok"], blocked_reason=None if gate["env_ok"] else gate["env_reason"],
                      note="握手只读取证书，不发送业务数据")
            )
        steps.append(
            _step(len(steps) + 1, "web.http_baseline", "确认网页入口活着",
                  f"打开 {normalized.url}，看它是否正常应答、返回什么状态",
                  "HTTP 状态码、页面首屏内容（最多 200 字）",
                  executable=gate["env_ok"] and target_gate,
                  blocked_reason=None if (gate["env_ok"] and target_gate) else (gate["env_reason"] or target_reason),
                  note="只发一次 GET")
        )
        steps.append(
            _step(len(steps) + 1, "web.http_security_headers", "检查基础安全响应头",
                  "看响应头里有没有防点击劫持、内容安全策略等基础设置",
                  "缺失项清单、已设置的值、服务器标识",
                  executable=gate["env_ok"] and target_gate,
                  blocked_reason=None if (gate["env_ok"] and target_gate) else (gate["env_reason"] or target_reason),
                  note="只读响应头")
        )
        steps.append(
            _step(len(steps) + 1, "web.policy_files", "看公开的策略文件",
                  "读 robots.txt 与 security.txt，判断站点是否公开了安全联系方式",
                  "两个文件是否存在、大小、前几行内容",
                  executable=gate["env_ok"] and target_gate,
                  blocked_reason=None if (gate["env_ok"] and target_gate) else (gate["env_reason"] or target_reason),
                  note="只读两个公开文件")
        )
        steps.append(
            _step(len(steps) + 1, "web.cookie_attributes", "看 Cookie 的安全属性",
                  "读一次响应的 Set-Cookie，检查 Secure / HttpOnly / SameSite 是否设置",
                  "每个 Cookie 的名称与属性命中情况、缺失项清单",
                  executable=gate["env_ok"] and target_gate,
                  blocked_reason=None if (gate["env_ok"] and target_gate) else (gate["env_reason"] or target_reason),
                  note="只解析响应头，不携带 Cookie、不登录")
        )
        steps.append(
            _step(len(steps) + 1, "web.redirect_behavior", "看跳转与 HSTS",
                  "不跟随重定向地请求一次，看是否强制 HTTPS、有没有 HSTS",
                  "状态码、跳转目标、HSTS 值",
                  executable=gate["env_ok"] and target_gate,
                  blocked_reason=None if (gate["env_ok"] and target_gate) else (gate["env_reason"] or target_reason),
                  note="只发一次 GET，不跟随跳转")
        )
    elif normalized.input_type == "ip":
        steps.append(
            _step(1, "network.port_surface", "看单机哪些常见端口能连上",
                  f"对 {normalized.host} 逐个尝试 16 个常见端口，看哪些真的能连上",
                  "开放端口清单、每个端口的连接耗时；这是轻量连通探测，不等同于 Nmap 全端口扫描",
                  executable=gate["env_ok"] and gate["target"],
                  blocked_reason=None if (gate["env_ok"] and gate["target"]) else (gate["env_reason"] or gate["target_reason"]),
                  note="逐端口 TCP connect，单端口 0.4 秒超时")
        )
        if normalized.port:
            steps.append(
                _step(2, "web.http_baseline", "确认这个端口上是网页",
                      f"请求 {normalized.url}，看是否返回网页而不是别的服务",
                      "HTTP 状态码、首屏片段",
                      executable=gate["env_ok"] and gate["target"],
                      blocked_reason=None if (gate["env_ok"] and gate["target"]) else (gate["env_reason"] or gate["target_reason"]))
            )
        else:
            steps.append(
                _step(2, "web.http_baseline", "有 Web 端口时再看网页",
                      "如果端口探测发现 80/443/8080 等端口开放，再对那个端口做网页体检",
                      "HTTP 状态码、响应头、公开文件",
                      executable=False,
                      blocked_reason="需要先知道开放的是哪个端口；本次输入未带端口",
                      note="把输入改成 IP:端口，或等端口探测结果出来后再单独测")
            )
    elif normalized.input_type == "cidr":
        steps.append(
            _step(1, "network.port_surface", "网段级资产测绘",
                  f"对 {normalized.cidr} 里的主机逐个找开放端口与服务",
                  "存活主机、开放端口、服务与版本",
                  executable=False,
                  blocked_reason="网段级扫描需要 Nmap/Masscan，本机未安装（台账里状态为未安装）",
                  requires_tools=["nmap"],
                  note="安装后在工具台账里会显示已安装，届时该步骤才能执行")
        )
        steps.append(
            _step(2, "web.asset_enum", "网段内 Web 资产清点",
                  "把网段里所有网站入口找出来并识别技术栈",
                  "URL 清单、状态码、框架指纹",
                  executable=False,
                  blocked_reason="需要 httpx/naabu 等资产测绘工具，本机未安装",
                  requires_tools=["httpx", "naabu"])
        )
    else:  # region
        steps.append(
            _step(1, "recon.region_asset", "地区资产检索",
                  f"检索“{normalized.raw}”范围内的公开资产（域名、IP 段、暴露服务）",
                  "该地区的资产清单与暴露面概览",
                  executable=False,
                  blocked_reason="地区级检索需要外部测绘数据源（FOFA / Shodan / ZoomEye 一类），当前未接入，平台不会凭空生成地区资产",
                  requires_tools=["subfinder"])
        )
        steps.append(
            _step(2, "recon.region_compliance", "合规边界核对",
                  "确认这次测试的授权范围：哪些域名/IP 在你手里有书面授权",
                  "可测清单与不可测清单（按你登记的环境与目标生成）",
                  executable=False,
                  blocked_reason="该步骤需要人工确认授权文件，平台只提示不代替授权",
                  note="把已授权的域名或 URL 单独输入，就能得到可执行方案")
        )

    executable_steps = sum(1 for step in steps if step["executable"])
    summary = _plan_summary(normalized, steps, executable_steps, gate)
    return {
        "input_type": normalized.input_type,
        "input_value": raw_value,
        "normalized": {
            "host": normalized.host,
            "scheme": normalized.scheme,
            "port": normalized.port,
            "url": normalized.url,
            "cidr": normalized.cidr,
        },
        "environment": None if environment is None else {
            "environment_id": environment.environment_id,
            "name": environment.name,
            "status": environment.status,
            "authorization_status": environment.authorization_status,
            "isolation_level": environment.isolation_level,
            "isolation_verified": bool(environment.isolation_verified),
        },
        "gate": gate,
        "summary": summary,
        "steps": steps,
        "step_total": len(steps),
        "executable_steps": executable_steps,
        "blocked_steps": len(steps) - executable_steps,
        "probes_available": sorted(recon_probes.PROBES),
    }


def _plan_summary(
    normalized: NormalizedInput, steps: List[Dict[str, Any]], executable_steps: int, gate: Dict[str, Any]
) -> str:
    if not steps:
        return "没有生成任何步骤"
    if executable_steps == 0:
        return f"共 {len(steps)} 步，当前环境下都不能执行（原因见每步说明）"
    head = f"共 {len(steps)} 步，其中 {executable_steps} 步现在就能执行"
    if not gate["env_ok"]:
        head += "；但环境闸门未通过，执行会被拒绝"
    return head + "。"


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _gate(
    db: Session, environment: Optional[TestEnvironments], normalized: NormalizedInput
) -> Dict[str, Any]:
    """环境与目标闸门：与能力调用保持同一套判定。"""
    if environment is None:
        return {
            "env_ok": False,
            "env_reason": "未选择测试环境（执行前必须选择一个已授权环境）",
            "target": False,
            "target_reason": "未选择环境，无法核对目标是否登记",
            "target_registered": None,
        }
    env_ok = True
    reasons: List[str] = []
    if (environment.status or "") != "active":
        env_ok = False
        reasons.append(f"环境状态为 {environment.status}，需先激活")
    if (environment.authorization_status or "").lower() != "authorized":
        env_ok = False
        reasons.append(f"环境授权状态为 {environment.authorization_status}，不允许执行")
    if (environment.isolation_level or "") not in ("isolated", "strict"):
        env_ok = False
        reasons.append(f"隔离等级为 {environment.isolation_level}，需 isolated / strict")
    if not environment.isolation_verified:
        env_ok = False
        reasons.append("环境尚未通过隔离验证")

    target_ok = False
    target_reason = "输入无法解析出主机，无法核对目标"
    registered: Optional[bool] = None
    host = normalized.host
    if host:
        registered = _target_exists(db, environment, host)
        if registered:
            target_ok = True
            target_reason = "目标已登记"
        else:
            target_reason = f"主机 {host} 未在该环境登记为目标，先去环境里登记再测"
    return {
        "env_ok": env_ok,
        "env_reason": "；".join(reasons) if reasons else "",
        "target": target_ok,
        "target_reason": target_reason,
        "target_registered": registered,
    }


def _target_exists(db: Session, environment: TestEnvironments, host: str) -> bool:
    rows = db.scalars(
        select(EnvironmentTargets).where(EnvironmentTargets.environment_id == environment.id)
    ).all()
    for row in rows:
        candidate = extract_host(row.address or "")
        if candidate and candidate.lower() == host.lower():
            return True
    return False


# --------------------------------------------------------------------------- 执行


def _run_step(
    db: Session,
    step: Dict[str, Any],
    normalized: NormalizedInput,
    environment: TestEnvironments,
) -> Dict[str, Any]:
    """执行单个步骤：只允许执行已登记能力，任何异常都收敛成 error 结果。"""
    cap = caps.get_capability(db, step["capability_key"])
    base = {
        "step_no": step["step_no"],
        "capability_key": step["capability_key"],
        "title": step["title"],
    }
    if cap is None or cap.status != "available":
        return {**base, "status": "blocked", "summary": "对应能力未登记或未实现", "findings": [], "evidence": []}
    probe = getattr(cap, "probe_key", None) or (
        "http_baseline" if cap.runner_key == "web_security_runner" else None
    )
    if probe is None:
        return {
            **base,
            "status": "blocked",
            "summary": f"能力 {cap.capability_key} 需要任务链路（审批 + 目标绑定），不支持方案直跑",
            "findings": [],
            "evidence": [],
        }

    expected_ips = _expected_ips(db, environment, normalized.host)
    try:
        if probe == "dns_profile":
            outcome = recon_probes.dns_profile(normalized.host or "")
        elif probe == "tls_certificate":
            outcome = recon_probes.tls_certificate(normalized.host or "", normalized.port or 443)
        elif probe == "http_baseline":
            outcome = caps.probe_http_baseline(
                caps.HttpProbePlan(
                    url=normalized.url or "",
                    max_requests=1,
                    timeout_seconds=5,
                    expected_ips=expected_ips,
                )
            )
        elif probe == "http_security_headers":
            outcome = recon_probes.http_security_headers(
                normalized.url or "", expected_ips=expected_ips
            )
        elif probe == "policy_files":
            outcome = recon_probes.policy_files(normalized.url or "", expected_ips=expected_ips)
        elif probe == "cookie_attributes":
            outcome = recon_probes.cookie_attributes(normalized.url or "", expected_ips=expected_ips)
        elif probe == "redirect_behavior":
            outcome = recon_probes.redirect_behavior(normalized.url or "", expected_ips=expected_ips)
        elif probe == "port_surface":
            outcome = recon_probes.port_surface(normalized.host or "")
        else:  # pragma: no cover - 注册表里有但这里没接
            return {**base, "status": "blocked", "summary": f"探针 {probe} 尚未接入方案执行", "findings": [], "evidence": []}
    except Exception as exc:  # noqa: BLE001 - 真实故障原样上报
        return {
            **base,
            "status": "error",
            "summary": f"步骤执行异常：{type(exc).__name__}: {exc}",
            "findings": [],
            "evidence": [],
            "error": str(exc),
        }

    findings = outcome.get("findings") or []
    return {
        **base,
        "status": outcome.get("status"),
        "summary": outcome.get("summary"),
        "findings": findings,
        "findings_count": len(findings),
        "evidence": outcome.get("evidence") or [],
        "metrics": outcome.get("metrics") or {},
        "error": outcome.get("error"),
        "probe": probe,
    }


def _expected_ips(db: Session, environment: TestEnvironments, host: Optional[str]) -> List[str]:
    """目标应解析到的 IP 列表；任何解析异常都按“没有固定 IP”处理，不影响探针本身。"""
    if not host:
        return []
    try:
        rows = db.scalars(
            select(EnvironmentTargets).where(EnvironmentTargets.environment_id == environment.id)
        ).all()
        for row in rows:
            if (extract_host(row.address or "") or "").lower() == host.lower():
                pinned = row.verified_ips if isinstance(row.verified_ips, list) else []
                return [str(ip) for ip in pinned] or resolve_host_ips(host)
        return resolve_host_ips(host)
    except (UnicodeError, OSError, ValueError):
        return []


def execute_plan(
    db: Session,
    *,
    value: str,
    environment: TestEnvironments,
    operator: Users,
    input_type: Optional[str] = None,
    operation_mode: Optional[str] = None,
    project_id: Optional[str] = None,
) -> AnalysisRuns:
    """构建方案并执行可执行步骤，落一条运行记录。"""
    plan = build_plan(db, value, input_type=input_type, environment=environment)
    normalized = normalize(value, plan["input_type"])
    run = AnalysisRuns(
        id=str(uuid.uuid4()),
        run_id=f"RUN-{uuid.uuid4().hex[:10].upper()}",
        project_id=project_id or getattr(environment, "project_id", None),
        input_type=plan["input_type"],
        input_value=value[:500],
        environment_id=environment.id,
        environment_ref=environment.environment_id,
        operation_mode=operation_mode,
        status="PLANNED",
        plan=plan,
        results=[],
        summary=plan["summary"],
        step_total=plan["step_total"],
        step_executed=0,
        step_blocked=plan["blocked_steps"],
        created_by=operator.id,
        created_at=utcnow(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    gate = plan["gate"]
    results: List[Dict[str, Any]] = []
    if not gate["env_ok"]:
        results = [
            {
                "step_no": step["step_no"],
                "capability_key": step["capability_key"],
                "title": step["title"],
                "status": "blocked",
                "summary": f"环境闸门未通过：{gate['env_reason']}",
                "findings": [],
                "evidence": [],
            }
            for step in plan["steps"]
        ]
        run.status = "BLOCKED"
        run.summary = f"未执行任何步骤：环境闸门未通过（{gate['env_reason']}）"
    else:
        for step in plan["steps"]:
            if not step["executable"]:
                results.append(
                    {
                        "step_no": step["step_no"],
                        "capability_key": step["capability_key"],
                        "title": step["title"],
                        "status": "blocked",
                        "summary": step["blocked_reason"] or "该步骤当前不可执行",
                        "findings": [],
                        "evidence": [],
                    }
                )
                continue
            results.append(_run_step(db, step, normalized, environment))
        executed = [r for r in results if r["status"] == "executed"]
        bad = [r for r in results if r["status"] not in ("executed",)]
        if executed and not bad:
            run.status = "EXECUTED"
        elif executed:
            run.status = "PARTIAL"
        else:
            run.status = "BLOCKED" if results else "ERROR"
        ok_summaries = [f"第 {r['step_no']} 步：{r['summary']}" for r in executed[:4]]
        run.summary = f"已执行 {len(executed)}/{len(results)} 步。" + ("；".join(ok_summaries) if ok_summaries else "")

    payload = json.dumps(results, ensure_ascii=False, sort_keys=True, default=str)
    run.results = results
    run.step_executed = sum(1 for r in results if r["status"] == "executed")
    run.step_blocked = sum(1 for r in results if r["status"] in ("blocked", "error"))
    run.finished_at = utcnow()
    run.summary = f"{run.summary}（结果指纹 {hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]}）"
    db.commit()
    db.refresh(run)
    return run


def run_to_dict(run: AnalysisRuns) -> Dict[str, Any]:
    payload = json.dumps(run.results or [], ensure_ascii=False, sort_keys=True, default=str)
    return {
        "run_id": run.run_id,
        "project_id": getattr(run, "project_id", None),
        "input_type": run.input_type,
        "input_value": run.input_value,
        "environment_ref": run.environment_ref,
        "operation_mode": run.operation_mode,
        "status": run.status,
        "summary": run.summary,
        "step_total": run.step_total,
        "step_executed": run.step_executed,
        "step_blocked": run.step_blocked,
        "results_hash": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
        "created_at": run.created_at,
        "finished_at": run.finished_at,
        "plan": run.plan or {},
        "results": run.results or [],
    }
