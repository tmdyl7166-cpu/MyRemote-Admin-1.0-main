"""攻方能力统一接口 API

- 目录：GET /capabilities、GET /capabilities/inventory、GET /capabilities/{key}
- 调用：POST /capabilities/{key}/invoke（管理员，且只对 available 能力生效）

`planned` 能力调用返回 `status=not_implemented`（HTTP 200），
这是统一的"未实现"表达，既不是成功也不是错误。
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import get_current_admin_user, get_current_user
from backend.db.base import get_db
from backend.db.models import EnvironmentTargets, TestEnvironments, Users
from backend.services import capabilities as caps
from backend.services.environment_service import extract_host, resolve_host_ips

router = APIRouter(prefix="/capabilities", tags=["capabilities"])


class CapabilityInvokeRequest(BaseModel):
    environment_id: str = Field(..., min_length=1)
    target_url: Optional[str] = Field(None, max_length=500)
    dry_run: bool = False


def _resolve_env(db: Session, ref: str) -> Optional[TestEnvironments]:
    return db.scalar(
        select(TestEnvironments).where(
            (TestEnvironments.id == ref) | (TestEnvironments.environment_id == ref)
        )
    )


@router.get("")
async def list_capabilities(
    category: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    rows = caps.list_capabilities(db, category=category, status=status_filter)
    return [caps.capability_to_dict(cap) for cap in rows]


@router.get("/inventory")
async def capability_inventory(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """能力盘点：available / planned 分开计数，并暴露"声明可用但没有 runner"的配置错误。"""
    return caps.capability_inventory(db)


@router.get("/{capability_key}")
async def get_capability(
    capability_key: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    cap = caps.get_capability(db, capability_key)
    if cap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="能力不存在")
    return caps.capability_to_dict(cap)


@router.post("/{capability_key}/invoke")
async def invoke_capability(
    capability_key: str,
    payload: CapabilityInvokeRequest,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_admin_user),
):
    """统一调用入口。

    仅 `available` 且绑定真实 runner 的能力可执行；其余返回 not_implemented。
    需要多步/审批的能力（authz、data_integrity）必须走任务执行链路，这里明确拒绝。
    """
    cap = caps.get_capability(db, capability_key)
    if cap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="能力不存在")

    if cap.status != "available":
        return caps.unified_result(
            capability_key=cap.capability_key,
            status=caps.RESULT_NOT_IMPLEMENTED,
            summary=f"能力 {cap.name} 尚未实现（{cap.status}），不提供执行结果",
            constraints={"kind": cap.kind, "status": cap.status, "runner_key": cap.runner_key},
        )

    env = _resolve_env(db, payload.environment_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")

    try:
        caps.validate_invocation(cap, env)
    except caps.CapabilityBlocked as exc:
        return caps.unified_result(
            capability_key=cap.capability_key,
            status=caps.RESULT_BLOCKED,
            summary=str(exc),
            error=str(exc),
            constraints={
                "environment_id": env.environment_id,
                "authorization_status": env.authorization_status,
                "isolation_level": env.isolation_level,
            },
        )

    # 只有 HTTP 基线探测在统一接口里直接可跑；其余真 runner 依赖任务上下文（目标、账号、审批）
    if cap.runner_key != "web_security_runner":
        return caps.unified_result(
            capability_key=cap.capability_key,
            status=caps.RESULT_BLOCKED,
            summary="该能力必须在任务链路中执行（需要策略评估、审批与目标绑定），不支持直连调用",
            constraints={"runner_key": cap.runner_key, "required_path": "/api/v1/tasks/{ref}/execute"},
        )

    if not payload.target_url:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="该能力需要 target_url")
    if payload.dry_run:
        return caps.unified_result(
            capability_key=cap.capability_key,
            status="dry_run",
            summary="dry_run：参数与授权校验通过，未发起真实请求",
            constraints={"environment_id": env.environment_id, "target_url": payload.target_url},
        )

    host = extract_host(payload.target_url)
    if not host:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="target_url 无法解析出主机")
    target = db.scalar(
        select(EnvironmentTargets).where(
            EnvironmentTargets.environment_id == env.id,
            EnvironmentTargets.address == host,
        )
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="目标主机未在环境中登记，拒绝执行（先登记目标再测试）",
        )
    expected_ips = list(target.verified_ips or []) or resolve_host_ips(host)
    result = caps.probe_http_baseline(
        caps.HttpProbePlan(
            url=payload.target_url,
            max_requests=2,
            timeout_seconds=5,
            expected_ips=expected_ips,
        )
    )
    return caps.unified_result(
        capability_key=cap.capability_key,
        status=result["status"],
        summary=result["summary"],
        findings=result["findings"],
        evidence=result["evidence"],
        metrics=result["metrics"],
        constraints={
            "environment_id": env.environment_id,
            "target_url": payload.target_url,
            "max_requests": 2,
            "timeout_seconds": 5,
        },
        error=result["error"],
    )
