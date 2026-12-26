"""AI Red Team - 测试任务管理 API

任务绑定：项目 + 测试环境 + 授权目标 + 测试场景 + 测试工具 + 创建人 + 审批记录。
状态机：PLANNED → SUBMITTED → APPROVED → ATTEMPTED → EXECUTED / FAILED / BLOCKED；
支持 APPROVED ↔ PAUSED、未完成任务的 CANCELLED、审批 REJECTED。
所有创建 / 提交 / 批准 / 执行操作均强制经过 Policy Engine 检查并落库 policy_evaluations。
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.core.authz import AuthzContext, NOT_FOUND_DETAIL
from backend.core.security import get_current_active_superuser, get_current_user
from backend.db.base import get_db
from backend.db.models import (
    AttackScenarios,
    EnvironmentTargets,
    EvidenceRecords,
    PolicyEvaluations,
    TaskApprovals,
    TaskEvents,
    TaskExecutions,
    TaskSteps,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    TestTools,
    Users,
)
from backend.services.events import event_to_dict, normalize_task_status, record_task_event
from backend.services.evidence_service import evidence_to_dict
from backend.services.execution_runner import enqueue_task_execution
from backend.services.task_queue import JobAlreadyQueued
from backend.services.executor import (
    InvalidTaskState,
    PolicyDenied,
    execute_task,
    execution_to_dict,
)
from backend.services.policy_engine import PolicyResult, evaluate_task_policy
from backend.services.steps import list_steps, step_to_dict

router = APIRouter(prefix="/tasks", tags=["tasks"])

TASK_STATUSES = {
    "PLANNED", "SUBMITTED", "APPROVED", "REJECTED", "ATTEMPTED",
    "PAUSED", "EXECUTED", "FAILED", "BLOCKED", "CANCELLED",
}
CANCELLABLE_STATUSES = {"PLANNED", "SUBMITTED", "APPROVED", "PAUSED", "REJECTED"}


class TaskCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    description: Optional[str] = Field(None, max_length=2000)
    campaign_id: str = Field(..., min_length=1, description="项目 UUID 或项目编号")
    environment_id: str = Field(..., min_length=1, description="环境 UUID 或环境编号")
    scenario_id: str = Field(..., min_length=1, description="场景 UUID 或场景编号")
    tool_id: str = Field(..., min_length=1, description="工具 UUID / 工具编号 / plugin_key")
    target: str = Field(..., min_length=1, max_length=255, description="环境登记目标 target_id")
    priority: int = Field(5, ge=1, le=10)
    evidence_requirements: Optional[Dict[str, Any]] = None


class TaskUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    description: Optional[str] = Field(None, max_length=2000)
    environment_id: Optional[str] = None
    scenario_id: Optional[str] = None
    tool_id: Optional[str] = None
    target: Optional[str] = Field(None, min_length=1, max_length=255)
    priority: Optional[int] = Field(None, ge=1, le=10)
    evidence_requirements: Optional[Dict[str, Any]] = None


class TaskActionRequest(BaseModel):
    comment: Optional[str] = Field(None, max_length=1000)


class QueueDispatchRequest(BaseModel):
    """TASK-QUEUE-002：异步执行时的派发要求（不传 = 不限制，由任意合格 Worker 领取）。"""

    requirements: Optional[Dict[str, Any]] = Field(
        None,
        description='派发要求：{"os","arch","tools","env_types","min_memory_mb"}，空值表示不限制',
    )
    priority: Optional[int] = Field(None, ge=0, le=100)
    max_attempts: Optional[int] = Field(None, ge=1, le=10)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _resolve_project(db: Session, ref: str) -> Optional[TestCampaigns]:
    return db.scalar(select(TestCampaigns).where((TestCampaigns.id == ref) | (TestCampaigns.campaign_id == ref)))


def _resolve_env(db: Session, ref: str) -> Optional[TestEnvironments]:
    return db.scalar(select(TestEnvironments).where((TestEnvironments.id == ref) | (TestEnvironments.environment_id == ref)))


def _resolve_scenario(db: Session, ref: str) -> Optional[AttackScenarios]:
    return db.scalar(select(AttackScenarios).where((AttackScenarios.id == ref) | (AttackScenarios.scenario_id == ref)))


def _resolve_tool(db: Session, ref: str) -> Optional[TestTools]:
    return db.scalar(
        select(TestTools).where((TestTools.id == ref) | (TestTools.tool_id == ref) | (TestTools.plugin_key == ref))
    )


def _resolve_task(db: Session, ref: str) -> Optional[TestTasks]:
    return db.scalar(select(TestTasks).where((TestTasks.id == ref) | (TestTasks.task_id == ref)))


def _can_access_task(db: Session, user: Users, task: TestTasks) -> bool:
    """项目级可见性：全局管理员 或 任务所属项目的有效成员（角色权限不在这里判）。"""
    ctx = AuthzContext(db=db, user=user)
    return ctx.can_access_campaign(task.campaign_id)


def _task_to_dict(db: Session, task: TestTasks) -> Dict[str, Any]:
    project = db.get(TestCampaigns, task.campaign_id) if task.campaign_id else None
    env = db.get(TestEnvironments, task.environment_id) if task.environment_id else None
    scenario = db.get(AttackScenarios, task.scenario_id) if task.scenario_id else None
    tool = db.get(TestTools, task.tool_id) if task.tool_id else None
    return {
        "id": task.id,
        "task_id": task.task_id,
        "name": task.name,
        "description": task.description,
        "campaign_id": task.campaign_id,
        "campaign_code": project.campaign_id if project else None,
        "campaign_name": project.name if project else None,
        "environment_id": task.environment_id,
        "environment_code": env.environment_id if env else None,
        "environment_name": env.name if env else None,
        "scenario_id": task.scenario_id,
        "scenario_code": scenario.scenario_id if scenario else None,
        "scenario_name": scenario.name if scenario else None,
        "tool_id": task.tool_id,
        "tool_code": tool.tool_id if tool else None,
        "tool_name": tool.name if tool else None,
        "plugin_key": tool.plugin_key if tool else None,
        "target": task.target,
        "priority": task.priority,
        "status": normalize_task_status(task.status),
        "policy_decision": task.policy_decision,
        "laboratory_id": task.laboratory_id,
        "operation_mode": task.operation_mode,
        "mode_policy_version": task.mode_policy_version,
        "evidence_requirements": task.evidence_requirements or {},
        "created_by": task.created_by,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "submitted_at": task.submitted_at,
        "approved_at": task.approved_at,
        "approved_by": task.approved_by,
        "paused_at": task.paused_at,
        "reject_reason": task.reject_reason,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
    }


def _deny(result: PolicyResult) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"message": "策略检查未通过", "policy": result.to_dict()},
    )


def _policy_denied(result: PolicyResult) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"message": "策略拒绝执行", "policy": result.to_dict()},
    )


def _require_task(
    db: Session, task_ref: str, user: Users, permission: str = "task.read"
) -> TestTasks:
    """取任务并做项目级隔离 + 权限码校验（越权统一 404，不泄露存在性）。"""
    task = _resolve_task(db, task_ref)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    ctx = AuthzContext(db=db, user=user)
    if not ctx.can_access_campaign(task.campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=task.campaign_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    ctx.require(permission, task.campaign_id)
    return task


# --- 端点：任务列表与创建 ---

@router.get("")
async def list_tasks(
    campaign_id: Optional[str] = None,
    task_status: Optional[str] = None,
    environment_id: Optional[str] = None,
    scenario_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    # 项目级隔离在 SQL 阶段完成：非全局管理员只能查到自己是成员的项目下的任务
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("task.read")
    rows = db.scalars(
        ctx.scope_query(
            select(TestTasks).order_by(TestTasks.created_at.desc()), TestTasks.campaign_id
        )
    ).all()
    project_id_filter = None
    env_id_filter = None
    scenario_id_filter = None
    if campaign_id:
        project = _resolve_project(db, campaign_id)
        project_id_filter = project.id if project else "__none__"
    if environment_id:
        env = _resolve_env(db, environment_id)
        env_id_filter = env.id if env else "__none__"
    if scenario_id:
        scenario = _resolve_scenario(db, scenario_id)
        scenario_id_filter = scenario.id if scenario else "__none__"
    result = []
    for task in rows:
        if project_id_filter and task.campaign_id != project_id_filter:
            continue
        if env_id_filter and task.environment_id != env_id_filter:
            continue
        if scenario_id_filter and task.scenario_id != scenario_id_filter:
            continue
        if task_status and normalize_task_status(task.status) != normalize_task_status(task_status):
            continue
        result.append(_task_to_dict(db, task))
    return result


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """创建测试任务（强制通过 Policy Engine create 阶段检查）"""
    project = _resolve_project(db, payload.campaign_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试项目不存在")
    # 项目归属 + task.create 权限：越权统一 404（不暴露项目是否存在）
    ctx = AuthzContext(db=db, user=current_user)
    ctx.ensure_campaign(project.id, "task.create")
    env = _resolve_env(db, payload.environment_id)
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    if env.project_id != project.id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="测试环境不属于该测试项目")
    scenario = _resolve_scenario(db, payload.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试场景不存在")
    tool = _resolve_tool(db, payload.tool_id)
    if tool is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试工具不存在")

    # 三级攻防模式：任务创建时冻结实验室、当前模式与策略版本（无实验室按 L1）
    from backend.services import operation_modes as modes

    laboratory = modes.laboratory_for_environment(db, env.id)
    created_mode = "L1"
    created_policy_version = None
    if laboratory is not None:
        mode_config = modes.get_config(db, laboratory)
        if mode_config is not None:
            created_mode = mode_config.current_mode or "L1"
            created_policy_version = mode_config.policy_version

    now = _utcnow()
    task = TestTasks(
        id=str(uuid.uuid4()),
        task_id=f"TASK-{uuid.uuid4().hex[:8].upper()}",
        campaign_id=project.id,
        name=payload.name,
        description=payload.description,
        platform="attack_simulation",
        scope={
            "target": payload.target,
            "environment_id": env.environment_id,
            "scenario_id": scenario.scenario_id,
            "tool_id": tool.tool_id,
        },
        status="PLANNED",
        environment_id=env.id,
        scenario_id=scenario.id,
        tool_id=tool.id,
        target=payload.target,
        priority=payload.priority,
        evidence_requirements=payload.evidence_requirements or (scenario.evidence_requirements or {}),
        created_by=current_user.id,
        created_at=now,
        updated_at=now,
        laboratory_id=laboratory.id if laboratory is not None else None,
        operation_mode=created_mode,
        mode_policy_version=created_policy_version,
    )

    policy = evaluate_task_policy(db, current_user, task, "create")
    if not policy.allowed:
        db.commit()  # 保留策略检查记录（任务未创建）
        raise _deny(policy)

    task.policy_decision = policy.decision
    db.add(task)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="task_planned",
        status="PLANNED",
        action="create_task",
        source="api",
        message=f"创建测试任务 {task.task_id}（场景 {scenario.scenario_id} / 工具 {tool.tool_id} / 目标 {payload.target}）",
        payload={
            "policy_evaluation_id": policy.evaluation_id,
            "policy_decision": policy.decision,
            "requires_approval": policy.requires_approval,
            "created_by": current_user.id,
        },
    )
    db.commit()
    db.refresh(task)
    data = _task_to_dict(db, task)
    data["policy"] = policy.to_dict()
    return data


@router.get("/{task_ref}")
async def get_task(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    task = _require_task(db, task_ref, current_user)
    return _task_to_dict(db, task)


@router.put("/{task_ref}")
async def update_task(
    task_ref: str,
    payload: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """编辑待执行任务（仅 PLANNED 状态）；修改绑定后重新执行 Policy Engine 检查"""
    task = _require_task(db, task_ref, current_user, "task.update")
    current_status = normalize_task_status(task.status)
    if current_status != "PLANNED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"仅 PLANNED 状态任务可编辑（当前 {current_status}）")

    new_env_id = task.environment_id
    new_scenario_id = task.scenario_id
    new_tool_id = task.tool_id
    new_target = task.target

    if payload.environment_id is not None:
        env = _resolve_env(db, payload.environment_id)
        if env is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
        if env.project_id != task.campaign_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="测试环境不属于该测试项目")
        new_env_id = env.id
    if payload.scenario_id is not None:
        scenario = _resolve_scenario(db, payload.scenario_id)
        if scenario is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试场景不存在")
        new_scenario_id = scenario.id
    if payload.tool_id is not None:
        tool = _resolve_tool(db, payload.tool_id)
        if tool is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试工具不存在")
        new_tool_id = tool.id
    if payload.target is not None:
        new_target = payload.target

    probe = TestTasks(
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        environment_id=new_env_id,
        scenario_id=new_scenario_id,
        tool_id=new_tool_id,
        target=new_target,
        approved_by=task.approved_by,
        approved_at=task.approved_at,
    )
    policy = evaluate_task_policy(db, current_user, probe, "create")
    if not policy.allowed:
        db.commit()  # 保留策略检查记录（任务不修改）
        raise _deny(policy)

    task.environment_id = new_env_id
    task.scenario_id = new_scenario_id
    task.tool_id = new_tool_id
    task.target = new_target
    if payload.name is not None:
        task.name = payload.name
    if payload.description is not None:
        task.description = payload.description
    if payload.priority is not None:
        task.priority = payload.priority
    if payload.evidence_requirements is not None:
        task.evidence_requirements = payload.evidence_requirements
    task.policy_decision = policy.decision
    task.status = "PLANNED"
    task.updated_at = _utcnow()
    db.add(task)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="task_updated",
        status="PLANNED",
        action="update_task",
        source="api",
        message=f"编辑待执行任务 {task.task_id}",
        payload={"policy_evaluation_id": policy.evaluation_id, "updated_by": current_user.id},
    )
    db.commit()
    db.refresh(task)
    data = _task_to_dict(db, task)
    data["policy"] = policy.to_dict()
    return data


# --- 端点：审批流程 ---

@router.post("/{task_ref}/submit")
async def submit_task(
    task_ref: str,
    payload: TaskActionRequest = TaskActionRequest(),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """提交审批（PLANNED → SUBMITTED），强制通过 Policy Engine submit 阶段检查"""
    task = _require_task(db, task_ref, current_user, "task.update")
    current_status = normalize_task_status(task.status)
    if current_status != "PLANNED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"仅 PLANNED 状态任务可提交审批（当前 {current_status}）")
    policy = evaluate_task_policy(db, current_user, task, "submit")
    if not policy.allowed:
        db.commit()
        raise _deny(policy)

    now = _utcnow()
    task.status = "SUBMITTED"
    task.submitted_at = now
    task.updated_at = now
    task.policy_decision = policy.decision
    db.add(task)
    db.add(TaskApprovals(
        id=str(uuid.uuid4()),
        approval_id=f"APR-{uuid.uuid4().hex[:10].upper()}",
        task_id=task.id,
        action="submitted",
        actor_id=current_user.id,
        comment=payload.comment,
        created_at=now,
    ))
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="approval_submitted",
        status="SUBMITTED",
        action="submit_task",
        source="api",
        message=f"任务 {task.task_id} 已提交人工审批",
        payload={
            "policy_evaluation_id": policy.evaluation_id,
            "policy_decision": policy.decision,
            "requires_approval": policy.requires_approval,
            "actor_id": current_user.id,
        },
    )
    db.commit()
    db.refresh(task)
    data = _task_to_dict(db, task)
    data["policy"] = policy.to_dict()
    return data


@router.post("/{task_ref}/approve")
async def approve_task(
    task_ref: str,
    payload: TaskActionRequest = TaskActionRequest(),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """批准任务（SUBMITTED → APPROVED，仅超级管理员，走 Policy Engine approve 阶段）"""
    task = _require_task(db, task_ref, current_user, "task.approve")
    current_status = normalize_task_status(task.status)
    if current_status != "SUBMITTED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"仅 SUBMITTED 状态任务可批准（当前 {current_status}）")
    policy = evaluate_task_policy(db, current_user, task, "approve")
    if not policy.allowed:
        db.commit()
        raise _deny(policy)

    now = _utcnow()
    task.status = "APPROVED"
    task.approved_by = current_user.id
    task.approved_at = now
    task.updated_at = now
    task.policy_decision = policy.decision
    db.add(task)
    db.add(TaskApprovals(
        id=str(uuid.uuid4()),
        approval_id=f"APR-{uuid.uuid4().hex[:10].upper()}",
        task_id=task.id,
        action="approved",
        actor_id=current_user.id,
        comment=payload.comment,
        created_at=now,
    ))
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="task_approved",
        status="APPROVED",
        action="approve_task",
        source="api",
        message=f"任务 {task.task_id} 已由 {current_user.username} 批准",
        payload={"policy_evaluation_id": policy.evaluation_id, "actor_id": current_user.id, "comment": payload.comment},
    )
    db.commit()
    db.refresh(task)
    data = _task_to_dict(db, task)
    data["policy"] = policy.to_dict()
    return data


@router.post("/{task_ref}/reject")
async def reject_task(
    task_ref: str,
    payload: TaskActionRequest = TaskActionRequest(),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """拒绝任务（SUBMITTED → REJECTED，仅超级管理员）"""
    task = _require_task(db, task_ref, current_user, "task.approve")
    current_status = normalize_task_status(task.status)
    if current_status != "SUBMITTED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"仅 SUBMITTED 状态任务可拒绝（当前 {current_status}）")
    now = _utcnow()
    task.status = "REJECTED"
    task.reject_reason = payload.comment or "审批拒绝"
    task.updated_at = now
    db.add(task)
    db.add(TaskApprovals(
        id=str(uuid.uuid4()),
        approval_id=f"APR-{uuid.uuid4().hex[:10].upper()}",
        task_id=task.id,
        action="rejected",
        actor_id=current_user.id,
        comment=payload.comment,
        created_at=now,
    ))
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="task_rejected",
        status="REJECTED",
        action="reject_task",
        source="api",
        message=f"任务 {task.task_id} 已被拒绝：{task.reject_reason}",
        payload={"actor_id": current_user.id, "comment": payload.comment},
    )
    db.commit()
    db.refresh(task)
    return _task_to_dict(db, task)


# --- 端点：执行 / 暂停 / 恢复 / 取消 ---

@router.post("/{task_ref}/execute")
async def execute_task_endpoint(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """执行已批准任务：调用受限执行器，强制 Policy Engine execute 阶段检查"""
    task = _require_task(db, task_ref, current_user, "execution.run")
    current_status = normalize_task_status(task.status)
    if current_status != "APPROVED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"仅 APPROVED 状态任务可执行（当前 {current_status}）")
    try:
        execution = await run_in_threadpool(execute_task, db, task, current_user)
    except PolicyDenied as exc:
        raise _policy_denied(exc.result)
    except InvalidTaskState as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    db.refresh(task)
    return {"task": _task_to_dict(db, task), "execution": execution_to_dict(execution)}


@router.post("/{task_ref}/execute-async", status_code=status.HTTP_202_ACCEPTED)
async def execute_task_async(
    task_ref: str,
    payload: Optional[QueueDispatchRequest] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """后台执行已批准任务：立即返回 202，执行过程通过步骤/执行记录轮询

    TASK-QUEUE-001：执行请求写入**持久化队列**（`task_queue`）后立即返回 202，
    由 Worker 领取执行；进程重启不会丢队列。同一任务已有未结束条目返回 409。
    """
    task = _require_task(db, task_ref, current_user, "execution.run")
    current_status = normalize_task_status(task.status)
    if current_status != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"仅 APPROVED 状态任务可执行（当前 {current_status}）",
        )
    try:
        job = enqueue_task_execution(
            db,
            task,
            current_user,
            **(
                {
                    "requirements": payload.requirements,
                    "priority": payload.priority,
                    "max_attempts": payload.max_attempts,
                }
                if payload is not None
                else {}
            ),
        )
    except JobAlreadyQueued as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.refresh(task)
    return {
        "task": _task_to_dict(db, task),
        "accepted": True,
        "mode": "queued",
        "job": {
            "job_ref": job.job_ref,
            "status": job.status,
            "priority": job.priority,
            "attempt": job.attempt,
            "max_attempts": job.max_attempts,
            "generation": int(job.generation or 1),
            "requirements": job.requirements or {},
        },
        "poll": {
            "job": f"/api/v1/task-queue/jobs/{job.job_ref}",
            "steps": f"/api/v1/tasks/{task.task_id}/steps",
            "executions": f"/api/v1/tasks/{task.task_id}/executions",
        },
    }


@router.get("/{task_ref}/steps")
async def list_task_steps(
    task_ref: str,
    execution_id: Optional[str] = Query(None, description="仅返回指定一次执行的步骤"),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """查询任务执行步骤（Phase 1.4：步骤级状态、耗时与错误）"""
    task = _require_task(db, task_ref, current_user)
    steps = list_steps(db, task.id, execution_id)
    return {
        "task_id": task.task_id,
        "execution_id": execution_id,
        "count": len(steps),
        "steps": [step_to_dict(step) for step in steps],
    }


@router.post("/{task_ref}/pause")
async def pause_task(
    task_ref: str,
    payload: TaskActionRequest = TaskActionRequest(),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """暂停已批准任务（APPROVED → PAUSED）"""
    task = _require_task(db, task_ref, current_user, "task.update")
    current_status = normalize_task_status(task.status)
    if current_status != "APPROVED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"仅 APPROVED 状态任务可暂停（当前 {current_status}）")
    now = _utcnow()
    task.status = "PAUSED"
    task.paused_at = now
    task.updated_at = now
    db.add(task)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="task_paused",
        status="PAUSED",
        action="pause_task",
        source="api",
        message=f"任务 {task.task_id} 已暂停",
        payload={"actor_id": current_user.id, "comment": payload.comment},
    )
    db.commit()
    db.refresh(task)
    return _task_to_dict(db, task)


@router.post("/{task_ref}/resume")
async def resume_task(
    task_ref: str,
    payload: TaskActionRequest = TaskActionRequest(),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """恢复已暂停任务（PAUSED → APPROVED）"""
    task = _require_task(db, task_ref, current_user, "task.update")
    current_status = normalize_task_status(task.status)
    if current_status != "PAUSED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"仅 PAUSED 状态任务可恢复（当前 {current_status}）")
    now = _utcnow()
    task.status = "APPROVED"
    task.paused_at = None
    task.updated_at = now
    db.add(task)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="task_resumed",
        status="APPROVED",
        action="resume_task",
        source="api",
        message=f"任务 {task.task_id} 已恢复为 APPROVED",
        payload={"actor_id": current_user.id, "comment": payload.comment},
    )
    db.commit()
    db.refresh(task)
    return _task_to_dict(db, task)


@router.post("/{task_ref}/cancel")
async def cancel_task(
    task_ref: str,
    payload: TaskActionRequest = TaskActionRequest(),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """取消未完成任务（PLANNED/SUBMITTED/APPROVED/PAUSED/REJECTED → CANCELLED）"""
    task = _require_task(db, task_ref, current_user, "task.update")
    current_status = normalize_task_status(task.status)
    if current_status not in CANCELLABLE_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"当前状态 {current_status} 不允许取消")
    now = _utcnow()
    task.status = "CANCELLED"
    task.updated_at = now
    db.add(task)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="task_cancelled",
        status="CANCELLED",
        action="cancel_task",
        source="api",
        message=f"任务 {task.task_id} 已取消",
        payload={"actor_id": current_user.id, "previous_status": current_status, "comment": payload.comment},
    )
    db.commit()
    db.refresh(task)
    return _task_to_dict(db, task)


# --- 端点：执行历史 / 事件 / 证据 / 策略评估 / 结果 ---

def _task_events(db: Session, task: TestTasks) -> List[TaskEvents]:
    return list(
        db.scalars(
            select(TaskEvents).where(TaskEvents.task_id == task.task_id).order_by(TaskEvents.created_at.asc())
        ).all()
    )


def _task_executions(db: Session, task: TestTasks) -> List[TaskExecutions]:
    return list(
        db.scalars(
            select(TaskExecutions)
            .where(TaskExecutions.task_id == task.id)
            .order_by(TaskExecutions.attempt_number.desc())
        ).all()
    )


def _task_evidence_rows(db: Session, task: TestTasks) -> List[EvidenceRecords]:
    return list(
        db.scalars(
            select(EvidenceRecords).where(EvidenceRecords.task_id == task.id).order_by(EvidenceRecords.captured_at.asc())
        ).all()
    )


def _task_evidence_dicts(db: Session, task: TestTasks) -> List[Dict[str, Any]]:
    project = db.get(TestCampaigns, task.campaign_id) if task.campaign_id else None
    return [
        evidence_to_dict(record, task_code=task.task_id, campaign_code=project.campaign_id if project else None)
        for record in _task_evidence_rows(db, task)
    ]


@router.get("/{task_ref}/events")
async def list_task_events(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """任务统一事件列表（计划 / 审批 / 尝试 / 执行 / 拦截 / 失败，按时间升序）"""
    task = _require_task(db, task_ref, current_user)
    return [event_to_dict(event) for event in _task_events(db, task)]


@router.get("/{task_ref}/executions")
async def list_task_executions(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """任务实际执行历史（按尝试次数倒序）"""
    task = _require_task(db, task_ref, current_user)
    return [execution_to_dict(execution) for execution in _task_executions(db, task)]


@router.get("/{task_ref}/evidence")
async def list_task_evidence(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """任务原始证据列表（只读元数据，不含文件内容）"""
    task = _require_task(db, task_ref, current_user)
    return _task_evidence_dicts(db, task)


@router.get("/{task_ref}/policy-evaluations")
async def list_task_policy_evaluations(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """任务 Policy Engine 检查记录（按时间倒序）"""
    task = _require_task(db, task_ref, current_user)
    rows = db.scalars(
        select(PolicyEvaluations)
        .where(PolicyEvaluations.task_id == task.task_id)
        .order_by(PolicyEvaluations.created_at.desc())
    ).all()
    return [
        {
            "id": row.id,
            "evaluation_id": row.evaluation_id,
            "task_id": row.task_id,
            "campaign_id": row.campaign_id,
            "stage": row.stage,
            "decision": row.decision,
            "checks": row.checks or [],
            "reasons": row.reasons or [],
            "evaluated_by": row.evaluated_by,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.get("/{task_ref}/approvals")
async def list_task_approvals(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """任务审批记录（提交 / 批准 / 拒绝）"""
    task = _require_task(db, task_ref, current_user)
    rows = db.scalars(
        select(TaskApprovals).where(TaskApprovals.task_id == task.id).order_by(TaskApprovals.created_at.asc())
    ).all()
    return [
        {
            "id": row.id,
            "approval_id": row.approval_id,
            "task_id": row.task_id,
            "action": row.action,
            "actor_id": row.actor_id,
            "comment": row.comment,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.get("/{task_ref}/status")
async def get_task_status(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """任务执行状态与时间线"""
    task = _require_task(db, task_ref, current_user)
    executions = _task_executions(db, task)
    evidence = _task_evidence_rows(db, task)
    return {
        "task_id": task.task_id,
        "status": normalize_task_status(task.status),
        "policy_decision": task.policy_decision,
        "approved_by": task.approved_by,
        "approved_at": task.approved_at,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
        "latest_execution": execution_to_dict(executions[0]) if executions else None,
        "execution_count": len(executions),
        "evidence_count": len(evidence),
        "timeline": [event_to_dict(event) for event in _task_events(db, task)],
    }


@router.get("/{task_ref}/result")
async def get_task_result(
    task_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """任务执行结果汇总（不虚构：未执行时明确返回 executed=false）"""
    task = _require_task(db, task_ref, current_user)
    executions = _task_executions(db, task)
    evidence = _task_evidence_dicts(db, task)
    if not executions:
        return {
            "task_id": task.task_id,
            "status": normalize_task_status(task.status),
            "executed": False,
            "message": "任务尚未实际执行",
            "execution": None,
            "evidence": evidence,
        }
    latest = executions[0]
    return {
        "task_id": task.task_id,
        "status": normalize_task_status(task.status),
        "executed": True,
        "message": latest.output_summary,
        "execution": execution_to_dict(latest),
        "attempts": len(executions),
        "evidence": evidence,
    }
