"""平台结构目录 + 预先授权自动批准策略接口。

只读：目录来自 `api_endpoints` 快照与 `sqlite_master` 现场核对；
策略接口只做评估，不写 `task_approvals`、不改任务状态。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import Users
from backend.platform import approval_policy as policy_service
from backend.platform import catalog as catalog_service

router = APIRouter()


@router.get("/catalog")
def get_catalog(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    """平台结构目录：全局静态结构，登录即可读；全库行数只对全局管理员展示。"""
    ctx = AuthzContext(db=db, user=current_user)
    return catalog_service.build_catalog(
        db, current_user, include_row_counts=ctx.is_global_admin
    )


@router.get("/api-matrix")
def get_api_matrix(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    return catalog_service.build_api_matrix(db, current_user)


@router.get("/approval-policy")
def get_approval_policy(
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    """策略说明书：规则、敏感类别、优先级与边界。"""
    return policy_service.describe_policy()


class ApprovalPreviewRequest(BaseModel):
    project_id: Optional[str] = Field(default=None, description="项目编号或内部 id")
    targets: List[str] = Field(default_factory=list, description="本次申请涉及的目标")
    data_categories: List[str] = Field(default_factory=list, description="申请的数据类别 key")
    is_new_subject: bool = Field(default=False, description="是否为新测试对象")
    device_ref: Optional[str] = Field(default=None, description="已登记的设备编号（可选）")


@router.post("/approval-policy/preview")
def preview_approval(
    payload: ApprovalPreviewRequest,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    """评估一次申请：自动批准 / 人工审核 / 拒绝，并给出逐条理由与真实依据。"""
    if payload.project_id:
        # 预演会读取项目授权状态，必须限定在自己有权访问的项目内
        ctx = AuthzContext(db=db, user=current_user)
        ctx.ensure_project(payload.project_id, "project.read")
    return policy_service.evaluate(
        db,
        project_id=payload.project_id,
        targets=payload.targets,
        data_categories=payload.data_categories,
        is_new_subject=payload.is_new_subject,
        device_ref=payload.device_ref,
    )
