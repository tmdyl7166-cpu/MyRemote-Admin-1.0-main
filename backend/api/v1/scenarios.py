"""AI Red Team - 攻击模拟场景库 API

场景字段覆盖：分类 / 版本 / 描述 / 执行条件 / 允许工具 / 授权要求 / 预期结果 /
证据要求 / 风险等级 / 状态。场景库为全局资源：读取需登录，维护仅限超级管理员。
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import get_current_active_superuser, get_current_user
from backend.db.base import get_db
from backend.db.models import AttackScenarios, TestTools, Users

router = APIRouter(prefix="/scenarios", tags=["scenarios"])

SCENARIO_CATEGORIES = [
    "web_security", "authentication", "authorization", "network_security",
    "application_security", "data_integrity", "defense_validation", "wallet_security",
]
RISK_LEVELS = {"low", "medium", "high", "critical"}
AUTH_REQUIREMENTS = {"none", "task-approval", "super-admin"}
SCENARIO_STATUSES = {"draft", "active", "archived"}


class ScenarioCreate(BaseModel):
    scenario_id: Optional[str] = Field(None, min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=150)
    category: str
    version: str = Field("1.0", min_length=1, max_length=20)
    description: Optional[str] = None
    execution_conditions: Optional[Dict[str, Any]] = None
    allowed_tools: List[str] = []
    authorization_requirement: str = "task-approval"
    expected_result: Optional[str] = None
    evidence_requirements: Optional[Dict[str, Any]] = None
    risk_level: str = "low"
    status: str = "draft"


class ScenarioUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    category: Optional[str] = None
    version: Optional[str] = Field(None, min_length=1, max_length=20)
    description: Optional[str] = None
    execution_conditions: Optional[Dict[str, Any]] = None
    allowed_tools: Optional[List[str]] = None
    authorization_requirement: Optional[str] = None
    expected_result: Optional[str] = None
    evidence_requirements: Optional[Dict[str, Any]] = None
    risk_level: Optional[str] = None
    status: Optional[str] = None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _resolve(db: Session, ref: str) -> Optional[AttackScenarios]:
    return db.scalar(
        select(AttackScenarios).where(
            (AttackScenarios.id == ref) | (AttackScenarios.scenario_id == ref)
        )
    )


def _normalize_tools(db: Session, tool_refs: List[str]) -> List[str]:
    normalized: List[str] = []
    for ref in tool_refs:
        tool = db.scalar(
            select(TestTools).where((TestTools.plugin_key == ref) | (TestTools.tool_id == ref) | (TestTools.id == ref))
        )
        if tool is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"允许工具包含未登记工具: {ref}",
            )
        if tool.plugin_key not in normalized:
            normalized.append(tool.plugin_key)
    return normalized


def _validate_enums(category: Optional[str], risk: Optional[str], auth: Optional[str], st: Optional[str]) -> None:
    if category is not None and category not in SCENARIO_CATEGORIES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"场景分类必须为 {SCENARIO_CATEGORIES} 之一")
    if risk is not None and risk not in RISK_LEVELS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="风险等级必须为 low / medium / high / critical")
    if auth is not None and auth not in AUTH_REQUIREMENTS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权要求必须为 none / task-approval / super-admin")
    if st is not None and st not in SCENARIO_STATUSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="场景状态必须为 draft / active / archived")


def _scenario_to_dict(sc: AttackScenarios) -> Dict[str, Any]:
    return {
        "id": sc.id,
        "scenario_id": sc.scenario_id,
        "name": sc.name,
        "category": sc.category,
        "version": sc.version,
        "description": sc.description,
        "execution_conditions": sc.execution_conditions or {},
        "allowed_tools": sc.allowed_tools or [],
        "authorization_requirement": sc.authorization_requirement,
        "expected_result": sc.expected_result,
        "evidence_requirements": sc.evidence_requirements or {},
        "risk_level": sc.risk_level,
        "status": sc.status,
        "created_by": sc.created_by,
        "created_at": sc.created_at,
        "updated_at": sc.updated_at,
    }


@router.get("")
async def list_scenarios(
    category: Optional[str] = None,
    scenario_status: Optional[str] = None,
    risk_level: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    query = select(AttackScenarios)
    if category:
        query = query.where(AttackScenarios.category == category)
    if scenario_status:
        query = query.where(AttackScenarios.status == scenario_status)
    if risk_level:
        query = query.where(AttackScenarios.risk_level == risk_level)
    rows = db.scalars(query.order_by(AttackScenarios.scenario_id.asc())).all()
    if search:
        keyword = search.strip().lower()
        rows = [
            r for r in rows
            if keyword in (r.scenario_id or "").lower()
            or keyword in (r.name or "").lower()
            or keyword in (r.description or "").lower()
        ]
    return [_scenario_to_dict(r) for r in rows]


@router.get("/categories")
async def scenario_category_summary(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """场景分类汇总（每个分类的场景数量与状态统计）"""
    rows = db.scalars(select(AttackScenarios)).all()
    summary = []
    for category in SCENARIO_CATEGORIES:
        items = [r for r in rows if r.category == category]
        summary.append({
            "category": category,
            "total": len(items),
            "active": sum(1 for r in items if r.status == "active"),
            "draft": sum(1 for r in items if r.status == "draft"),
            "archived": sum(1 for r in items if r.status == "archived"),
        })
    return summary


@router.get("/{scenario_ref}")
async def get_scenario(
    scenario_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    scenario = _resolve(db, scenario_ref)
    if scenario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试场景不存在")
    return _scenario_to_dict(scenario)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_scenario(
    payload: ScenarioCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """新增场景（仅超级管理员）；允许工具必须是已登记工具"""
    _validate_enums(payload.category, payload.risk_level, payload.authorization_requirement, payload.status)
    allowed_tools = _normalize_tools(db, payload.allowed_tools)
    scenario_code = payload.scenario_id or f"SCN-{uuid.uuid4().hex[:8].upper()}"
    if _resolve(db, scenario_code) is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="场景编号已存在")
    scenario = AttackScenarios(
        id=str(uuid.uuid4()),
        scenario_id=scenario_code,
        name=payload.name,
        category=payload.category,
        version=payload.version,
        description=payload.description,
        execution_conditions=payload.execution_conditions or {},
        allowed_tools=allowed_tools,
        authorization_requirement=payload.authorization_requirement,
        expected_result=payload.expected_result,
        evidence_requirements=payload.evidence_requirements or {},
        risk_level=payload.risk_level,
        status=payload.status,
        created_by=current_user.id,
        created_at=_utcnow(),
        updated_at=_utcnow(),
    )
    db.add(scenario)
    db.commit()
    db.refresh(scenario)
    return _scenario_to_dict(scenario)


@router.put("/{scenario_ref}")
async def update_scenario(
    scenario_ref: str,
    payload: ScenarioUpdate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """编辑场景（仅超级管理员）"""
    scenario = _resolve(db, scenario_ref)
    if scenario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试场景不存在")
    _validate_enums(payload.category, payload.risk_level, payload.authorization_requirement, payload.status)
    if payload.allowed_tools is not None:
        scenario.allowed_tools = _normalize_tools(db, payload.allowed_tools)
    if payload.name is not None:
        scenario.name = payload.name
    if payload.category is not None:
        scenario.category = payload.category
    if payload.version is not None:
        scenario.version = payload.version
    if payload.description is not None:
        scenario.description = payload.description
    if payload.execution_conditions is not None:
        scenario.execution_conditions = payload.execution_conditions
    if payload.authorization_requirement is not None:
        scenario.authorization_requirement = payload.authorization_requirement
    if payload.expected_result is not None:
        scenario.expected_result = payload.expected_result
    if payload.evidence_requirements is not None:
        scenario.evidence_requirements = payload.evidence_requirements
    if payload.risk_level is not None:
        scenario.risk_level = payload.risk_level
    if payload.status is not None:
        scenario.status = payload.status
    scenario.updated_at = _utcnow()
    db.add(scenario)
    db.commit()
    db.refresh(scenario)
    return _scenario_to_dict(scenario)
