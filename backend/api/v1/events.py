"""AI Red Team - 统一测试事件查询 API

事件严格区分计划 / 审批 / 尝试 / 实际执行 / 拦截 / 失败，只读查询，不推断防御结果。

鉴权口径（TASK-AUTH-001）：
- 事件归属项目 = `task_events.campaign_id`（缺失时回落 `task_id → 任务 → campaign_id`）；
- 列表在 SQL 阶段按有效项目成员关系过滤（任务与项目两条路径都覆盖），
  统计与 `limit` 使用同一条件，避免只隐藏明细却泄漏计数；
- 详情越权统一 404，不泄露事件是否存在。
"""

from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext, NOT_FOUND_DETAIL
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import TaskEvents, TestCampaigns, TestTasks, Users
from backend.services.events import event_to_dict
from fastapi import HTTPException, status

router = APIRouter(prefix="/events", tags=["events"])


def _can_access_event(ctx: AuthzContext, event: TaskEvents) -> bool:
    """事件可见性：优先自身 campaign_id，其次经任务反查（与列表过滤口径一致）。"""
    if event.campaign_id:
        return ctx.can_access_campaign(event.campaign_id)
    if event.task_id:
        task = ctx.db.scalar(select(TestTasks).where(TestTasks.task_id == event.task_id))
        if task is not None:
            return ctx.can_access_campaign(task.campaign_id)
    return ctx.is_global_admin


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
    """查询统一事件列表（按时间倒序；项目范围在 SQL 阶段过滤）"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("task.read")
    query = select(TaskEvents).order_by(TaskEvents.created_at.desc())
    campaign_ids = ctx.campaign_ids
    if campaign_ids is not None:
        scoped_task_codes = select(TestTasks.task_id).where(
            TestTasks.campaign_id.in_(campaign_ids)
        )
        query = query.where(
            TaskEvents.campaign_id.in_(campaign_ids) | TaskEvents.task_id.in_(scoped_task_codes)
        )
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
    return [event_to_dict(event) for event in rows]


@router.get("/{event_ref}")
async def get_event(
    event_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """获取单条事件详情（按 id 或 event_id；越权统一 404）"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("task.read")
    event = db.scalar(select(TaskEvents).where((TaskEvents.id == event_ref) | (TaskEvents.event_id == event_ref)))
    if event is None or not _can_access_event(ctx, event):
        ctx.audit_denial(permission="task.read", campaign_id=None, detail="事件不存在或跨项目访问")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    return event_to_dict(event)
