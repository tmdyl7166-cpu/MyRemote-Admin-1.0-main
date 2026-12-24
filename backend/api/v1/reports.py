"""测试报告 API

- `POST /tasks/{task_ref}/reports`：管理员对已执行任务生成报告（重复生成会产出新报告，历史保留）；
- `GET /reports`：按项目/任务筛选，非管理员只能看到自己项目或自己生成的报告；
- `GET /reports/{report_ref}`：报告详情（含结构化内容）；
- `GET /reports/{report_ref}/download?format=markdown|html`：导出正式格式（HTML 可直接打印为 PDF）。

报告内容一律来自真实执行记录与证据，接口不接受手填结论。
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import Reports, TestCampaigns, TestTasks, Users
from backend.services.reports import (
    ReportError,
    generate_report,
    render_html,
    render_markdown,
    report_to_dict,
)

router = APIRouter(tags=["reports"])


def _resolve_task(db: Session, task_ref: str) -> Optional[TestTasks]:
    return db.scalar(select(TestTasks).where((TestTasks.id == task_ref) | (TestTasks.task_id == task_ref)))


def _resolve_report(db: Session, report_ref: str) -> Optional[Reports]:
    return db.scalar(select(Reports).where((Reports.id == report_ref) | (Reports.report_id == report_ref)))


def _can_access_report(db: Session, user: Users, report: Reports) -> bool:
    if user.is_superuser:
        return True
    if report.generated_by == user.id:
        return True
    if report.project_id:
        project = db.get(TestCampaigns, report.project_id)
        if project is not None and project.created_by == user.id:
            return True
    return False


def _task_visible(db: Session, user: Users, task: TestTasks) -> bool:
    if user.is_superuser:
        return True
    if task.created_by == user.id:
        return True
    if task.campaign_id:
        project = db.get(TestCampaigns, task.campaign_id)
        if project is not None and project.created_by == user.id:
            return True
    return False


@router.post("/tasks/{task_ref}/reports", status_code=status.HTTP_201_CREATED)
async def create_task_report(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    if not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可以生成测试报告")
    task = _resolve_task(db, task_ref)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试任务不存在")
    if not _task_visible(db, current_user, task):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问此测试任务")
    try:
        report = generate_report(db, task, generated_by=current_user.username)
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return report_to_dict(report, include_content=True)


@router.get("/reports")
async def list_reports(
    project_id: Optional[str] = Query(default=None),
    task_id: Optional[str] = Query(default=None, description="任务内部 id 或 TASK- 编号"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    stmt = select(Reports).order_by(Reports.generated_at.desc(), Reports.report_id.desc())
    if not current_user.is_superuser:
        owned = select(TestCampaigns.id).where(TestCampaigns.created_by == current_user.id)
        stmt = stmt.where(
            or_(
                Reports.generated_by == current_user.id,
                Reports.project_id.in_(owned),
            )
        )
    if project_id:
        project = db.scalar(
            select(TestCampaigns).where(
                (TestCampaigns.id == project_id) | (TestCampaigns.campaign_id == project_id)
            )
        )
        stmt = stmt.where(Reports.project_id == (project.id if project else project_id))
    if task_id:
        task = _resolve_task(db, task_id)
        stmt = stmt.where(Reports.task_id == (task.id if task else task_id))
    rows: List[Reports] = db.scalars(stmt.limit(limit)).all()
    return [report_to_dict(r) for r in rows]


@router.get("/reports/{report_ref}")
async def get_report(
    report_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    report = _resolve_report(db, report_ref)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="报告不存在")
    if not _can_access_report(db, current_user, report):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此报告")
    return report_to_dict(report, include_content=True)


@router.get("/reports/{report_ref}/download")
async def download_report(
    report_ref: str,
    format: str = Query(default="markdown", pattern="^(markdown|html)$"),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    report = _resolve_report(db, report_ref)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="报告不存在")
    if not _can_access_report(db, current_user, report):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权导出此报告")
    if format == "html":
        body = render_html(report)
        media_type = "text/html; charset=utf-8"
        filename = f"{report.report_id}.html"
    else:
        body = render_markdown(report)
        media_type = "text/markdown; charset=utf-8"
        filename = f"{report.report_id}.md"
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
