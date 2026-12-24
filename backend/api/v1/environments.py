"""AI Red Team - 测试环境管理 API

- 登记测试环境（登记 != 已隔离：创建后状态为 pending_check，isolation_verified=False）；
- 登记测试目标（必须在环境允许的私有/回环网段内）；
- 执行真实环境检查（授权 / 隔离级别 / 网段 / 目标登记 / DNS 解析 / 连通性 / 隔离验证证据），
  全部通过才置为 active 且 isolation_verified=True，并固定目标解析地址；
- 停用环境；修改网段 / 隔离级别 / 配置 / 目标后自动重置为未验证状态并清除隔离证据与固定地址。
"""

import socket
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import (
    EnvironmentChecks,
    EnvironmentTargets,
    TestCampaigns,
    TestEnvironments,
    Users,
)
from backend.services.credentials import (
    credential_to_dict,
    environment_credential,
    get_credential,
)
from backend.services.environment_recognition import recognize_environment
from backend.services.environment_service import (
    ALLOWED_ENV_TYPES,
    ALLOWED_ISOLATION_LEVELS,
    check_target_in_scope,
    extract_host,
    resolve_host_ips,
    run_environment_check,
    validate_network_cidr,
)

router = APIRouter(prefix="/environments", tags=["environments"])

TARGET_TYPES = {"web_service", "auth_service", "receiver_endpoint", "wallet_test_chain"}
AUTH_STATUSES = {"pending", "authorized"}
SECRET_KEY_HINTS = ("password", "secret", "token", "credential")


# --- Pydantic 模型 ---

class EnvironmentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    environment_id: Optional[str] = Field(None, min_length=1, max_length=50)
    env_type: str
    isolation_level: str
    project_id: str
    network_cidr: str
    description: Optional[str] = Field(None, max_length=1000)
    config: Optional[Dict[str, Any]] = None
    authorization_status: str = "pending"
    authorized_by: Optional[str] = None
    authorization_reference: Optional[str] = Field(None, max_length=100)
    authorization_expires_at: Optional[str] = None


class EnvironmentUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    env_type: Optional[str] = None
    isolation_level: Optional[str] = None
    network_cidr: Optional[str] = None
    description: Optional[str] = Field(None, max_length=1000)
    config: Optional[Dict[str, Any]] = None
    authorization_status: Optional[str] = None
    authorized_by: Optional[str] = None
    authorization_reference: Optional[str] = Field(None, max_length=100)
    authorization_expires_at: Optional[str] = None


class TargetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    target_type: str
    address: str = Field(..., min_length=1, max_length=255)
    port: Optional[int] = Field(None, ge=1, le=65535)
    path: Optional[str] = Field(None, max_length=255)
    protocol: str = "http"
    notes: Optional[str] = Field(None, max_length=1000)


class TargetUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    address: Optional[str] = Field(None, min_length=1, max_length=255)
    port: Optional[int] = Field(None, ge=1, le=65535)
    path: Optional[str] = Field(None, max_length=255)
    protocol: Optional[str] = None
    enabled: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=1000)


class CredentialBind(BaseModel):
    credential_id: str = Field(..., min_length=1, max_length=60)


class ConnectTestRequest(BaseModel):
    """TCP 可达性测试参数。凭据不参与本测试，任何秘密都不会被读取。"""

    host: Optional[str] = Field(None, max_length=255)
    port: Optional[int] = Field(None, ge=1, le=65535)
    timeout_seconds: float = Field(3.0, gt=0, le=10)


# --- 辅助函数 ---

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    text = value.strip()
    try:
        if len(text) == 10:
            return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc) + timedelta(days=1)
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权有效期格式必须为 ISO 日期/时间")


def _mask_config(value: Any) -> Any:
    if isinstance(value, dict):
        masked = {}
        for k, v in value.items():
            if any(hint in str(k).lower() for hint in SECRET_KEY_HINTS):
                masked[k] = "******" if v not in (None, "") else v
            else:
                masked[k] = _mask_config(v)
        return masked
    if isinstance(value, list):
        return [_mask_config(v) for v in value]
    return value


def _project_ref(db: Session, ref: str) -> Optional[TestCampaigns]:
    return db.scalar(
        select(TestCampaigns).where((TestCampaigns.id == ref) | (TestCampaigns.campaign_id == ref))
    )


def _env_ref(db: Session, ref: str) -> Optional[TestEnvironments]:
    return db.scalar(
        select(TestEnvironments).where(
            (TestEnvironments.id == ref) | (TestEnvironments.environment_id == ref)
        )
    )


def _can_access_env(db: Session, user: Users, env: TestEnvironments) -> bool:
    if user.is_superuser:
        return True
    if env.created_by == user.id:
        return True
    if env.project_id:
        project = db.get(TestCampaigns, env.project_id)
        if project is not None and project.created_by == user.id:
            return True
    return False


def _check_to_dict(check: EnvironmentChecks) -> Dict[str, Any]:
    return {
        "id": check.id,
        "check_id": check.check_id,
        "environment_id": check.environment_id,
        "status": check.status,
        "checks": check.checks or [],
        "results": check.results or [],
        "checked_by": check.checked_by,
        "checked_at": check.checked_at,
    }


def _target_to_dict(t: EnvironmentTargets) -> Dict[str, Any]:
    return {
        "id": t.id,
        "target_id": t.target_id,
        "environment_id": t.environment_id,
        "name": t.name,
        "target_type": t.target_type,
        "address": t.address,
        "port": t.port,
        "path": t.path,
        "protocol": t.protocol,
        "enabled": t.enabled,
        "notes": t.notes,
        "created_by": t.created_by,
        "created_at": t.created_at,
        "verified_ips": t.verified_ips or [],
        "verified_at": t.verified_at,
    }


def _env_to_dict(db: Session, env: TestEnvironments, *, with_targets: bool = False) -> Dict[str, Any]:
    project = db.get(TestCampaigns, env.project_id) if env.project_id else None
    all_targets = db.scalars(
        select(EnvironmentTargets)
        .where(EnvironmentTargets.environment_id == env.id)
        .order_by(EnvironmentTargets.created_at.asc())
    ).all()
    data = {
        "id": env.id,
        "environment_id": env.environment_id,
        "name": env.name,
        "env_type": env.env_type,
        "isolation_level": env.isolation_level,
        "project_id": env.project_id,
        "project_code": project.campaign_id if project else None,
        "project_name": project.name if project else None,
        "status": env.status,
        "network_cidr": env.network_cidr,
        "description": env.description,
        "config": _mask_config(env.config or {}),
        "authorization_status": env.authorization_status,
        "authorized_by": env.authorized_by,
        "authorization_reference": env.authorization_reference,
        "authorization_expires_at": env.authorization_expires_at,
        "isolation_verified": bool(env.isolation_verified),
        "isolation_evidence": env.isolation_evidence or None,
        "isolation_verified_at": env.isolation_verified_at,
        "last_check_status": env.last_check_status,
        "last_check_at": env.last_check_at,
        "recognition": env.recognition or None,
        "recognized_at": env.recognized_at,
        "created_by": env.created_by,
        "created_at": env.created_at,
        "updated_at": env.updated_at,
        "target_count": len(all_targets),
    }
    bound = environment_credential(db, env)
    data["credential"] = (
        {
            "credential_id": bound.credential_id,
            "name": bound.name,
            "kind": bound.kind,
            "provider": bound.provider,
            "status": bound.status,
        }
        if bound is not None
        else None
    )
    if with_targets:
        data["targets"] = [_target_to_dict(t) for t in all_targets]
        latest_check = db.scalar(
            select(EnvironmentChecks)
            .where(EnvironmentChecks.environment_id == env.id)
            .order_by(EnvironmentChecks.checked_at.desc())
            .limit(1)
        )
        data["latest_check"] = _check_to_dict(latest_check) if latest_check else None
    return data


def _mark_unverified(db: Session, env: TestEnvironments) -> None:
    """环境配置 / 目标发生变化后重置验证状态：清除隔离证据与目标固定解析地址。"""
    env.isolation_verified = False
    env.isolation_evidence = None
    env.isolation_verified_at = None
    env.last_check_status = None
    if env.status != "disabled":
        env.status = "pending_check"
    env.updated_at = _utcnow()
    targets = db.scalars(
        select(EnvironmentTargets).where(EnvironmentTargets.environment_id == env.id)
    ).all()
    for target in targets:
        target.verified_ips = None
        target.verified_at = None
        db.add(target)
    db.add(env)


def _validate_auth_fields(auth_status: str, reference: Optional[str], expires_at: Optional[datetime]) -> None:
    if auth_status not in AUTH_STATUSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权状态必须为 pending 或 authorized")
    if auth_status == "authorized":
        if not reference:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="环境授权必须填写授权依据（authorization_reference）")
        if expires_at is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="环境授权必须填写授权有效期（authorization_expires_at）")


def _validate_target_scope(env: TestEnvironments, address: str) -> None:
    cidr_ok, cidr_detail = validate_network_cidr(env.network_cidr)
    if not cidr_ok:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=cidr_detail)
    probe = EnvironmentTargets(address=address, target_type="web_service")
    in_scope, scope_detail, _ = check_target_in_scope(probe, env.network_cidr)
    if not in_scope:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"目标地址不在环境允许网段内或无法解析: {scope_detail}",
        )


# --- 端点：环境 ---

@router.get("")
async def list_environments(
    project_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """查询测试环境列表（超级管理员看全部，普通用户看自己或自己项目下的环境）"""
    envs = db.scalars(
        select(TestEnvironments).order_by(TestEnvironments.created_at.desc())
    ).all()
    project_filter_id = None
    if project_id:
        project = _project_ref(db, project_id)
        if project is None:
            return []
        project_filter_id = project.id
    result = []
    for env in envs:
        if not _can_access_env(db, current_user, env):
            continue
        if project_filter_id and env.project_id != project_filter_id:
            continue
        if status_filter and env.status != status_filter:
            continue
        result.append(_env_to_dict(db, env))
    return result


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_environment(
    payload: EnvironmentCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """登记测试环境（创建后状态为 pending_check，必须通过环境检查才算已隔离）"""
    project = _project_ref(db, payload.project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试项目不存在")
    if not current_user.is_superuser and project.created_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权在此项目下登记测试环境")

    if payload.env_type not in ALLOWED_ENV_TYPES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"环境类型必须为 {sorted(ALLOWED_ENV_TYPES)} 之一")
    if payload.isolation_level not in ALLOWED_ISOLATION_LEVELS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="隔离级别必须为 strict 或 isolated")
    cidr_ok, cidr_detail = validate_network_cidr(payload.network_cidr)
    if not cidr_ok:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=cidr_detail)
    expires_at = _parse_dt(payload.authorization_expires_at)
    _validate_auth_fields(payload.authorization_status, payload.authorization_reference, expires_at)

    environment_code = payload.environment_id or f"ENV-{uuid.uuid4().hex[:8].upper()}"
    if _env_ref(db, environment_code) is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="环境编号已存在")

    env = TestEnvironments(
        id=str(uuid.uuid4()),
        environment_id=environment_code,
        name=payload.name,
        env_type=payload.env_type,
        isolation_level=payload.isolation_level,
        project_id=project.id,
        status="pending_check",
        config=payload.config or {},
        network_cidr=payload.network_cidr,
        description=payload.description,
        created_by=current_user.id,
        created_at=_utcnow(),
        updated_at=_utcnow(),
        authorization_status=payload.authorization_status,
        authorized_by=payload.authorized_by,
        authorization_reference=payload.authorization_reference,
        authorization_expires_at=expires_at,
        isolation_verified=False,
        last_check_status=None,
        last_check_at=None,
    )
    db.add(env)
    db.commit()
    db.refresh(env)
    return _env_to_dict(db, env, with_targets=True)


@router.get("/{env_id}")
async def get_environment(
    env_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此测试环境")
    return _env_to_dict(db, env, with_targets=True)


@router.put("/{env_id}")
async def update_environment(
    env_id: str,
    payload: EnvironmentUpdate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """编辑测试环境；修改隔离级别 / 网段 / 配置后自动重置为未验证状态"""
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权修改此测试环境")

    dirty = False
    if payload.env_type is not None:
        if payload.env_type not in ALLOWED_ENV_TYPES:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"环境类型必须为 {sorted(ALLOWED_ENV_TYPES)} 之一")
        if payload.env_type != env.env_type:
            env.env_type = payload.env_type
            dirty = True
    if payload.isolation_level is not None:
        if payload.isolation_level not in ALLOWED_ISOLATION_LEVELS:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="隔离级别必须为 strict 或 isolated")
        if payload.isolation_level != env.isolation_level:
            env.isolation_level = payload.isolation_level
            dirty = True
    if payload.network_cidr is not None:
        cidr_ok, cidr_detail = validate_network_cidr(payload.network_cidr)
        if not cidr_ok:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=cidr_detail)
        if payload.network_cidr != env.network_cidr:
            env.network_cidr = payload.network_cidr
            dirty = True
    if payload.name is not None:
        env.name = payload.name
    if payload.description is not None:
        env.description = payload.description
    if payload.config is not None:
        env.config = payload.config
        dirty = True

    if (
        payload.authorization_status is not None
        or payload.authorization_reference is not None
        or payload.authorization_expires_at is not None
    ):
        new_auth_status = payload.authorization_status if payload.authorization_status is not None else (env.authorization_status or "pending")
        new_reference = payload.authorization_reference if payload.authorization_reference is not None else env.authorization_reference
        new_expires = (
            _parse_dt(payload.authorization_expires_at)
            if payload.authorization_expires_at is not None
            else env.authorization_expires_at
        )
        _validate_auth_fields(new_auth_status, new_reference, new_expires)
        env.authorization_status = new_auth_status
        env.authorization_reference = new_reference
        env.authorization_expires_at = new_expires
        dirty = True
    if payload.authorized_by is not None:
        env.authorized_by = payload.authorized_by

    if dirty:
        _mark_unverified(db, env)
    env.updated_at = _utcnow()
    db.add(env)
    db.commit()
    db.refresh(env)
    return _env_to_dict(db, env, with_targets=True)


@router.post("/{env_id}/disable")
async def disable_environment(
    env_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权停用此测试环境")
    env.status = "disabled"
    _mark_unverified(db, env)
    db.commit()
    db.refresh(env)
    return _env_to_dict(db, env, with_targets=True)


@router.post("/{env_id}/enable")
async def enable_environment(
    env_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """重新启用已停用环境（仍需重新执行环境检查才能变为 active）"""
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权启用此测试环境")
    env.status = "pending_check"
    _mark_unverified(db, env)
    db.commit()
    db.refresh(env)
    return _env_to_dict(db, env, with_targets=True)


@router.post("/{env_id}/check")
async def check_environment(
    env_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """执行真实环境检查（隔离级别 / 网段 / 授权 / 目标连通性），全部通过才置为 active"""
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权检查此测试环境")
    if env.status == "disabled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已停用的环境不能执行检查，请先启用")
    check = run_environment_check(db, env, current_user)
    db.commit()
    db.refresh(env)
    db.refresh(check)
    return {"environment": _env_to_dict(db, env, with_targets=True), "check": _check_to_dict(check)}


@router.get("/{env_id}/checks")
async def list_environment_checks(
    env_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此测试环境")
    checks = db.scalars(
        select(EnvironmentChecks)
        .where(EnvironmentChecks.environment_id == env.id)
        .order_by(EnvironmentChecks.checked_at.desc())
    ).all()
    return [_check_to_dict(c) for c in checks]


@router.post("/{env_id}/recognize")
async def recognize_environment_endpoint(
    env_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """环境识别（A2）：被动识别系统/服务指纹、依赖状态与当前环境可用能力。

    只读取 HTTP 响应头/标题与 TCP banner，不发送攻击载荷、不读取凭据。
    识别不改变环境激活状态：激活仍只由 `/check` 的真实检查决定。
    """
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    _require_admin(current_user)
    if env.status == "disabled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已停用的环境不能执行识别，请先启用")
    report = recognize_environment(db, env)
    db.commit()
    db.refresh(env)
    return {"environment": _env_to_dict(db, env, with_targets=True), "recognition": report}

# --- 端点：环境凭据绑定与连接测试（连接中心） ---

def _require_admin(user: Users) -> None:
    if not user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可以管理环境凭据")


def _first_enabled_target(db: Session, env: TestEnvironments) -> Optional[EnvironmentTargets]:
    return db.scalar(
        select(EnvironmentTargets)
        .where(
            EnvironmentTargets.environment_id == env.id,
            EnvironmentTargets.enabled.is_(True),
        )
        .order_by(EnvironmentTargets.created_at.asc())
    )


def _env_hosts(db: Session, env: TestEnvironments) -> set:
    hosts = set()
    for target in db.scalars(
        select(EnvironmentTargets).where(EnvironmentTargets.environment_id == env.id)
    ).all():
        hosts.add(extract_host(target.address or "").lower())
    return {h for h in hosts if h}


@router.post("/{env_id}/credential")
async def bind_environment_credential(
    env_id: str,
    payload: CredentialBind,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """给环境绑定凭据引用（管理员）。绑定/更换后环境重置为未验证，需重新执行环境检查。"""
    _require_admin(current_user)
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    cred = get_credential(db, payload.credential_id)
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="凭据引用不存在")
    if cred.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已停用的凭据引用不能绑定")
    env.credential_ref = cred.id
    _mark_unverified(db, env)
    db.commit()
    db.refresh(env)
    data = _env_to_dict(db, env, with_targets=True)
    data["credential_detail"] = credential_to_dict(cred)
    return data


@router.delete("/{env_id}/credential")
async def unbind_environment_credential(
    env_id: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """解除环境凭据绑定（管理员）。环境随即重置为未验证。"""
    _require_admin(current_user)
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    env.credential_ref = None
    _mark_unverified(db, env)
    db.commit()
    db.refresh(env)
    return _env_to_dict(db, env, with_targets=True)


@router.post("/{env_id}/connect-test")
async def connect_test(
    env_id: str,
    payload: ConnectTestRequest,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """真实 TCP 可达性测试（不读取凭据，不做认证）。

    - 目标主机必须是本环境已登记的目标地址，避免把环境检查当成任意端口扫描器；
    - 记录本次测试到 environment_checks（status=passed/failed），返回真实耗时与错误；
    - 响应明确标注 mode=tcp_reachability 与 credential_used=false，避免把"能连上"当成"认证通过"。
    """
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权测试此环境连接")
    if env.status == "disabled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已停用的环境不能做连接测试")

    target = _first_enabled_target(db, env)
    host = (payload.host or "").strip()
    port = payload.port
    if not host:
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="环境没有可用目标，请先登记目标或显式提供 host/port",
            )
        host = extract_host(target.address or "")
    if port is None:
        if target is None or target.port is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="无法确定端口，请显式提供 port",
            )
        port = int(target.port)

    allowed_hosts = _env_hosts(db, env)
    if host.lower() not in allowed_hosts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"目标主机 {host} 未在本环境登记，连接测试仅允许环境内已登记目标",
        )

    started = datetime.now(timezone.utc)
    reachable = False
    latency_ms: Optional[int] = None
    error: Optional[str] = None
    try:
        with socket.create_connection((host, port), timeout=payload.timeout_seconds):
            pass
        reachable = True
        latency_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
    except OSError as exc:  # 连接被拒 / 超时 / DNS 失败等真实错误
        error = f"{type(exc).__name__}: {exc}"

    bound = environment_credential(db, env)
    check_result = {
        "name": "tcp_connect",
        "target": target.target_id if target is not None else None,
        "host": host,
        "port": port,
        "reachable": reachable,
        "latency_ms": latency_ms,
        "error": error,
        "timeout_seconds": payload.timeout_seconds,
        "credential_used": False,
        "credential_id": bound.credential_id if bound is not None else None,
        "note": "TCP 可达性测试：不验证认证，也不读取凭据内容",
        "checked_at": started.isoformat(),
    }
    check = EnvironmentChecks(
        id=str(uuid.uuid4()),
        check_id=f"CHK-{uuid.uuid4().hex[:8].upper()}",
        environment_id=env.id,
        status="passed" if reachable else "failed",
        checks=[check_result],
        results=[check_result],
        checked_by=current_user.id,
        checked_at=started,
    )
    db.add(check)
    env.last_check_status = check.status
    env.last_check_at = started
    env.updated_at = started
    db.add(env)
    db.commit()
    db.refresh(check)
    return {
        "mode": "tcp_reachability",
        "credential_used": False,
        "credential_bound": bound.credential_id if bound is not None else None,
        "result": check_result,
        "check": _check_to_dict(check),
        "environment_status": env.status,
    }


# --- 端点：测试目标 ---

@router.post("/{env_id}/targets", status_code=status.HTTP_201_CREATED)
async def register_target(
    env_id: str,
    payload: TargetCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """登记测试目标（地址必须在环境允许的私有/回环网段内，登记后环境需重新检查）"""
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权修改此测试环境")
    if env.status == "disabled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已停用的环境不能登记目标")
    if payload.target_type not in TARGET_TYPES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"目标类型必须为 {sorted(TARGET_TYPES)} 之一")
    _validate_target_scope(env, payload.address)
    target = EnvironmentTargets(
        id=str(uuid.uuid4()),
        target_id=f"TGT-{uuid.uuid4().hex[:8].upper()}",
        environment_id=env.id,
        name=payload.name,
        target_type=payload.target_type,
        address=payload.address.strip(),
        port=payload.port,
        path=payload.path,
        protocol=payload.protocol or "http",
        enabled=True,
        notes=payload.notes,
        created_by=current_user.id,
        created_at=_utcnow(),
    )
    db.add(target)
    _mark_unverified(db, env)
    db.commit()
    db.refresh(target)
    return _target_to_dict(target)


@router.put("/{env_id}/targets/{target_id}")
async def update_target(
    env_id: str,
    target_id: str,
    payload: TargetUpdate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """编辑 / 启停测试目标；任何变更都会重置环境验证状态"""
    env = _env_ref(db, env_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if not _can_access_env(db, current_user, env):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权修改此测试环境")
    target = db.scalar(
        select(EnvironmentTargets).where(
            EnvironmentTargets.environment_id == env.id,
            (EnvironmentTargets.target_id == target_id) | (EnvironmentTargets.id == target_id),
        )
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试目标不存在")

    if payload.address is not None:
        _validate_target_scope(env, payload.address)
        target.address = payload.address.strip()
    if payload.name is not None:
        target.name = payload.name
    if payload.port is not None:
        target.port = payload.port
    if payload.path is not None:
        target.path = payload.path
    if payload.protocol is not None:
        target.protocol = payload.protocol
    if payload.enabled is not None:
        target.enabled = payload.enabled
    if payload.notes is not None:
        target.notes = payload.notes
    db.add(target)
    _mark_unverified(db, env)
    db.commit()
    db.refresh(target)
    return _target_to_dict(target)
