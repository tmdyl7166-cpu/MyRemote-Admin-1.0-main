"""测试报告 API

- `POST /tasks/{task_ref}/reports`：对已执行任务生成报告（重复生成会产出新报告，历史保留）；
- `GET /reports`：按项目/任务筛选，SQL 阶段按有效项目成员关系过滤；
- `GET /reports/{report_ref}`：报告详情（含结构化内容）；
- `GET /reports/{report_ref}/download?format=markdown|html`：导出正式格式（HTML 可直接打印为 PDF）。

报告内容一律来自真实执行记录与证据，接口不接受手填结论。

鉴权口径（TASK-AUTH-001）：
- 报告的项目归属 = `reports.project_id`，缺失时回落到 `task_id → test_tasks.campaign_id`；
- 读报告需要在该项目上有 `report.read`，越权统一 404（不泄露报告是否存在）；
- 生成报告在该项目上需要 `report.read`（报告只是既有执行结果的呈现，不改变任务状态）。
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext, ensure_report_access, ensure_task_access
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


@router.post("/tasks/{task_ref}/reports", status_code=status.HTTP_201_CREATED)
async def create_task_report(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    task = ensure_task_access(ctx, task_ref, "report.read")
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
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("report.read")
    stmt = select(Reports).order_by(Reports.generated_at.desc(), Reports.report_id.desc())
    campaign_ids = ctx.campaign_ids
    if campaign_ids is not None:
        scoped_task_ids = select(TestTasks.id).where(TestTasks.campaign_id.in_(campaign_ids))
        # 报告可能只带 task_id（project_id 为空），因此两条归属路径都要覆盖
        stmt = stmt.where(
            Reports.project_id.in_(campaign_ids) | Reports.task_id.in_(scoped_task_ids)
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
    ctx = AuthzContext(db=db, user=current_user)
    report = ensure_report_access(ctx, report_ref, "report.read")
    return report_to_dict(report, include_content=True)


@router.get("/reports/{report_ref}/download")
async def download_report(
    report_ref: str,
    format: str = Query(default="markdown", pattern="^(markdown|html)$"),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    report = ensure_report_access(ctx, report_ref, "report.read")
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
