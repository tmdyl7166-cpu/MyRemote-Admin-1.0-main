"""攻方工具接入中心 API

流程：上传/登记 → 静态分析（不执行）→ 适配健康检查 → 管理员审批 → 注册进工具注册表。

硬约束：
- 平台不执行上传的脚本，也不运行 shell 命令；
- 审批只在"适配健康检查通过"时允许，避免把不可执行的条目注册成可用工具；
- 所有结论（哈希、依赖、风险特征、检查结果）都落库，可复核。
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import get_current_admin_user, get_current_user
from backend.db.base import get_db
from backend.db.models import TestTools, ToolImports, Users
from backend.services import tool_intake

router = APIRouter(prefix="/tools/imports", tags=["tool-intake"])

REVIEW_DECISIONS = {"approve", "reject"}


class ToolImportCreate(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    content_base64: Optional[str] = Field(None, description="文件内容的 Base64（≤256KiB），与 source_path 二选一")
    source_path: Optional[str] = Field(None, max_length=500, description="本机已存在文件的绝对路径，只读")
    declared_plugin_key: Optional[str] = Field(None, max_length=60)
    declared_category: Optional[str] = Field(None, max_length=40)
    notes: Optional[str] = Field(None, max_length=1000)


class ToolImportReview(BaseModel):
    decision: str
    note: Optional[str] = Field(None, max_length=1000)


def _to_dict(item: ToolImports) -> Dict[str, Any]:
    return {
        "import_id": item.import_id,
        "filename": item.filename,
        "stored_path": item.stored_path,
        "size_bytes": item.size_bytes,
        "sha256": item.sha256,
        "language": item.language,
        "entrypoint": item.entrypoint,
        "dependencies": item.dependencies or [],
        "risk_flags": item.risk_flags or [],
        "capability_tags": item.capability_tags or [],
        "declared_plugin_key": item.declared_plugin_key,
        "declared_category": item.declared_category,
        "status": item.status,
        "health_check": item.health_check or {},
        "reviewer": item.reviewer,
        "reviewed_at": item.reviewed_at,
        "notes": item.notes,
        "created_by": item.created_by,
        "created_at": item.created_at,
    }


def _resolve(db: Session, ref: str) -> Optional[ToolImports]:
    return db.scalar(select(ToolImports).where((ToolImports.import_id == ref) | (ToolImports.id == ref)))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_import(
    payload: ToolImportCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_admin_user),
):
    try:
        data, stored_source = tool_intake.decode_content(payload.content_base64, payload.source_path)
    except tool_intake.IntakeError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    analysis = tool_intake.analyze_bytes(payload.filename, data)
    import_id = f"IMP-{analysis['sha256'][:10].upper()}"
    existing = db.scalar(select(ToolImports).where(ToolImports.import_id == import_id))
    if existing is not None:
        # 相同内容重复接入：返回已有记录，不重复落盘（幂等）
        return _to_dict(existing)

    stored_path = stored_source or tool_intake.store_payload(import_id, payload.filename, data)
    item = ToolImports(
        import_id=import_id,
        filename=payload.filename,
        stored_path=stored_path,
        size_bytes=analysis["size_bytes"],
        sha256=analysis["sha256"],
        language=analysis["language"],
        entrypoint=analysis["entrypoint"],
        dependencies=analysis["dependencies"],
        risk_flags=analysis["risk_flags"],
        capability_tags=analysis["capability_tags"],
        declared_plugin_key=payload.declared_plugin_key,
        declared_category=payload.declared_category,
        status="pending_review",
        notes=payload.notes or analysis["notes"],
        created_by=current_user.username,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _to_dict(item)


@router.get("")
async def list_imports(
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    query = select(ToolImports).order_by(ToolImports.created_at.desc())
    if status_filter:
        query = query.where(ToolImports.status == status_filter)
    return [_to_dict(item) for item in db.scalars(query).all()]


@router.get("/{import_ref}")
async def get_import(
    import_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    item = _resolve(db, import_ref)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="接入单不存在")
    return _to_dict(item)


@router.post("/{import_ref}/health-check")
async def run_health_check(
    import_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_admin_user),
):
    item = _resolve(db, import_ref)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="接入单不存在")
    check = tool_intake.adapter_health_check(item.declared_plugin_key)
    item.health_check = check
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"import_id": item.import_id, "health_check": check}


@router.post("/{import_ref}/review")
async def review_import(
    import_ref: str,
    payload: ToolImportReview,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_admin_user),
):
    item = _resolve(db, import_ref)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="接入单不存在")
    if payload.decision not in REVIEW_DECISIONS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="decision 必须为 approve 或 reject")
    if item.status != "pending_review":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"接入单已是 {item.status} 状态")

    if payload.decision == "reject":
        item.status = "rejected"
        item.reviewer = current_user.username
        item.reviewed_at = datetime.now(timezone.utc)
        if payload.note:
            item.notes = payload.note
        db.add(item)
        db.commit()
        db.refresh(item)
        return _to_dict(item)

    # approve：必须先有通过的适配健康检查，否则不允许注册
    check = item.health_check or {}
    if check.get("status") != "adapter_ok":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="适配健康检查未通过，不能审批注册（先执行 /health-check，且 plugin_key 必须是已注册 Runner）",
        )

    plugin_key = item.declared_plugin_key
    tool = db.scalar(select(TestTools).where(TestTools.plugin_key == plugin_key))
    tool_id = f"TOOL-{item.sha256[:8].upper()}"
    if tool is None:
        tool = TestTools(
            tool_id=tool_id,
            name=f"导入工具：{item.filename}",
            category=item.declared_category or "imported",
            purpose=item.notes or f"通过工具接入中心登记（{item.language or 'unknown'}）",
            version="imported",
            plugin_key=plugin_key,
            runtime="python-restricted-http",
            environment_requirements={"import_id": item.import_id},
            authorization_requirement="task-approval",
            resource_limits={"max_response_bytes": check.get("response_cap_bytes")},
            timeout_seconds=10,
            execution_status="available",
            enabled=True,
            risk_level="high" if item.risk_flags else "medium",
        )
        db.add(tool)
    item.status = "approved"
    item.reviewer = current_user.username
    item.reviewed_at = datetime.now(timezone.utc)
    if payload.note:
        item.notes = payload.note
    db.add(item)
    db.commit()
    db.refresh(item)
    return {**_to_dict(item), "registered_tool": {"tool_id": tool.tool_id, "plugin_key": tool.plugin_key}}
