"""爬虫采集 API：输入一个已登记的入口地址 → 真实抓取 → 拿到页面/图片/命中清单。

- GET  /crawler/guide                     这个爬虫能干什么、边界在哪（自然语言）
- POST /crawler/preview                   只做闸门检查与计划预览（不发请求）
- POST /crawler/runs                      创建并执行采集任务（管理员）
- GET  /crawler/runs                      最近任务
- GET  /crawler/runs/{ref}                任务详情（页面清单 / 图片 / 命中 / robots 判定）
- GET  /crawler/runs/{ref}/interpretation 自然语言解读：抓到了什么、能拿去干什么

口径：
1. 入口主机必须在该环境登记为目标，环境必须 authorized + isolated/strict + 隔离已验证；
2. 只爬同源，页数/深度/字节数/间隔全部有硬上限，robots.txt 说不让抓就不抓；
3. 不执行 JS、不登录、不提交表单；地区字段不参与抓取（无外部数据源）。
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import (
    AuthzContext,
    ensure_crawl_run_access,
    ensure_environment_access,
    get_authz,
    resolve_write_project,
)
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import CrawlRuns, TestEnvironments, Users
from backend.services import crawler, interpret

router = APIRouter(prefix="/crawler", tags=["crawler"])

#: 读采集记录需要的权限码；新建采集任务需要写码（TASK-AUTH-002）
READ_PERMISSION = "workspace.redteam.read"
WRITE_PERMISSION = "workspace.redteam.write"

CAPABILITY_GUIDE = {
    "label": "爬虫采集（页面 / 图片 / 名称线索）",
    "what_it_does": (
        "从一个已登记的入口地址出发，按同源广度优先抓页面，抽出标题、正文、链接和图片，"
        "需要时再按你输入的名称做命中标注"
    ),
    "what_you_get": [
        "页面清单：URL、状态码、字节数、标题、正文长度、链接/图片数量",
        "图片清单：图片地址、alt 说明、来源页面",
        "链接清单：同源跟进、跨源跳过（附原因）",
        "命中清单：关键词在正文片段 / 图片 alt / 链接文本里的位置",
        "robots.txt 判定与所有被跳过的 URL 及原因",
        "结果指纹（results_hash），同输入可复现比对",
    ],
    "what_it_wont_do": [
        "不执行 JavaScript、不登录、不提交表单：需要渲染或鉴权的内容抓不到",
        "不跨主机、不猜隐藏目录：只爬入口同源的链接",
        "不做地区级检索：没有外部测绘/搜索数据源，不会凭空给出某地区站点清单",
        "不存页面正文和图片二进制：只留结构化摘要与 URL",
    ],
}


class PreviewRequest(BaseModel):
    environment_id: str = Field(..., max_length=80)
    seed_url: str = Field(..., max_length=500)
    keyword: Optional[str] = Field(None, max_length=200)
    max_pages: int = Field(3, ge=1, le=crawler.MAX_PAGES)
    max_depth: int = Field(1, ge=0, le=crawler.MAX_DEPTH)
    delay_ms: int = Field(crawler.DEFAULT_DELAY_MS, ge=0, le=crawler.MAX_DELAY_MS)
    respect_robots: bool = True
    project_id: Optional[str] = Field(None, max_length=80)


class RunRequest(PreviewRequest):
    pass


def _resolve_env(db: Session, ref: str) -> TestEnvironments:
    env = db.scalar(
        select(TestEnvironments).where(
            (TestEnvironments.id == ref) | (TestEnvironments.environment_id == ref)
        )
    )
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    return env


def _scope_host(seed: str) -> Optional[str]:
    normalized = crawler.normalize_seed(seed)
    if not normalized:
        return None
    return crawler.origin_of(normalized)[1] or None


@router.get("/guide")
async def guide(current_user: Users = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        **CAPABILITY_GUIDE,
        "limits": {
            "max_pages": crawler.MAX_PAGES,
            "max_depth": crawler.MAX_DEPTH,
            "max_page_bytes": crawler.MAX_PAGE_BYTES,
            "max_images": crawler.MAX_IMAGES,
            "max_delay_ms": crawler.MAX_DELAY_MS,
            "default_delay_ms": crawler.DEFAULT_DELAY_MS,
        },
        "gate_note": "入口主机必须先在所选环境登记为目标；环境需 authorized + isolated/strict + 隔离已验证",
        "region_note": crawler.REGION_NOTE,
    }


@router.post("/preview")
async def preview(
    payload: PreviewRequest,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    _resolve_env(db, payload.environment_id)
    env = ensure_environment_access(ctx, payload.environment_id, permission=READ_PERMISSION)
    host = _scope_host(payload.seed_url)
    if not host:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="请填写要采集的入口地址（域名或 http(s) 网址）",
        )
    verdict = crawler.gate(db, env, host)
    seed = crawler.normalize_seed(payload.seed_url)
    limits = crawler.CrawlLimits(
        max_pages=payload.max_pages,
        max_depth=payload.max_depth,
        delay_ms=payload.delay_ms,
        respect_robots=payload.respect_robots,
        keyword=payload.keyword or "",
    ).normalized()
    steps = [
        {"step": 1, "what": "校验环境授权与隔离验证", "ok": True},
        {"step": 2, "what": f"确认 {host} 已登记为该环境目标", "ok": bool(verdict.get("target_registered"))},
        {
            "step": 3,
            "what": (
                f"读取 robots.txt（{'开启' if limits.respect_robots else '已关闭'}），被禁止的路径跳过并留痕"
            ),
            "ok": verdict["ok"],
        },
        {
            "step": 4,
            "what": f"从 {seed} 开始按同源广度优先抓，最多 {limits.max_pages} 页、深度 {limits.max_depth}、间隔 {limits.delay_ms} ms",
            "ok": verdict["ok"],
        },
        {
            "step": 5,
            "what": "抽取标题/正文/链接/图片" + (f"，并标注关键词「{limits.keyword}」命中" if limits.keyword else ""),
            "ok": verdict["ok"],
        },
        {"step": 6, "what": "落库页面清单、图片清单、命中与结果指纹", "ok": verdict["ok"]},
    ]
    return {
        "can_execute": verdict["ok"],
        "reason": verdict["reason"],
        "scope_host": host,
        "seed_url": seed,
        "limits": {
            "max_pages": limits.max_pages,
            "max_depth": limits.max_depth,
            "delay_ms": limits.delay_ms,
            "respect_robots": limits.respect_robots,
        },
        "steps": steps,
        "what_you_will_get": CAPABILITY_GUIDE["what_you_get"],
    }


@router.post("/runs", status_code=status.HTTP_201_CREATED)
async def create_run(
    payload: RunRequest,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    _resolve_env(db, payload.environment_id)
    env = ensure_environment_access(ctx, payload.environment_id, permission=WRITE_PERMISSION)
    project_id = resolve_write_project(
        ctx,
        payload.project_id,
        WRITE_PERMISSION,
        fallback_project_id=getattr(env, "project_id", None),
    )
    seed = crawler.normalize_seed(payload.seed_url)
    if not seed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="请填写要采集的入口地址"
        )
    limits = crawler.CrawlLimits(
        max_pages=payload.max_pages,
        max_depth=payload.max_depth,
        delay_ms=payload.delay_ms,
        respect_robots=payload.respect_robots,
        keyword=payload.keyword or "",
    ).normalized()

    run = CrawlRuns(
        run_id="CR-" + uuid.uuid4().hex[:10].upper(),
        project_id=project_id,
        environment_id=env.id,
        environment_ref=env.environment_id,
        seed_url=seed,
        keyword=limits.keyword or None,
        max_pages=limits.max_pages,
        max_depth=limits.max_depth,
        delay_ms=limits.delay_ms,
        respect_robots=limits.respect_robots,
        status="PLANNED",
        created_by=getattr(ctx.user, "username", None),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    run = crawler.run_crawl(db, run, environment=env)
    data = crawler.run_to_dict(run)
    data["interpretation"] = interpret.interpret_crawl_run(data)
    return data


@router.get("/runs")
async def list_runs(
    limit: int = Query(20, ge=1, le=100),
    project_id: Optional[str] = Query(None, max_length=80),
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> List[Dict[str, Any]]:
    query = select(CrawlRuns)
    if project_id:
        project = ctx.ensure_project(project_id, READ_PERMISSION)
        query = query.where(CrawlRuns.project_id == project.id)
    else:
        query = ctx.scope_query(query, CrawlRuns.project_id)
    rows = db.scalars(query.order_by(CrawlRuns.created_at.desc()).limit(limit)).all()
    return [crawler.run_to_dict(row) for row in rows]


def _resolve_run(db: Session, ref: str) -> CrawlRuns:
    row = db.scalar(select(CrawlRuns).where((CrawlRuns.run_id == ref) | (CrawlRuns.id == ref)))
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="采集任务不存在")
    return row


@router.get("/runs/{ref}")
async def get_run(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    run = ensure_crawl_run_access(ctx, ref, permission=READ_PERMISSION)
    return crawler.run_to_dict(run)


@router.get("/runs/{ref}/interpretation")
async def interpret_run_endpoint(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    run = ensure_crawl_run_access(ctx, ref, permission=READ_PERMISSION)
    return interpret.interpret_crawl_run(crawler.run_to_dict(run))
