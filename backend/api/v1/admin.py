"""管理员控制台聚合接口。

原则：首页所有数字都来自真实表，不硬编码、不估算。缺数据的模块显式返回
`implemented=false` 与原因，避免把"还没做"显示成 0 个结果。
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext, require_superadmin
from backend.core.security import get_current_user, hash_password, is_admin_user
from backend.db.base import get_db
from backend.db.models import (
    Permissions,
    ProjectMemberships,
    Reports,
    Credentials,
    EnvironmentChecks,
    EnvironmentTargets,
    EvidenceRecords,
    RolePermissions,
    Roles,
    TaskEvents,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    TestTools,
    Users,
)
from backend.services.events import normalize_task_status
from backend.services import platform_limits
from backend.developer_center.security import audit as audit_service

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
    role: str = Field(default="observer", pattern="^(admin|observer|operator)$")
    is_superuser: bool = False
    permissions: List[str] = Field(default_factory=list)


class AdminUserUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=100)
    role: Optional[str] = Field(default=None, pattern="^(admin|observer|operator)$")
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=200)
    permissions: Optional[List[str]] = None


# 模块权限目录：权限名 -> 能做什么（写进页面的下拉项，避免出现"授予了但没有对应的东西"）
PERMISSION_CATALOG = [
    {"key": "redteam", "label": "红方设备测试中心", "what": "登记设备、授予/撤销测试范围、下发合成样本任务"},
    {"key": "crawler", "label": "爬虫采集", "what": "创建采集任务（只读采集，受环境与 robots 限制）"},
    {"key": "analysis", "label": "目标分析", "what": "运行只读侦察探针与方案分析"},
    {"key": "content_match", "label": "内容匹配", "what": "创建关键词/图片相似度比对任务"},
]
VALID_PERMISSIONS = {item["key"] for item in PERMISSION_CATALOG}


def _effective_role(user: Users) -> str:
    if user.is_superuser or getattr(user, "role", None) == "admin":
        return "admin"
    role = getattr(user, "role", None)
    return role if role in ("observer", "operator") else "observer"


def _user_row(user: Users) -> Dict[str, Any]:
    return {
        "username": user.username,
        "display_name": getattr(user, "display_name", None),
        "email": user.email,
        "role": _effective_role(user),
        "is_superuser": bool(user.is_superuser),
        "is_active": bool(user.is_active),
        "permissions": list(getattr(user, "permissions", None) or []),
        "date_joined": user.date_joined.isoformat() if user.date_joined else None,
        "last_login": user.last_login.isoformat() if user.last_login else None,
    }


def _clean_permissions(values: List[str]) -> List[str]:
    unknown = [v for v in values if v not in VALID_PERMISSIONS]
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"未知的权限项：{unknown}；可选 {sorted(VALID_PERMISSIONS)}",
        )
    return sorted({v for v in values})


def _check_password_length(db: Session, password: str) -> None:
    """密码长度下限从平台限制读，避免"页面写了 8 位、后端只查 6 位"。"""
    minimum = int(platform_limits.get_value(db, "auth.password_min_length"))
    if len(password) < minimum:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"密码至少 {minimum} 位（当前平台限制）",
        )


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
    http_request: Request,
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
    _check_password_length(db, request.password)
    user = Users(
        username=request.username,
        email=email,
        password_hash=hash_password(request.password),
        display_name=(request.display_name or "").strip() or None,
        is_superuser=bool(request.is_superuser),
        is_active=True,
        role=request.role,
        permissions=_clean_permissions(request.permissions),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    audit_service.write_audit(
        action="user.create",
        target_type="user",
        target_ref=user.username,
        actor=current_user,
        before=None,
        after=_user_row(user),
        risk="medium",
        request=http_request,
    )
    return _user_row(user)


@router.patch("/users/{username}")
async def update_admin_user(
    username: str,
    request: AdminUserUpdate,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """改显示名 / 角色 / 启停 / 重置密码；不允许把自己降级或停用（防止把自己锁出门外）。"""
    _require_superuser(current_user)
    user = db.query(Users).filter(Users.username == username).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    before_row = _user_row(user)
    if user.id == current_user.id:
        if request.role is not None and request.role != "admin":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="不能把自己降级为观察者")
        if request.is_active is False:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="不能停用当前登录账号")
    if request.display_name is not None:
        user.display_name = request.display_name.strip() or None
    if request.role is not None:
        if user.id == current_user.id and request.role != "admin":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="不能把自己降级")
        user.role = request.role
        if request.role != "admin":
            user.is_superuser = False
        if request.role != "operator":
            user.permissions = []
    if request.permissions is not None:
        user.permissions = _clean_permissions(request.permissions)
    if request.is_active is not None:
        user.is_active = bool(request.is_active)
    if request.password:
        _check_password_length(db, request.password)
        user.password_hash = hash_password(request.password)
    db.commit()
    db.refresh(user)
    after_row = _user_row(user)
    privilege_fields = ("role", "is_superuser", "is_active", "permissions")
    risk = "high" if any(before_row.get(f) != after_row.get(f) for f in privilege_fields) else "medium"
    audit_service.write_audit(
        action="user.update",
        target_type="user",
        target_ref=user.username,
        actor=current_user,
        before=before_row,
        after=after_row,
        risk=risk,
        request=http_request,
    )
    return after_row


# --- 限制中心（迁移 0018：platform_limits） ---
# 超级管理员可以设置 / 解除任何一项平台限制；每一项都真实生效在代码里（见 platform_limits 文档）。

class LimitsUpdate(BaseModel):
    values: Dict[str, Any] = Field(..., description="限制项 key -> 新值（类型必须与默认值一致）")


@router.get("/limits")
async def get_limits(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """限制清单：当前值、默认值、来源（db/default）、最后修改人。"""
    _require_superuser(current_user)
    return {
        "items": platform_limits.get_all(db),
        "note": "source=default 表示还没被改过；reset 会把所有改动删掉，回到默认值",
    }


def _limits_snapshot(db: Session, keys: Optional[List[str]] = None) -> Dict[str, Any]:
    """限制项的当前值快照（审计 before/after 用，不含任何凭据）。"""
    values = {item["key"]: item.get("value") for item in platform_limits.get_all(db)}
    if keys is None:
        return values
    return {key: values.get(key) for key in keys}


@router.patch("/limits")
async def update_limits(
    request: LimitsUpdate,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """设置限制：写进去立即生效（下一次请求就按新值判定）。"""
    _require_superuser(current_user)
    keys = list(request.values.keys())
    before = _limits_snapshot(db, keys)
    try:
        changed = platform_limits.set_values(db, request.values, actor=current_user.username)
    except (ValueError, KeyError) as exc:
        audit_service.write_audit(
            action="limits.update",
            target_type="platform_limits",
            target_ref=",".join(keys)[:200],
            actor=current_user,
            before=before,
            after=None,
            result="failure",
            risk="high",
            request=http_request,
        )
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    after = _limits_snapshot(db, keys)
    audit_service.write_audit(
        action="limits.update",
        target_type="platform_limits",
        target_ref=",".join(keys)[:200],
        actor=current_user,
        before=before,
        after=after,
        risk="high",
        request=http_request,
    )
    return {"changed": changed, "items": platform_limits.get_all(db)}


@router.post("/limits/reset")
async def reset_limits(
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """解除全部限制：删掉所有自定义值，全部回到默认（默认值本身也会限制，见文档）。"""
    _require_superuser(current_user)
    before = _limits_snapshot(db)
    items = platform_limits.reset_to_defaults(db, actor=current_user.username)
    audit_service.write_audit(
        action="limits.reset",
        target_type="platform_limits",
        target_ref="all",
        actor=current_user,
        before=before,
        after=_limits_snapshot(db),
        risk="high",
        request=http_request,
    )
    return {"items": items}


@router.get("/permissions")
async def permission_catalog(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """权限目录：`items` 是旧模块级权限（兼容前端），`rbac_items` 是 RBAC 真实权限码种子。"""
    _require_superuser(current_user)
    rbac_items = [
        {"codename": p.codename, "name": p.name, "description": p.description}
        for p in db.scalars(select(Permissions).order_by(Permissions.codename)).all()
    ]
    return {
        "items": PERMISSION_CATALOG,
        "rbac_items": rbac_items,
        "rbac_total": len(rbac_items),
        "note": "admin / 超级管理员不受模块权限限制；observer 只能读；项目级授权见 /admin/members",
    }


# --- RBAC 与项目成员管理（TASK-AUTH-001 / 第六阶段） ---------------------------
#
# 口径：
# - 全部接口要求超级管理员（`is_superuser` 或 RBAC `superadmin` 全局角色），不做"项目管理员"放权；
# - 只允许分配 `scope='PROJECT'` 的角色，`superadmin` 不能通过项目成员关系获得；
# - `user_id` / `role_id` 全部由服务端从真实行解析，请求体里传的 id 不能冒充别人；
# - 每次分配 / 停用 / 移除都写审计（谁在哪个项目给了谁什么角色）。


class MemberAssignRequest(BaseModel):
    campaign_id: str = Field(..., description="项目内部 id 或业务编号")
    username: str = Field(..., description="被分配人的登录名（不接受 user_id 冒充）")
    role_code: str = Field(..., description="PROJECT 作用域角色代码：redteam / blueteam / observer")


class MemberStatusRequest(BaseModel):
    is_active: bool = Field(..., description="是否启用该项目角色")


def _role_payload(role: Roles, permission_codes: List[str]) -> Dict[str, Any]:
    return {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "scope": role.scope,
        "description": role.description,
        "is_system_role": bool(role.is_system_role),
        "permissions": permission_codes,
        "permission_count": len(permission_codes),
    }


def _role_permissions_map(db: Session) -> Dict[str, List[str]]:
    rows = db.execute(
        select(Roles.code, Permissions.codename)
        .join(RolePermissions, RolePermissions.role_id == Roles.id)
        .join(Permissions, Permissions.id == RolePermissions.permission_id)
    ).all()
    mapping: Dict[str, List[str]] = {}
    for code, codename in rows:
        if code and codename:
            mapping.setdefault(code, []).append(codename)
    return {code: sorted(codes) for code, codes in mapping.items()}


@router.get("/roles")
async def list_roles(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """角色清单 + 角色权限矩阵（数据来自 roles / role_permissions / permissions 三张真实表）。"""
    require_superadmin(AuthzContext(db=db, user=current_user))
    roles = db.scalars(select(Roles).order_by(Roles.scope.desc(), Roles.code)).all()
    matrix = _role_permissions_map(db)
    items = [_role_payload(role, matrix.get(role.code, [])) for role in roles]
    return {
        "total": len(items),
        "items": items,
        "scope_note": "GLOBAL 只有 superadmin；PROJECT 角色通过 project_memberships 分配到具体项目",
    }



@router.get("/members")
async def list_members(
    campaign_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """项目成员关系清单（含已停用），可按项目过滤。"""
    require_superadmin(AuthzContext(db=db, user=current_user))
    stmt = select(ProjectMemberships).order_by(ProjectMemberships.created_at.desc())
    if campaign_id:
        project = db.scalar(
            select(TestCampaigns).where(
                (TestCampaigns.id == campaign_id) | (TestCampaigns.campaign_id == campaign_id)
            )
        )
        if project is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")
        stmt = stmt.where(ProjectMemberships.campaign_id == project.id)
    rows = db.scalars(stmt).all()
    users = {u.id: u for u in db.scalars(select(Users)).all()}
    roles = {r.id: r for r in db.scalars(select(Roles)).all()}
    projects = {p.id: p for p in db.scalars(select(TestCampaigns)).all()}
    items = []
    for row in rows:
        user = users.get(row.user_id)
        role = roles.get(row.role_id)
        project = projects.get(row.campaign_id)
        items.append(
            {
                "id": row.id,
                "campaign_id": row.campaign_id,
                "campaign_code": project.campaign_id if project else None,
                "project_name": project.name if project else None,
                "username": user.username if user else None,
                "display_name": getattr(user, "display_name", None) if user else None,
                "role_code": role.code if role else None,
                "role_name": role.name if role else None,
                "is_active": bool(row.is_active),
                "assigned_by": row.assigned_by,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
        )
    return {"total": len(items), "items": items}


@router.post("/members", status_code=status.HTTP_201_CREATED)
async def assign_member(
    request_body: MemberAssignRequest,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """给用户分配项目角色。重复分配同一角色会复用并重新启用，不产生重复行。"""
    ctx = AuthzContext(db=db, user=current_user)
    require_superadmin(ctx)
    project = db.scalar(
        select(TestCampaigns).where(
            (TestCampaigns.id == request_body.campaign_id)
            | (TestCampaigns.campaign_id == request_body.campaign_id)
        )
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")
    role = db.scalar(select(Roles).where(Roles.code == request_body.role_code))
    if role is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="角色代码不存在")
    if role.scope != "PROJECT":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="只能分配 PROJECT 作用域角色；superadmin 是全局身份，不能通过项目成员关系获得",
        )
    user = db.scalar(select(Users).where(Users.username == request_body.username))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已停用的账号不能被分配项目角色")

    existing = db.scalar(
        select(ProjectMemberships).where(
            ProjectMemberships.campaign_id == project.id,
            ProjectMemberships.user_id == user.id,
            ProjectMemberships.role_id == role.id,
        )
    )
    if existing is not None:
        existing.is_active = True
        existing.assigned_by = current_user.id
        membership = existing
        action = "member.reactivate"
    else:
        membership = ProjectMemberships(
            id=str(uuid.uuid4()),
            campaign_id=project.id,
            user_id=user.id,
            role_id=role.id,
            is_active=True,
            assigned_by=current_user.id,
        )
        db.add(membership)
        action = "member.assign"
    db.commit()
    db.refresh(membership)
    audit_service.write_audit(
        action=action,
        target_type="project_membership",
        target_ref=membership.id,
        actor=current_user,
        after={
            "campaign_id": project.id,
            "campaign_code": project.campaign_id,
            "username": user.username,
            "role_code": role.code,
            "is_active": True,
        },
        risk="high",
        request=http_request,
    )
    return {
        "id": membership.id,
        "campaign_id": membership.campaign_id,
        "campaign_code": project.campaign_id,
        "username": user.username,
        "role_code": role.code,
        "is_active": bool(membership.is_active),
    }


@router.patch("/members/{membership_id}")
async def update_member_status(
    membership_id: str,
    request_body: MemberStatusRequest,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """启用 / 停用项目成员关系。停用后该用户立即失去这个项目的访问权。"""
    require_superadmin(AuthzContext(db=db, user=current_user))
    membership = db.get(ProjectMemberships, membership_id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目成员关系不存在")
    before = bool(membership.is_active)
    membership.is_active = bool(request_body.is_active)
    membership.assigned_by = current_user.id
    db.add(membership)
    db.commit()
    db.refresh(membership)
    audit_service.write_audit(
        action="member.status",
        target_type="project_membership",
        target_ref=membership.id,
        actor=current_user,
        before={"is_active": before},
        after={"is_active": bool(membership.is_active)},
        risk="high",
        request=http_request,
    )
    return {"id": membership.id, "is_active": bool(membership.is_active)}


@router.delete("/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    membership_id: str,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """移除项目成员关系（物理删除分配记录；停用请用 PATCH）。"""
    require_superadmin(AuthzContext(db=db, user=current_user))
    membership = db.get(ProjectMemberships, membership_id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目成员关系不存在")
    snapshot = {
        "campaign_id": membership.campaign_id,
        "user_id": membership.user_id,
        "role_id": membership.role_id,
    }
    db.delete(membership)
    db.commit()
    audit_service.write_audit(
        action="member.remove",
        target_type="project_membership",
        target_ref=membership_id,
        actor=current_user,
        before=snapshot,
        risk="high",
        request=http_request,
    )
    return
