"""把技术结果翻译成"这说明什么、接下来能拿它干什么"。

约定：
1. 每一句都能对应到 results 里的真实字段，没有证据就不写；
2. "能做"分三档：现在就能做（平台内已有能力）/ 需要装工具才能做 / 需要额外授权才能做；
3. 不给出"一定能打穿"这类结论，只写证据支持的范围与下一步的验证动作。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

SECURITY_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
)


def _evidence(result: Dict[str, Any]) -> Any:
    data = result.get("evidence")
    if isinstance(data, dict):
        return data.get("content", data)
    return data


def _step(results: List[Dict[str, Any]], capability: str) -> Optional[Dict[str, Any]]:
    for item in results or []:
        if item.get("capability") == capability:
            return item
    return None


def interpret_run(run: Dict[str, Any]) -> Dict[str, Any]:
    """针对一次方案执行（/analysis/runs）产出自然语言解读。"""
    results = run.get("results") or []
    got: List[str] = []
    can_do: List[str] = []
    limits: List[str] = []
    next_steps: List[str] = []
    executed = [r for r in results if (r.get("status") or "").lower() in ("executed", "ok")]
    blocked = [r for r in results if (r.get("status") or "").lower() in ("blocked", "failed")]

    headers_step = _step(results, "http_security_headers")
    if headers_step:
        content = _evidence(headers_step) or {}
        missing = content.get("missing") or []
        status = content.get("status_code")
        if status:
            got.append(f"目标返回 HTTP {status}，可以正常对话")
        if missing:
            got.append(f"缺少 {len(missing)} 项安全响应头：{'、'.join(missing)}")
            can_do.append(
                "把缺头做成基线对照：同一批响应头在加固后再抓一次，用两次结果比对证明加固生效"
            )
            if "content-security-policy" in missing:
                can_do.append("CSP 缺失时，可继续验证页面是否加载了第三方脚本（XSS 影响面评估的入口）")
            if "x-frame-options" in missing:
                can_do.append("X-Frame 缺失意味着可做点击劫持的**自有靶场**验证（只在授权环境）")
        elif status:
            can_do.append("六项安全响应头齐全，可作为加固基线样本，用于和其他目标做对照")

    tls_step = _step(results, "tls_certificate")
    if tls_step:
        content = _evidence(tls_step) or {}
        if content.get("subject") or content.get("issuer"):
            got.append(
                f"证书主体 {content.get('subject')}，签发者 {content.get('issuer')}，"
                f"有效期至 {content.get('not_after')}"
            )
        days = content.get("days_remaining")
        if isinstance(days, int):
            if days < 0:
                can_do.append("证书已过期：可用来验证浏览器/客户端的过期拦截行为")
            elif days < 30:
                next_steps.append(f"证书 {days} 天后到期，先把续期排期，再谈其他 TLS 整改")
            else:
                can_do.append("证书仍在有效期，可把 TLS 版本与套件清单作为下一层验证对象")

    dns_step = _step(results, "dns_profile")
    if dns_step:
        content = _evidence(dns_step) or {}
        addresses = content.get("addresses") or []
        if addresses:
            got.append(f"解析到 {len(addresses)} 个地址：{'、'.join(map(str, addresses[:4]))}")
            can_do.append("把解析结果和资产台账对齐，能发现没登记的暴露面（影子资产）")

    policy_step = _step(results, "policy_files")
    if policy_step:
        content = _evidence(policy_step) or {}
        files = content.get("files") or {}
        missing_files = [name for name, info in files.items() if (info or {}).get("status") in (404, None)]
        present = [name for name in files if name not in missing_files]
        if present:
            got.append(f"存在策略文件：{'、'.join(present)}（可读里面的联系方式与授权范围）")
        if missing_files:
            got.append(f"缺少策略文件：{'、'.join(missing_files)}（robots.txt / security.txt 均不存在的站点通常没有安全响应流程）")

    port_step = _step(results, "port_surface")
    if port_step:
        content = _evidence(port_step) or {}
        opened = content.get("open") or content.get("ports") or []
        if opened:
            got.append(f"探测到开放端口：{opened}")

    if blocked:
        limits.append(
            f"{len(blocked)} 步没有执行成功，原因："
            + "；".join(f"{b.get('capability')}={b.get('reason') or b.get('status')}" for b in blocked[:4])
        )
    if not executed:
        limits.append("本次没有任何一步真实执行，下面的结论仅为计划层面")

    canonical = [r for r in results if (r.get("capability") or "").startswith("http")]
    if canonical:
        can_do.append(
            "把本次证据（状态码、响应头、证书、指纹）固化为基线报告：加固后再跑同一份方案，"
            "两次 results_hash 不同即证明有变化"
        )
    next_steps.append("按证据挑一条最想验证的假设，交给方案执行再跑一次，用结果差异收敛判断")
    if any("content-security-policy" in str(g) for g in got):
        next_steps.append("CSP 缺失先行整改，再把页面加载的第三方域名清单作为验证输入")

    return {
        "headline": run.get("summary") or f"{run.get('input_type')} 分析完成：{run.get('status')}",
        "what_you_got": got or ["本次执行没有产出可解读的证据条目"],
        "what_you_can_do": can_do or ["当前证据只够确认目标可访问，还不足以支撑进一步判断"],
        "limits": limits,
        "next_steps": next_steps,
        "evidence_steps": [
            {
                "capability": r.get("capability"),
                "status": r.get("status"),
                "reason": r.get("reason"),
            }
            for r in results
        ],
    }


def interpret_content_job(job: Dict[str, Any]) -> Dict[str, Any]:
    """针对一次图片/名称匹配任务产出自然语言解读。"""
    results = job.get("results") or {}
    coverage = job.get("coverage") or {}
    matches = results.get("matches") or []
    status = job.get("status")
    got: List[str] = []
    can_do: List[str] = []
    limits: List[str] = []

    if status == "BLOCKED":
        return {
            "headline": job.get("summary") or "任务被拦截",
            "what_you_got": ["没有产出内容：闸门在抓取前就把它拦下了"],
            "what_you_can_do": [
                "补上缺失条件后重跑：环境授权/隔离验证、把域名登记为目标、或接入地区数据源"
            ],
            "limits": [job.get("summary") or ""],
            "next_steps": ["先在环境页把目标登记进去，再用同一份输入重跑一次"],
        }

    pages = coverage.get("pages_with_content") or 0
    got.append(f"真实抓取 {pages} 个页面，看到 {coverage.get('images_seen', 0)} 张图片")
    if job.get("mode") == "image":
        got.append(
            f"完成比对 {coverage.get('images_compared', 0)} 张，"
            f"相似度 ≥ {coverage.get('threshold', 0):.0%} 的命中 {len(matches)} 张"
        )
    else:
        got.append(f"命中「{job.get('query_text')}」{len(matches)} 处")
    if matches:
        top = max(matches, key=lambda m: m.get("similarity") or 0)
        if top.get("similarity") is not None:
            got.append(f"最高相似度 {top['similarity']:.2%}，来源 {top.get('image_url') or top.get('source_url')}")
        can_do.append("把命中的图片地址整理成复核清单，逐张人工确认是否同一素材（相似度只做初筛）")
        can_do.append("命中集中在同一目录/同一站点，说明素材复用；可作为版权或品牌冒用的取证线索")
    else:
        can_do.append("本次范围内没有命中：把阈值调低或扩大范围再跑一次，用两次结果说明命中边界")

    if coverage.get("pinning_waived"):
        limits.append("本次经代理出网，无法校验对端 IP 是否等于目标固定解析地址（已在结果里记录豁免）")
    if job.get("region"):
        limits.append("地区字段只作记录：地区级检索需要外部测绘/搜索数据源，本次未参与筛选")
    next_steps = ["对命中的每条记录点开来源页确认，再把结论写进报告（相似度不是结论，只是线索）"]

    return {
        "headline": job.get("summary") or f"内容匹配任务 {status}",
        "what_you_got": got,
        "what_you_can_do": can_do,
        "limits": limits,
        "next_steps": next_steps,
        "result_fingerprint": job.get("results_hash"),
    }
