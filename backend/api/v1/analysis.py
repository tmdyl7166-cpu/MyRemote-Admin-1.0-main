"""目标分析执行 API

- GET  /analysis/inputs        支持的输入类型与示例（自然语言）
- POST /analysis/plans         只生成方案（不执行、不发网络请求）
- POST /analysis/runs          生成方案并真实执行可执行步骤（管理员）
- GET  /analysis/runs          最近的运行记录
- GET  /analysis/runs/{ref}    单次运行详情（方案 + 逐步结果）

约定：读者（观察者）可以看方案与历史，但不能触发执行；执行前必须选择已授权环境。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import get_current_admin_user, get_current_user
from backend.db.base import get_db
from backend.db.models import AnalysisRuns, TestEnvironments, Users
from backend.services import plan_analysis

router = APIRouter(prefix="/analysis", tags=["analysis"])


class PlanRequest(BaseModel):
    input_value: str = Field(..., min_length=1, max_length=500)
    input_type: Optional[str] = Field(None, max_length=20)
    environment_id: Optional[str] = Field(None, max_length=80)


class RunRequest(BaseModel):
    input_value: str = Field(..., min_length=1, max_length=500)
    environment_id: str = Field(..., min_length=1, max_length=80)
    input_type: Optional[str] = Field(None, max_length=20)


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
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    env = _resolve_env(db, payload.environment_id)
    if payload.environment_id and env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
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
    current_user: Users = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    env = _resolve_env(db, payload.environment_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    preview = plan_analysis.build_plan(
        db, payload.input_value, input_type=payload.input_type, environment=env
    )
    if preview["input_type"] == "unknown":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=preview["summary"])
    run = plan_analysis.execute_plan(
        db,
        value=payload.input_value,
        environment=env,
        operator=current_user,
        input_type=payload.input_type,
    )
    return plan_analysis.run_to_dict(run)


@router.get("/runs")
async def list_runs(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    rows = db.scalars(
        select(AnalysisRuns).order_by(AnalysisRuns.created_at.desc()).limit(limit)
    ).all()
    return [plan_analysis.run_to_dict(row) for row in rows]


@router.get("/runs/{run_ref}")
async def get_run(
    run_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    run = db.scalar(
        select(AnalysisRuns).where(
            (AnalysisRuns.run_id == run_ref) | (AnalysisRuns.id == run_ref)
        )
    )
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="运行记录不存在")
    return plan_analysis.run_to_dict(run)


@router.get("/runs/{run_ref}/interpretation")
async def interpret_run(
    run_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    """把这次执行的证据翻译成「拿到了什么 / 能用来做什么 / 还差什么」。"""
    from backend.services import interpret as interpret_service

    run = db.scalar(
        select(AnalysisRuns).where(
            (AnalysisRuns.run_id == run_ref) | (AnalysisRuns.id == run_ref)
        )
    )
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="运行记录不存在")
    return interpret_service.interpret_run(plan_analysis.run_to_dict(run))
