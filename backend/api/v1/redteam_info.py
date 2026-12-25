"""红方「信息获取能力」接口（只读：能力目录 + 统一结果结构 + 结果记录）。

边界：
- 这里只回答「理论上具备哪些能力、现在真实处在哪个状态」；
- 不部署采集器、不发起任何对外请求、不写入任何记录；
- 结果记录全部读 `info_capability_records`，没有记录就返回 0 条，不造样例数据。

项目隔离（TASK-AUTH-001 / GAP-01）：
- 能力目录本身是全局静态知识，登录即可读；
- 记录数与记录清单按当前用户的有效项目成员关系过滤（`campaign_ids=None` 仅超级管理员），
  `project_id` 为空的记录不对普通项目用户开放；
- 普通项目用户看不到来源表的全库行数，避免通过行数推断其他项目数据量。
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import Users
from backend.redteam import info_capability as service

router = APIRouter()


@router.get("/capabilities")
def info_capabilities_overview(
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    """12 类信息能力总览：能力状态、字段数、声明的数据来源与真实记录数（按项目过滤）。"""
    ctx = AuthzContext(db=db, user=user)
    ctx.require("info_record.read")
    return service.build_overview(db, campaign_ids=ctx.campaign_ids)


@router.get("/capabilities/{category_key}")
def info_capability_detail(
    category_key: str,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    """单个信息类别：统一字段结构、来源探测、结果记录与管理字段清单。"""
    ctx = AuthzContext(db=db, user=user)
    ctx.require("info_record.read")
    detail = service.get_category(db, category_key, campaign_ids=ctx.campaign_ids)
    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "category_not_found", "message": f"未知的信息类别：{category_key}"},
        )
    return detail


@router.get("/records")
def info_capability_records(
    category: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    """统一结果记录清单（当前为空：采集能力尚未实现）。"""
    ctx = AuthzContext(db=db, user=user)
    ctx.require("info_record.read")
    items = service.list_records(
        db, category=category, limit=limit, campaign_ids=ctx.campaign_ids
    )
    return {"total": len(items), "items": items, "category": category}
