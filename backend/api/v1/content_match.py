"""内容匹配 API：上传一张图片或输入一个名称 → 在指定范围真实抓取并比对。

- GET  /content/modes            支持的两种模式与参数说明（自然语言）
- POST /content/preview          只做闸门检查与计划预览（不发抓取请求）
- POST /content/jobs             创建并执行任务（管理员）；图片走 base64 字段
- GET  /content/jobs             最近任务
- GET  /content/jobs/{ref}       任务详情（含命中明细与结果指纹）
- GET  /content/jobs/{ref}/interpretation  自然语言解读：拿到了什么、能拿它做什么

图片不落原始文件：只存 sha256 与感知哈希，命中明细存来源 URL，
避免平台自己变成图片仓库。
"""

import base64
import hashlib
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import (
    AuthzContext,
    ensure_content_job_access,
    ensure_environment_access,
    get_authz,
    resolve_write_project,
)
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import ContentJobs, ContentMatches, TestEnvironments, Users
from backend.services import content_match, interpret

router = APIRouter(prefix="/content", tags=["content-match"])

#: 读内容匹配结果需要的权限码；新建匹配任务需要写码（TASK-AUTH-002）
READ_PERMISSION = "workspace.redteam.read"
WRITE_PERMISSION = "workspace.redteam.write"

MODE_GUIDE = [
    {
        "mode": "image",
        "label": "上传图片找相似",
        "need": "一张参考图片 + 要检索的域名或网址（地区可选）",
        "result": "每张命中图片的相似度、来源页面、原图地址，按阈值过滤",
        "threshold": "默认 0.85；越低命中越多、误报越多",
    },
    {
        "mode": "keyword",
        "label": "输入名称做匹配",
        "need": "一个名称/关键词 + 要检索的域名或网址",
        "result": "页面文本里出现该词的上下文片段，以及图片 alt 命中的图片地址",
        "threshold": "不需要",
    },
]


class PreviewRequest(BaseModel):
    mode: str = Field(..., max_length=20)
    query_text: Optional[str] = Field(None, max_length=500)
    scope: Optional[str] = Field(None, max_length=500)
    region: Optional[str] = Field(None, max_length=200)
    threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    environment_id: str = Field(..., max_length=80)
    project_id: Optional[str] = Field(None, max_length=80)


class JobRequest(PreviewRequest):
    image_base64: Optional[str] = Field(None, max_length=12_000_000)


def _resolve_env(db: Session, ref: str) -> TestEnvironments:
    env = db.scalar(
        select(TestEnvironments).where(
            (TestEnvironments.id == ref) | (TestEnvironments.environment_id == ref)
        )
    )
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    return env


def _decode_image(raw: Optional[str]) -> Optional[bytes]:
    if not raw:
        return None
    payload = raw.split(",", 1)[1] if raw.startswith("data:") else raw
    try:
        return base64.b64decode(payload, validate=True)
    except Exception:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="image_base64 不是合法的 base64 图片数据",
        )


def _validate_mode(mode: str) -> None:
    if mode not in content_match.MODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"mode 只能是 {'/'.join(content_match.MODES)}",
        )


@router.get("/modes")
async def list_modes(current_user: Users = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "modes": MODE_GUIDE,
        "limits": {
            "max_pages": content_match.MAX_PAGES,
            "max_images": content_match.MAX_IMAGES,
            "max_page_bytes": content_match.MAX_PAGE_BYTES,
            "max_image_bytes": content_match.MAX_IMAGE_BYTES,
        },
        "region_note": content_match.REGION_BLOCKER,
        "gate_note": "范围里的主机必须先在所选环境登记为目标；环境需 authorized + isolated/strict + 隔离已验证",
    }


@router.post("/preview")
async def preview(
    payload: PreviewRequest,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    _validate_mode(payload.mode)
    _resolve_env(db, payload.environment_id)
    env = ensure_environment_access(ctx, payload.environment_id, permission=READ_PERMISSION)
    scope_host = content_match.resolve_scope_host(payload.scope)
    if not payload.scope and payload.region:
        return {
            "can_execute": False,
            "reason": content_match.REGION_BLOCKER,
            "scope_host": None,
            "steps": [],
        }
    verdict = content_match.gate(db, env, scope_host)
    steps = [
        {"step": 1, "what": "校验环境授权与隔离", "ok": True},
        {"step": 2, "what": "确认主机已登记为目标", "ok": bool(verdict.get("target_registered"))},
        {"step": 3, "what": f"抓取最多 {content_match.MAX_PAGES} 个页面（首页 + 同源链接）", "ok": verdict["ok"]},
        {"step": 4, "what": "抽取图片并逐一取回（单图上限 2 MiB）", "ok": verdict["ok"]},
        {
            "step": 5,
            "what": (
                f"用感知哈希比对，相似度 ≥ {payload.threshold if payload.threshold is not None else content_match.DEFAULT_THRESHOLD:.0%} 记为命中"
                if payload.mode == "image"
                else "在页面文本与图片 alt 里匹配关键词"
            ),
            "ok": verdict["ok"],
        },
    ]
    return {
        "can_execute": verdict["ok"],
        "reason": verdict["reason"],
        "scope_host": scope_host,
        "steps": steps,
    }


@router.post("/jobs", status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobRequest,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    _validate_mode(payload.mode)
    _resolve_env(db, payload.environment_id)
    env = ensure_environment_access(ctx, payload.environment_id, permission=WRITE_PERMISSION)
    project_id = resolve_write_project(
        ctx,
        payload.project_id,
        WRITE_PERMISSION,
        fallback_project_id=getattr(env, "project_id", None),
    )
    if payload.mode == "image" and not payload.image_base64:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="图片模式必须上传一张参考图片"
        )
    if payload.mode == "keyword" and not (payload.query_text or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="名称模式必须填写要匹配的名称"
        )
    image_bytes = _decode_image(payload.image_base64)
    if image_bytes is not None:
        try:
            content_match.image_fingerprint(image_bytes)
        except Exception:  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="上传内容不是可解析的图片（支持 PNG/JPEG/GIF/BMP/WebP）",
            )
        if len(image_bytes) > content_match.MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"参考图片超过 {content_match.MAX_IMAGE_BYTES // (1024 * 1024)} MiB 上限",
            )

    job = ContentJobs(
        job_id="CJ-" + uuid.uuid4().hex[:10].upper(),
        project_id=project_id,
        mode=payload.mode,
        query_text=(payload.query_text or None),
        scope=(payload.scope or None),
        region=(payload.region or None),
        threshold=payload.threshold if payload.mode == "image" else None,
        environment_id=env.id,
        environment_ref=env.environment_id,
        created_by=getattr(ctx.user, "username", None),
        status="PLANNED",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    job = content_match.run_job(db, job, environment=env, image_bytes=image_bytes)
    data = content_match.job_to_dict(job)
    data["interpretation"] = interpret.interpret_content_job(data)
    data["image_sha256"] = job.image_sha256
    return data


@router.get("/jobs")
async def list_jobs(
    limit: int = Query(20, ge=1, le=100),
    project_id: Optional[str] = Query(None, max_length=80),
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> List[Dict[str, Any]]:
    query = select(ContentJobs)
    if project_id:
        project = ctx.ensure_project(project_id, READ_PERMISSION)
        query = query.where(ContentJobs.project_id == project.id)
    else:
        query = ctx.scope_query(query, ContentJobs.project_id)
    rows = db.scalars(query.order_by(ContentJobs.created_at.desc()).limit(limit)).all()
    return [content_match.job_to_dict(row) for row in rows]


def _resolve_job(db: Session, ref: str) -> ContentJobs:
    job = db.scalar(
        select(ContentJobs).where((ContentJobs.job_id == ref) | (ContentJobs.id == ref))
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="内容匹配任务不存在")
    return job


@router.get("/jobs/{ref}")
async def get_job(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    job = ensure_content_job_access(ctx, ref, permission=READ_PERMISSION)
    data = content_match.job_to_dict(job)
    matches = db.scalars(
        select(ContentMatches)
        .where(ContentMatches.job_id == job.job_id)
        .order_by(ContentMatches.similarity.desc().nullslast())
    ).all()
    data["match_rows"] = [
        {
            "match_id": m.match_id,
            "match_type": m.match_type,
            "source_url": m.source_url,
            "image_url": m.image_url,
            "similarity": m.similarity,
            "snippet": m.snippet,
            "width": m.width,
            "height": m.height,
        }
        for m in matches
    ]
    return data


@router.get("/jobs/{ref}/interpretation")
async def interpret_job(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    job = ensure_content_job_access(ctx, ref, permission=READ_PERMISSION)
    return interpret.interpret_content_job(content_match.job_to_dict(job))
