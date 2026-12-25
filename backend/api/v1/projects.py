"""AI Red Team - 测试项目管理 API 路由 (S3)"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext, NOT_FOUND_DETAIL, get_authz
from backend.core.security import get_current_user, get_current_active_superuser
from backend.db.base import get_db
from backend.db.models import Users, TestCampaigns, TestTasks
from backend.services.project_profile import git_reader
from backend.services.project_profile import profile as profile_service

router = APIRouter(prefix="/projects", tags=["projects"])

# 统一状态枚举（与 PROJECT_ARCHITECTURE 第九章一致）
PROJECT_STATUSES = {
    "planned", "approved", "attempted", "executed",
    "detected", "blocked", "received", "failed", "unknown",
    "paused", "completed", "archived",
}


# --- Pydantic 模型 ---

class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    campaign_id: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = Field(None, max_length=1000)
    scope: Optional[Dict[str, Any]] = None
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    scope: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ProjectAuthorizationRegister(BaseModel):
    """项目授权登记：写入 scope.authorization，供创建任务前的策略校验使用。"""

    authorized_by: str = Field(..., min_length=1, max_length=100, description="授权人/授权单位")
    authorization_reference: str = Field(..., min_length=1, max_length=200, description="授权凭据编号或邮件/工单引用")
    expires_at: str = Field(..., description="授权到期时间，YYYY-MM-DD 或 ISO8601")
    note: Optional[str] = Field(None, max_length=500)


class ProjectAuthorizationRevoke(BaseModel):
    reason: str = Field(..., min_length=1, max_length=200)


# --- 辅助函数 ---

def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="日期格式必须为 YYYY-MM-DD")


def _fmt_date(value) -> Optional[str]:
    if not value:
        return None
    if isinstance(value, str):
        return value[:10]
    return value.strftime("%Y-%m-%d")


def _project_to_dict(p: TestCampaigns) -> dict:
    return {
        "id": p.id,
        "campaign_id": p.campaign_id,
        "name": p.name,
        "description": p.description,
        "scope": p.scope,
        "status": p.status,
        "start_date": _fmt_date(p.start_date),
        "end_date": _fmt_date(p.end_date),
        "created_by": p.created_by,
        "created_at": p.created_at,
    }


def _parse_authorization_expiry(value: str) -> datetime:
    """解析授权到期时间：支持 YYYY-MM-DD（当天 23:59:59 UTC）与 ISO8601。"""
    text = (value or "").strip()
    if not text:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权到期时间不能为空")
    try:
        if len(text) == 10:
            day = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return day.replace(hour=23, minute=59, second=59)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权到期时间格式非法，需 YYYY-MM-DD 或 ISO8601")
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _authorization_of(project: TestCampaigns) -> Optional[Dict[str, Any]]:
    scope = project.scope if isinstance(project.scope, dict) else {}
    auth = scope.get("authorization")
    return auth if isinstance(auth, dict) else None


def _can_manage_project(project: TestCampaigns, ctx: AuthzContext) -> bool:
    """项目级管理能力：由 RBAC 权限码 + 有效成员关系决定（不再是"创建者"模型）。"""
    return ctx.has("project.update", project.id)


# --- 端点 ---

@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(
    project: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """创建测试项目（仅超级管理员）"""
    existing = db.scalar(
        select(TestCampaigns).where(TestCampaigns.campaign_id == project.campaign_id)
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="项目编号已存在")

    db_project = TestCampaigns(
        id=str(uuid.uuid4()),
        campaign_id=project.campaign_id,
        name=project.name,
        description=project.description,
        scope=project.scope,
        status="planned",
        start_date=_parse_date(project.start_date),
        end_date=_parse_date(project.end_date),
        created_by=current_user.id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return _project_to_dict(db_project)


@router.get("")
async def list_projects(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
    status_filter: Optional[str] = None,
):
    """查询项目列表（全局管理员看全部，其他用户只看自己是有效成员的项目）"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("project.read")
    query = ctx.scope_query(select(TestCampaigns), TestCampaigns.id)
    if status_filter:
        query = query.where(TestCampaigns.status == status_filter)
    result = db.execute(query.order_by(TestCampaigns.created_at.desc()))
    return [_project_to_dict(p) for p in result.scalars().all()]


@router.get("/{project_id}")
async def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """获取单个项目详情（越权统一 404）"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.read")
    return _project_to_dict(project)


@router.put("/{project_id}")
async def update_project(
    project_id: str,
    project_update: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """编辑项目（需要该项目上的 project.update 权限）"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.update")

    if project_update.status is not None:
        if project_update.status not in PROJECT_STATUSES:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="非法的项目状态")
        project.status = project_update.status
    if project_update.name is not None:
        project.name = project_update.name
    if project_update.description is not None:
        project.description = project_update.description
    if project_update.scope is not None:
        project.scope = project_update.scope
    if project_update.start_date is not None:
        project.start_date = _parse_date(project_update.start_date)
    if project_update.end_date is not None:
        project.end_date = _parse_date(project_update.end_date)

    db.add(project)
    db.commit()
    db.refresh(project)
    return _project_to_dict(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """删除项目（仅超级管理员）；若有关联任务则转为归档"""
    project = db.scalar(select(TestCampaigns).where(TestCampaigns.id == project_id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在")

    task_count = db.scalar(
        select(func.count()).select_from(TestTasks).where(TestTasks.campaign_id == project.id)
    )
    if task_count and task_count > 0:
        project.status = "archived"
        project.description = (project.description or "") + " (archived: has linked tasks)"
        db.add(project)
        db.commit()
        return

    db.delete(project)
    db.commit()


# --- 项目授权（scope.authorization）---

@router.get("/{project_id}/authorization")
async def get_project_authorization(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """读取项目授权登记信息（未登记时返回 status=missing）。"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.read")
    auth = _authorization_of(project)
    if not auth:
        return {"project_id": project.id, "status": "missing", "authorization": None}
    return {"project_id": project.id, "status": auth.get("status", "unknown"), "authorization": auth}


@router.post("/{project_id}/authorization")
async def register_project_authorization(
    project_id: str,
    payload: ProjectAuthorizationRegister,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """登记项目授权信息，写入 scope.authorization（保留 scope 内其它键）。

    这是任务创建前策略 `project_authorization` 的唯一真实数据来源：
    没有 status=authorized、有效 expires_at 与授权引用时，任务一律无法创建。
    """
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.update")

    expires = _parse_authorization_expiry(payload.expires_at)
    now = datetime.now(timezone.utc)
    if expires <= now:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"授权到期时间必须晚于当前时间，收到 {payload.expires_at}",
        )

    scope = dict(project.scope) if isinstance(project.scope, dict) else {}
    scope["authorization"] = {
        "status": "authorized",
        "authorized_by": payload.authorized_by.strip(),
        "reference": payload.authorization_reference.strip(),
        "expires_at": expires.isoformat(),
        "registered_at": now.isoformat(),
        "registered_by": current_user.username,
        "note": (payload.note or "").strip() or None,
    }
    project.scope = scope
    db.add(project)
    db.commit()
    db.refresh(project)
    return _project_to_dict(project)


@router.post("/{project_id}/authorization/revoke")
async def revoke_project_authorization(
    project_id: str,
    payload: ProjectAuthorizationRevoke,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """撤销项目授权：状态置 revoked 后，创建任务会被策略立即拒绝。"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.update")
    auth = _authorization_of(project)
    if not auth:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该项目尚未登记授权，无需撤销")

    now = datetime.now(timezone.utc)
    auth = dict(auth)
    auth.update({
        "status": "revoked",
        "revoked_at": now.isoformat(),
        "revoked_by": current_user.username,
        "revoke_reason": payload.reason.strip(),
    })
    scope = dict(project.scope) if isinstance(project.scope, dict) else {}
    scope["authorization"] = auth
    project.scope = scope
    db.add(project)
    db.commit()
    db.refresh(project)
    return _project_to_dict(project)


# --- 项目源码档案与静态情报（TASK-PI-001）---
#
# 权限口径（用户批准）：
#   * 读：复用 project.read（不新增重复读权限码）；
#   * 写：developer.center.project.manage（0026 新增，仅 superadmin）；
#   * 项目范围：两个入口都经 ctx.ensure_project()，非全局管理员在目标项目上没有
#     有效成员关系即 404，因此"持有全局管理码"并不能管理其他项目。
#
# 能力边界（写在响应里，避免前端把未实现能力显示成已实现）：
#   本轮只做只读 Git、静态识别、静态扫描；不做 AI 推理、构建、测试执行、部署、
#   运行/错误日志、定时任务。

PROFILE_CAPABILITIES = {
    "implemented": [
        {"key": "source_association", "label": "项目源码关联（项目 → 仓库/目录）", "evidence": "project_profiles"},
        {"key": "git_readonly", "label": "只读 Git 读取（分支/Commit/文件清单）", "evidence": "project_source_scans"},
        {"key": "tech_stack_detect", "label": "静态技术栈识别（12 类）", "evidence": "project_source_scans.tech_stack"},
        {"key": "static_scan", "label": "静态扫描（语言/依赖/配置/入口/模块/风险）", "evidence": "project_source_scans"},
        {"key": "scan_evidence", "label": "扫描结果作为证据留存（sha256 + 文件）", "evidence": "evidence_records"},
        {"key": "project_isolation", "label": "跨项目隔离（非成员 404）", "evidence": "backend/tests/test_project_profile.py"},
    ],
    "not_implemented": [
        {"key": "ai_inference", "label": "llama.cpp / AI 模型推理接入", "status": "NOT_IMPLEMENTED"},
        {"key": "build", "label": "真实构建（安装依赖 / 编译）", "status": "NOT_IMPLEMENTED"},
        {"key": "test_execution", "label": "测试调度与执行", "status": "NOT_IMPLEMENTED"},
        {"key": "deploy", "label": "部署与回滚", "status": "NOT_IMPLEMENTED"},
        {"key": "runtime_logs", "label": "运行日志 / 错误日志收集", "status": "NOT_IMPLEMENTED"},
        {"key": "scheduled_tasks", "label": "定时任务调度", "status": "NOT_IMPLEMENTED"},
    ],
}


class ProjectProfileUpsert(BaseModel):
    """项目源码档案写入（只保存配置与引用，不保存任何凭据明文）。"""

    source_kind: Optional[str] = Field(None, description="local_repo / remote_git / archive / external_system")
    repo_path: Optional[str] = Field(None, max_length=512, description="本地仓库绝对路径（只读扫描用）")
    repo_url: Optional[str] = Field(None, max_length=512, description="远端仓库地址（仅登记，本轮不拉取）")
    branch: Optional[str] = Field(None, max_length=200)
    credential_ref: Optional[str] = Field(
        None, max_length=120, description="凭据引用标识（如 secret 管理器中的 key 名），禁止填入明文 Token"
    )
    tech_stack: Optional[List[str]] = None
    entrypoints: Optional[List[Dict[str, Any]]] = None
    build_hint: Optional[str] = Field(None, max_length=256)
    run_hint: Optional[str] = Field(None, max_length=256)


class ProjectScanRequest(BaseModel):
    path: Optional[str] = Field(None, max_length=512, description="可选：本次扫描使用的本地路径（默认取档案 repo_path）")
    trigger: str = Field("manual", description="manual / task")


def _validate_credential_ref(value: Optional[str]) -> Optional[str]:
    """凭据引用只接受短标识；疑似明文令牌直接拒绝，避免把密钥写进数据库。"""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if any(ch.isspace() for ch in text) or len(text) > 120:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="credential_ref 只能是不含空白的短引用标识，禁止填入 Token 等明文凭据",
        )
    return text


@router.get("/{project_id}/profile")
async def get_project_profile(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """读取项目源码档案（未建立档案时 exists=false，不伪造字段）。"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.read")
    profile = profile_service.get_profile(db, project.id)
    payload = profile_service.profile_to_dict(profile, project)
    payload["capabilities"] = PROFILE_CAPABILITIES
    return payload


@router.put("/{project_id}/profile")
async def upsert_project_profile(
    project_id: str,
    payload: ProjectProfileUpsert,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """建立/更新项目源码档案（需要该项目上的 developer.center.project.manage）。"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "developer.center.project.manage")

    data = payload.model_dump(exclude_unset=True)
    if "credential_ref" in data:
        data["credential_ref"] = _validate_credential_ref(data.get("credential_ref"))
    if data.get("repo_path"):
        data["repo_path"] = str(data["repo_path"]).strip()
        try:
            git_reader.validate_repo_path(data["repo_path"])
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"repo_path 不可用：{exc}")
    if data.get("repo_url"):
        data["repo_url"] = str(data["repo_url"]).strip()
        if "://" not in data["repo_url"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="repo_url 必须是完整地址（如 https://…）；本轮只登记，不拉取远端仓库",
            )

    try:
        profile = profile_service.upsert_profile(db, project=project, payload=data, actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    result = profile_service.profile_to_dict(profile, project)
    result["capabilities"] = PROFILE_CAPABILITIES
    return result


@router.post("/{project_id}/source-scans", status_code=status.HTTP_201_CREATED)
async def create_project_source_scan(
    project_id: str,
    request: Request,
    payload: Optional[ProjectScanRequest] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """对项目源码执行一次**静态**扫描（只读文件，不执行任何仓库代码）。"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "developer.center.project.manage")

    path_override = (payload.path if payload else None) or None
    if path_override:
        path_override = path_override.strip()
        try:
            git_reader.validate_repo_path(path_override)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"扫描路径不可用：{exc}")

    scan = profile_service.run_scan(
        db,
        project=project,
        actor=current_user,
        trigger=(payload.trigger if payload else "manual") or "manual",
        path_override=path_override,
        request=request,
    )
    return profile_service.scan_to_dict(scan)


@router.get("/{project_id}/source-scans")
async def list_project_source_scans(
    project_id: str,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """扫描历史（列表不含明细，避免列表响应过大）。"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.read")
    rows = profile_service.list_scans(db, project.id, limit=limit)
    return {"project_id": project.id, "total": len(rows), "items": [profile_service.scan_to_dict(r, include_detail=False) for r in rows]}


@router.get("/{project_id}/source-scans/{scan_ref}")
async def get_project_source_scan(
    project_id: str,
    scan_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """扫描明细（跨项目或不存在统一 404）。"""
    ctx = AuthzContext(db=db, user=current_user)
    project = ctx.ensure_project(project_id, "project.read")
    scan = profile_service.get_scan(db, project.id, scan_ref)
    if scan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    return profile_service.scan_to_dict(scan)
