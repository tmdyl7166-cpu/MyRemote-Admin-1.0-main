"""管理员控制台聚合接口。

原则：首页所有数字都来自真实表，不硬编码、不估算。缺数据的模块显式返回
`implemented=false` 与原因，避免把"还没做"显示成 0 个结果。
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.security import get_current_user, hash_password, is_admin_user
from backend.db.base import get_db
from backend.db.models import (
    Reports,
    Credentials,
    EnvironmentChecks,
    EnvironmentTargets,
    EvidenceRecords,
    TaskEvents,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    TestTools,
    Users,
)
from backend.services.events import normalize_task_status

router = APIRouter(prefix="/admin", tags=["admin"])

RECENT_EVENT_LIMIT = 10


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def _group_counts(db: Session, column) -> Dict[str, int]:
    rows = db.execute(select(column, func.count()).group_by(column)).all()
    result: Dict[str, int] = {}
    for key, value in rows:
        result[str(key) if key is not None else "unknown"] = int(value)
    return result


def _task_status_summary(db: Session) -> Dict[str, int]:
    summary: Dict[str, int] = {}
    for (status,) in db.execute(select(TestTasks.status)).all():
        unified = normalize_task_status(status)
        summary[unified] = summary.get(unified, 0) + 1
    return dict(sorted(summary.items(), key=lambda item: (-item[1], item[0])))


def _recent_events(db: Session) -> List[Dict[str, Any]]:
    rows = db.scalars(
        select(TaskEvents).order_by(TaskEvents.created_at.desc()).limit(RECENT_EVENT_LIMIT)
    ).all()
    return [
        {
            "event_id": event.event_id,
            "task_id": event.task_id,
            "event_type": event.event_type,
            "status": event.status,
            "message": event.message,
            "created_at": event.created_at,
        }
        for event in rows
    ]


@router.get("/dashboard")
async def admin_dashboard(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """管理员首页聚合（观察用户也可读取，只读）。

    每块数据都标注来源表；未实现的模块（发现项、报告、防御情报）显式
    `implemented=false`，不伪造数字。
    """
    env_by_status = _group_counts(db, TestEnvironments.status)
    env_total = sum(env_by_status.values())
    isolation_verified = int(
        db.scalar(
            select(func.count()).select_from(TestEnvironments).where(
                TestEnvironments.isolation_verified.is_(True)
            )
        )
        or 0
    )
    evidence_hash = _group_counts(db, EvidenceRecords.hash_verification_status)
    tasks_by_status = _task_status_summary(db)
    pending_approval = sum(
        count
        for status, count in tasks_by_status.items()
        if status in ("SUBMITTED", "PENDING_APPROVAL", "DRAFT")
    )
    tools_by_status = _group_counts(db, TestTools.execution_status)
    credentials_by_status = _group_counts(db, Credentials.status)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "viewer": {
            "user_id": current_user.id,
            "username": current_user.username,
            "role": "admin" if is_admin_user(current_user) else "observer",
        },
        "system": {
            "database": "ok",
            "schema_revision_note": "见 /health 的 schema_revision",
            "worker_mode": "threadpool(4) + 独立会话（见 services/execution_runner.py）",
        },
        "projects": {"total": _count(db, TestCampaigns)},
        "environments": {
            "total": env_total,
            "by_status": env_by_status,
            "isolation_verified": isolation_verified,
            "targets": _count(db, EnvironmentTargets),
            "last_checks": _count(db, EnvironmentChecks),
        },
        "capabilities": {
            "tools_total": _count(db, TestTools),
            "tools_by_status": tools_by_status,
            "credentials_total": _count(db, Credentials),
            "credentials_by_status": credentials_by_status,
        },
        "tasks": {
            "total": sum(tasks_by_status.values()),
            "by_status": tasks_by_status,
            "pending_approval": pending_approval,
        },
        "evidence": {
            "total": _count(db, EvidenceRecords),
            "hash_verification": evidence_hash,
        },
        "findings": {
            "implemented": False,
            "total": 0,
            "note": "发现项模型尚未实现（路线 S7），此处不提供数字",
        },
        "reports": {
            "implemented": True,
            "total": _count(db, Reports),
            "by_status": _group_counts(db, Reports.status),
            "note": "报告由任务真实执行记录生成（第 10 步），导出 Markdown / HTML",
        },
        "defense": {
            "implemented": False,
            "note": "UDA 防御情报集成为只读同步，尚未实现（路线 S17）",
        },
        "recent_events": _recent_events(db),
        "data_sources": [
            "test_campaigns",
            "test_environments",
            "environment_targets",
            "environment_checks",
            "test_tools",
            "credentials",
            "test_tasks",
            "evidence_records",
            "task_events",
        ],
    }


@router.get("/system")
async def admin_system(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """系统概况：真实表计数 + 观察/管理员人数，供控制台顶部条使用。"""
    admin_count = int(
        db.scalar(
            select(func.count()).select_from(Users).where(
                (Users.is_superuser.is_(True)) | (Users.role == "admin")
            )
        )
        or 0
    )
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "users": {
            "total": _count(db, Users),
            "admins": admin_count,
            "observers": max(0, _count(db, Users) - admin_count),
        },
        "schema_revision_note": "见 /health 的 schema_revision",
    }

# --- 用户与角色管理（迁移 0017：users.display_name） ---
# 只允许超级管理员操作：创建账号是"开权限"的动作，观察者连自己的角色都不能改。

class AdminUserCreate(BaseModel):
    username: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., min_length=6, max_length=200)
    email: Optional[str] = Field(default=None, max_length=191)
    display_name: Optional[str] = Field(default=None, max_length=100)
    role: str = Field(default="observer", pattern="^(admin|observer)$")
    is_superuser: bool = False


class AdminUserUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=100)
    role: Optional[str] = Field(default=None, pattern="^(admin|observer)$")
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=200)


def _effective_role(user: Users) -> str:
    return "admin" if (user.is_superuser or getattr(user, "role", None) == "admin") else "observer"


def _user_row(user: Users) -> Dict[str, Any]:
    return {
        "username": user.username,
        "display_name": getattr(user, "display_name", None),
        "email": user.email,
        "role": _effective_role(user),
        "is_superuser": bool(user.is_superuser),
        "is_active": bool(user.is_active),
        "date_joined": user.date_joined.isoformat() if user.date_joined else None,
        "last_login": user.last_login.isoformat() if user.last_login else None,
    }


def _require_superuser(current_user: Users) -> None:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="只有超级管理员可以管理账号",
        )


@router.get("/users")
async def list_admin_users(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """账号清单（含显示名 / 角色 / 是否启用），供管理员核对"谁能看、谁能改"。"""
    _require_superuser(current_user)
    users = db.query(Users).order_by(Users.date_joined.asc()).all()
    return {
        "total": len(users),
        "items": [_user_row(u) for u in users],
        "note": "role=observer 的账号只能读：所有写方法由中间件统一返回 403",
    }


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_admin_user(
    request: AdminUserCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """创建账号：username 用于登录，display_name 用于界面展示；密码只存哈希。"""
    _require_superuser(current_user)
    if request.is_superuser and request.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="is_superuser=true 必须同时 role=admin",
        )
    email = (request.email or f"{request.username}@localhost").strip().lower()
    existing = db.query(Users).filter(
        (Users.username == request.username) | (Users.email == email)
    ).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名或邮箱已存在")
    user = Users(
        username=request.username,
        email=email,
        password_hash=hash_password(request.password),
        display_name=(request.display_name or "").strip() or None,
        is_superuser=bool(request.is_superuser),
        is_active=True,
        role=request.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_row(user)


@router.patch("/users/{username}")
async def update_admin_user(
    username: str,
    request: AdminUserUpdate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """改显示名 / 角色 / 启停 / 重置密码；不允许把自己降级或停用（防止把自己锁出门外）。"""
    _require_superuser(current_user)
    user = db.query(Users).filter(Users.username == username).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    if user.id == current_user.id:
        if request.role is not None and request.role != "admin":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="不能把自己降级为观察者")
        if request.is_active is False:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="不能停用当前登录账号")
    if request.display_name is not None:
        user.display_name = request.display_name.strip() or None
    if request.role is not None:
        user.role = request.role
        if request.role != "admin":
            user.is_superuser = False
    if request.is_active is not None:
        user.is_active = bool(request.is_active)
    if request.password:
        user.password_hash = hash_password(request.password)
    db.commit()
    db.refresh(user)
    return _user_row(user)
