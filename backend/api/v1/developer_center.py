"""开发管理中心 · P1 只读接口。

边界（与用户拍板的 P1 范围一致）：
- 只返回**数据库里真实存在**的数据：端点快照、调用记录、审计记录；
- 不提供 Provider 管理、工具执行、工作流执行、部署操作等任何按钮式接口；
- 未实现能力在 `capabilities` 里显式列出，前端据此标注，不造假数据；
- 权限：仅管理员（`is_admin_user`：superuser 或 role=admin）可读。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.security import get_current_admin_user
from backend.db.base import get_db
from backend.db.models import ApiCalls, ApiEndpoints, AuditLog, Users
from backend.developer_center.monitoring import call_log
from backend.developer_center.security import audit as audit_service

router = APIRouter()

IMPLEMENTED = ["overview", "endpoints", "calls", "audit"]
NOT_IMPLEMENTED = [
    "providers",  # P2：OpenAI 兼容 + 本机 LLM.CC，含凭据/模型/连通性/预算
    "tools",  # P3：工具注册与受控执行
    "workflows",  # P4
    "monitoring",  # P5：实时事件流
    "security_center",  # P8
    "network_services",  # P9
    "system_config",  # P10：只读配置视图，不含 .env 编辑
    "automation_tests",  # P11
    "runtime_diagnostics",  # P12
    "deploy_management",  # P6：仅 migration verify/upgrade + 白名单重启，尚未接入
    "external_projects",  # UDA-Manager 等：仅登记，未接入
]


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _since(hours: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=hours)


def _count(db: Session, model, *filters) -> int:
    query = db.query(func.count(model.id))
    for item in filters:
        query = query.filter(item)
    return int(query.scalar() or 0)


@router.get("/overview")
def get_overview(
    current_user: Users = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """控制中心总览：全部数字来自数据库真实记录。"""
    active = ApiEndpoints.status == "active"
    endpoint_total = _count(db, ApiEndpoints, active)
    unique_paths = int(
        db.query(func.count(func.distinct(ApiEndpoints.normalized_path))).filter(active).scalar() or 0
    )

    by_method = {
        (row[0] or "UNKNOWN"): int(row[1])
        for row in db.query(ApiEndpoints.method, func.count(ApiEndpoints.id)).filter(active).group_by(ApiEndpoints.method).all()
    }
    by_auth = {
        (row[0] or "unknown"): int(row[1])
        for row in db.query(ApiEndpoints.auth_kind, func.count(ApiEndpoints.id)).filter(active).group_by(ApiEndpoints.auth_kind).all()
    }
    module_rows = (
        db.query(ApiEndpoints.module, func.count(ApiEndpoints.id))
        .filter(active)
        .group_by(ApiEndpoints.module)
        .order_by(func.count(ApiEndpoints.id).desc())
        .all()
    )
    by_module = [{"module": row[0] or "unknown", "count": int(row[1])} for row in module_rows]

    last_seen = db.query(func.max(ApiEndpoints.last_seen_at)).filter(active).scalar()
    recent_rows = (
        db.query(ApiEndpoints)
        .filter(active, ApiEndpoints.first_seen_at >= _since(24))
        .order_by(ApiEndpoints.first_seen_at.desc())
        .limit(10)
        .all()
    )
    removed_rows = (
        db.query(ApiEndpoints)
        .filter(ApiEndpoints.status == "removed")
        .order_by(ApiEndpoints.updated_at.desc())
        .limit(10)
        .all()
    )

    recent_calls = _count(db, ApiCalls, ApiCalls.created_at >= _since(24))
    error_calls = _count(db, ApiCalls, ApiCalls.created_at >= _since(24), ApiCalls.ok.is_(False))
    avg_duration = (
        db.query(func.avg(ApiCalls.duration_ms)).filter(ApiCalls.created_at >= _since(24)).scalar() or 0.0
    )
    slow_calls = _count(db, ApiCalls, ApiCalls.created_at >= _since(24), ApiCalls.duration_ms >= 1000)

    audit_recent = _count(db, AuditLog, AuditLog.created_at >= _since(24))
    last_audits = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(5).all()

    return {
        "generated_at": _iso(datetime.now(timezone.utc)),
        "registry": {
            "endpoint_total": endpoint_total,
            "unique_paths": unique_paths,
            "removed_total": _count(db, ApiEndpoints, ApiEndpoints.status == "removed"),
            "by_method": by_method,
            "by_module": by_module,
            "by_auth": by_auth,
            "unknown_auth": by_auth.get("unknown", 0),
            "without_frontend": _count(db, ApiEndpoints, active, ApiEndpoints.has_frontend_page.is_(False)),
            "last_snapshot_at": _iso(last_seen),
            "recently_added": [
                {
                    "endpoint_identity": row.endpoint_identity,
                    "path": row.path,
                    "module": row.module,
                    "auth_kind": row.auth_kind,
                    "first_seen_at": _iso(row.first_seen_at),
                }
                for row in recent_rows
            ],
            "recently_removed": [
                {
                    "endpoint_identity": row.endpoint_identity,
                    "path": row.path,
                    "module": row.module,
                    "updated_at": _iso(row.updated_at),
                }
                for row in removed_rows
            ],
        },
        "calls": {
            "recent_24h": recent_calls,
            "errors_24h": error_calls,
            "avg_duration_ms_24h": round(float(avg_duration), 2),
            "slow_24h": slow_calls,
            "slow_threshold_ms": 1000,
            "total": _count(db, ApiCalls),
        },
        "audit": {
            "recent_24h": audit_recent,
            "total": _count(db, AuditLog),
            "last": [
                {
                    "audit_id": row.audit_id,
                    "action": row.action,
                    "target_type": row.target_type,
                    "target_ref": row.target_ref,
                    "actor_name": row.actor_name,
                    "result": row.result,
                    "risk": row.risk,
                    "created_at": _iso(row.created_at),
                }
                for row in last_audits
            ],
        },
        "observability": {
            "call_writes_enabled": True,
            "call_write_failures": call_log.write_failures(),
            "audit_write_failures": audit_service.failures(),
            "call_queue": call_log.stats(),
            "note": "调用记录走有界内存队列 + 后台批量落库：不阻塞请求、不与业务事务抢锁；"
            "队列满会丢弃并计数，写入失败计数 + ERROR 日志，不静默。",
        },
        "capabilities": {
            "implemented": IMPLEMENTED,
            "not_implemented": NOT_IMPLEMENTED,
            "note": "P1 只读阶段：仅端点/调用/审计有真实数据源；Provider、工具、工作流、部署操作尚未实现。",
        },
    }


@router.get("/endpoints")
def list_endpoints(
    current_user: Users = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
    method: Optional[str] = Query(default=None, description="按 HTTP 方法过滤"),
    module: Optional[str] = Query(default=None, description="按模块名前缀过滤"),
    auth_kind: Optional[str] = Query(default=None, description="按权限分类过滤"),
    status: Optional[str] = Query(default=None, description="active / removed"),
    q: Optional[str] = Query(default=None, description="路径或函数名关键字"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    query = db.query(ApiEndpoints)
    if method:
        query = query.filter(ApiEndpoints.method == method.upper())
    if module:
        query = query.filter(ApiEndpoints.module.like(f"{module}%"))
    if auth_kind:
        query = query.filter(ApiEndpoints.auth_kind == auth_kind)
    if status:
        query = query.filter(ApiEndpoints.status == status)
    if q:
        like = f"%{q}%"
        query = query.filter((ApiEndpoints.path.like(like)) | (ApiEndpoints.func_name.like(like)))

    total = query.count()
    rows = query.order_by(ApiEndpoints.path.asc(), ApiEndpoints.method.asc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "endpoint_identity": row.endpoint_identity,
                "method": row.method,
                "path": row.path,
                "normalized_path": row.normalized_path,
                "module": row.module,
                "file_path": row.file_path,
                "func_name": row.func_name,
                "summary": row.summary,
                "auth_kind": row.auth_kind,
                "permission_source": row.permission_source,
                "has_frontend_page": row.has_frontend_page,
                "status": row.status,
                "first_seen_at": _iso(row.first_seen_at),
                "last_seen_at": _iso(row.last_seen_at),
            }
            for row in rows
        ],
    }


@router.get("/endpoints/{endpoint_identity:path}")
def get_endpoint(
    endpoint_identity: str,
    current_user: Users = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    raw = endpoint_identity.strip()
    if " " in raw:
        method_part, path_part = raw.split(" ", 1)
        identity = f"{method_part.upper()} {path_part}"
    else:
        identity = raw
    row = db.query(ApiEndpoints).filter(ApiEndpoints.endpoint_identity == identity).first()
    if row is None:
        raise HTTPException(status_code=404, detail="端点不存在")
    call_total = _count(db, ApiCalls, ApiCalls.path == row.path, ApiCalls.method == row.method)
    return {
        "endpoint_identity": row.endpoint_identity,
        "method": row.method,
        "path": row.path,
        "normalized_path": row.normalized_path,
        "module": row.module,
        "file_path": row.file_path,
        "func_name": row.func_name,
        "summary": row.summary,
        "tags": row.tags or [],
        "auth_kind": row.auth_kind,
        "permission_source": row.permission_source,
        "has_frontend_page": row.has_frontend_page,
        "status": row.status,
        "first_seen_at": _iso(row.first_seen_at),
        "last_seen_at": _iso(row.last_seen_at),
        "calls": {
            "total": call_total,
            "last_24h": _count(
                db, ApiCalls, ApiCalls.path == row.path, ApiCalls.method == row.method, ApiCalls.created_at >= _since(24)
            ),
        },
        "note": "注册仅代表接口存在与元数据，不代表对该接口授予调用权限。",
    }


@router.get("/calls")
def list_calls(
    current_user: Users = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
    method: Optional[str] = Query(default=None),
    status_code: Optional[int] = Query(default=None, ge=100, le=599),
    only_errors: bool = Query(default=False),
    path: Optional[str] = Query(default=None, description="路径关键字"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    query = db.query(ApiCalls)
    if method:
        query = query.filter(ApiCalls.method == method.upper())
    if status_code:
        query = query.filter(ApiCalls.status_code == status_code)
    if only_errors:
        query = query.filter(ApiCalls.ok.is_(False))
    if path:
        query = query.filter(ApiCalls.path.like(f"%{path}%"))

    total = query.count()
    rows = query.order_by(ApiCalls.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "call_id": row.call_id,
                "correlation_id": row.correlation_id,
                "method": row.method,
                "path": row.path,
                "status_code": row.status_code,
                "ok": row.ok,
                "duration_ms": row.duration_ms,
                "actor_id": row.actor_id,
                "client_ip": row.client_ip,
                "req_bytes": row.req_bytes,
                "resp_bytes": row.resp_bytes,
                "error_type": row.error_type,
                "created_at": _iso(row.created_at),
            }
            for row in rows
        ],
        "privacy_note": "只记录方法与状态与耗时等元数据；不记录请求体、Authorization、Cookie 或任何密钥。",
    }


@router.get("/audit")
def list_audit(
    current_user: Users = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
    action: Optional[str] = Query(default=None, description="动作前缀"),
    result: Optional[str] = Query(default=None, description="success / failure"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action.like(f"{action}%"))
    if result:
        query = query.filter(AuditLog.result == result)
    total = query.count()
    rows = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "audit_id": row.audit_id,
                "actor_id": row.actor_id,
                "actor_name": row.actor_name,
                "action": row.action,
                "target_type": row.target_type,
                "target_ref": row.target_ref,
                "before": row.before_json,
                "after": row.after_json,
                "result": row.result,
                "risk": row.risk,
                "correlation_id": row.correlation_id,
                "created_at": _iso(row.created_at),
            }
            for row in rows
        ],
        "retention_note": "审计记录只追加；普通管理员无修改/删除接口，保留策略由部署侧统一执行。",
    }
