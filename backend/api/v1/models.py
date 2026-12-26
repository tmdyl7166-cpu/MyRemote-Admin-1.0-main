"""本地模型中心 API（TASK-LOCAL-AI-P3-001 / P3A-07）。

统一前缀 `/api/v1/models`，所有端点接入现有 JWT + AuthzContext(RBAC/project) 体系：
- 读：model.read（全局模型元数据所有已认证角色可读；项目私有模型仅项目成员）；
- 管理：model.manage（扫描/登记/更新/注销，GLOBAL 资源仅全局管理员）；
- 执行：model.execute（创建实例/加载/停止/健康核实/推理测试，强制项目上下文校验）；
- 不接收任意文件系统路径（仅受控 storage_ref）与任意命令/参数（启动配置白名单）；
- 响应与错误不暴露系统绝对路径、进程身份令牌、prompt 内容。
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import TestCampaigns, Users
from backend.developer_center.security.audit import write_audit
from backend.domains.models import service as model_service
from backend.domains.models.service import ModelDomainError, new_ref

router = APIRouter(prefix="/models", tags=["models"])


# ---------------------------------------------------------------------------
# 请求模型（extra="forbid"：拒绝 executable/argv/command/绝对路径等未知字段）
# ---------------------------------------------------------------------------


class RuntimeConfigBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_length: Optional[int] = Field(None, ge=128, le=131072)
    threads: Optional[int] = Field(None, ge=1, le=64)
    gpu_layers: Optional[int] = Field(None, ge=0, le=200)
    parallel: Optional[int] = Field(None, ge=1, le=4)


class ModelRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    family: Optional[str] = Field(None, max_length=64)
    source: Optional[str] = Field(None, max_length=255)
    version: str = Field("1.0", min_length=1, max_length=64)
    storage_ref: str = Field(..., min_length=1, max_length=512, description="受控模型存储目录内的相对路径")
    architecture: Optional[str] = Field(None, max_length=64)
    quantization: Optional[str] = Field(None, max_length=64)
    context_length: Optional[int] = Field(None, ge=128, le=131072)
    expected_sha256: Optional[str] = Field(None, pattern=r"^[a-fA-F0-9]{64}$")
    capabilities: list[str] = Field(default_factory=list, max_length=16)
    project_ref: Optional[str] = Field(None, max_length=128, description="为空表示 GLOBAL 模型库条目")


class ModelUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    family: Optional[str] = Field(None, max_length=64)
    source: Optional[str] = Field(None, max_length=255)


class InstanceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_ref: Optional[str] = Field(None, max_length=64)
    project_ref: Optional[str] = Field(None, max_length=128, description="执行上下文项目；GLOBAL 模型非管理员必须指定")
    runtime_config: Optional[RuntimeConfigBody] = None


class TestRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instance_ref: Optional[str] = Field(None, max_length=64)
    version_ref: Optional[str] = Field(None, max_length=64)
    project_ref: Optional[str] = Field(None, max_length=128)
    test_type: str = Field("chat_completion", max_length=64)
    prompt: str = Field(..., min_length=1, max_length=8000)
    max_tokens: int = Field(64, ge=1, le=2048)
    temperature: float = Field(0.2, ge=0.0, le=2.0)
    system_prompt: Optional[str] = Field(None, max_length=2000)
    capability_key: Optional[str] = Field(None, max_length=64)


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------


def _ctx(db: Session, current_user: Users, request: Request) -> AuthzContext:
    return AuthzContext(db=db, user=current_user, request=request)


def _domain_error(exc: ModelDomainError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail={"code": exc.code, "message": exc.message})


def _internal_project_id(db: Session, project_ref: Optional[str]) -> Optional[str]:
    if not project_ref:
        return None
    row = db.scalar(
        select(TestCampaigns.id).where((TestCampaigns.id == project_ref) | (TestCampaigns.campaign_id == project_ref))
    )
    return row


def _audit(
    request: Request,
    current_user: Users,
    *,
    action: str,
    target_type: str = "model",
    target_ref: Optional[str] = None,
    after: Optional[dict[str, Any]] = None,
    before: Optional[dict[str, Any]] = None,
    result: str = "success",
    risk: str = "low",
    campaign_id: Optional[str] = None,
) -> None:
    try:
        write_audit(
            action=action,
            target_type=target_type,
            target_ref=target_ref,
            actor=current_user,
            before=before,
            after=after,
            result=result,
            risk=risk,
            request=request,
            campaign_id=campaign_id,
        )
    except Exception:  # noqa: BLE001 - 审计失败不影响响应，但由 audit 模块自身记录失败计数
        pass


# ---------------------------------------------------------------------------
# 静态路径：总览 / 扫描 / Runtime / 全局列表（必须早于 /{model_ref}）
# ---------------------------------------------------------------------------


@router.get("/overview")
async def models_overview(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.get_overview(db, ctx)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.post("/scan")
async def models_scan(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        result = model_service.scan_models(db, ctx)
        _audit(
            request,
            current_user,
            action="model.scan",
            target_type="model_storage",
            target_ref=result.get("root_label") or "model_storage",
            after={
                "total_items": len(result.get("items") or []),
                "valid_items": len([i for i in (result.get("items") or []) if i.get("valid")]),
                "duplicate_items": len([i for i in (result.get("items") or []) if i.get("duplicate")]),
                "truncated": bool(result.get("truncated")),
                "skipped_symlinks": int(result.get("skipped_symlinks") or 0),
                "storage_available": bool(result.get("storage_available")),
            },
        )
        return result
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/runtime/status")
async def runtime_status(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.get_runtime_status(db, ctx)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/runtime/capabilities")
async def runtime_capabilities(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.get_runtime_capabilities(db, ctx)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/instances")
async def list_instances(
    request: Request,
    model_ref: Optional[str] = Query(None),
    project_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.list_instances(
            db, ctx, model_ref=model_ref, project_ref=project_id, status=status_filter, limit=limit, offset=offset
        )
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/instances/{instance_ref}")
async def get_instance(
    instance_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.get_instance(db, ctx, instance_ref)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/instances/{instance_ref}/status")
async def instance_status(
    instance_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """实时核实进程身份与健康，不直接信任数据库 status 字段（只读，不回写）。"""
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.health_check_instance(db, ctx, instance_ref, persist=False)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.post("/instances/{instance_ref}/health-check")
async def instance_health_check(
    instance_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        result = model_service.health_check_instance(db, ctx, instance_ref, persist=True)
        _audit(
            request,
            current_user,
            action="model.instance.health_check",
            target_type="model_instance",
            target_ref=instance_ref,
            after={"status": result.get("status"), "effective_status": result.get("effective_status"), "error_code": result.get("error_code")},
            campaign_id=_internal_project_id(db, result.get("project_ref")),
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.instance.health_check",
            target_type="model_instance",
            target_ref=instance_ref,
            after={"error_code": exc.code},
            result="failed",
        )
        raise _domain_error(exc)


@router.post("/instances/{instance_ref}/load")
async def instance_load(
    instance_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        result = model_service.load_instance(db, ctx, instance_ref)
        _audit(
            request,
            current_user,
            action="model.instance.load",
            target_type="model_instance",
            target_ref=instance_ref,
            after={"status": result.get("status"), "model_ref": result.get("model_ref"), "version_ref": result.get("version_ref")},
            campaign_id=_internal_project_id(db, result.get("project_ref")),
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.instance.load",
            target_type="model_instance",
            target_ref=instance_ref,
            after={"error_code": exc.code},
            result="failed",
        )
        raise _domain_error(exc)


@router.post("/instances/{instance_ref}/stop")
async def instance_stop(
    instance_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        result = model_service.stop_instance(db, ctx, instance_ref)
        _audit(
            request,
            current_user,
            action="model.instance.stop",
            target_type="model_instance",
            target_ref=instance_ref,
            after={"status": result.get("status"), "model_ref": result.get("model_ref")},
            campaign_id=_internal_project_id(db, result.get("project_ref")),
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.instance.stop",
            target_type="model_instance",
            target_ref=instance_ref,
            after={"error_code": exc.code},
            result="failed",
        )
        raise _domain_error(exc)


@router.get("/versions")
async def list_all_versions(
    request: Request,
    model_ref: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.list_versions(db, ctx, model_ref=model_ref, limit=limit, offset=offset)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/capabilities")
async def list_capabilities(
    request: Request,
    model_ref: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.list_capabilities(db, ctx, model_ref=model_ref)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/test-runs")
async def list_all_test_runs(
    request: Request,
    model_ref: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.list_test_runs(db, ctx, model_ref=model_ref, limit=limit, offset=offset)
    except ModelDomainError as exc:
        raise _domain_error(exc)


# ---------------------------------------------------------------------------
# 模型库（artifact / version）
# ---------------------------------------------------------------------------


@router.get("")
async def list_models(
    request: Request,
    q: Optional[str] = Query(None, max_length=200),
    project_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.list_models(
            db, ctx, query=q, project_ref=project_id, status=status_filter, limit=limit, offset=offset
        )
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.post("", status_code=status.HTTP_201_CREATED)
async def register_model(
    payload: ModelRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        result = model_service.register_model(db, ctx, payload.model_dump())
        _audit(
            request,
            current_user,
            action="model.register",
            target_type="model",
            target_ref=result.get("model_ref"),
            after={
                "name": result.get("name"),
                "project_ref": result.get("project_ref"),
                "sha256": result.get("sha256"),
                "storage_ref": result.get("storage_ref"),
                "file_size": result.get("file_size"),
                "capabilities_declared": result.get("capabilities_declared"),
            },
            campaign_id=_internal_project_id(db, result.get("project_ref")),
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.register",
            target_type="model",
            after={"error_code": exc.code, "storage_ref": payload.storage_ref, "project_ref": payload.project_ref},
            result="failed",
            campaign_id=_internal_project_id(db, payload.project_ref),
        )
        raise _domain_error(exc)


@router.get("/{model_ref}")
async def get_model(
    model_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.get_model_detail(db, ctx, model_ref)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.patch("/{model_ref}")
async def update_model(
    model_ref: str,
    payload: ModelUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        result = model_service.update_model(db, ctx, model_ref, payload.model_dump(exclude_unset=True))
        _audit(
            request,
            current_user,
            action="model.update",
            target_type="model",
            target_ref=result.get("model_ref"),
            after={"name": result.get("name"), "description": result.get("description"), "family": result.get("family"), "source": result.get("source")},
            campaign_id=_internal_project_id(db, result.get("project_ref")),
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.update",
            target_type="model",
            target_ref=model_ref,
            after={"error_code": exc.code},
            result="failed",
        )
        raise _domain_error(exc)


@router.delete("/{model_ref}")
async def delete_model(
    model_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        result = model_service.delete_model(db, ctx, model_ref)
        _audit(
            request,
            current_user,
            action="model.delete",
            target_type="model",
            target_ref=model_ref,
            after={"deleted": True, "file_removed": False},
            risk="medium",
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.delete",
            target_type="model",
            target_ref=model_ref,
            after={"error_code": exc.code},
            result="failed",
            risk="medium",
        )
        raise _domain_error(exc)


@router.get("/{model_ref}/versions")
async def list_model_versions(
    model_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        detail = model_service.get_model_detail(db, ctx, model_ref)
        return {
            "items": detail.get("versions") or [],
            "total": len(detail.get("versions") or []),
            "model_ref": detail.get("model_ref"),
            "model_name": detail.get("name"),
        }
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.get("/{model_ref}/instances")
async def list_model_instances(
    model_ref: str,
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.list_instances(
            db, ctx, model_ref=model_ref, status=status_filter, limit=limit, offset=offset
        )
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.post("/{model_ref}/instances", status_code=status.HTTP_201_CREATED)
async def create_model_instance(
    model_ref: str,
    payload: InstanceCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        cfg = payload.runtime_config.model_dump(exclude_none=True) if payload.runtime_config is not None else None
        result = model_service.create_instance(
            db,
            ctx,
            model_ref,
            version_ref=payload.version_ref,
            project_ref=payload.project_ref,
            runtime_config=cfg,
        )
        _audit(
            request,
            current_user,
            action="model.instance.create",
            target_type="model_instance",
            target_ref=result.get("instance_ref"),
            after={
                "model_ref": result.get("model_ref"),
                "version_ref": result.get("version_ref"),
                "project_ref": result.get("project_ref"),
                "runtime_config": result.get("runtime_config"),
            },
            campaign_id=_internal_project_id(db, result.get("project_ref")),
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.instance.create",
            target_type="model",
            target_ref=model_ref,
            after={"error_code": exc.code},
            result="failed",
        )
        raise _domain_error(exc)


@router.get("/{model_ref}/test-runs")
async def list_model_test_runs(
    model_ref: str,
    request: Request,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    try:
        return model_service.list_test_runs(db, ctx, model_ref=model_ref, limit=limit, offset=offset)
    except ModelDomainError as exc:
        raise _domain_error(exc)


@router.post("/{model_ref}/test-runs", status_code=status.HTTP_201_CREATED)
async def create_model_test_run(
    model_ref: str,
    payload: TestRunCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = _ctx(db, current_user, request)
    correlation_id = getattr(request.state, "correlation_id", None) or new_ref("TRC")
    try:
        result = model_service.create_test_run(
            db,
            ctx,
            model_ref,
            payload.model_dump(),
            trace_id=correlation_id,
        )
        _audit(
            request,
            current_user,
            action="model.test_run.create",
            target_type="model_test_run",
            target_ref=result.get("test_run_ref"),
            after={
                "model_ref": result.get("model_ref"),
                "version_ref": result.get("version_ref"),
                "instance_ref": result.get("instance_ref"),
                "test_type": result.get("test_type"),
                "status": result.get("status"),
                "latency_ms": result.get("latency_ms"),
                "error_code": result.get("error_code"),
                "capability_key": payload.capability_key,
            },
            result="success" if result.get("status") == "SUCCEEDED" else "failed",
            campaign_id=_internal_project_id(db, result.get("project_ref")),
        )
        return result
    except ModelDomainError as exc:
        _audit(
            request,
            current_user,
            action="model.test_run.create",
            target_type="model",
            target_ref=model_ref,
            after={"error_code": exc.code, "test_type": payload.test_type},
            result="failed",
        )
        raise _domain_error(exc)