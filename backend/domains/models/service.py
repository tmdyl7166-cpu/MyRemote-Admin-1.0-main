"""本地模型中心生命周期服务（TASK-LOCAL-AI-P3-001 / P3A-06）。

职责边界：
- 存储层 `ModelStorageService`：路径/格式/SHA-256/文件状态；
- Runtime 层 `RuntimeAdapter`：进程/健康/推理；
- 本服务：数据库状态流转、权限边界、并发占位、审计由 API 层触发、启动恢复。

安全规则：
- 不信任数据库中的 RUNNING/READY 字段，状态查询/恢复必须实时核验进程身份与健康；
- 模型加载/停止/推理前不暴露系统绝对路径；
- 跨项目/全局资源执行严格按 AuthzContext 项目成员关系与权限码校验；
- 失败时记录安全错误码与安全消息，不写入 prompt/系统路径/认证信息。
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Optional, Sequence

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from backend.core import rbac_catalog as catalog
from backend.core.authz import NOT_FOUND_DETAIL, AuthzContext, _deny_403, _deny_404
from backend.core.config import settings
from backend.domains.models.constants import (
    ACTIVE_INSTANCE_STATUSES,
    CAPABILITY_KEYS,
    INFERENCE_BOUNDS,
    INSTANCE_STATUSES,
    RUNTIME_DEFAULTS,
    RUNTIME_LLAMA_CPP,
    RUNTIME_PARAM_BOUNDS,
    TEST_TYPES,
    derive_unified_state,
)
from backend.domains.models.storage import ModelStorageError, ModelStorageService
from backend.domains.model_runtimes.schemas.runtime_schemas import (
    InferenceRequest,
    RuntimeAdapterError,
    RuntimeStartError,
    RuntimeStopError,
    RuntimeUnavailableError,
)
from backend.db.models import (
    ModelArtifacts,
    ModelCapabilities,
    ModelInstances,
    ModelTestRuns,
    ModelVersions,
    TestCampaigns,
)

_storage_override: Optional[ModelStorageService] = None


class ModelDomainError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def set_storage_service_for_tests(service: Optional[ModelStorageService]) -> None:
    """仅测试注入；生产使用 ModelStorageService.from_settings(settings)。"""
    global _storage_override
    _storage_override = service


def get_model_storage() -> ModelStorageService:
    if _storage_override is not None:
        return _storage_override
    return ModelStorageService.from_settings(settings)


def get_runtime_adapter():
    """每次调用时解析适配器，便于测试替换；生产只返回正式 LlamaCppRuntimeAdapter。"""
    from backend.domains.model_runtimes.registry import get_runtime_adapter as _resolve

    return _resolve()


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value is not None else None


def new_ref(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(6).upper()}"


def _safe_text(value: Any, limit: int = 200) -> str:
    return " ".join(str(value or "").split())[:limit]


def normalize_runtime_config(raw: Optional[dict[str, Any]]) -> dict[str, int]:
    source = dict(raw or {})
    if source is None:
        source = {}
    unknown = sorted(set(source) - set(RUNTIME_PARAM_BOUNDS))
    if unknown:
        raise ModelDomainError("MODEL_RUNTIME_PARAM_INVALID", f"不支持的模型启动参数：{', '.join(unknown)}", 422)
    result: dict[str, int] = {}
    for key, (low, high) in RUNTIME_PARAM_BOUNDS.items():
        value = source.get(key, RUNTIME_DEFAULTS[key])
        if isinstance(value, bool):
            raise ModelDomainError("MODEL_RUNTIME_PARAM_INVALID", f"参数 {key} 必须是整数", 422)
        try:
            int_value = int(value)
        except (TypeError, ValueError) as exc:
            raise ModelDomainError("MODEL_RUNTIME_PARAM_INVALID", f"参数 {key} 必须是整数", 422) from exc
        if int_value < low or int_value > high:
            raise ModelDomainError("MODEL_RUNTIME_PARAM_INVALID", f"参数 {key} 超出允许范围 [{low}, {high}]", 422)
        result[key] = int_value
    return result


def _project_ref_map(db: Session, project_ids: Sequence[Optional[str]]) -> dict[str, dict[str, str]]:
    ids = sorted({pid for pid in project_ids if pid})
    if not ids:
        return {}
    rows = db.execute(
        select(TestCampaigns.id, TestCampaigns.campaign_id, TestCampaigns.name).where(TestCampaigns.id.in_(ids))
    ).all()
    return {row[0]: {"project_ref": row[1], "project_name": row[2]} for row in rows}


def _resolve_artifact(db: Session, model_ref: str) -> ModelArtifacts:
    artifact = db.scalar(select(ModelArtifacts).where(ModelArtifacts.artifact_ref == model_ref))
    if artifact is not None:
        return artifact
    version = db.scalar(select(ModelVersions).where(ModelVersions.version_ref == model_ref))
    if version is not None:
        artifact = db.get(ModelArtifacts, version.artifact_id)
        if artifact is not None:
            return artifact
    raise ModelDomainError("MODEL_NOT_FOUND", "模型不存在或无权访问", 404)


def _resolve_version(db: Session, model_ref: str, version_ref: Optional[str] = None) -> tuple[ModelArtifacts, ModelVersions]:
    version = db.scalar(select(ModelVersions).where(ModelVersions.version_ref == model_ref))
    if version is not None:
        artifact = db.get(ModelArtifacts, version.artifact_id)
        if artifact is None:
            raise ModelDomainError("MODEL_NOT_FOUND", "模型不存在或无权访问", 404)
        if version_ref and version_ref != version.version_ref:
            raise ModelDomainError("MODEL_VERSION_MISMATCH", "指定的模型版本与路径版本不一致", 422)
        return artifact, version
    artifact = _resolve_artifact(db, model_ref)
    versions = db.scalars(
        select(ModelVersions)
        .where(ModelVersions.artifact_id == artifact.id)
        .order_by(ModelVersions.created_at.asc())
    ).all()
    if not versions:
        raise ModelDomainError("MODEL_VERSION_NOT_FOUND", "模型没有可用版本", 404)
    if version_ref:
        matched = next((item for item in versions if item.version_ref == version_ref or item.version == version_ref), None)
        if matched is None:
            raise ModelDomainError("MODEL_VERSION_NOT_FOUND", "模型版本不存在", 404)
        return artifact, matched
    if len(versions) == 1:
        return artifact, versions[0]
    raise ModelDomainError("MODEL_VERSION_REQUIRED", "模型存在多个版本，请指定 version_ref", 422)


def _resolve_instance(db: Session, instance_ref: str) -> ModelInstances:
    instance = db.scalar(select(ModelInstances).where(ModelInstances.instance_ref == instance_ref))
    if instance is None:
        raise ModelDomainError("MODEL_INSTANCE_NOT_FOUND", "模型实例不存在或无权访问", 404)
    return instance


def _artifact_versions(db: Session, artifact_ids: Sequence[str]) -> dict[str, list[ModelVersions]]:
    if not artifact_ids:
        return {}
    rows = db.scalars(
        select(ModelVersions).where(ModelVersions.artifact_id.in_(artifact_ids)).order_by(ModelVersions.created_at.asc())
    ).all()
    mapping: dict[str, list[ModelVersions]] = {aid: [] for aid in artifact_ids}
    for row in rows:
        mapping.setdefault(row.artifact_id, []).append(row)
    return mapping


def _version_capabilities(db: Session, version_ids: Sequence[str]) -> dict[str, list[ModelCapabilities]]:
    if not version_ids:
        return {}
    rows = db.scalars(
        select(ModelCapabilities).where(ModelCapabilities.version_id.in_(version_ids)).order_by(ModelCapabilities.capability_key.asc())
    ).all()
    mapping: dict[str, list[ModelCapabilities]] = {vid: [] for vid in version_ids}
    for row in rows:
        mapping.setdefault(row.version_id, []).append(row)
    return mapping


def _version_instances(db: Session, version_ids: Sequence[str], *, visible_project_ids: Optional[set[str]] = None, only_visible_non_admin: bool = False) -> dict[str, list[ModelInstances]]:
    if not version_ids:
        return {}
    stmt = select(ModelInstances).where(ModelInstances.version_id.in_(version_ids))
    if only_visible_non_admin:
        if not visible_project_ids:
            return {vid: [] for vid in version_ids}
        stmt = stmt.where(ModelInstances.project_id.in_(visible_project_ids))
    rows = db.scalars(stmt.order_by(ModelInstances.created_at.asc())).all()
    mapping: dict[str, list[ModelInstances]] = {vid: [] for vid in version_ids}
    for row in rows:
        mapping.setdefault(row.version_id, []).append(row)
    return mapping


# ---------------------------------------------------------------------------
# 权限与可见性
# ---------------------------------------------------------------------------


def ensure_artifact_readable(ctx: AuthzContext, artifact: ModelArtifacts) -> None:
    if ctx.is_global_admin:
        return
    if artifact.project_id is None:
        ctx.require("model.read", None)
        return
    if artifact.project_id not in (ctx.campaign_ids or set()):
        ctx.audit_denial(permission="model.read", campaign_id=artifact.project_id)
        raise ModelDomainError("MODEL_NOT_FOUND", "模型不存在或无权访问", 404)
    ctx.require("model.read", artifact.project_id)


def require_artifact_manage(ctx: AuthzContext, artifact: ModelArtifacts) -> None:
    if ctx.is_global_admin:
        return
    if artifact.project_id is None:
        ctx.audit_denial(permission="model.manage", campaign_id=None, detail="仅全局管理员可管理 GLOBAL 模型")
        raise _deny_403("仅全局管理员可管理 GLOBAL 模型")
    if artifact.project_id not in (ctx.campaign_ids or set()):
        ctx.audit_denial(permission="model.manage", campaign_id=artifact.project_id)
        raise ModelDomainError("MODEL_NOT_FOUND", "模型不存在或无权访问", 404)
    ctx.require("model.manage", artifact.project_id)


def _resolve_execution_project_id(ctx: AuthzContext, artifact: ModelArtifacts, project_ref: Optional[str]) -> Optional[str]:
    """返回实例/测试执行所属项目 id；GLOBAL 模型可由项目成员在项目上下文执行。"""
    requested_project_id: Optional[str] = None
    if project_ref:
        project = ctx.ensure_project(project_ref, None)
        requested_project_id = project.id
        if artifact.project_id is not None and project.id != artifact.project_id:
            if not ctx.is_global_admin:
                ctx.audit_denial(permission="model.execute", campaign_id=project.id, detail="跨项目访问项目私有模型")
                raise _deny_404()
            raise ModelDomainError("MODEL_PROJECT_MISMATCH", "项目私有模型只能在所属项目执行", 422)
    if artifact.project_id is not None:
        target = artifact.project_id
        if ctx.is_global_admin:
            return target
        if target not in (ctx.campaign_ids or set()):
            ctx.audit_denial(permission="model.execute", campaign_id=target)
            raise _deny_404()
        ctx.require("model.execute", target)
        return target
    # GLOBAL 模型
    if requested_project_id is not None:
        if ctx.is_global_admin:
            return requested_project_id
        if requested_project_id not in (ctx.campaign_ids or set()):
            ctx.audit_denial(permission="model.execute", campaign_id=requested_project_id)
            raise _deny_404()
        ctx.require("model.execute", requested_project_id)
        return requested_project_id
    if ctx.is_global_admin:
        return None
    ctx.audit_denial(permission="model.execute", campaign_id=None, detail="执行全局模型必须指定已授权项目上下文")
    raise _deny_403("执行全局模型需要指定已授权的项目上下文")


def _require_instance_read(ctx: AuthzContext, instance: ModelInstances) -> None:
    if ctx.is_global_admin:
        return
    if instance.project_id is None or instance.project_id not in (ctx.campaign_ids or set()):
        ctx.audit_denial(permission="model.read", campaign_id=instance.project_id)
        raise _deny_404()
    ctx.require("model.read", instance.project_id)


def _require_instance_execute(ctx: AuthzContext, instance: ModelInstances) -> None:
    if ctx.is_global_admin:
        return
    if instance.project_id is None or instance.project_id not in (ctx.campaign_ids or set()):
        ctx.audit_denial(permission="model.execute", campaign_id=instance.project_id)
        raise _deny_404()
    ctx.require("model.execute", instance.project_id)


def _require_test_run_read(ctx: AuthzContext, run: ModelTestRuns) -> None:
    if ctx.is_global_admin:
        return
    if run.project_id is None or run.project_id not in (ctx.campaign_ids or set()):
        ctx.audit_denial(permission="model.read", campaign_id=run.project_id)
        raise _deny_404()
    ctx.require("model.read", run.project_id)


# ---------------------------------------------------------------------------
# 序列化
# ---------------------------------------------------------------------------


def serialize_capability(cap: ModelCapabilities, *, version: Optional[ModelVersions] = None, artifact: Optional[ModelArtifacts] = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "capability_key": cap.capability_key,
        "capability_value": cap.capability_value,
        "verified": bool(cap.verified),
        "verification_ref": cap.verification_ref,
        "created_at": _iso(cap.created_at),
        "updated_at": _iso(cap.updated_at),
    }
    if version is not None:
        data["version_ref"] = version.version_ref
        data["version"] = version.version
    if artifact is not None:
        data["model_ref"] = artifact.artifact_ref
        data["model_name"] = artifact.name
    return data


def serialize_version(version: ModelVersions, capabilities: Optional[list[ModelCapabilities]] = None) -> dict[str, Any]:
    return {
        "version_ref": version.version_ref,
        "version": version.version,
        "format": version.format,
        "storage_ref": version.storage_ref,
        "file_name": PurePosixPath(version.storage_ref).name,
        "file_size": int(version.file_size),
        "sha256": version.sha256,
        "architecture": version.architecture,
        "quantization": version.quantization,
        "context_length": version.context_length,
        "source": version.source,
        "model_metadata": version.model_metadata,
        "status": version.status,
        "file_status": version.file_status,
        "validated_at": _iso(version.validated_at),
        "created_at": _iso(version.created_at),
        "updated_at": _iso(version.updated_at),
        "capabilities": [serialize_capability(cap) for cap in (capabilities or [])],
        "unified_status": derive_unified_state(artifact_status=version.status, version_status=version.status),
    }


def serialize_instance(
    instance: ModelInstances,
    *,
    version: Optional[ModelVersions] = None,
    artifact: Optional[ModelArtifacts] = None,
    project_info: Optional[dict[str, str]] = None,
    live: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "instance_ref": instance.instance_ref,
        "runtime": instance.runtime,
        "host": instance.host,
        "port": instance.port,
        "pid": instance.process_id,
        "status": instance.status,
        "runtime_config": instance.runtime_config,
        "resource_summary": instance.resource_summary,
        "error_code": instance.error_code,
        "error_message": instance.error_message,
        "started_at": _iso(instance.started_at),
        "stopped_at": _iso(instance.stopped_at),
        "last_health_check": _iso(instance.last_health_check),
        "created_at": _iso(instance.created_at),
        "updated_at": _iso(instance.updated_at),
        "project_ref": (project_info or {}).get("project_ref"),
        "project_name": (project_info or {}).get("project_name"),
        "unified_status": derive_unified_state(
            artifact_status=artifact.status if artifact else "REGISTERED",
            version_status=version.status if version else None,
            instance_status=instance.status,
            live_healthy=(live or {}).get("healthy") if live else None,
            live_alive=(live or {}).get("alive") if live else None,
        ),
    }
    if version is not None:
        data["version_ref"] = version.version_ref
        data["version"] = version.version
        data["version_status"] = version.status
    if artifact is not None:
        data["model_ref"] = artifact.artifact_ref
        data["model_name"] = artifact.name
    if live is not None:
        data["live"] = live
    return data


def serialize_test_run(
    run: ModelTestRuns,
    *,
    version: Optional[ModelVersions] = None,
    artifact: Optional[ModelArtifacts] = None,
    instance: Optional[ModelInstances] = None,
    project_info: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    return {
        "test_run_ref": run.test_run_ref,
        "trace_id": run.trace_id,
        "test_type": run.test_type,
        "status": run.status,
        "latency_ms": run.latency_ms,
        "first_token_latency_ms": run.first_token_latency_ms,
        "tokens_per_second": run.tokens_per_second,
        "prompt_tokens": run.prompt_tokens,
        "completion_tokens": run.completion_tokens,
        "memory_usage": run.memory_usage,
        "result_summary": run.result_summary,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "evidence_ref": run.evidence_ref,
        "created_at": _iso(run.created_at),
        "started_at": _iso(run.started_at),
        "finished_at": _iso(run.finished_at),
        "project_ref": (project_info or {}).get("project_ref"),
        "project_name": (project_info or {}).get("project_name"),
        "model_ref": artifact.artifact_ref if artifact else None,
        "model_name": artifact.name if artifact else None,
        "version_ref": version.version_ref if version else None,
        "version": version.version if version else None,
        "instance_ref": instance.instance_ref if instance else None,
    }


def serialize_artifact(
    artifact: ModelArtifacts,
    versions: Sequence[ModelVersions],
    capabilities_by_version: Optional[dict[str, list[ModelCapabilities]]] = None,
    *,
    project_info: Optional[dict[str, str]] = None,
    include_versions: bool = True,
    instances_by_version: Optional[dict[str, list[ModelInstances]]] = None,
) -> dict[str, Any]:
    caps_map = capabilities_by_version or {}
    ordered = list(versions)
    latest = ordered[-1] if ordered else None
    caps_by_vid = {v.version_ref: [serialize_capability(c) for c in caps_map.get(v.id, [])] for v in ordered}
    versions_payload = []
    for version in ordered:
        item = serialize_version(version, caps_map.get(version.id, []))
        if instances_by_version is not None:
            item["instance_count"] = len(instances_by_version.get(version.id, []))
        versions_payload.append(item)
    latest_payload = None
    if latest is not None:
        latest_payload = serialize_version(latest, caps_map.get(latest.id, []))
    return {
        "model_ref": artifact.artifact_ref,
        "artifact_ref": artifact.artifact_ref,
        "name": artifact.name,
        "description": artifact.description,
        "family": artifact.family,
        "source": artifact.source,
        "format": artifact.format,
        "status": artifact.status,
        "project_ref": (project_info or {}).get("project_ref"),
        "project_name": (project_info or {}).get("project_name"),
        "created_at": _iso(artifact.created_at),
        "updated_at": _iso(artifact.updated_at),
        "version_count": len(ordered),
        "latest_version": latest_payload,
        "versions": versions_payload if include_versions else [],
        "can_load": bool(latest and latest.status == "AVAILABLE" and latest.file_status == "VALID"),
        "file_status": latest.file_status if latest else "MISSING",
        "quantization": latest.quantization if latest else None,
        "context_length": latest.context_length if latest else None,
        "file_size": int(latest.file_size) if latest else 0,
        "sha256": latest.sha256 if latest else None,
        "storage_ref": latest.storage_ref if latest else None,
        "capabilities_declared": sum(len(caps_map.get(v.id, [])) for v in ordered),
        "capabilities_verified": sum(
            1 for v in ordered for c in caps_map.get(v.id, []) if bool(c.verified)
        ),
        "unified_status": derive_unified_state(
            artifact_status=artifact.status,
            version_status=latest.status if latest else None,
        ),
    }


# ---------------------------------------------------------------------------
# 查询
# ---------------------------------------------------------------------------


def _visibility_artifact_filter(ctx: AuthzContext, stmt):
    if ctx.is_global_admin:
        return stmt
    memberships = ctx.campaign_ids or set()
    if memberships:
        return stmt.where(or_(ModelArtifacts.project_id.is_(None), ModelArtifacts.project_id.in_(memberships)))
    return stmt.where(ModelArtifacts.project_id.is_(None))


def list_models(
    db: Session,
    ctx: AuthzContext,
    *,
    query: Optional[str] = None,
    project_ref: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    ctx.require("model.read", None)
    stmt = _visibility_artifact_filter(ctx, select(ModelArtifacts))
    if project_ref:
        project = ctx.ensure_project(project_ref, "model.read")
        stmt = stmt.where(ModelArtifacts.project_id == project.id)
    if status:
        stmt = stmt.where(ModelArtifacts.status == status)
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(or_(ModelArtifacts.name.ilike(pattern), ModelArtifacts.artifact_ref.ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    artifacts = db.scalars(
        stmt.order_by(ModelArtifacts.created_at.desc()).limit(max(1, min(limit, 200))).offset(max(0, offset))
    ).all()
    ids = [a.id for a in artifacts]
    versions_map = _artifact_versions(db, ids)
    all_versions = [v for vs in versions_map.values() for v in vs]
    caps_map = _version_capabilities(db, [v.id for v in all_versions])
    project_infos = _project_ref_map(db, [a.project_id for a in artifacts])
    items = [
        serialize_artifact(
            a,
            versions_map.get(a.id, []),
            caps_map,
            project_info=project_infos.get(a.project_id) if a.project_id else None,
            include_versions=False,
        )
        for a in artifacts
    ]
    return {"items": items, "total": int(total), "limit": max(1, min(limit, 200)), "offset": max(0, offset)}


def get_model_detail(db: Session, ctx: AuthzContext, model_ref: str) -> dict[str, Any]:
    ctx.require("model.read", None)
    artifact = _resolve_artifact(db, model_ref)
    ensure_artifact_readable(ctx, artifact)
    versions = _artifact_versions(db, [artifact.id]).get(artifact.id, [])
    version_ids = [v.id for v in versions]
    caps_map = _version_capabilities(db, version_ids)
    instances_map = _version_instances(
        db,
        version_ids,
        visible_project_ids=ctx.campaign_ids or set(),
        only_visible_non_admin=not ctx.is_global_admin,
    )
    project_infos = _project_ref_map(db, [artifact.project_id] + [i.project_id for vs in instances_map.values() for i in vs])
    payload = serialize_artifact(
        artifact,
        versions,
        caps_map,
        project_info=project_infos.get(artifact.project_id) if artifact.project_id else None,
        include_versions=True,
        instances_by_version=instances_map,
    )
    payload["instances"] = [
        serialize_instance(
            inst,
            version=next((v for v in versions if v.id == inst.version_id), None),
            artifact=artifact,
            project_info=project_infos.get(inst.project_id) if inst.project_id else None,
        )
        for vs in instances_map.values()
        for inst in vs
    ]
    return payload


def list_versions(db: Session, ctx: AuthzContext, *, model_ref: Optional[str] = None, limit: int = 200, offset: int = 0) -> dict[str, Any]:
    ctx.require("model.read", None)
    if model_ref:
        artifact = _resolve_artifact(db, model_ref)
        ensure_artifact_readable(ctx, artifact)
        versions = _artifact_versions(db, [artifact.id]).get(artifact.id, [])
        artifact_map = {artifact.id: artifact}
    else:
        stmt = _visibility_artifact_filter(ctx, select(ModelArtifacts))
        artifacts = db.scalars(stmt.order_by(ModelArtifacts.created_at.desc())).all()
        artifact_map = {a.id: a for a in artifacts}
        versions = [v for vs in _artifact_versions(db, list(artifact_map)).values() for v in vs]
    versions.sort(key=lambda v: v.created_at, reverse=True)
    total = len(versions)
    page = versions[max(0, offset): max(0, offset) + max(1, min(limit, 500))]
    caps_map = _version_capabilities(db, [v.id for v in page])
    items = []
    for version in page:
        artifact = artifact_map.get(version.artifact_id)
        item = serialize_version(version, caps_map.get(version.id, []))
        item["model_ref"] = artifact.artifact_ref if artifact else None
        item["model_name"] = artifact.name if artifact else None
        items.append(item)
    return {"items": items, "total": total, "limit": max(1, min(limit, 500)), "offset": max(0, offset)}


def scan_models(db: Session, ctx: AuthzContext) -> dict[str, Any]:
    ctx.require("model.manage", None)
    versions = db.scalars(select(ModelVersions).order_by(ModelVersions.created_at.desc())).all()
    artifact_by_id = {
        a.id: a for a in db.scalars(select(ModelArtifacts).where(ModelArtifacts.id.in_([v.artifact_id for v in versions]))).all()
    } if versions else {}
    known: dict[str, dict[str, Any]] = {}
    for version in versions:
        known.setdefault(
            version.sha256,
            {
                "artifact_ref": artifact_by_id.get(version.artifact_id).artifact_ref if artifact_by_id.get(version.artifact_id) else None,
                "version_ref": version.version_ref,
                "storage_ref": version.storage_ref,
            },
        )
    storage = get_model_storage()
    result = storage.scan(known_hashes=known)
    result["known_registered_hashes"] = len(known)
    return result


def register_model(db: Session, ctx: AuthzContext, payload: dict[str, Any]) -> dict[str, Any]:
    project_ref = payload.get("project_ref") or payload.get("project_id")
    project_id: Optional[str] = None
    if project_ref:
        project = ctx.ensure_project(project_ref, "model.manage")
        project_id = project.id
    else:
        if not ctx.is_global_admin:
            ctx.audit_denial(permission="model.manage", detail="仅全局管理员可登记 GLOBAL 模型")
            raise _deny_403("仅全局管理员可登记 GLOBAL 模型")
        ctx.require("model.manage", None)

    name = _safe_text(payload.get("name"), 200)
    if not name:
        raise ModelDomainError("MODEL_NAME_INVALID", "模型名称不能为空", 422)
    version_label = _safe_text(payload.get("version") or "1.0", 64)
    if not version_label:
        raise ModelDomainError("MODEL_VERSION_INVALID", "模型版本不能为空", 422)
    description = payload.get("description")
    if description is not None:
        description = str(description)[:4000]
    source = payload.get("source")
    if source is not None:
        source = _safe_text(source, 255)
    architecture = payload.get("architecture")
    if architecture is not None:
        architecture = _safe_text(architecture, 64)
    quantization = payload.get("quantization")
    if quantization is not None:
        quantization = _safe_text(quantization, 64)
    family = payload.get("family")
    if family is not None:
        family = _safe_text(family, 64)
    context_length = payload.get("context_length")
    if context_length is not None:
        if isinstance(context_length, bool):
            raise ModelDomainError("MODEL_CONTEXT_INVALID", "context_length 必须是整数", 422)
        try:
            context_length = int(context_length)
        except (TypeError, ValueError) as exc:
            raise ModelDomainError("MODEL_CONTEXT_INVALID", "context_length 必须是整数", 422) from exc
        low, high = RUNTIME_PARAM_BOUNDS["context_length"]
        if context_length < low or context_length > high:
            raise ModelDomainError("MODEL_CONTEXT_INVALID", f"context_length 超出范围 [{low}, {high}]", 422)

    declared_caps: list[str] = []
    for key in payload.get("capabilities") or []:
        key_norm = str(key).strip()
        if key_norm not in CAPABILITY_KEYS:
            raise ModelDomainError("MODEL_CAPABILITY_INVALID", f"不支持的模型能力标识：{key_norm}", 422)
        if key_norm not in declared_caps:
            declared_caps.append(key_norm)

    storage = get_model_storage()
    try:
        info = storage.describe_file(payload.get("storage_ref", ""), expected_sha256=payload.get("expected_sha256"))
    except ModelStorageError as exc:
        raise ModelDomainError(exc.code, exc.message, exc.http_status) from exc

    existing = db.scalar(select(ModelVersions).where(ModelVersions.sha256 == info.sha256))
    if existing is not None:
        raise ModelDomainError(
            "MODEL_DUPLICATE",
            "相同 SHA-256 的模型文件已登记，请勿重复登记",
            409,
        )

    now = _utcnow()
    artifact = ModelArtifacts(
        artifact_ref=new_ref("MDL"),
        name=name,
        description=description,
        family=family,
        source=source,
        format="GGUF",
        project_id=project_id,
        status="REGISTERED",
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(artifact)
    db.flush()
    version = ModelVersions(
        version_ref=new_ref("MDV"),
        artifact_id=artifact.id,
        version=version_label,
        format=info.format,
        storage_ref=info.storage_ref,
        file_size=info.file_size,
        sha256=info.sha256,
        architecture=architecture,
        quantization=quantization,
        context_length=context_length,
        source=source,
        model_metadata={
            "format_version": info.format_version,
            "tensor_count": info.tensor_count,
            "metadata_count": info.metadata_count,
            "file_name": info.file_name,
        },
        status="AVAILABLE",
        file_status="VALID",
        validated_at=now,
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(version)
    db.flush()
    for key in declared_caps:
        db.add(
            ModelCapabilities(
                version_id=version.id,
                capability_key=key,
                capability_value={"declared": True},
                verified=False,
                verification_ref=None,
                created_at=now,
                updated_at=now,
            )
        )
    db.commit()
    db.refresh(artifact)
    db.refresh(version)
    return get_model_detail(db, ctx, artifact.artifact_ref)


def update_model(db: Session, ctx: AuthzContext, model_ref: str, payload: dict[str, Any]) -> dict[str, Any]:
    artifact = _resolve_artifact(db, model_ref)
    require_artifact_manage(ctx, artifact)
    changed = False
    for field, limit in (("name", 200), ("description", 4000), ("family", 64), ("source", 255)):
        if field in payload and payload[field] is not None:
            value = str(payload[field])[:limit]
            if field == "name":
                value = _safe_text(value, limit)
                if not value:
                    raise ModelDomainError("MODEL_NAME_INVALID", "模型名称不能为空", 422)
            else:
                value = " ".join(value.split())[:limit] if field != "description" else value.strip()[:limit]
            setattr(artifact, field, value)
            changed = True
    if changed:
        artifact.updated_at = _utcnow()
        db.commit()
    return get_model_detail(db, ctx, artifact.artifact_ref)


def delete_model(db: Session, ctx: AuthzContext, model_ref: str) -> dict[str, Any]:
    artifact = _resolve_artifact(db, model_ref)
    require_artifact_manage(ctx, artifact)
    artifact_ref = artifact.artifact_ref
    versions = _artifact_versions(db, [artifact.id]).get(artifact.id, [])
    version_ids = [v.id for v in versions]
    if version_ids:
        instance_count = db.scalar(select(func.count()).select_from(ModelInstances).where(ModelInstances.version_id.in_(version_ids))) or 0
        if instance_count > 0:
            active = db.scalar(
                select(func.count()).select_from(ModelInstances).where(
                    ModelInstances.version_id.in_(version_ids),
                    ModelInstances.status.in_(ACTIVE_INSTANCE_STATUSES),
                )
            ) or 0
            code = "MODEL_IN_USE" if active else "MODEL_HAS_INSTANCES"
            raise ModelDomainError(code, "模型存在运行中/历史模型实例引用，禁止注销；模型文件不会被删除", 409)
        test_run_count = db.scalar(select(func.count()).select_from(ModelTestRuns).where(ModelTestRuns.version_id.in_(version_ids))) or 0
        if test_run_count > 0:
            raise ModelDomainError("MODEL_HAS_TEST_RUNS", "模型存在测试记录引用，禁止注销以保留历史证据", 409)
        db.execute(ModelCapabilities.__table__.delete().where(ModelCapabilities.version_id.in_(version_ids)))
        db.execute(ModelVersions.__table__.delete().where(ModelVersions.artifact_id == artifact.id))
    db.execute(ModelArtifacts.__table__.delete().where(ModelArtifacts.id == artifact.id))
    db.commit()
    return {"deleted": True, "model_ref": artifact_ref, "file_removed": False}


# ---------------------------------------------------------------------------
# 实例生命周期
# ---------------------------------------------------------------------------


def list_instances(
    db: Session,
    ctx: AuthzContext,
    *,
    model_ref: Optional[str] = None,
    project_ref: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
) -> dict[str, Any]:
    ctx.require("model.read", None)
    version_filter_ids: Optional[list[str]] = None
    if model_ref:
        artifact = _resolve_artifact(db, model_ref)
        ensure_artifact_readable(ctx, artifact)
        version_filter_ids = [v.id for v in _artifact_versions(db, [artifact.id]).get(artifact.id, [])]
    stmt = select(ModelInstances)
    if version_filter_ids is not None:
        if not version_filter_ids:
            return {"items": [], "total": 0, "limit": limit, "offset": offset}
        stmt = stmt.where(ModelInstances.version_id.in_(version_filter_ids))
    if not ctx.is_global_admin:
        memberships = ctx.campaign_ids or set()
        if not memberships:
            return {"items": [], "total": 0, "limit": max(1, min(limit, 500)), "offset": max(0, offset)}
        stmt = stmt.where(ModelInstances.project_id.in_(memberships))
    if project_ref:
        project = ctx.ensure_project(project_ref, "model.read")
        stmt = stmt.where(ModelInstances.project_id == project.id)
    if status:
        stmt = stmt.where(ModelInstances.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    instances = db.scalars(
        stmt.order_by(ModelInstances.created_at.desc()).limit(max(1, min(limit, 500))).offset(max(0, offset))
    ).all()
    version_ids = sorted({i.version_id for i in instances})
    versions = {v.id: v for v in db.scalars(select(ModelVersions).where(ModelVersions.id.in_(version_ids))).all()} if version_ids else {}
    artifact_ids = sorted({v.artifact_id for v in versions.values()})
    artifacts = {a.id: a for a in db.scalars(select(ModelArtifacts).where(ModelArtifacts.id.in_(artifact_ids))).all()} if artifact_ids else {}
    project_infos = _project_ref_map(db, [i.project_id for i in instances])
    items = []
    for inst in instances:
        version = versions.get(inst.version_id)
        artifact = artifacts.get(version.artifact_id) if version else None
        items.append(
            serialize_instance(
                inst,
                version=version,
                artifact=artifact,
                project_info=project_infos.get(inst.project_id) if inst.project_id else None,
            )
        )
    return {"items": items, "total": int(total), "limit": max(1, min(limit, 500)), "offset": max(0, offset)}


def get_instance(db: Session, ctx: AuthzContext, instance_ref: str) -> dict[str, Any]:
    ctx.require("model.read", None)
    instance = _resolve_instance(db, instance_ref)
    _require_instance_read(ctx, instance)
    version = db.get(ModelVersions, instance.version_id)
    artifact = db.get(ModelArtifacts, version.artifact_id) if version else None
    project_infos = _project_ref_map(db, [instance.project_id])
    return serialize_instance(
        instance,
        version=version,
        artifact=artifact,
        project_info=project_infos.get(instance.project_id) if instance.project_id else None,
    )


def create_instance(
    db: Session,
    ctx: AuthzContext,
    model_ref: str,
    *,
    version_ref: Optional[str] = None,
    project_ref: Optional[str] = None,
    runtime_config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    ctx.require("model.read", None)
    artifact, version = _resolve_version(db, model_ref, version_ref)
    target_project_id = _resolve_execution_project_id(ctx, artifact, project_ref)
    if artifact.status == "RETIRED":
        raise ModelDomainError("MODEL_RETIRED", "模型已注销，不能创建实例", 409)
    if version.status != "AVAILABLE" or version.file_status != "VALID":
        raise ModelDomainError("MODEL_VERSION_UNAVAILABLE", "模型版本文件未处于可用状态", 409)
    cfg = normalize_runtime_config(runtime_config)
    now = _utcnow()
    instance = ModelInstances(
        instance_ref=new_ref("MDI"),
        version_id=version.id,
        project_id=target_project_id,
        runtime=RUNTIME_LLAMA_CPP,
        status="STOPPED",
        runtime_config=cfg,
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(instance)
    db.commit()
    db.refresh(instance)
    project_infos = _project_ref_map(db, [instance.project_id])
    return serialize_instance(
        instance,
        version=version,
        artifact=artifact,
        project_info=project_infos.get(instance.project_id) if instance.project_id else None,
    )


def _mark_instance_version_unavailable(db: Session, instance: ModelInstances, version: ModelVersions, artifact: ModelArtifacts, error: ModelStorageError) -> None:
    now = _utcnow()
    file_status = get_model_storage().classify_error_code(error)
    version.file_status = file_status
    version.status = "UNAVAILABLE" if file_status == "MISSING" else "ERROR"
    version.updated_at = now
    artifact.status = "UNAVAILABLE" if file_status == "MISSING" else "ERROR"
    artifact.updated_at = now
    instance.status = "FAILED"
    instance.error_code = error.code
    instance.error_message = error.message[:500]
    instance.updated_at = now
    db.commit()


def load_instance(db: Session, ctx: AuthzContext, instance_ref: str) -> dict[str, Any]:
    ctx.require("model.read", None)
    instance = _resolve_instance(db, instance_ref)
    _require_instance_execute(ctx, instance)
    if instance.status in ("LOADING", "READY"):
        raise ModelDomainError("INSTANCE_ALREADY_ACTIVE", "模型实例正在加载或已就绪，拒绝重复请求", 409)
    if instance.status == "STOPPING":
        raise ModelDomainError("INSTANCE_STOPPING", "模型实例正在停止，请稍后重试", 409)
    now = _utcnow()
    claimed = db.execute(
        update(ModelInstances)
        .where(
            ModelInstances.id == instance.id,
            ModelInstances.status.in_(("STOPPED", "FAILED")),
        )
        .values(
            status="LOADING",
            error_code=None,
            error_message=None,
            stopped_at=None,
            updated_at=now,
        )
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise ModelDomainError("INSTANCE_STATE_CONFLICT", "模型实例状态已变化，加载请求被拒绝", 409)
    db.commit()
    db.refresh(instance)

    version = db.get(ModelVersions, instance.version_id)
    artifact = db.get(ModelArtifacts, version.artifact_id) if version else None
    if version is None or artifact is None:
        instance.status = "FAILED"
        instance.error_code = "MODEL_VERSION_NOT_FOUND"
        instance.error_message = "模型版本记录不存在"
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError("MODEL_VERSION_NOT_FOUND", "模型版本记录不存在", 409)
    if artifact.status == "RETIRED":
        instance.status = "FAILED"
        instance.error_code = "MODEL_RETIRED"
        instance.error_message = "模型已注销，不能加载"
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError("MODEL_RETIRED", "模型已注销，不能加载", 409)

    storage = get_model_storage()
    try:
        model_path = storage.resolve_for_runtime(
            version.storage_ref,
            expected_sha256=version.sha256,
            expected_size=version.file_size,
        )
    except ModelStorageError as exc:
        _mark_instance_version_unavailable(db, instance, version, artifact, exc)
        raise ModelDomainError(exc.code, exc.message, 409) from exc

    adapter = get_runtime_adapter()
    try:
        started = adapter.start_instance(instance.instance_ref, model_path, dict(instance.runtime_config or {}))
    except RuntimeUnavailableError as exc:
        instance.status = "FAILED"
        instance.error_code = exc.code
        instance.error_message = _safe_text(exc.message, 500)
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError(exc.code, exc.message, 503) from exc
    except RuntimeStartError as exc:
        instance.status = "FAILED"
        instance.error_code = exc.code
        instance.error_message = _safe_text(exc.message, 500)
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError(exc.code, exc.message, 409) from exc
    except RuntimeAdapterError as exc:
        instance.status = "FAILED"
        instance.error_code = exc.code
        instance.error_message = _safe_text(exc.message, 500)
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError(exc.code, exc.message, 409) from exc
    except Exception as exc:  # noqa: BLE001
        instance.status = "FAILED"
        instance.error_code = "MODEL_LOAD_FAILED"
        instance.error_message = "模型加载失败"
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError("MODEL_LOAD_FAILED", "模型加载失败", 500) from exc

    now = _utcnow()
    instance.host = started.host
    instance.port = int(started.port)
    instance.process_id = int(started.pid)
    instance.process_identity = started.process_identity
    instance.status = "READY"
    instance.started_at = now
    instance.stopped_at = None
    instance.last_health_check = now
    instance.error_code = None
    instance.error_message = None
    instance.updated_at = now
    instance.resource_summary = adapter.collect_metrics(instance.process_id, instance.process_identity).to_dict()
    db.commit()
    db.refresh(instance)
    project_infos = _project_ref_map(db, [instance.project_id])
    return serialize_instance(
        instance,
        version=version,
        artifact=artifact,
        project_info=project_infos.get(instance.project_id) if instance.project_id else None,
    )


def _live_check(instance: ModelInstances) -> dict[str, Any]:
    if not instance.process_id:
        return {"alive": False, "identity_matches": False, "healthy": False, "detail": "实例未记录进程 PID", "error_code": "PROCESS_EXITED"}
    adapter = get_runtime_adapter()
    inspection = adapter.inspect_process(instance.process_id, instance.process_identity)
    if not inspection.alive:
        return {
            "alive": False,
            "identity_matches": False,
            "healthy": False,
            "detail": "模型进程已退出",
            "error_code": "PROCESS_EXITED",
        }
    if not inspection.identity_matches:
        return {
            "alive": True,
            "identity_matches": False,
            "healthy": False,
            "detail": "进程身份令牌不匹配，无法确认该进程属于本实例",
            "error_code": "PID_IDENTITY_MISMATCH",
        }
    health = adapter.health_check(instance.host or settings.MODEL_RUNTIME_HOST, int(instance.port or 0), instance.process_id, instance.process_identity)
    metrics = adapter.collect_metrics(instance.process_id, instance.process_identity).to_dict()
    return {
        "alive": True,
        "identity_matches": True,
        "healthy": bool(health.healthy),
        "detail": health.detail,
        "error_code": health.error_code,
        "status_code": health.status_code,
        "health_latency_ms": health.latency_ms,
        "metrics": metrics,
    }


def _compute_live_state(instance: ModelInstances, live_result: dict[str, Any]) -> dict[str, Any]:
    """根据实时核验结果计算应落库字段；不直接修改 ORM 对象（只读查询不写库）。"""
    now = _utcnow()
    original_status = instance.status
    changes: dict[str, Any] = {}
    if original_status in ("STOPPED", "FAILED") and not instance.process_id:
        return changes
    if not live_result.get("alive"):
        new_status = "STOPPED" if original_status == "STOPPING" else "FAILED"
        changes.update(
            {
                "status": new_status,
                "error_code": None if new_status == "STOPPED" else "PROCESS_EXITED",
                "error_message": None if new_status == "STOPPED" else "模型进程已退出",
                "stopped_at": now if new_status == "STOPPED" else instance.stopped_at,
                "process_id": None,
                "process_identity": None,
                "port": None,
                "last_health_check": now,
                "updated_at": now,
            }
        )
    elif not live_result.get("identity_matches"):
        changes.update(
            {
                "status": "FAILED",
                "error_code": "PID_IDENTITY_MISMATCH",
                "error_message": "进程身份令牌不匹配，已拒绝操作且不终止该进程",
                "process_id": None,
                "process_identity": None,
                "port": None,
                "last_health_check": now,
                "updated_at": now,
            }
        )
    else:
        healthy = bool(live_result.get("healthy"))
        changes.update(
            {
                "status": "READY" if healthy else "UNHEALTHY",
                "error_code": None if healthy else (live_result.get("error_code") or "HEALTH_CHECK_FAILED"),
                "error_message": None if healthy else _safe_text(live_result.get("detail"), 500),
                "last_health_check": now,
                "updated_at": now,
            }
        )
        if isinstance(live_result.get("metrics"), dict):
            changes["resource_summary"] = live_result["metrics"]
    return changes


def _refresh_instance_state(db: Session, instance: ModelInstances, *, live: Optional[dict[str, Any]] = None, persist: bool = True) -> dict[str, Any]:
    """根据真实进程/健康结果核实状态；严禁只凭 DB 状态判定运行。persist=True 时才回写数据库。"""
    live_result = live if live is not None else _live_check(instance)
    if persist:
        changes = _compute_live_state(instance, live_result)
        for key, value in changes.items():
            setattr(instance, key, value)
        if changes:
            db.commit()
            db.refresh(instance)
    return live_result


def health_check_instance(db: Session, ctx: AuthzContext, instance_ref: str, *, persist: bool = True) -> dict[str, Any]:
    """POST health-check（persist=True）或 GET status（persist=False）共用逻辑。"""
    ctx.require("model.read", None)
    instance = _resolve_instance(db, instance_ref)
    if persist:
        _require_instance_execute(ctx, instance)
    else:
        _require_instance_read(ctx, instance)
    live = _live_check(instance)
    if persist:
        _refresh_instance_state(db, instance, live=live, persist=True)
        effective_status = instance.status
    else:
        changes = _compute_live_state(instance, live)
        effective_status = changes.get("status", instance.status)
    version = db.get(ModelVersions, instance.version_id)
    artifact = db.get(ModelArtifacts, version.artifact_id) if version else None
    project_infos = _project_ref_map(db, [instance.project_id])
    live_payload = {
        "alive": bool(live.get("alive")),
        "identity_matches": bool(live.get("identity_matches")),
        "healthy": bool(live.get("healthy")),
        "detail": live.get("detail"),
        "error_code": live.get("error_code"),
        "metrics": live.get("metrics"),
        "checked_at": _iso(_utcnow()),
    }
    if live_payload["alive"] and live_payload["identity_matches"] and live_payload["healthy"]:
        live_status = "RUNNING"
    elif live_payload["alive"] and live_payload["identity_matches"]:
        live_status = "UNHEALTHY"
    elif live_payload["alive"]:
        live_status = "FAILED"
    else:
        live_status = "STOPPED"
    payload = serialize_instance(
        instance,
        version=version,
        artifact=artifact,
        project_info=project_infos.get(instance.project_id) if instance.project_id else None,
        live=live_payload,
    )
    payload["effective_status"] = effective_status
    payload["live_status"] = live_status
    if not persist and effective_status != instance.status:
        payload["effective_error_code"] = live.get("error_code")
        payload["needs_attention"] = True
    return payload


def stop_instance(db: Session, ctx: AuthzContext, instance_ref: str) -> dict[str, Any]:
    ctx.require("model.read", None)
    instance = _resolve_instance(db, instance_ref)
    _require_instance_execute(ctx, instance)
    if instance.status == "STOPPED" or (instance.status == "FAILED" and not instance.process_id):
        version = db.get(ModelVersions, instance.version_id)
        artifact = db.get(ModelArtifacts, version.artifact_id) if version else None
        project_infos = _project_ref_map(db, [instance.project_id])
        return serialize_instance(
            instance,
            version=version,
            artifact=artifact,
            project_info=project_infos.get(instance.project_id) if instance.project_id else None,
        )
    now = _utcnow()
    claimed = db.execute(
        update(ModelInstances)
        .where(
            ModelInstances.id == instance.id,
            ModelInstances.status.in_(("LOADING", "READY", "UNHEALTHY", "STOPPING")),
        )
        .values(status="STOPPING", updated_at=now)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise ModelDomainError("INSTANCE_STATE_CONFLICT", "模型实例状态已变化，停止请求被拒绝", 409)
    db.commit()
    db.refresh(instance)
    pid = instance.process_id
    identity = instance.process_identity
    adapter = get_runtime_adapter()
    try:
        result = adapter.stop_instance(instance.instance_ref, pid, identity)
    except RuntimeStopError as exc:
        instance.status = "FAILED"
        instance.error_code = exc.code
        instance.error_message = _safe_text(exc.message, 500)
        if exc.code == "PID_IDENTITY_MISMATCH":
            instance.process_id = None
            instance.process_identity = None
            instance.port = None
        else:
            instance.status = "UNHEALTHY" if exc.code == "STOP_TIMEOUT" else "FAILED"
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError(exc.code, exc.message, 409) from exc
    except Exception as exc:  # noqa: BLE001
        instance.status = "FAILED"
        instance.error_code = "STOP_FAILED"
        instance.error_message = "停止模型实例失败"
        instance.updated_at = _utcnow()
        db.commit()
        raise ModelDomainError("STOP_FAILED", "停止模型实例失败", 500) from exc
    now = _utcnow()
    instance.status = "STOPPED"
    instance.process_id = None
    instance.process_identity = None
    instance.port = None
    instance.stopped_at = now
    instance.last_health_check = now
    instance.error_code = None
    instance.error_message = None
    instance.resource_summary = None
    instance.updated_at = now
    db.commit()
    db.refresh(instance)
    version = db.get(ModelVersions, instance.version_id)
    artifact = db.get(ModelArtifacts, version.artifact_id) if version else None
    project_infos = _project_ref_map(db, [instance.project_id])
    payload = serialize_instance(
        instance,
        version=version,
        artifact=artifact,
        project_info=project_infos.get(instance.project_id) if instance.project_id else None,
    )
    payload["stop_result"] = {
        "stopped": bool(result.stopped),
        "forced": bool(result.forced),
        "already_exited": bool(result.already_exited),
        "exit_code": result.exit_code,
        "detail": result.detail,
    }
    return payload


def reconcile_instances_on_startup(db: Session) -> dict[str, Any]:
    """后端启动恢复：对处于活动态的实例逐条实时核验；不凭 DB 状态假定存活，不误杀其他进程。"""
    instances = db.scalars(
        select(ModelInstances).where(ModelInstances.status.in_(ACTIVE_INSTANCE_STATUSES))
    ).all()
    checked = 0
    changed = 0
    errors: list[str] = []
    for instance in instances:
        checked += 1
        old_status = instance.status
        try:
            live = _live_check(instance)
            _refresh_instance_state(db, instance, live=live, persist=True)
            if instance.status != old_status:
                changed += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            errors.append(f"{instance.instance_ref}:{type(exc).__name__}")
    return {"checked": checked, "changed": changed, "errors": errors}


# ---------------------------------------------------------------------------
# 测试记录
# ---------------------------------------------------------------------------


def create_test_run(
    db: Session,
    ctx: AuthzContext,
    model_ref: str,
    payload: dict[str, Any],
    *,
    trace_id: Optional[str] = None,
) -> dict[str, Any]:
    ctx.require("model.read", None)
    artifact, version = _resolve_version(db, model_ref, payload.get("version_ref"))
    ensure_artifact_readable(ctx, artifact)
    test_type = str(payload.get("test_type") or "chat_completion")
    if test_type not in TEST_TYPES:
        raise ModelDomainError("MODEL_TEST_TYPE_UNSUPPORTED", "不支持的模型测试类型", 422)
    prompt = str(payload.get("prompt") or "").strip()
    if len(prompt) < INFERENCE_BOUNDS["prompt_min_chars"] or len(prompt) > INFERENCE_BOUNDS["prompt_max_chars"]:
        raise ModelDomainError("MODEL_TEST_PROMPT_INVALID", "测试提示长度超出允许范围", 422)
    try:
        max_tokens = int(payload.get("max_tokens", 64))
        temperature = float(payload.get("temperature", 0.2))
    except (TypeError, ValueError) as exc:
        raise ModelDomainError("MODEL_TEST_PARAM_INVALID", "推理测试参数无效", 422) from exc
    if max_tokens < INFERENCE_BOUNDS["max_tokens_min"] or max_tokens > INFERENCE_BOUNDS["max_tokens_max"]:
        raise ModelDomainError("MODEL_TEST_PARAM_INVALID", "max_tokens 超出允许范围", 422)
    if temperature < INFERENCE_BOUNDS["temperature_min"] or temperature > INFERENCE_BOUNDS["temperature_max"]:
        raise ModelDomainError("MODEL_TEST_PARAM_INVALID", "temperature 超出允许范围", 422)
    capability_key = payload.get("capability_key")
    if capability_key is not None:
        capability_key = str(capability_key).strip()
        if capability_key not in CAPABILITY_KEYS:
            raise ModelDomainError("MODEL_CAPABILITY_INVALID", "不支持的模型能力标识", 422)

    target_instance: Optional[ModelInstances] = None
    instance_ref = payload.get("instance_ref")
    if instance_ref:
        target_instance = _resolve_instance(db, str(instance_ref))
        if target_instance.version_id != version.id:
            raise ModelDomainError("MODEL_INSTANCE_MISMATCH", "模型实例不属于目标模型版本", 422)
        _require_instance_execute(ctx, target_instance)
        if target_instance.status != "READY" or not target_instance.process_id:
            raise ModelDomainError("MODEL_INSTANCE_NOT_READY", "模型实例未处于 READY 状态，无法执行推理测试", 409)
    else:
        project_filter_id: Optional[str] = None
        if payload.get("project_ref"):
            project_filter_id = _resolve_execution_project_id(ctx, artifact, payload.get("project_ref"))
        candidates = db.scalars(
            select(ModelInstances)
            .where(ModelInstances.version_id == version.id, ModelInstances.status == "READY")
            .order_by(ModelInstances.created_at.desc())
        ).all()
        for candidate in candidates:
            if project_filter_id and candidate.project_id != project_filter_id:
                continue
            try:
                _require_instance_execute(ctx, candidate)
            except Exception:  # noqa: BLE001 - 只筛选有执行权限的候选，不泄露越权实例
                continue
            target_instance = candidate
            break
        if target_instance is None:
            raise ModelDomainError("MODEL_INSTANCE_NOT_READY", "没有处于 READY 状态且有权执行的模型实例", 409)

    now = _utcnow()
    run = ModelTestRuns(
        test_run_ref=new_ref("MTR"),
        version_id=version.id,
        instance_id=target_instance.id,
        project_id=target_instance.project_id,
        trace_id=trace_id or new_ref("TRC"),
        test_type=test_type,
        status="RUNNING",
        created_by=ctx.user.id,
        created_at=now,
        started_at=now,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    adapter = get_runtime_adapter()
    request = InferenceRequest(
        prompt=prompt,
        max_tokens=max_tokens,
        temperature=temperature,
        system_prompt=payload.get("system_prompt"),
    )
    try:
        result = adapter.inference(
            target_instance.host or settings.MODEL_RUNTIME_HOST,
            int(target_instance.port or 0),
            target_instance.process_id,
            target_instance.process_identity,
            request,
        )
    except Exception as exc:  # noqa: BLE001
        result = None
        safe_code = "INFERENCE_FAILED"
        safe_message = "模型推理调用失败"
        if isinstance(exc, RuntimeAdapterError):
            safe_code = exc.code
            safe_message = _safe_text(exc.message, 500)

    finished = _utcnow()
    if result is not None and result.ok:
        run.status = "SUCCEEDED"
        run.latency_ms = result.latency_ms
        run.first_token_latency_ms = result.first_token_latency_ms
        run.tokens_per_second = result.tokens_per_second
        run.prompt_tokens = result.prompt_tokens
        run.completion_tokens = result.completion_tokens
        run.result_summary = {
            "reply_preview": (result.content or "")[:500],
            "finish_reason": result.finish_reason,
            "prompt_chars": len(prompt),
        }
        run.error_code = None
        run.error_message = None
        try:
            metrics = adapter.collect_metrics(target_instance.process_id, target_instance.process_identity)
            run.memory_usage = metrics.to_dict()
        except Exception:  # noqa: BLE001
            run.memory_usage = None
        if capability_key:
            cap = db.scalar(
                select(ModelCapabilities).where(
                    ModelCapabilities.version_id == version.id,
                    ModelCapabilities.capability_key == capability_key,
                )
            )
            if cap is None:
                cap = ModelCapabilities(
                    version_id=version.id,
                    capability_key=capability_key,
                    capability_value={},
                    verified=False,
                    created_at=now,
                    updated_at=now,
                )
                db.add(cap)
            cap.verified = True
            cap.verification_ref = run.test_run_ref
            cap.capability_value = {
                "verified_by": test_type,
                "tokens_per_second": result.tokens_per_second,
                "latency_ms": result.latency_ms,
                "test_run_ref": run.test_run_ref,
            }
            cap.updated_at = finished
    else:
        run.status = "FAILED"
        if result is not None:
            run.latency_ms = result.latency_ms
            run.error_code = result.error_code or "INFERENCE_FAILED"
            run.error_message = _safe_text(result.error_message or "模型推理失败", 500)
        else:
            run.error_code = safe_code
            run.error_message = safe_message
        run.result_summary = {"reply_preview": None, "prompt_chars": len(prompt)}
    run.finished_at = finished
    db.commit()
    db.refresh(run)
    project_infos = _project_ref_map(db, [run.project_id])
    return serialize_test_run(
        run,
        version=version,
        artifact=artifact,
        instance=target_instance,
        project_info=project_infos.get(run.project_id) if run.project_id else None,
    )


def list_test_runs(
    db: Session,
    ctx: AuthzContext,
    *,
    model_ref: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    ctx.require("model.read", None)
    stmt = select(ModelTestRuns)
    version_filter_ids: Optional[list[str]] = None
    if model_ref:
        artifact = _resolve_artifact(db, model_ref)
        ensure_artifact_readable(ctx, artifact)
        version_filter_ids = [v.id for v in _artifact_versions(db, [artifact.id]).get(artifact.id, [])]
    if version_filter_ids is not None:
        if not version_filter_ids:
            return {"items": [], "total": 0, "limit": limit, "offset": offset}
        stmt = stmt.where(ModelTestRuns.version_id.in_(version_filter_ids))
    if not ctx.is_global_admin:
        memberships = ctx.campaign_ids or set()
        if not memberships:
            return {"items": [], "total": 0, "limit": max(1, min(limit, 500)), "offset": max(0, offset)}
        stmt = stmt.where(ModelTestRuns.project_id.in_(memberships))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    runs = db.scalars(
        stmt.order_by(ModelTestRuns.created_at.desc()).limit(max(1, min(limit, 500))).offset(max(0, offset))
    ).all()
    version_ids = sorted({r.version_id for r in runs})
    instance_ids = sorted({r.instance_id for r in runs if r.instance_id})
    versions = {v.id: v for v in db.scalars(select(ModelVersions).where(ModelVersions.id.in_(version_ids))).all()} if version_ids else {}
    artifacts = {
        a.id: a
        for a in db.scalars(select(ModelArtifacts).where(ModelArtifacts.id.in_([v.artifact_id for v in versions.values()]))).all()
    } if versions else {}
    instances = {i.id: i for i in db.scalars(select(ModelInstances).where(ModelInstances.id.in_(instance_ids))).all()} if instance_ids else {}
    project_infos = _project_ref_map(db, [r.project_id for r in runs])
    items = []
    for run in runs:
        version = versions.get(run.version_id)
        artifact = artifacts.get(version.artifact_id) if version else None
        items.append(
            serialize_test_run(
                run,
                version=version,
                artifact=artifact,
                instance=instances.get(run.instance_id) if run.instance_id else None,
                project_info=project_infos.get(run.project_id) if run.project_id else None,
            )
        )
    return {"items": items, "total": int(total), "limit": max(1, min(limit, 500)), "offset": max(0, offset)}


def list_capabilities(db: Session, ctx: AuthzContext, *, model_ref: Optional[str] = None) -> dict[str, Any]:
    ctx.require("model.read", None)
    if model_ref:
        artifact = _resolve_artifact(db, model_ref)
        ensure_artifact_readable(ctx, artifact)
        artifacts = [artifact]
    else:
        stmt = _visibility_artifact_filter(ctx, select(ModelArtifacts))
        artifacts = db.scalars(stmt.order_by(ModelArtifacts.created_at.desc())).all()
    artifact_by_id = {a.id: a for a in artifacts}
    versions = {
        v.id: v for vs in _artifact_versions(db, list(artifact_by_id)).values() for v in vs
    }
    caps_map = _version_capabilities(db, list(versions))
    items = []
    for vid, caps in caps_map.items():
        version = versions.get(vid)
        artifact = artifact_by_id.get(version.artifact_id) if version else None
        for cap in caps:
            items.append(serialize_capability(cap, version=version, artifact=artifact))
    return {"items": items, "total": len(items)}


# ---------------------------------------------------------------------------
# Runtime / 总览
# ---------------------------------------------------------------------------


def get_runtime_status(db: Session, ctx: AuthzContext) -> dict[str, Any]:
    ctx.require("model.read", None)
    adapter = get_runtime_adapter()
    detection = adapter.detect_runtime()
    storage_status = get_model_storage().public_root_status()
    inst_stmt = select(ModelInstances.status)
    if not ctx.is_global_admin:
        memberships = ctx.campaign_ids or set()
        inst_stmt = inst_stmt.where(ModelInstances.project_id.in_(memberships)) if memberships else inst_stmt.where(ModelInstances.id == "")
    statuses = [row[0] for row in db.execute(inst_stmt).all()]
    return {
        "runtime": detection.runtime,
        "status": detection.status,
        "available": bool(detection.available),
        "version": detection.version,
        "executable_configured": bool(detection.executable_configured),
        "executable_available": bool(detection.executable_available),
        "executable_name": "llama-server",
        "host": detection.host,
        "port_range": detection.port_range,
        "detail_code": detection.detail_code,
        "detail": detection.detail,
        "storage": storage_status,
        "active_instances": sum(1 for s in statuses if s in ACTIVE_INSTANCE_STATUSES),
        "running_instances": sum(1 for s in statuses if s == "READY"),
        "unhealthy_instances": sum(1 for s in statuses if s in ("UNHEALTHY", "FAILED")),
        "checked_at": _iso(_utcnow()),
        "runtime_poc_status": "RUNTIME_NOT_TESTED",
    }


def get_runtime_capabilities(db: Session, ctx: AuthzContext) -> dict[str, Any]:
    ctx.require("model.read", None)
    adapter = get_runtime_adapter()
    capabilities = adapter.get_capabilities()
    capabilities["storage"] = get_model_storage().public_root_status()
    capabilities["runtime_poc_status"] = "RUNTIME_NOT_TESTED"
    return capabilities


def get_overview(db: Session, ctx: AuthzContext) -> dict[str, Any]:
    ctx.require("model.read", None)
    artifacts = db.scalars(_visibility_artifact_filter(ctx, select(ModelArtifacts))).all()
    artifact_ids = [a.id for a in artifacts]
    versions_map = _artifact_versions(db, artifact_ids)
    all_versions = [v for vs in versions_map.values() for v in vs]
    version_ids = [v.id for v in all_versions]
    available_artifact_ids = {
        v.artifact_id for v in all_versions if v.status == "AVAILABLE" and v.file_status == "VALID"
    }

    inst_stmt = select(ModelInstances)
    run_stmt = select(ModelTestRuns)
    if not ctx.is_global_admin:
        memberships = ctx.campaign_ids or set()
        if not memberships:
            instances: list[ModelInstances] = []
            runs: list[ModelTestRuns] = []
        else:
            instances = db.scalars(inst_stmt.where(ModelInstances.project_id.in_(memberships))).all()
            runs = db.scalars(run_stmt.where(ModelTestRuns.project_id.in_(memberships))).all()
    else:
        instances = db.scalars(inst_stmt).all()
        runs = db.scalars(run_stmt).all()
    runs_sorted = sorted(runs, key=lambda r: r.created_at, reverse=True)[:5]
    version_by_id = {v.id: v for v in all_versions}
    # 如果当前用户看不到 artifact（例如仅项目成员查看成员项目的测试），补充 run 关联的版本/模型
    missing_vids = sorted({r.version_id for r in runs_sorted} - set(version_by_id))
    if missing_vids:
        extra_versions = db.scalars(select(ModelVersions).where(ModelVersions.id.in_(missing_vids))).all()
        version_by_id.update({v.id: v for v in extra_versions})
        missing_aids = sorted({v.artifact_id for v in extra_versions} - set(artifact_ids))
        if missing_aids:
            extra_artifacts = db.scalars(select(ModelArtifacts).where(ModelArtifacts.id.in_(missing_aids))).all()
            artifacts = list(artifacts) + list(extra_artifacts)
            artifact_by_id_extra = {a.id: a for a in artifacts}
        else:
            artifact_by_id_extra = {a.id: a for a in artifacts}
    else:
        artifact_by_id_extra = {a.id: a for a in artifacts}
    instance_by_id = {i.id: i for i in instances}
    project_infos = _project_ref_map(db, [r.project_id for r in runs_sorted])
    recent_runs = []
    for run in runs_sorted:
        version = version_by_id.get(run.version_id)
        artifact = artifact_by_id_extra.get(version.artifact_id) if version else None
        recent_runs.append(
            serialize_test_run(
                run,
                version=version,
                artifact=artifact,
                instance=instance_by_id.get(run.instance_id) if run.instance_id else None,
                project_info=project_infos.get(run.project_id) if run.project_id else None,
            )
        )
    adapter = get_runtime_adapter()
    detection = adapter.detect_runtime()
    return {
        "total_models": len([a for a in artifacts if a.status != "RETIRED"]),
        "registered_models": len([a for a in artifacts if a.status in ("REGISTERED", "AVAILABLE")]),
        "available_models": len(available_artifact_ids),
        "loaded_models": len({inst.version_id for inst in instances if inst.status == "READY"}),
        "running_instances": len([i for i in instances if i.status == "READY"]),
        "abnormal_instances": len([i for i in instances if i.status in ("UNHEALTHY", "FAILED")]),
        "active_instances": len([i for i in instances if i.status in ACTIVE_INSTANCE_STATUSES]),
        "total_instances": len(instances),
        "total_test_runs": len(runs),
        "recent_test_runs": recent_runs,
        "runtime": {
            "runtime": detection.runtime,
            "status": detection.status,
            "available": bool(detection.available),
            "version": detection.version,
            "detail_code": detection.detail_code,
            "detail": detection.detail,
            "host": detection.host,
        },
        "storage": get_model_storage().public_root_status(),
        "runtime_poc_status": "RUNTIME_NOT_TESTED",
        "generated_at": _iso(_utcnow()),
    }