"""开发管理中心 · P1 接口（只读查询 + 受控手动扫描）。

边界（与用户拍板的 P1 范围一致）：
- 只返回**数据库里真实存在**的数据：端点快照、调用记录、审计记录；
- 手动扫描（`POST /endpoints/scan`）只做"重新发现 + 写快照"，不执行任何业务动作，
  并且只允许管理员触发、同一时刻只允许一个扫描在跑（避免并发扫描把库写乱）；
- 不提供 Provider 管理、工具执行、工作流执行、部署操作等任何按钮式接口；
- 未实现能力在 `capabilities` 里显式列出，前端据此标注，不造假数据。

权限（TASK-AUTH-002 起统一走 `AuthzContext` + `rbac_catalog`，不再用 `get_current_admin_user`）：

1. **全局系统监控**（平台级，无项目维度）：`developer.center.read`
   - `/overview`、`/endpoints`、`/endpoints/scan`、`/endpoints/{id}`、`/calls`、`/audit`（全局视图）
   - 默认只有 superadmin 持有；旧 `admin` 账号按 `LEGACY_ADMIN_PERMISSIONS` 也持有。
2. **项目业务监控**（项目级，按项目范围过滤）：`developer.center.project.read`
   - `/project/overview`、`/project/activity`、`/project/logs`、`/project/statistics`
   - redteam / blueteam / observer 通过项目成员关系获得，只能看自己被分配的项目；
   - 数据源全部是真实业务表（任务、执行、事件、证据、报告、分析、采集、内容匹配、
     设备、靶场目标、项目审计），不做任何 Mock。

明确的设计边界（写进文档，不是缺陷）：
- `api_calls` 表没有项目维度（只有 path / actor），因此"调用记录"属于**系统监控**，
  只对持有 `developer.center.read` 的人可见；项目级的"调用/执行记录"用 `task_executions`
  与 `task_events` 表达，这两张表都能落到项目。
- 项目源码分析、项目情报、LLM 调用记录、构建/测试/部署任务、运行日志、错误日志
  等能力在本仓库尚未实现（仍在 `NOT_IMPLEMENTED`），本文件不伪造这些接口。
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext, get_authz
from backend.db.base import get_db
from backend.db.models import (
    AnalysisRuns,
    ApiCalls,
    ApiEndpoints,
    AuditLog,
    ContentJobs,
    CrawlRuns,
    EvidenceRecords,
    LabDevices,
    RangeTargets,
    Reports,
    TaskEvents,
    TaskExecutions,
    TestEnvironments,
    TestTasks,
    Users,
)
from backend.developer_center.monitoring import call_log
from backend.developer_center.registry import api_registry
from backend.developer_center.security import audit as audit_service

router = APIRouter()

#: 全局系统监控权限码（平台级数据）
SYSTEM_PERMISSION = "developer.center.read"
#: 项目业务监控权限码（只返回自己项目的数据）
PROJECT_PERMISSION = "developer.center.project.read"

IMPLEMENTED = [
    "overview",
    "endpoints",
    "modules",
    "scan",
    "calls",
    "audit",
    "project_overview",
    "project_activity",
    "project_logs",
    "project_statistics",
]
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
    "source_analysis",  # 项目源码分析：无表、无接口，未实现
    "project_intelligence",  # 项目情报：无数据源，未实现
    "llm_call_records",  # LLM 调用记录：无 Provider 接入，未实现
    "build_jobs",  # 构建任务：无表，未实现
    "test_jobs",  # 测试任务（平台自测调度）：无表，未实现
    "deploy_jobs",  # 部署任务：无表，未实现
    "runtime_logs",  # 运行日志（进程/容器级）：无采集通道，未实现
    "error_logs",  # 错误日志（异常聚合）：无采集通道，未实现
]


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


# 同一时刻只允许一个扫描：并发扫描会让快照互相覆盖（后来者把前者刚写的行再标一遍）
_scan_lock = threading.Lock()


def _endpoint_payload(row: ApiEndpoints) -> Dict[str, Any]:
    return {
        "id": row.id,
        "endpoint_identity": row.endpoint_identity,
        "method": row.method,
        "path": row.path,
        "normalized_path": row.normalized_path,
        "module": row.module,
        "file_path": row.file_path,
        "func_name": row.func_name,
        "summary": row.summary,
        "auth_kind": row.auth_kind,
        "auth_type": row.auth_type,
        "permission_level": row.permission_level,
        "permission_source": row.permission_source,
        "discovery_source": row.discovery_source,
        "has_frontend_page": row.has_frontend_page,
        "status": row.status,
        "is_active": bool(row.is_active),
        "first_seen_at": _iso(row.first_seen_at),
        "last_seen_at": _iso(row.last_seen_at),
    }


def _since(hours: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=hours)


def _count(db: Session, model, *filters) -> int:
    query = db.query(func.count(model.id))
    for item in filters:
        query = query.filter(item)
    return int(query.scalar() or 0)


@router.get("/overview")
def get_overview(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """控制中心总览：全部数字来自数据库真实记录（全局系统监控）。"""
    ctx.require(SYSTEM_PERMISSION)
    active = ApiEndpoints.is_active.is_(True)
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
    by_level = {
        (row[0] or "UNKNOWN"): int(row[1])
        for row in db.query(ApiEndpoints.permission_level, func.count(ApiEndpoints.id))
        .filter(active)
        .group_by(ApiEndpoints.permission_level)
        .all()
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

    recent_calls = _count(
        db, ApiCalls, ApiCalls.created_at >= _since(24), ApiCalls.route_class == "api"
    )
    error_calls = _count(
        db,
        ApiCalls,
        ApiCalls.created_at >= _since(24),
        ApiCalls.route_class == "api",
        ApiCalls.ok.is_(False),
    )
    avg_duration = (
        db.query(func.avg(ApiCalls.duration_ms))
        .filter(
            ApiCalls.created_at >= _since(24),
            ApiCalls.route_class == "api",
        )
        .scalar()
        or 0.0
    )
    slow_calls = _count(
        db,
        ApiCalls,
        ApiCalls.created_at >= _since(24),
        ApiCalls.route_class == "api",
        ApiCalls.duration_ms >= 1000,
    )
    health_calls_24h = _count(
        db, ApiCalls, ApiCalls.created_at >= _since(24), ApiCalls.route_class == "health"
    )

    audit_recent = _count(db, AuditLog, AuditLog.created_at >= _since(24))
    last_audits = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(5).all()

    return {
        "generated_at": _iso(datetime.now(timezone.utc)),
        "registry": {
            "endpoint_total": endpoint_total,
            "unique_paths": unique_paths,
            "module_total": len(by_module),
            "active_total": endpoint_total,
            "inactive_total": _count(db, ApiEndpoints, ApiEndpoints.is_active.is_(False)),
            "removed_total": _count(db, ApiEndpoints, ApiEndpoints.status == "removed"),
            "by_method": by_method,
            "by_module": by_module,
            "by_auth": by_auth,
            "by_permission_level": by_level,
            "unknown_auth": by_level.get("UNKNOWN", 0),
            "without_frontend": _count(db, ApiEndpoints, active, ApiEndpoints.has_frontend_page.is_(False)),
            "last_snapshot_at": _iso(last_seen),
            "request_index_size": api_registry.request_index_size(),
            "scan_running": _scan_lock.locked(),
            "recently_added": [
                {
                    "endpoint_identity": row.endpoint_identity,
                    "path": row.path,
                    "module": row.module,
                    "auth_kind": row.auth_kind,
                    "permission_level": row.permission_level,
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
            "health_24h": health_calls_24h,
            "total": _count(db, ApiCalls),
            "by_actor_type": {
                (row[0] or "anonymous"): int(row[1])
                for row in db.query(ApiCalls.actor_type, func.count(ApiCalls.id))
                .filter(ApiCalls.created_at >= _since(24))
                .group_by(ApiCalls.actor_type)
                .all()
            },
            "linked_to_endpoint_24h": _count(
                db,
                ApiCalls,
                ApiCalls.created_at >= _since(24),
                ApiCalls.endpoint_identity.isnot(None),
            ),
            "note": "统计口径：route_class=api 才计入请求数与错误率；health/static 单列，不与业务混算。",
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
                    "actor_type": row.actor_type,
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
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    method: Optional[str] = Query(default=None, description="按 HTTP 方法过滤"),
    module: Optional[str] = Query(default=None, description="按模块名前缀过滤"),
    auth_kind: Optional[str] = Query(default=None, description="按权限分类过滤（superuser/admin/user/device_token/public/unknown）"),
    permission_level: Optional[str] = Query(default=None, description="按权限等级过滤（大写枚举）"),
    status: Optional[str] = Query(default=None, description="active / removed（is_active 的字符串视图）"),
    q: Optional[str] = Query(default=None, description="路径或函数名关键字"),
    order_by: str = Query(default="path", description="path / method / module / last_seen_at / first_seen_at"),
    order: str = Query(default="asc", description="asc / desc"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    ctx.require(SYSTEM_PERMISSION)
    query = db.query(ApiEndpoints)
    if method:
        query = query.filter(ApiEndpoints.method == method.upper())
    if module:
        query = query.filter(ApiEndpoints.module.like(f"{module}%"))
    if auth_kind:
        query = query.filter(ApiEndpoints.auth_kind == auth_kind)
    if permission_level:
        query = query.filter(ApiEndpoints.permission_level == permission_level.upper())
    if status:
        query = query.filter(ApiEndpoints.is_active.is_(status == "active"))
    if q:
        like = f"%{q}%"
        query = query.filter((ApiEndpoints.path.like(like)) | (ApiEndpoints.func_name.like(like)))

    order_columns = {
        "path": ApiEndpoints.path,
        "method": ApiEndpoints.method,
        "module": ApiEndpoints.module,
        "last_seen_at": ApiEndpoints.last_seen_at,
        "first_seen_at": ApiEndpoints.first_seen_at,
    }
    column = order_columns.get(order_by, ApiEndpoints.path)
    query = query.order_by(column.desc() if order.lower() == "desc" else column.asc())

    total = query.count()
    rows = query.offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "order_by": order_by,
        "order": order.lower(),
        "items": [_endpoint_payload(row) for row in rows],
        "note": "注册仅代表接口存在与元数据，不代表对该接口授予调用权限。",
    }


@router.get("/modules")
def list_modules(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    include_inactive: bool = Query(default=False, description="是否包含已失效接口"),
) -> Dict[str, Any]:
    """按模块统计（模块 = 处理函数所在的 Python 模块，如 backend.api.v1.tasks）。"""
    ctx.require(SYSTEM_PERMISSION)
    query = db.query(
        ApiEndpoints.module,
        func.count(ApiEndpoints.id),
        func.count(func.distinct(ApiEndpoints.normalized_path)),
    )
    if not include_inactive:
        query = query.filter(ApiEndpoints.is_active.is_(True))
    rows = query.group_by(ApiEndpoints.module).all()

    items: List[Dict[str, Any]] = []
    for module, total, paths in rows:
        base = db.query(ApiEndpoints).filter(ApiEndpoints.module == module)
        if not include_inactive:
            base = base.filter(ApiEndpoints.is_active.is_(True))
        methods = {
            (row[0] or "UNKNOWN"): int(row[1])
            for row in base.with_entities(ApiEndpoints.method, func.count(ApiEndpoints.id))
            .group_by(ApiEndpoints.method)
            .all()
        }
        levels = {
            (row[0] or "UNKNOWN"): int(row[1])
            for row in base.with_entities(ApiEndpoints.permission_level, func.count(ApiEndpoints.id))
            .group_by(ApiEndpoints.permission_level)
            .all()
        }
        items.append(
            {
                "module": module or "unknown",
                "endpoint_total": int(total),
                "unique_paths": int(paths),
                "by_method": methods,
                "by_permission_level": levels,
            }
        )
    items.sort(key=lambda item: item["endpoint_total"], reverse=True)
    return {
        "total_modules": len(items),
        "include_inactive": include_inactive,
        "items": items,
        "note": "同一模块的不同 HTTP 方法分别计数；唯一路径按规范化路径去重。",
    }


@router.post("/endpoints/scan")
def scan_endpoints(
    http_request: Request,
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """手动重新扫描（需全局系统监控权限）。只重新发现路由并写快照，不执行业务动作。"""
    ctx.require(SYSTEM_PERMISSION)
    if not _scan_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="已有扫描在执行，请稍后再试")
    try:
        from backend.main import app as fastapi_app  # 延迟导入，避免 main ↔ router 循环

        result = api_registry.rescan(db, fastapi_app, source="manual_scan")
    finally:
        _scan_lock.release()

    audit_service.write_audit(
        action="developer_center.scan",
        target_type="api_registry",
        target_ref="endpoints",
        actor=ctx.user,
        before=None,
        after={
            "ok": result.get("ok"),
            "discovered": result.get("discovered"),
            "inserted": result.get("inserted"),
            "removed": result.get("removed"),
            "active": result.get("active"),
            "duration_ms": result.get("duration_ms"),
        },
        result="success" if result.get("ok") else "failure",
        risk="low",
        request=http_request,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=500, detail=f"扫描失败：{result.get('error')}")
    return result


@router.get("/endpoints/{endpoint_identity:path}")
def get_endpoint(
    endpoint_identity: str,
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ctx.require(SYSTEM_PERMISSION)
    raw = endpoint_identity.strip()
    if " " in raw:
        method_part, path_part = raw.split(" ", 1)
        identity = f"{method_part.upper()} {path_part}"
    else:
        identity = raw
    row = db.query(ApiEndpoints).filter(ApiEndpoints.endpoint_identity == identity).first()
    if row is None:
        raise HTTPException(status_code=404, detail="端点不存在")
    call_total = _count(db, ApiCalls, ApiCalls.endpoint_identity == row.endpoint_identity)
    return {
        **_endpoint_payload(row),
        "tags": row.tags or [],
        "metadata": row.metadata_json,
        "calls": {
            "total": call_total,
            "last_24h": _count(
                db,
                ApiCalls,
                ApiCalls.endpoint_identity == row.endpoint_identity,
                ApiCalls.created_at >= _since(24),
            ),
            "errors": _count(db, ApiCalls, ApiCalls.endpoint_identity == row.endpoint_identity, ApiCalls.ok.is_(False)),
            "avg_duration_ms": round(
                float(
                    db.query(func.avg(ApiCalls.duration_ms))
                    .filter(ApiCalls.endpoint_identity == row.endpoint_identity)
                    .scalar()
                    or 0.0
                ),
                2,
            ),
        },
        "note": "注册仅代表接口存在与元数据，不代表对该接口授予调用权限。",
    }


@router.get("/calls")
def list_calls(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    method: Optional[str] = Query(default=None),
    status_code: Optional[int] = Query(default=None, ge=100, le=599),
    only_errors: bool = Query(default=False),
    path: Optional[str] = Query(default=None, description="路径关键字"),
    route_class: Optional[str] = Query(default=None, description="api / health / static / other"),
    actor_type: Optional[str] = Query(default=None, description="user / device / anonymous"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    ctx.require(SYSTEM_PERMISSION)
    query = db.query(ApiCalls)
    if method:
        query = query.filter(ApiCalls.method == method.upper())
    if status_code:
        query = query.filter(ApiCalls.status_code == status_code)
    if only_errors:
        query = query.filter(ApiCalls.ok.is_(False))
    if path:
        query = query.filter(ApiCalls.path.like(f"%{path}%"))
    if route_class:
        query = query.filter(ApiCalls.route_class == route_class)
    if actor_type:
        query = query.filter(ApiCalls.actor_type == actor_type)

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
                "endpoint_identity": row.endpoint_identity,
                "endpoint_id": row.endpoint_id,
                "method": row.method,
                "path": row.path,
                "route_class": row.route_class,
                "status_code": row.status_code,
                "ok": row.ok,
                "success": row.ok,
                "duration_ms": row.duration_ms,
                "actor_id": row.actor_id,
                "actor_type": row.actor_type,
                "client_ip": row.client_ip,
                "req_bytes": row.req_bytes,
                "resp_bytes": row.resp_bytes,
                "error_type": row.error_type,
                "created_at": _iso(row.created_at),
            }
            for row in rows
        ],
        "queue": call_log.stats(),
        "privacy_note": "只记录方法与状态与耗时等元数据；不记录请求体、Authorization、Cookie 或任何密钥。",
    }


@router.get("/audit")
def list_audit(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    action: Optional[str] = Query(default=None, description="动作前缀"),
    result: Optional[str] = Query(default=None, description="success / failure"),
    actor_type: Optional[str] = Query(default=None, description="user / device / system"),
    campaign_id: Optional[str] = Query(default=None, description="按项目过滤（仅项目业务监控）"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    """审计记录。

    - 持有 `developer.center.read`（全局系统监控）：可看全部审计，可选按 `campaign_id` 过滤；
    - 只有 `developer.center.project.read`（项目业务监控）：强制按自己可访问的项目过滤，
      指定不属于自己的 `campaign_id` 按"不存在"处理（404）。
    """
    system_view = ctx.has(SYSTEM_PERMISSION)
    scope_note = "system"
    if system_view:
        query = db.query(AuditLog)
        if campaign_id:
            project = ctx.ensure_project(campaign_id)
            query = query.filter(AuditLog.campaign_id == project.id)
    else:
        ctx.require(PROJECT_PERMISSION)
        scope_note = "project"
        allowed = ctx.campaign_ids or set()
        if campaign_id:
            project = ctx.ensure_project(campaign_id, PROJECT_PERMISSION)
            allowed = {project.id}
        elif not allowed:
            return {"total": 0, "limit": limit, "offset": offset, "items": [], "scope": scope_note}
        query = db.query(AuditLog).filter(AuditLog.campaign_id.in_(allowed))
    if action:
        query = query.filter(AuditLog.action.like(f"{action}%"))
    if result:
        query = query.filter(AuditLog.result == result)
    if actor_type:
        query = query.filter(AuditLog.actor_type == actor_type)
    total = query.count()
    rows = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "scope": scope_note,
        "items": [
            {
                "audit_id": row.audit_id,
                "actor_id": row.actor_id,
                "actor_name": row.actor_name,
                "actor_type": row.actor_type,
                "action": row.action,
                "target_type": row.target_type,
                "target_ref": row.target_ref,
                "campaign_id": row.campaign_id,
                "before": row.before_json,
                "after": row.after_json,
                "result": row.result,
                "risk": row.risk,
                "source_ip": row.source_ip,
                "correlation_id": row.correlation_id,
                "created_at": _iso(row.created_at),
            }
            for row in rows
        ],
        "write_failures": audit_service.failures(),
        "retention_note": "审计记录只追加；普通管理员无修改/删除接口，保留策略由部署侧统一执行。",
        "scope_note": (
            "全局系统监控：可看平台级与所有项目审计"
            if system_view
            else "项目业务监控：只返回自己所属项目的审计（campaign_id 非空的记录）"
        ),
    }


# --- 项目业务监控（TASK-AUTH-002 / 项目级，数据全部来自真实业务表） -------------
#
# 这里的每个数字都能在对应业务表里查到；没有数据源的能力（源码分析、项目情报、
# LLM 调用、构建/测试/部署任务、进程级运行/错误日志）不提供接口，统一列在
# `NOT_IMPLEMENTED`，前端如实标注为"未实现"。
#
# 与全局系统监控的边界：
# - 全局：`/overview`、`/endpoints*`、`/calls`（`api_calls` 无项目维度）
# - 项目：`/project/*`（任务、执行、事件、证据、报告、分析、采集、内容匹配、设备、
#   靶场目标、项目审计），全部按 `campaign_id` 在 SQL 阶段过滤。

#: 视为"错误/失败"的事件状态与类型（用于项目级错误日志筛选）
ERROR_STATUSES = ("failed", "failure", "error", "blocked", "timeout")


def _require_project_scope(ctx: AuthzContext, campaign_id: Optional[str]) -> str:
    """确定本次请求的项目：显式指定就校验成员关系，否则在唯一可访问项目上自动定位。"""
    if campaign_id:
        return ctx.ensure_project(campaign_id, PROJECT_PERMISSION).id
    allowed = ctx.campaign_ids
    if allowed is None:
        raise HTTPException(
            status_code=422,
            detail="全局管理员查看项目业务监控时必须指定 campaign_id（项目内部 id 或业务编号）",
        )
    if not allowed:
        ctx.audit_denial(permission=PROJECT_PERMISSION, campaign_id=None, detail="没有任何项目归属")
        raise HTTPException(status_code=404, detail="对象不存在或无权访问")
    if len(allowed) == 1:
        return next(iter(allowed))
    raise HTTPException(
        status_code=422,
        detail={"message": "你属于多个项目，请指定 campaign_id", "accessible": sorted(allowed)},
    )


def _task_ids_of_project(db: Session, campaign_id: str):
    return select(TestTasks.id).where(TestTasks.campaign_id == campaign_id)


def _count_where(db: Session, model, *conditions) -> int:
    query = db.query(func.count(model.id))
    for condition in conditions:
        query = query.filter(condition)
    return int(query.scalar() or 0)


@router.get("/project/overview")
def project_overview(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    campaign_id: Optional[str] = Query(default=None, description="项目内部 id 或业务编号"),
) -> Dict[str, Any]:
    """单个项目的业务监控总览（只统计该项目真实存在的记录）。"""
    ctx.require(PROJECT_PERMISSION)
    project_id = _require_project_scope(ctx, campaign_id)
    task_ids = _task_ids_of_project(db, project_id)

    counts = {
        "tasks": _count_where(db, TestTasks, TestTasks.campaign_id == project_id),
        "task_executions": _count_where(db, TaskExecutions, TaskExecutions.task_id.in_(task_ids)),
        "task_events": _count_where(db, TaskEvents, TaskEvents.campaign_id == project_id),
        "evidence": _count_where(db, EvidenceRecords, EvidenceRecords.task_id.in_(task_ids)),
        "reports": _count_where(db, Reports, Reports.project_id == project_id),
        "analysis_runs": _count_where(db, AnalysisRuns, AnalysisRuns.project_id == project_id),
        "crawl_runs": _count_where(db, CrawlRuns, CrawlRuns.project_id == project_id),
        "content_jobs": _count_where(db, ContentJobs, ContentJobs.project_id == project_id),
        "range_targets": _count_where(db, RangeTargets, RangeTargets.project_id == project_id),
        "lab_devices": _count_where(
            db,
            LabDevices,
            LabDevices.environment_id.in_(
                select(TestEnvironments.id).where(TestEnvironments.project_id == project_id)
            ),
        ),
        "audit_records": _count_where(db, AuditLog, AuditLog.campaign_id == project_id),
    }

    recent_events = (
        db.query(TaskEvents)
        .filter(TaskEvents.campaign_id == project_id)
        .order_by(TaskEvents.created_at.desc())
        .limit(5)
        .all()
    )
    recent_audits = (
        db.query(AuditLog)
        .filter(AuditLog.campaign_id == project_id)
        .order_by(AuditLog.created_at.desc())
        .limit(5)
        .all()
    )

    return {
        "generated_at": _iso(datetime.now(timezone.utc)),
        "campaign_id": project_id,
        "scope": "project",
        "counts": counts,
        "recent_events": [
            {
                "event_id": row.event_id,
                "event_category": row.event_category,
                "event_type": row.event_type,
                "status": row.status,
                "action": row.action,
                "message": row.message,
                "created_at": _iso(row.created_at),
            }
            for row in recent_events
        ],
        "recent_audits": [
            {
                "audit_id": row.audit_id,
                "action": row.action,
                "target_type": row.target_type,
                "target_ref": row.target_ref,
                "actor_name": row.actor_name,
                "result": row.result,
                "created_at": _iso(row.created_at),
            }
            for row in recent_audits
        ],
        "data_sources": {
            "tasks": "test_tasks.campaign_id",
            "task_executions": "task_executions.task_id → test_tasks.campaign_id",
            "task_events": "task_events.campaign_id",
            "evidence": "evidence_records.task_id → test_tasks.campaign_id",
            "reports": "reports.project_id",
            "analysis_runs": "analysis_runs.project_id",
            "crawl_runs": "crawl_runs.project_id",
            "content_jobs": "content_jobs.project_id",
            "range_targets": "range_targets.project_id",
            "lab_devices": "lab_devices.environment_id → test_environments.project_id",
            "audit_records": "audit_log.campaign_id",
        },
        "not_available": NOT_IMPLEMENTED,
        "note": "项目业务监控只统计该项目真实存在的记录；未实现的能力不在本接口返回任何数字。",
    }


@router.get("/project/activity")
def project_activity(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    campaign_id: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
) -> Dict[str, Any]:
    """项目最近活动：事件、执行、审计三类，各自按时间倒序，全部限定在该项目。"""
    ctx.require(PROJECT_PERMISSION)
    project_id = _require_project_scope(ctx, campaign_id)
    task_ids = _task_ids_of_project(db, project_id)

    events = (
        db.query(TaskEvents)
        .filter(TaskEvents.campaign_id == project_id)
        .order_by(TaskEvents.created_at.desc())
        .limit(limit)
        .all()
    )
    executions = (
        db.query(TaskExecutions)
        .filter(TaskExecutions.task_id.in_(task_ids))
        .order_by(TaskExecutions.created_at.desc())
        .limit(limit)
        .all()
    )
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.campaign_id == project_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )

    return {
        "campaign_id": project_id,
        "scope": "project",
        "events": [
            {
                "event_id": row.event_id,
                "event_category": row.event_category,
                "event_type": row.event_type,
                "status": row.status,
                "action": row.action,
                "message": row.message,
                "created_at": _iso(row.created_at),
            }
            for row in events
        ],
        "executions": [
            {
                "execution_id": row.execution_id,
                "task_id": row.task_id,
                "runner_key": row.runner_key,
                "status": row.status,
                "attempt_number": row.attempt_number,
                "started_at": _iso(row.started_at),
                "finished_at": _iso(row.finished_at),
                "error": row.error,
                "created_at": _iso(row.created_at),
            }
            for row in executions
        ],
        "audits": [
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
            for row in audits
        ],
        "note": "活动只来自本项目；跨项目记录不会出现在任何一类的列表里。",
    }


@router.get("/project/logs")
def project_logs(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    campaign_id: Optional[str] = Query(default=None),
    severity: str = Query(default="all", description="all / error / info"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    """项目级运行/错误日志。

    数据源是 `task_events`（进程级运行日志与异常聚合通道在本仓库尚未实现）：
    - `severity=error`：状态属于 failed/failure/error/blocked/timeout 的事件；
    - `severity=info`：其余事件。
    """
    ctx.require(PROJECT_PERMISSION)
    project_id = _require_project_scope(ctx, campaign_id)
    if severity not in ("all", "error", "info"):
        raise HTTPException(status_code=422, detail="severity 只能是 all / error / info")

    query = db.query(TaskEvents).filter(TaskEvents.campaign_id == project_id)
    if severity == "error":
        query = query.filter(TaskEvents.status.in_(ERROR_STATUSES))
    elif severity == "info":
        query = query.filter(
            (TaskEvents.status.is_(None)) | (TaskEvents.status.notin_(ERROR_STATUSES))
        )
    total = query.count()
    rows = (
        query.order_by(TaskEvents.created_at.desc()).offset(offset).limit(limit).all()
    )
    return {
        "campaign_id": project_id,
        "scope": "project",
        "severity": severity,
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "event_id": row.event_id,
                "task_id": row.task_id,
                "event_category": row.event_category,
                "event_type": row.event_type,
                "source": row.source,
                "action": row.action,
                "status": row.status,
                "severity": "error" if (row.status or "") in ERROR_STATUSES else "info",
                "message": row.message,
                "payload": row.payload,
                "created_at": _iso(row.created_at),
            }
            for row in rows
        ],
        "source_note": "数据源：task_events（项目事件日志）。进程/容器级运行日志与异常聚合尚未实现，不伪造。",
    }


@router.get("/project/statistics")
def project_statistics(
    ctx: AuthzContext = Depends(get_authz),
    db: Session = Depends(get_db),
    campaign_id: Optional[str] = Query(default=None),
    days: int = Query(default=7, ge=1, le=90),
) -> Dict[str, Any]:
    """项目任务统计：状态分布、执行结果分布、事件分类分布与按天趋势（只算本项目）。"""
    ctx.require(PROJECT_PERMISSION)
    project_id = _require_project_scope(ctx, campaign_id)
    task_ids = _task_ids_of_project(db, project_id)

    task_by_status = {
        (row[0] or "UNKNOWN"): int(row[1])
        for row in db.query(TestTasks.status, func.count(TestTasks.id))
        .filter(TestTasks.campaign_id == project_id)
        .group_by(TestTasks.status)
        .all()
    }
    execution_by_status = {
        (row[0] or "UNKNOWN"): int(row[1])
        for row in db.query(TaskExecutions.status, func.count(TaskExecutions.id))
        .filter(TaskExecutions.task_id.in_(task_ids))
        .group_by(TaskExecutions.status)
        .all()
    }
    event_by_category = {
        (row[0] or "unknown"): int(row[1])
        for row in db.query(TaskEvents.event_category, func.count(TaskEvents.id))
        .filter(TaskEvents.campaign_id == project_id)
        .group_by(TaskEvents.event_category)
        .all()
    }

    since = _since(days * 24)
    daily_rows = (
        db.query(func.date(TaskEvents.created_at), func.count(TaskEvents.id))
        .filter(TaskEvents.campaign_id == project_id, TaskEvents.created_at >= since)
        .group_by(func.date(TaskEvents.created_at))
        .all()
    )
    daily = [{"date": str(row[0]), "events": int(row[1])} for row in daily_rows]

    audit_by_action = {
        (row[0] or "unknown"): int(row[1])
        for row in db.query(AuditLog.action, func.count(AuditLog.id))
        .filter(AuditLog.campaign_id == project_id, AuditLog.created_at >= since)
        .group_by(AuditLog.action)
        .all()
    }

    return {
        "campaign_id": project_id,
        "scope": "project",
        "window_days": days,
        "tasks_by_status": task_by_status,
        "executions_by_status": execution_by_status,
        "events_by_category": event_by_category,
        "events_daily": daily,
        "audit_by_action": audit_by_action,
        "note": "统计范围仅限本项目；错误率按 task_executions.status=failed 计算，不混算全站调用。",
    }
