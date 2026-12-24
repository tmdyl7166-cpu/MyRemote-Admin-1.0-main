"""管理员控制台聚合接口。

原则：首页所有数字都来自真实表，不硬编码、不估算。缺数据的模块显式返回
`implemented=false` 与原因，避免把"还没做"显示成 0 个结果。
"""

from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.security import get_current_user, is_admin_user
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
