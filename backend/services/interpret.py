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


def interpret_crawl_run(run: Dict[str, Any]) -> Dict[str, Any]:
    """针对一次爬虫采集产出自然语言解读：抓到了什么、这些线索能拿去干什么。"""
    status = run.get("status")
    coverage = run.get("coverage") or {}
    pages = run.get("pages") or []
    images = run.get("images") or []
    hits = run.get("hits") or []
    robots = run.get("robots") or {}
    skipped = run.get("skipped") or []

    if status == "BLOCKED":
        return {
            "headline": run.get("summary") or "采集被拦截",
            "what_you_got": ["没有发出任何抓取请求：闸门在抓取前就把它拦下了"],
            "what_you_can_do": [
                "先把环境授权、隔离验证补齐，并把要爬的域名登记为该环境的目标，再重跑同一份输入"
            ],
            "limits": [run.get("summary") or ""],
            "next_steps": ["到环境页登记目标 → 回到本页用同一入口地址重跑"],
        }

    got: List[str] = []
    can_do: List[str] = []
    limits: List[str] = []
    next_steps: List[str] = []

    ok_pages = [p for p in pages if not p.get("error")]
    failed_pages = [p for p in pages if p.get("error")]
    got.append(f"真实抓取 {coverage.get('pages_ok', len(ok_pages))} 个页面，失败 {coverage.get('pages_failed', len(failed_pages))} 个")
    if images:
        alt_count = len([i for i in images if (i.get("alt") or "").strip()])
        got.append(f"整理出 {len(images)} 张图片，其中 {alt_count} 张带 alt 说明")
        can_do.append("图片清单可直接作为「图片相似检索」的输入：先在这里拿素材地址，再去内容匹配页比对相似率")
    if coverage.get("links_seen"):
        got.append(f"看到 {coverage['links_seen']} 条链接（同源才继续跟进，跨源一律跳过并记录）")
        can_do.append("链接清单用于画站点结构：入口页 → 二级页的层级关系就是最小地图")
    if run.get("keyword"):
        got.append(f"关键词「{run['keyword']}」命中 {len(hits)} 处（正文片段 / 图片 alt / 链接文本）")
        if hits:
            can_do.append("命中处带上下文片段与来源 URL，可直接作为人工复核清单逐条确认")
            can_do.append("同一关键词在多页命中，说明是该站的核心概念，可据此确定下一层要抓的栏目")
        else:
            can_do.append("本次范围内没命中：把关键词换成近义词，或调大页数/深度再跑，用两次差异界定覆盖边界")
    if coverage.get("sitemap_url_count"):
        can_do.append(
            f"站点自报 sitemap 有 {coverage['sitemap_url_count']} 条 URL，可作为「还有哪些页面没抓到」的对照基线"
        )
    titles = [p.get("title") for p in ok_pages if p.get("title")]
    if titles:
        got.append(f"页面标题示例：「{titles[0]}」（用于快速判断内容类型）")

    mode = robots.get("mode")
    if mode == "parsed":
        limits.append("robots.txt 已按规则逐条判定，被禁止的路径已跳过并记录在 skipped 里")
    elif mode == "allow_all":
        limits.append(f"目标没有可用 robots.txt（{robots.get('reason')}），本次按允许抓取处理")
    elif mode == "disallow_all":
        limits.append(f"robots.txt 判定为禁止抓取：{robots.get('reason')}")
    if skipped:
        limits.append(f"有 {len(skipped)} 个 URL 被跳过（跨源 / 静态资源 / robots 禁止），原因逐条可查")
    if coverage.get("truncated"):
        limits.append("触达页数或清单上限，结果被截断：这是覆盖率上限，不是站点只有这些内容")
    if coverage.get("pinning_waived"):
        limits.append("本次经代理出网，无法校验对端 IP 是否等于目标固定解析地址（结果里已记录豁免）")
    limits.append("爬虫不执行 JS、不登录、不提交表单：需要登录或前端渲染的内容不会出现在结果里")

    if failed_pages:
        next_steps.append(
            "失败页面先看原因（HTTP 4xx/5xx、超时、超字节上限），再决定是否单独重试该 URL"
        )
    next_steps.append("把这次 pages + images + hits 作为基线，改版后再跑同一入口，用 results_hash 差异证明变化")
    if images:
        next_steps.append("挑一批图片地址去「图片相似 / 名称匹配」页做相似率筛查，把采集和比对串成一条线")

    return {
        "headline": run.get("summary") or f"采集任务 {status}",
        "what_you_got": got,
        "what_you_can_do": can_do,
        "limits": limits,
        "next_steps": next_steps,
        "result_fingerprint": run.get("results_hash"),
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
