"""目标分析执行 API（TASK-AUTH-002：项目级隔离）

- GET  /analysis/inputs        支持的输入类型与示例（自然语言，纯静态目录）
- POST /analysis/plans         只生成方案（不执行、不发网络请求；有环境时校验环境归属）
- POST /analysis/runs          生成方案并真实执行可执行步骤（需项目写权限）
- GET  /analysis/runs          最近的运行记录（只返回有权项目的数据）
- GET  /analysis/runs/{ref}    单次运行详情（方案 + 逐步结果）
- GET  /analysis/runs/{ref}/interpretation  自然语言解读

项目隔离口径（与 `/crawler`、`/content`、`/egress`、`/laboratories` 一致）：

- 列表/统计/详情一律在 SQL 阶段按项目过滤（`AuthzContext.scope_query`），
  不在 Python 里二次过滤，也不允许"先查全表再筛"。
- 越权读详情统一 404（`对象不存在或无权访问`），不泄露记录是否存在，并写 `audit_log`。
- 新建记录必须能确定项目：优先用显式 `project_id`，其次从所选环境推导；
  都确定不了时，全局管理员写入「待归属」（`project_id = NULL`），
  项目成员则 422（不能创建自己都看不见的数据）。
- 待归属记录只有全局管理员可见，归属动作走 `POST /admin/project-scope/assign`。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import (
    AuthzContext,
    ensure_analysis_run_access,
    ensure_environment_access,
    get_authz,
    resolve_write_project,
)
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import AnalysisRuns, TestEnvironments, Users
from backend.services import plan_analysis

router = APIRouter(prefix="/analysis", tags=["analysis"])

#: 读这一类数据需要的权限码（红方工作区读取）
READ_PERMISSION = "workspace.redteam.read"
#: 发起真实执行需要的权限码
WRITE_PERMISSION = "workspace.redteam.write"


class PlanRequest(BaseModel):
    input_value: str = Field(..., min_length=1, max_length=500)
    input_type: Optional[str] = Field(None, max_length=20)
    environment_id: Optional[str] = Field(None, max_length=80)
    project_id: Optional[str] = Field(None, max_length=80)


class RunRequest(BaseModel):
    input_value: str = Field(..., min_length=1, max_length=500)
    environment_id: str = Field(..., min_length=1, max_length=80)
    input_type: Optional[str] = Field(None, max_length=20)
    project_id: Optional[str] = Field(None, max_length=80)


def _resolve_env(db: Session, ref: Optional[str]) -> Optional[TestEnvironments]:
    if not ref:
        return None
    return db.scalar(
        select(TestEnvironments).where(
            (TestEnvironments.id == ref) | (TestEnvironments.environment_id == ref)
        )
    )


@router.get("/inputs")
async def supported_inputs(current_user: Users = Depends(get_current_user)) -> List[Dict[str, Any]]:
    return plan_analysis.INPUT_GUIDE


@router.post("/plans")
async def create_plan(
    payload: PlanRequest,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    env = None
    if payload.environment_id:
        env = _resolve_env(db, payload.environment_id)
        if env is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
        # 环境对象级校验：不是自己项目的环境按"不存在"处理
        env = ensure_environment_access(ctx, payload.environment_id, permission=READ_PERMISSION)
    plan = plan_analysis.build_plan(
        db, payload.input_value, input_type=payload.input_type, environment=env
    )
    if plan["input_type"] == "unknown":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=plan["summary"])
    return plan


@router.post("/runs")
async def create_run(
    payload: RunRequest,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    env_row = _resolve_env(db, payload.environment_id)
    if env_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    env = ensure_environment_access(ctx, payload.environment_id, permission=WRITE_PERMISSION)
    project_id = resolve_write_project(
        ctx,
        payload.project_id,
        WRITE_PERMISSION,
        fallback_project_id=getattr(env, "project_id", None),
    )
    preview = plan_analysis.build_plan(
        db, payload.input_value, input_type=payload.input_type, environment=env
    )
    if preview["input_type"] == "unknown":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=preview["summary"])
    run = plan_analysis.execute_plan(
        db,
        value=payload.input_value,
        environment=env,
        operator=ctx.user,
        input_type=payload.input_type,
        project_id=project_id,
    )
    return plan_analysis.run_to_dict(run)


@router.get("/runs")
async def list_runs(
    limit: int = Query(20, ge=1, le=100),
    project_id: Optional[str] = Query(None, max_length=80),
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> List[Dict[str, Any]]:
    query = select(AnalysisRuns)
    if project_id:
        project = ctx.ensure_project(project_id, READ_PERMISSION)
        query = query.where(AnalysisRuns.project_id == project.id)
    else:
        query = ctx.scope_query(query, AnalysisRuns.project_id)
    rows = db.scalars(query.order_by(AnalysisRuns.created_at.desc()).limit(limit)).all()
    return [plan_analysis.run_to_dict(row) for row in rows]


@router.get("/runs/{run_ref}")
async def get_run(
    run_ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    run = ensure_analysis_run_access(ctx, run_ref, permission=READ_PERMISSION)
    return plan_analysis.run_to_dict(run)


@router.get("/runs/{run_ref}/interpretation")
async def interpret_run(
    run_ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    """把这次执行的证据翻译成「拿到了什么 / 能用来做什么 / 还差什么」。"""
    from backend.services import interpret as interpret_service

    run = ensure_analysis_run_access(ctx, run_ref, permission=READ_PERMISSION)
    return interpret_service.interpret_run(plan_analysis.run_to_dict(run))
