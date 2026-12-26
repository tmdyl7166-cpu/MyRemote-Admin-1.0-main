"""持久化任务队列 + Worker API（TASK-QUEUE-001 / 迁移 0031）

权限约定（**不新增权限码**，复用既有码）：

| 能力 | 权限码 | 说明 |
| --- | --- | --- |
| 队列列表 / 详情 / 汇总 | `task.read` | 只返回当前身份可访问项目的条目 |
| 取消 / 重试 | `task.update` | 写操作，走审计 |
| Worker 列表 / 详情 / 历史 / 汇总 | `node.read` | 与执行节点同属执行侧基础设施 |
| Worker 注册 / 停用 / 轮换令牌 | `node.manage` | 仅全局管理员 |

**心跳**走 Worker 令牌（`X-Worker-Token`），不使用用户 JWT：Worker 是进程，不能借用人的会话。

项目隔离：队列条目通过 `campaign_id` 做 SQL 级过滤；`campaign_id IS NULL` 的历史条目
只对全局管理员可见（`include_unassigned=False`），避免"无项目归属"变成越权后门。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import TaskQueue, TestTasks, Users, Workers
from backend.developer_center.security.audit import write_audit
from backend.services import task_queue as service

router = APIRouter(prefix="/task-queue", tags=["task-queue"])
workers_router = APIRouter(prefix="/workers", tags=["workers"])


# --- 请求模型 ---

class CancelRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class RetryRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class WorkerRegister(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    host: Optional[str] = Field(default=None, max_length=255)
    process_id: Optional[int] = Field(default=None, ge=0)
    version: Optional[str] = Field(default=None, max_length=64)
    node_ref: Optional[str] = Field(default=None, description="可选：绑定到某个执行节点")
    max_concurrency: int = Field(default=2, ge=1, le=service.WORKER_MAX_CONCURRENCY_LIMIT)
    capability_tags: List[str] = Field(default_factory=list)
    capabilities: Optional[Dict[str, Any]] = Field(
        default=None,
        description="可选：注册时一并上报能力（os_name/arch/cpu_cores/memory_mb/declared_tools/"
        "runtime_versions/network_caps/environments），必须来自 Worker 本机自检",
    )
    notes: Optional[str] = Field(default=None, max_length=2000)


class WorkerCapabilitiesBody(BaseModel):
    """Worker 本机自检后上报的能力；只写显式给出的字段，不补默认值。"""

    os_name: Optional[str] = Field(default=None, max_length=32)
    arch: Optional[str] = Field(default=None, max_length=32)
    cpu_cores: Optional[int] = Field(default=None, ge=1, le=1024)
    memory_mb: Optional[int] = Field(default=None, ge=1, le=4_194_304)
    declared_tools: Optional[List[str]] = None
    runtime_versions: Optional[Dict[str, str]] = None
    network_caps: Optional[List[str]] = None
    environments: Optional[List[str]] = None
    capability_tags: Optional[List[str]] = None
    version: Optional[str] = Field(default=None, max_length=64)
    host: Optional[str] = Field(default=None, max_length=255)


class WorkerJobStartBody(BaseModel):
    lease_token: str = Field(min_length=8, max_length=64)
    generation: int = Field(ge=1)


class WorkerJobFinishBody(BaseModel):
    lease_token: str = Field(min_length=8, max_length=64)
    generation: int = Field(ge=1)
    status: str = Field(description="SUCCEEDED / FAILED / TIMEOUT")
    error: Optional[str] = Field(default=None, max_length=4000)
    execution_id: Optional[str] = Field(default=None, max_length=64)


class WorkerHeartbeatBody(BaseModel):
    running_tasks: Optional[int] = Field(default=None, ge=0, le=10000)
    max_concurrency: Optional[int] = Field(default=None, ge=1, le=service.WORKER_MAX_CONCURRENCY_LIMIT)
    capability_tags: Optional[List[str]] = None
    version: Optional[str] = Field(default=None, max_length=64)


class WorkerStatusUpdate(BaseModel):
    status: str = Field(description="offline（解除停用）/ draining（排空）/ disabled（停用）")
    note: Optional[str] = Field(default=None, max_length=1000)


# --- 内部 ---

def _visible_job(db: Session, ctx: AuthzContext, job_ref: str, permission: str) -> TaskQueue:
    """按 job_ref 取条目；不可见一律 404（不暴露"存在但无权"）。"""
    job = service.resolve_job(db, job_ref)
    if job is None or not ctx.can_access_campaign(job.campaign_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="队列条目不存在")
    ctx.require(permission, job.campaign_id)
    return job


def _job_payload(db: Session, job: TaskQueue) -> Dict[str, Any]:
    task = db.get(TestTasks, job.task_id)
    worker_ref = None
    if job.worker_pk:
        worker = db.get(Workers, job.worker_pk)
        worker_ref = worker.worker_ref if worker else None
    return service.job_to_dict(job, task=task, worker_ref=worker_ref)


# --- 队列 ---

@router.get("/summary")
async def queue_summary(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """队列汇总：全部来自 `task_queue` / `workers` 真实行，不补默认值。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("task.read")
    query = ctx.scope_query(select(TaskQueue), TaskQueue.campaign_id)
    jobs = list(db.scalars(query).all())
    workers = list(db.scalars(select(Workers)).all())
    data = service.summarize_jobs(db, jobs)
    data["workers"] = service.summarize_workers(workers)
    data["lease_seconds_default"] = service.DEFAULT_LEASE_SECONDS
    return data


@router.get("/jobs")
async def list_queue_jobs(
    job_status: Optional[str] = Query(default=None, alias="status"),
    campaign_id: Optional[str] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("task.read")
    query = ctx.scope_query(select(TaskQueue), TaskQueue.campaign_id)
    if campaign_id:
        project = ctx.ensure_project(campaign_id, "task.read")
        query = query.where(TaskQueue.campaign_id == project.id)
    if job_status:
        wanted = [item.strip().upper() for item in job_status.split(",") if item.strip()]
        unknown = [item for item in wanted if item not in service.QUEUE_STATUSES]
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"未知队列状态：{', '.join(unknown)}（可选 {', '.join(service.QUEUE_STATUSES)}）",
            )
        query = query.where(TaskQueue.status.in_(wanted))
    query = query.order_by(TaskQueue.created_at.desc()).limit(max(1, min(limit, 500)))
    jobs = list(db.scalars(query).all())
    return {
        "total": len(jobs),
        "summary": service.summarize_jobs(db, jobs),
        "items": [_job_payload(db, job) for job in jobs],
    }


@router.get("/jobs/{job_ref}")
async def get_queue_job(
    job_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    job = _visible_job(db, ctx, job_ref, "task.read")
    data = _job_payload(db, job)
    task = db.get(TestTasks, job.task_id)
    if task is not None:
        data["task"] = {
            "task_id": task.task_id,
            "name": task.name,
            "status": task.status,
            "campaign_id": task.campaign_id,
            "approved_at": task.approved_at.isoformat() if task.approved_at else None,
        }
    return data


@router.post("/jobs/{job_ref}/cancel")
async def cancel_queue_job(
    job_ref: str,
    payload: CancelRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """取消：排队中立即生效；执行中只登记请求（响应里 `effective` 说明真实结果）。"""
    ctx = AuthzContext(db=db, user=current_user)
    job = _visible_job(db, ctx, job_ref, "task.update")
    try:
        result = service.request_cancel(db, job, actor=current_user, reason=payload.reason)
    except service.JobNotCancellable as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    write_audit(
        action="task_queue.cancel",
        target_type="task_queue_job",
        target_ref=job.job_ref,
        actor=current_user,
        after={"status": result["job"].status, "effective": result["effective"], "reason": payload.reason},
        result="success",
        risk="medium",
        request=request,
        campaign_id=job.campaign_id,
    )
    data = _job_payload(db, result["job"])
    data["effective"] = result["effective"]
    data["detail"] = result["detail"]
    return data


@router.post("/jobs/{job_ref}/retry")
async def retry_queue_job(
    job_ref: str,
    payload: RetryRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """把失败 / 超时 / 已取消 / 死信条目重新入队（保留 attempt 历史）。"""
    ctx = AuthzContext(db=db, user=current_user)
    job = _visible_job(db, ctx, job_ref, "task.update")
    try:
        job = service.retry_job(db, job, actor=current_user)
    except service.JobNotCancellable as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.JobAlreadyQueued as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    write_audit(
        action="task_queue.retry",
        target_type="task_queue_job",
        target_ref=job.job_ref,
        actor=current_user,
        after={"status": job.status, "max_attempts": job.max_attempts, "reason": payload.reason},
        result="success",
        risk="medium",
        request=request,
        campaign_id=job.campaign_id,
    )
    return _job_payload(db, job)


# --- Worker ---

@workers_router.get("/summary")
async def workers_summary(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.read")
    workers = list(db.scalars(select(Workers)).all())
    return service.summarize_workers(workers)


@workers_router.get("")
async def list_workers(
    worker_status: Optional[str] = Query(default=None, alias="status"),
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.read")
    workers = list(db.scalars(select(Workers).order_by(Workers.created_at.desc()).limit(max(1, min(limit, 500)))).all())
    now = service.utcnow()
    rows = []
    for worker in workers:
        data = service.worker_to_dict(worker, now=now)
        if worker.node_pk:
            from backend.db.models import ExecutionNodes

            node = db.get(ExecutionNodes, worker.node_pk)
            data["node_ref"] = node.node_ref if node else None
        rows.append(data)
    if worker_status:
        wanted = {item.strip() for item in worker_status.split(",") if item.strip()}
        rows = [row for row in rows if row["status"] in wanted]
    return {
        "total": len(rows),
        "summary": service.summarize_workers(workers, now=now),
        "items": rows,
        "heartbeat_timeout_seconds": service.WORKER_HEARTBEAT_TIMEOUT_SECONDS,
    }


@workers_router.post("", status_code=status.HTTP_201_CREATED)
async def register_worker(
    payload: WorkerRegister,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """注册 Worker。响应里的 `token` 是**唯一一次**可见明文。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.manage")
    try:
        worker, plaintext = service.register_worker(
            db,
            name=payload.name,
            host=payload.host,
            process_id=payload.process_id,
            version=payload.version,
            node_ref=payload.node_ref,
            max_concurrency=payload.max_concurrency,
            capability_tags=payload.capability_tags,
            capabilities=payload.capabilities,
            notes=payload.notes,
            actor=current_user,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    write_audit(
        action="worker.register",
        target_type="worker",
        target_ref=worker.worker_ref,
        actor=current_user,
        after={
            "name": worker.name,
            "max_concurrency": worker.max_concurrency,
            "node_ref": payload.node_ref,
            "token_hint": f"…{worker.token_hint}",
        },
        result="success",
        risk="medium",
        request=request,
    )
    data = service.worker_to_dict(worker)
    data["token"] = plaintext
    data["token_notice"] = "明文令牌只在此响应中出现一次；服务端只保存 sha256 摘要"
    return data


@workers_router.post("/{worker_ref}/capabilities")
async def report_worker_capabilities(
    worker_ref: str,
    payload: WorkerCapabilitiesBody,
    request: Request,
    db: Session = Depends(get_db),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
):
    """Worker 上报本机检测到的能力（令牌认证）。

    TASK-QUEUE-002：能力不能只由服务端猜，必须由 Worker 在本机检测后上报；
    调度器只按这里写入的真实字段做匹配，未上报的字段视为不具备。
    """
    if not x_worker_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Worker 令牌 X-Worker-Token"
        )
    try:
        worker = service.authenticate_worker(db, worker_ref, x_worker_token)
    except service.InvalidWorkerToken as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Worker 令牌无效") from exc
    fields = payload.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="能力上报不能为空"
        )
    try:
        worker = service.set_worker_capabilities(db, worker, payload=fields, actor=None)
    except service.WorkerError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    write_audit(
        action="worker.capabilities",
        target_type="worker",
        target_ref=worker.worker_ref,
        actor=None,
        after={"changed": sorted(fields.keys())},
        result="success",
        risk="low",
        request=request,
    )
    return service.worker_to_dict(worker)


@workers_router.post("/{worker_ref}/jobs/claim")
async def worker_claim_job(
    worker_ref: str,
    db: Session = Depends(get_db),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
):
    """Worker 拉取一条可执行条目（令牌认证）。

    调度规则在服务层：先判 Worker 停用/排空、绑定节点状态、并发余量，再按
    `requirements` 与 Worker **自报能力**逐条匹配；不匹配就不领，不做"在线就派"。
    没有可领条目返回 204（不是错误）。
    """
    if not x_worker_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Worker 令牌 X-Worker-Token"
        )
    try:
        worker = service.authenticate_worker(db, worker_ref, x_worker_token)
    except service.InvalidWorkerToken as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Worker 令牌无效") from exc
    except service.WorkerDisabled as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    job = service.claim_job(db, worker)
    if job is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    payload = _job_payload(db, job)
    payload["lease_token"] = job.lease_token
    payload["lease_expires_at"] = job.lease_expires_at.isoformat() if job.lease_expires_at else None
    payload["lease_seconds"] = job.lease_seconds
    payload["timeout_seconds"] = job.timeout_seconds
    task = db.get(TestTasks, job.task_id)
    if task is not None:
        payload["task"] = {
            "task_id": task.task_id,
            "name": task.name,
            "scenario_id": task.scenario_id,
            "tool_id": task.tool_id,
            "target": task.target,
            "environment_id": task.environment_id,
            "operation_mode": task.operation_mode,
        }
    return payload


@workers_router.post("/{worker_ref}/jobs/{job_ref}/start")
async def worker_start_job(
    worker_ref: str,
    job_ref: str,
    payload: WorkerJobStartBody,
    db: Session = Depends(get_db),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
):
    """Worker 宣告开始执行；代次不匹配 → 409（旧执行者不能启动新一代执行）。"""
    if not x_worker_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Worker 令牌 X-Worker-Token"
        )
    try:
        worker = service.authenticate_worker(db, worker_ref, x_worker_token)
    except service.InvalidWorkerToken as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Worker 令牌无效") from exc
    job = service.resolve_job(db, job_ref)
    if job is None or job.worker_pk != worker.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该 Worker 名下没有这个条目")
    try:
        service.start_job(db, job, lease_token=payload.lease_token, generation=payload.generation)
    except service.InvalidLease as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.QueueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _job_payload(db, job)


@workers_router.post("/{worker_ref}/jobs/{job_ref}/finish")
async def worker_finish_job(
    worker_ref: str,
    job_ref: str,
    payload: WorkerJobFinishBody,
    db: Session = Depends(get_db),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
):
    """Worker 回写结果；**必须带当前代次**，旧代次结果被拒绝（fencing）。

    只允许 SUCCEEDED / FAILED / TIMEOUT —— Worker 无权把条目写成 CANCELLED / DEAD_LETTER
    （那是服务端与管理员的行为）。
    """
    if not x_worker_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Worker 令牌 X-Worker-Token"
        )
    if payload.status not in ("SUCCEEDED", "FAILED", "TIMEOUT"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Worker 只能提交 SUCCEEDED / FAILED / TIMEOUT",
        )
    try:
        worker = service.authenticate_worker(db, worker_ref, x_worker_token)
    except service.InvalidWorkerToken as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Worker 令牌无效") from exc
    job = service.resolve_job(db, job_ref)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="队列条目不存在")
    try:
        service.finish_job(
            db,
            job,
            lease_token=payload.lease_token,
            generation=payload.generation,
            status=payload.status,
            error=payload.error,
            execution_id=payload.execution_id,
        )
    except service.InvalidLease as exc:
        # 旧代次 / 令牌不符：409 且不动条目，防止旧 Worker 覆盖新执行者
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.QueueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _job_payload(db, job)


@workers_router.post("/{worker_ref}/heartbeat")
async def worker_heartbeat(
    worker_ref: str,
    payload: WorkerHeartbeatBody,
    db: Session = Depends(get_db),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
):
    """Worker 心跳（令牌认证，不需要用户 JWT；心跳体不含任何指令）。"""
    if not x_worker_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Worker 令牌 X-Worker-Token"
        )
    try:
        worker = service.worker_heartbeat(
            db,
            worker_ref=worker_ref,
            token=x_worker_token,
            running_tasks=payload.running_tasks,
            max_concurrency=payload.max_concurrency,
            capability_tags=payload.capability_tags,
            version=payload.version,
        )
    except service.InvalidWorkerToken as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Worker 令牌无效") from exc
    except service.WorkerDisabled as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    info = service.effective_worker_status(worker)
    return {
        "worker_ref": worker.worker_ref,
        "status": info["status"],
        "running_tasks": worker.running_tasks,
        "available_slots": max(0, int(worker.max_concurrency or 0) - int(worker.running_tasks or 0)),
        "next_heartbeat_seconds": service.WORKER_HEARTBEAT_TIMEOUT_SECONDS // 3,
    }


@workers_router.get("/{worker_ref}/events")
async def worker_events(
    worker_ref: str,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.read")
    worker = service.resolve_worker(db, worker_ref)
    if worker is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker 不存在")
    return [service.worker_event_to_dict(e) for e in service.list_worker_events(db, worker, limit=limit)]


@workers_router.get("/{worker_ref}")
async def get_worker(
    worker_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.read")
    worker = service.resolve_worker(db, worker_ref)
    if worker is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker 不存在")
    data = service.worker_to_dict(worker)
    if worker.node_pk:
        from backend.db.models import ExecutionNodes

        node = db.get(ExecutionNodes, worker.node_pk)
        data["node_ref"] = node.node_ref if node else None
    data["events"] = [service.worker_event_to_dict(e) for e in service.list_worker_events(db, worker, limit=20)]
    open_jobs = list(
        db.scalars(
            select(TaskQueue)
            .where(TaskQueue.worker_pk == worker.id, TaskQueue.status.in_(service.OPEN_STATUSES))
            .order_by(TaskQueue.created_at.desc())
        ).all()
    )
    data["open_jobs"] = [_job_payload(db, job) for job in open_jobs]
    return data


@workers_router.post("/{worker_ref}/status")
async def update_worker_status(
    worker_ref: str,
    payload: WorkerStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """人工停用 / 排空 / 解除停用。**不能**把 Worker 人工设为在线（在线只能由心跳产生）。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.manage")
    worker = service.resolve_worker(db, worker_ref)
    if worker is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker 不存在")
    before = worker.configured_status
    try:
        worker = service.set_worker_status(db, worker, status=payload.status, actor=current_user, note=payload.note)
    except service.InvalidWorkerStatus as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    write_audit(
        action="worker.status",
        target_type="worker",
        target_ref=worker.worker_ref,
        actor=current_user,
        before={"configured_status": before},
        after={"configured_status": worker.configured_status, "note": payload.note},
        result="success",
        risk="medium",
        request=request,
    )
    return service.worker_to_dict(worker)


@workers_router.post("/{worker_ref}/rotate-token")
async def rotate_worker_token(
    worker_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """轮换 Worker 令牌：旧令牌立即失效，新明文只在本响应出现一次。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.manage")
    worker = service.resolve_worker(db, worker_ref)
    if worker is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker 不存在")
    worker, plaintext = service.rotate_worker_token(db, worker, actor=current_user)
    write_audit(
        action="worker.rotate_token",
        target_type="worker",
        target_ref=worker.worker_ref,
        actor=current_user,
        after={"token_hint": f"…{worker.token_hint}"},
        result="success",
        risk="high",
        request=request,
    )
    data = service.worker_to_dict(worker)
    data["token"] = plaintext
    data["token_notice"] = "旧令牌已失效；明文只在此响应中出现一次"
    return data
