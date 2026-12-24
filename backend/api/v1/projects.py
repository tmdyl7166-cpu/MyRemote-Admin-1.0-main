"""AI Red Team - 测试项目管理 API 路由 (S3)"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.security import get_current_user, get_current_active_superuser
from backend.db.base import get_db
from backend.db.models import Users, TestCampaigns, TestTasks

router = APIRouter(prefix="/projects", tags=["projects"])

# 统一状态枚举（与 PROJECT_ARCHITECTURE 第九章一致）
PROJECT_STATUSES = {
    "planned", "approved", "attempted", "executed",
    "detected", "blocked", "received", "failed", "unknown",
    "paused", "completed", "archived",
}


# --- Pydantic 模型 ---

class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    campaign_id: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = Field(None, max_length=1000)
    scope: Optional[Dict[str, Any]] = None
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    scope: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ProjectAuthorizationRegister(BaseModel):
    """项目授权登记：写入 scope.authorization，供创建任务前的策略校验使用。"""

    authorized_by: str = Field(..., min_length=1, max_length=100, description="授权人/授权单位")
    authorization_reference: str = Field(..., min_length=1, max_length=200, description="授权凭据编号或邮件/工单引用")
    expires_at: str = Field(..., description="授权到期时间，YYYY-MM-DD 或 ISO8601")
    note: Optional[str] = Field(None, max_length=500)


class ProjectAuthorizationRevoke(BaseModel):
    reason: str = Field(..., min_length=1, max_length=200)


# --- 辅助函数 ---

def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="日期格式必须为 YYYY-MM-DD")


def _fmt_date(value) -> Optional[str]:
    if not value:
        return None
    if isinstance(value, str):
        return value[:10]
    return value.strftime("%Y-%m-%d")


def _project_to_dict(p: TestCampaigns) -> dict:
    return {
        "id": p.id,
        "campaign_id": p.campaign_id,
        "name": p.name,
        "description": p.description,
        "scope": p.scope,
        "status": p.status,
        "start_date": _fmt_date(p.start_date),
        "end_date": _fmt_date(p.end_date),
        "created_by": p.created_by,
        "created_at": p.created_at,
    }


def _parse_authorization_expiry(value: str) -> datetime:
    """解析授权到期时间：支持 YYYY-MM-DD（当天 23:59:59 UTC）与 ISO8601。"""
    text = (value or "").strip()
    if not text:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权到期时间不能为空")
    try:
        if len(text) == 10:
            day = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return day.replace(hour=23, minute=59, second=59)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权到期时间格式非法，需 YYYY-MM-DD 或 ISO8601")
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _authorization_of(project: TestCampaigns) -> Optional[Dict[str, Any]]:
    scope = project.scope if isinstance(project.scope, dict) else {}
    auth = scope.get("authorization")
    return auth if isinstance(auth, dict) else None


def _can_manage_project(project: TestCampaigns, user: Users) -> bool:
    return bool(user.is_superuser or project.created_by == user.id)


# --- 端点 ---

@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(
    project: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """创建测试项目（仅超级管理员）"""
    existing = db.scalar(
        select(TestCampaigns).where(TestCampaigns.campaign_id == project.campaign_id)
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="项目编号已存在")

    db_project = TestCampaigns(
        id=str(uuid.uuid4()),
        campaign_id=project.campaign_id,
        name=project.name,
        description=project.description,
        scope=project.scope,
        status="planned",
        start_date=_parse_date(project.start_date),
        end_date=_parse_date(project.end_date),
        created_by=current_user.id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return _project_to_dict(db_project)


@router.get("")
async def list_projects(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
    status_filter: Optional[str] = None,
):
    """查询项目列表（超级管理员看全部，普通用户看自己创建的）"""
    query = select(TestCampaigns)
    if not current_user.is_superuser:
        query = query.where(TestCampaigns.created_by == current_user.id)
    if status_filter:
        query = query.where(TestCampaigns.status == status_filter)
    result = db.execute(query.order_by(TestCampaigns.created_at.desc()))
    return [_project_to_dict(p) for p in result.scalars().all()]


@router.get("/{project_id}")
async def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """获取单个项目详情"""
    project = db.scalar(select(TestCampaigns).where(TestCampaigns.id == project_id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")
    if not current_user.is_superuser and project.created_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此项目")
    return _project_to_dict(project)


@router.put("/{project_id}")
async def update_project(
    project_id: str,
    project_update: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """编辑项目"""
    project = db.scalar(select(TestCampaigns).where(TestCampaigns.id == project_id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")
    if not current_user.is_superuser and project.created_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权修改此项目")

    if project_update.status is not None:
        if project_update.status not in PROJECT_STATUSES:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="非法的项目状态")
        project.status = project_update.status
    if project_update.name is not None:
        project.name = project_update.name
    if project_update.description is not None:
        project.description = project_update.description
    if project_update.scope is not None:
        project.scope = project_update.scope
    if project_update.start_date is not None:
        project.start_date = _parse_date(project_update.start_date)
    if project_update.end_date is not None:
        project.end_date = _parse_date(project_update.end_date)

    db.add(project)
    db.commit()
    db.refresh(project)
    return _project_to_dict(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """删除项目（仅超级管理员）；若有关联任务则转为归档"""
    project = db.scalar(select(TestCampaigns).where(TestCampaigns.id == project_id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")

    task_count = db.scalar(
        select(func.count()).select_from(TestTasks).where(TestTasks.campaign_id == project.id)
    )
    if task_count and task_count > 0:
        project.status = "archived"
        project.description = (project.description or "") + " (archived: has linked tasks)"
        db.add(project)
        db.commit()
        return

    db.delete(project)
    db.commit()


# --- 项目授权（scope.authorization）---

@router.get("/{project_id}/authorization")
async def get_project_authorization(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """读取项目授权登记信息（未登记时返回 status=missing）。"""
    project = db.scalar(select(TestCampaigns).where(TestCampaigns.id == project_id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")
    if not _can_manage_project(project, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此项目")
    auth = _authorization_of(project)
    if not auth:
        return {"project_id": project.id, "status": "missing", "authorization": None}
    return {"project_id": project.id, "status": auth.get("status", "unknown"), "authorization": auth}


@router.post("/{project_id}/authorization")
async def register_project_authorization(
    project_id: str,
    payload: ProjectAuthorizationRegister,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """登记项目授权信息，写入 scope.authorization（保留 scope 内其它键）。

    这是任务创建前策略 `project_authorization` 的唯一真实数据来源：
    没有 status=authorized、有效 expires_at 与授权引用时，任务一律无法创建。
    """
    project = db.scalar(select(TestCampaigns).where(TestCampaigns.id == project_id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")
    if not _can_manage_project(project, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权修改此项目")

    expires = _parse_authorization_expiry(payload.expires_at)
    now = datetime.now(timezone.utc)
    if expires <= now:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"授权到期时间必须晚于当前时间，收到 {payload.expires_at}",
        )

    scope = dict(project.scope) if isinstance(project.scope, dict) else {}
    scope["authorization"] = {
        "status": "authorized",
        "authorized_by": payload.authorized_by.strip(),
        "reference": payload.authorization_reference.strip(),
        "expires_at": expires.isoformat(),
        "registered_at": now.isoformat(),
        "registered_by": current_user.username,
        "note": (payload.note or "").strip() or None,
    }
    project.scope = scope
    db.add(project)
    db.commit()
    db.refresh(project)
    return _project_to_dict(project)


@router.post("/{project_id}/authorization/revoke")
async def revoke_project_authorization(
    project_id: str,
    payload: ProjectAuthorizationRevoke,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """撤销项目授权：状态置 revoked 后，创建任务会被策略立即拒绝。"""
    project = db.scalar(select(TestCampaigns).where(TestCampaigns.id == project_id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")
    if not _can_manage_project(project, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权修改此项目")
    auth = _authorization_of(project)
    if not auth:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该项目尚未登记授权，无需撤销")

    now = datetime.now(timezone.utc)
    auth = dict(auth)
    auth.update({
        "status": "revoked",
        "revoked_at": now.isoformat(),
        "revoked_by": current_user.username,
        "revoke_reason": payload.reason.strip(),
    })
    scope = dict(project.scope) if isinstance(project.scope, dict) else {}
    scope["authorization"] = auth
    project.scope = scope
    db.add(project)
    db.commit()
    db.refresh(project)
    return _project_to_dict(project)
