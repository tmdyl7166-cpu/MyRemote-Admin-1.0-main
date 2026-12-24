"""AI Red Team - 统一测试事件查询 API

事件严格区分计划 / 审批 / 尝试 / 实际执行 / 拦截 / 失败，只读查询，不推断防御结果。
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import TaskEvents, TestCampaigns, TestTasks, Users
from backend.services.events import event_to_dict

router = APIRouter(prefix="/events", tags=["events"])


def _can_access_event(db: Session, user: Users, event: TaskEvents) -> bool:
    if user.is_superuser:
        return True
    if event.task_id:
        task = db.scalar(select(TestTasks).where(TestTasks.task_id == event.task_id))
        if task is not None:
            if task.created_by == user.id:
                return True
            if task.campaign_id:
                project = db.get(TestCampaigns, task.campaign_id)
                if project is not None and project.created_by == user.id:
                    return True
    if event.campaign_id:
        project = db.get(TestCampaigns, event.campaign_id)
        if project is not None and project.created_by == user.id:
            return True
    return False


@router.get("")
async def list_events(
    task_id: Optional[str] = None,
    campaign_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    event_type: Optional[str] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """查询统一事件列表（按时间倒序）"""
    query = select(TaskEvents).order_by(TaskEvents.created_at.desc())
    if task_id:
        task = db.scalar(select(TestTasks).where((TestTasks.id == task_id) | (TestTasks.task_id == task_id)))
        query = query.where(TaskEvents.task_id == (task.task_id if task is not None else task_id))
    if campaign_id:
        project = db.scalar(
            select(TestCampaigns).where((TestCampaigns.id == campaign_id) | (TestCampaigns.campaign_id == campaign_id))
        )
        query = query.where(TaskEvents.campaign_id == (project.id if project is not None else campaign_id))
    if status_filter:
        query = query.where(TaskEvents.status == status_filter.strip().upper())
    if event_type:
        query = query.where(TaskEvents.event_type == event_type)

    rows = db.scalars(query.limit(max(1, min(limit, 500)))).all()
    return [event_to_dict(event) for event in rows if _can_access_event(db, current_user, event)]


@router.get("/{event_ref}")
async def get_event(
    event_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """获取单条事件详情（按 id 或 event_id）"""
    event = db.scalar(select(TaskEvents).where((TaskEvents.id == event_ref) | (TaskEvents.event_id == event_ref)))
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="事件不存在")
    if not _can_access_event(db, current_user, event):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问此事件")
    return event_to_dict(event)
