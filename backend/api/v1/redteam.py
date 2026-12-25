"""红方设备测试中心 API（同意优先，不是远控）。

- GET  /redteam/guide                        这套东西能做什么、明确不做什么
- GET  /redteam/portal/detect?ua=            按 UA 识别设备系统（公共入口用）
- GET  /redteam/portal/catalog               客户端下载目录（只列真实存在的产物）
- GET  /redteam/portal/download/{os_family}  下载真实构建产物（不存在就是 404）
- POST /redteam/devices                      登记设备（一次性返回设备令牌，库只存哈希）
- GET  /redteam/devices                      设备列表（含在线状态推导）
- GET  /redteam/devices/{ref}                设备详情：授权历史 / 任务 / 事件
- POST /redteam/devices/{ref}/heartbeat      设备心跳（设备令牌鉴权）
- POST /redteam/devices/{ref}/consents       授予/撤销某项测试范围（留痕）
- POST /redteam/devices/{ref}/consents/revoke-all  一次性撤销全部
- POST /redteam/devices/{ref}/tasks          下发合成样本任务（四道闸门）
- GET  /redteam/devices/{ref}/tasks          该设备任务清单
- POST /redteam/devices/{ref}/tasks/pull     设备领取待执行任务（设备令牌鉴权）
- POST /redteam/devices/{ref}/tasks/{task_ref}/complete  设备回传结果（校验授权未撤销）
- GET  /redteam/events                       最近事件流（监控页轮询）
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import (
    AuthzContext,
    ensure_device_access,
    ensure_environment_access,
    environment_ids_of,
)
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import LabDevices, LabTasks, Users
from backend.redteam import SCOPES
from backend.redteam import activity_ledger as activity_ledger_service
from backend.redteam.authorization import consent_records, revoke
from backend.redteam.device_manager import device_status, heartbeat, registration
from backend.redteam.execution import queue as task_queue
from backend.redteam.portal import device_detection, download_center
from backend.redteam.telemetry import events as telemetry
from backend.services import platform_limits

router = APIRouter(prefix="/redteam", tags=["redteam"])

CAPABILITY_GUIDE = {
    "label": "红方设备测试中心（同意优先）",
    "what_it_does": (
        "登记你自己的测试设备，设备主动心跳上线，你按项授予测试范围（照片样本 / 联系人样本 / 文件样本），"
        "然后下发只使用合成样本的任务，回传结果带证据哈希"
    ),
    "what_you_get": [
        "设备台账：系统、型号、版本、在线状态（由心跳推导，不伪装在线）",
        "授权历史：谁在什么时候授予/撤销了哪一项，撤销立即生效",
        "任务清单：队列状态、合成样本条目、结果证据哈希",
        "事件流：注册 / 心跳 / 授权 / 任务 / 结果的时间线",
        "客户端下载：只给真实构建好的产物，没构建就显示构建命令",
    ],
    "what_it_wont_do": [
        "不做远控：没有远程桌面、没有命令执行、没有隐藏安装入口",
        "不绕过授权：任何 scope 未授予或已撤销，任务直接拒绝",
        "不读真实数据：只产出合成样本，不含真实照片/联系人/文件内容",
        "不做隐蔽保活：设备不心跳就是离线，前端如实显示最后在线时间",
    ],
}


def _device_or_404(db: Session, ref: str) -> LabDevices:
    device = registration.find_by_ref(db, ref)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="设备未登记")
    return device


def _device_auth(db: Session, ref: str, token: Optional[str]) -> LabDevices:
    device = _device_or_404(db, ref)
    if not token or registration._hash_token(token) != device.device_token_hash:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="设备令牌无效")
    return device


def _user_device(db: Session, ref: str, user: Users, permission: str = "device.read") -> LabDevices:
    """用户侧取设备：按"设备 → 环境 → 项目"校验归属（越权统一 404）。

    设备自身用 `X-Device-Token` 的接口（心跳 / 拉任务 / 回传）不走这里。
    """
    ctx = AuthzContext(db=db, user=user)
    return ensure_device_access(ctx, ref, permission)


class DeviceCreate(BaseModel):
    os_family: str = Field(..., max_length=20)
    model: Optional[str] = Field(None, max_length=120)
    os_version: Optional[str] = Field(None, max_length=60)
    agent_version: Optional[str] = Field(None, max_length=40)
    environment_id: Optional[str] = Field(None, max_length=80)
    note: Optional[str] = Field(None, max_length=500)


class ConsentRequest(BaseModel):
    scope: str = Field(..., max_length=40)
    action: str = Field("grant", max_length=10)
    reason: Optional[str] = Field(None, max_length=300)


class TaskCreate(BaseModel):
    kind: str = Field(..., max_length=30)


class TaskComplete(BaseModel):
    result: Dict[str, Any] = Field(...)


class HeartbeatRequest(BaseModel):
    model: Optional[str] = Field(None, max_length=120)
    os_version: Optional[str] = Field(None, max_length=60)
    agent_version: Optional[str] = Field(None, max_length=40)


@router.get("/guide")
def guide():
    return {**CAPABILITY_GUIDE, "scopes": SCOPES}


@router.get("/portal/detect")
def portal_detect(ua: Optional[str] = Query(None, max_length=400), db: Session = Depends(get_db)):
    detected = device_detection.detect(ua)
    detected["catalog"] = download_center.catalog()
    return detected


@router.get("/portal/catalog")
def portal_catalog():
    return download_center.catalog()


@router.get("/portal/download/{os_family}")
def portal_download(os_family: str):
    path = download_center.artifact_path(os_family)
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该平台还没有构建产物")
    return FileResponse(path, filename=path.name)


@router.post("/devices", status_code=status.HTTP_201_CREATED)
def create_device(
    payload: DeviceCreate,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    if payload.os_family not in ("ios", "android", "windows"):
        raise HTTPException(status_code=422, detail="os_family 只支持 ios / android / windows")
    ctx = AuthzContext(db=db, user=user)
    ctx.require("device.manage")
    if payload.environment_id:
        # 设备归属由"环境 → 项目"确定，环境必须在自己有权限的项目里
        env = ensure_environment_access(ctx, payload.environment_id, "device.manage")
        payload.environment_id = env.id
    elif not ctx.is_global_admin:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="非全局管理员登记设备必须指定自己有权限的环境（environment_id）",
        )
    device, token = registration.create_device(
        db,
        os_family=payload.os_family,
        model=payload.model,
        os_version=payload.os_version,
        agent_version=payload.agent_version,
        owner=user.username,
        environment_id=payload.environment_id,
        note=payload.note,
    )
    telemetry.emit(db, device, "device_registered", f"{user.username} 登记设备 {device.device_ref}", {"os_family": device.os_family})
    return {
        **registration.device_to_dict(device, False, None),
        "device_token": token,
        "token_notice": "令牌只返回这一次，请写进设备本地配置文件；服务端只存 sha256，丢失只能重新登记",
    }


@router.get("/devices")
def list_devices(
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
):
    ctx = AuthzContext(db=db, user=user)
    ctx.require("device.read")
    query = select(LabDevices)
    env_ids = environment_ids_of(ctx)
    if env_ids is not None:
        # 设备没有自己的 project_id：通过 environment_id → 环境 → 项目 在 SQL 阶段收敛
        query = query.where(LabDevices.environment_id.in_(env_ids))
    rows = db.scalars(query.order_by(LabDevices.created_at.desc()).limit(limit)).all()
    items = []
    for device in rows:
        online, seconds = device_status.evaluate(device)
        items.append(registration.device_to_dict(device, online, seconds))
    return {"items": items, "total": len(items)}


@router.get("/devices/{ref}")
def device_detail(ref: str, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    device = _user_device(db, ref, user, "device.read")
    online, seconds = device_status.evaluate(device)
    tasks = db.scalars(
        select(LabTasks).where(LabTasks.device_id == device.id).order_by(LabTasks.created_at.desc()).limit(50)
    ).all()
    return {
        **registration.device_to_dict(device, online, seconds),
        "consents": consent_records.history(db, device),
        "tasks": [task_queue.task_to_dict(task) for task in tasks],
        "events": telemetry.recent(db, limit=30, device_ref=device.device_ref),
    }


@router.post("/devices/{ref}/heartbeat")
def device_heartbeat(
    ref: str,
    payload: HeartbeatRequest,
    db: Session = Depends(get_db),
    x_device_token: Optional[str] = Header(None),
):
    device = _device_auth(db, ref, x_device_token)
    return heartbeat.record(db, device, payload.model_dump(exclude_none=True))


@router.post("/devices/{ref}/consents")
def set_consent(
    ref: str,
    payload: ConsentRequest,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    device = _user_device(db, ref, user, "device.manage")
    try:
        return consent_records.apply(
            db,
            device,
            scope=payload.scope,
            action=payload.action,
            actor=user.username,
            reason=payload.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/devices/{ref}/consents/revoke-all")
def revoke_all_consents(
    ref: str,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    device = _user_device(db, ref, user, "device.manage")
    return revoke.revoke_all(db, device, actor=user.username, reason="一次性撤销全部测试范围")


@router.post("/devices/{ref}/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    ref: str,
    payload: TaskCreate,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    device = _user_device(db, ref, user, "device.manage")
    try:
        task = task_queue.create(
            db,
            device,
            kind=payload.kind,
            actor=user.username,
            require_online=platform_limits.is_enabled(db, "redteam.require_online"),
            max_queued=int(platform_limits.get_value(db, "redteam.max_queued_tasks_per_device")),
        )
    except task_queue.TaskRejected as exc:
        code = status.HTTP_409_CONFLICT if exc.code in ("device_offline", "queue_full", "scope_revoked") else 422
        raise HTTPException(status_code=code, detail={"code": exc.code, "message": exc.message})
    return task_queue.task_to_dict(task)


@router.get("/devices/{ref}/tasks")
def list_tasks(
    ref: str,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
):
    device = _user_device(db, ref, user, "execution.read")
    rows = db.scalars(
        select(LabTasks).where(LabTasks.device_id == device.id).order_by(LabTasks.created_at.desc()).limit(limit)
    ).all()
    return {"items": [task_queue.task_to_dict(task) for task in rows]}


@router.post("/devices/{ref}/tasks/pull")
def pull_tasks(
    ref: str,
    db: Session = Depends(get_db),
    x_device_token: Optional[str] = Header(None),
):
    device = _device_auth(db, ref, x_device_token)
    rows = task_queue.pending_for(db, device)
    return {"items": [task_queue.task_to_dict(task) for task in rows], "count": len(rows)}


@router.post("/devices/{ref}/tasks/{task_ref}/complete")
def complete_task(
    ref: str,
    task_ref: str,
    payload: TaskComplete,
    db: Session = Depends(get_db),
    x_device_token: Optional[str] = Header(None),
):
    device = _device_auth(db, ref, x_device_token)
    if payload.result.get("synthetic") is not True:
        raise HTTPException(status_code=422, detail="结果必须带 synthetic=true：只接受合成样本")
    try:
        task = task_queue.complete(db, device, task_ref, payload.result)
    except task_queue.TaskRejected as exc:
        code = status.HTTP_404_NOT_FOUND if exc.code == "task_not_found" else status.HTTP_409_CONFLICT
        raise HTTPException(status_code=code, detail={"code": exc.code, "message": exc.message})
    return task_queue.task_to_dict(task)


@router.get("/events")
def recent_events(
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
    limit: int = Query(30, ge=1, le=200),
    device_ref: Optional[str] = Query(None, max_length=20),
):
    ctx = AuthzContext(db=db, user=user)
    ctx.require("execution.read")
    if device_ref:
        # 指定设备时先校验设备归属（越权统一 404）
        ensure_device_access(ctx, device_ref, "execution.read")
    env_ids = environment_ids_of(ctx)
    device_ids = None
    if env_ids is not None:
        device_ids = set(
            db.scalars(
                select(LabDevices.id).where(LabDevices.environment_id.in_(env_ids))
            ).all()
        )
    return {"items": telemetry.recent(db, limit=limit, device_ref=device_ref, device_ids=device_ids)}


@router.get("/activity-ledger")
def activity_ledger(
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    source: Optional[str] = Query(None, pattern="^(device_task|project_task)$"),
):
    """红方测试活动全链路台账：手段 / 设备 / 设备影响 / 状态 / 产出数据 / 留存 / 授权依据。

    只读聚合现有表，字段在库里不存在时返回 None 并登记 missing_dimensions，不填充示例值。
    项目范围在聚合查询里过滤（项目任务按 campaign_id，设备任务按 设备→环境→项目）。
    """
    ctx = AuthzContext(db=db, user=user)
    ctx.require("execution.read")
    return activity_ledger_service.build_ledger(
        db, limit=limit, offset=offset, source=source, campaign_ids=ctx.campaign_ids
    )
