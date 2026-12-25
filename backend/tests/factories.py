"""AI Red Team - 测试数据工厂（仅用于 pytest）"""

import ipaddress
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.core.security import create_access_token
from backend.db.models import (
    AttackScenarios,
    EnvironmentTargets,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    TestTools,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def auth_headers(user) -> Dict[str, str]:
    """生成测试用 JWT 认证头"""
    return {"Authorization": f"Bearer {create_access_token(subject=user.id)}"}


def make_project(
    db: Session,
    owner,
    *,
    authorized: bool = True,
    expires_at: str = "2099-12-31",
    status: str = "planned",
) -> TestCampaigns:
    code = f"PRJ-{uuid.uuid4().hex[:8].upper()}"
    scope: Dict[str, Any] = {"targets": ["127.0.0.1"]}
    if authorized:
        scope["authorization"] = {
            "status": "authorized",
            "authorized_by": owner.username,
            "reference": f"AUTH-{code}",
            "expires_at": expires_at,
        }
    project = TestCampaigns(
        id=str(uuid.uuid4()),
        campaign_id=code,
        name=f"测试项目 {code}",
        description="pytest fixture project",
        scope=scope,
        status=status,
        created_by=owner.id,
        created_at=utcnow(),
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def make_environment(
    db: Session,
    project: TestCampaigns,
    owner,
    *,
    network_cidr: str = "127.0.0.0/8",
    isolation_level: str = "strict",
    env_type: str = "container",
    verified: bool = True,
    authorization_status: str = "authorized",
    config: Optional[Dict[str, Any]] = None,
) -> TestEnvironments:
    now = utcnow()
    env_config = config or {"execution_node": "local-restricted"}
    evidence = None
    if verified:
        evidence = {
            "passed": True,
            "execution_node": str(env_config.get("execution_node") or "local-restricted"),
            "network_cidr": network_cidr,
            "isolation_level": isolation_level,
            "verified_at": now.isoformat(),
            "fixture": "factories.make_environment",
        }
    env = TestEnvironments(
        id=str(uuid.uuid4()),
        environment_id=f"ENV-{uuid.uuid4().hex[:8].upper()}",
        name="pytest 隔离环境",
        env_type=env_type,
        isolation_level=isolation_level,
        project_id=project.id,
        status="active" if verified else "pending_check",
        config=env_config,
        network_cidr=network_cidr,
        description="pytest fixture environment",
        created_by=owner.id,
        created_at=now,
        updated_at=now,
        authorization_status=authorization_status,
        authorized_by=owner.username,
        authorization_reference=f"AUTH-{uuid.uuid4().hex[:8].upper()}",
        authorization_expires_at=now + timedelta(days=30),
        isolation_verified=verified,
        isolation_evidence=evidence,
        isolation_verified_at=now if verified else None,
        last_check_status="passed" if verified else None,
        last_check_at=now if verified else None,
    )
    db.add(env)
    db.commit()
    db.refresh(env)
    return env


def make_target(
    db: Session,
    env: TestEnvironments,
    owner,
    *,
    target_type: str = "web_service",
    address: str = "127.0.0.1",
    port: Optional[int] = 8000,
    path: Optional[str] = None,
    protocol: str = "http",
    enabled: bool = True,
) -> EnvironmentTargets:
    now = utcnow()
    verified_ips = None
    verified_at = None
    try:
        ipaddress.ip_address(str(address).strip())
        is_literal_ip = True
    except ValueError:
        is_literal_ip = False
    if is_literal_ip and env.isolation_verified:
        verified_ips = [str(address).strip()]
        verified_at = now
    target = EnvironmentTargets(
        id=str(uuid.uuid4()),
        target_id=f"TGT-{uuid.uuid4().hex[:8].upper()}",
        environment_id=env.id,
        name="pytest 测试目标",
        target_type=target_type,
        address=address,
        port=port,
        path=path,
        protocol=protocol,
        enabled=enabled,
        verified_ips=verified_ips,
        verified_at=verified_at,
        notes="pytest fixture target",
        created_by=owner.id,
        created_at=now,
    )
    db.add(target)
    db.commit()
    db.refresh(target)
    return target


def make_runner_context(
    db: Session,
    owner,
    http_target,
    *,
    runner_key: str = "web_security_runner",
    scenario_id: str = "SCN-WEB-001",
    env_config: Optional[Dict[str, Any]] = None,
    target_type: str = "web_service",
    target_path: Optional[str] = None,
    network_cidr: str = "127.0.0.0/8",
    env_verified: bool = True,
    max_requests: int = 5,
    timeout_seconds: int = 3,
    max_file_bytes: int = 4096,
    max_response_bytes: Optional[int] = None,
):
    """构造指向本地回环测试目标的 RunnerContext（不写任务 / 策略记录以外的数据）。"""
    from backend.services.runners import RunnerContext

    project = make_project(db, owner)
    env = make_environment(
        db, project, owner, verified=env_verified, network_cidr=network_cidr, config=env_config
    )
    target = make_target(
        db, env, owner, port=http_target["port"], target_type=target_type, path=target_path
    )
    scenario = get_scenario(db, scenario_id)
    tool = get_tool(db, runner_key)
    task = make_task(db, project, env, scenario, tool, target, owner)
    return RunnerContext(
        task=task,
        environment=env,
        target=target,
        scenario=scenario,
        tool=tool,
        operator_id=owner.id,
        timeout_seconds=timeout_seconds,
        max_requests=max_requests,
        max_file_bytes=max_file_bytes,
        max_response_bytes=max_response_bytes,
    )


def grant_membership(db: Session, project: TestCampaigns, user, role_code: str, *, is_active: bool = True):
    """给用户分配项目角色（真实写 project_memberships，走迁移 0024 的种子角色）。"""
    from sqlalchemy import select

    from backend.db.models import ProjectMemberships, Roles

    role = db.scalar(select(Roles).where(Roles.code == role_code))
    assert role is not None, f"角色种子缺失：{role_code}"
    membership = ProjectMemberships(
        id=str(uuid.uuid4()),
        campaign_id=project.id,
        user_id=user.id,
        role_id=role.id,
        is_active=is_active,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


def get_scenario(db: Session, scenario_id: str) -> AttackScenarios:
    scenario = db.query(AttackScenarios).filter(AttackScenarios.scenario_id == scenario_id).first()
    assert scenario is not None, f"种子场景缺失: {scenario_id}"
    return scenario


def get_tool(db: Session, plugin_key: str) -> TestTools:
    tool = db.query(TestTools).filter(TestTools.plugin_key == plugin_key).first()
    assert tool is not None, f"种子工具缺失: {plugin_key}"
    return tool


def make_task(
    db: Session,
    project: TestCampaigns,
    env: TestEnvironments,
    scenario: AttackScenarios,
    tool: TestTools,
    target: EnvironmentTargets,
    owner,
    *,
    status: str = "PLANNED",
    approved: bool = False,
    name: str = "pytest 测试任务",
) -> TestTasks:
    now = utcnow()
    task = TestTasks(
        id=str(uuid.uuid4()),
        task_id=f"TASK-{uuid.uuid4().hex[:8].upper()}",
        campaign_id=project.id,
        name=name,
        description="pytest fixture task",
        platform="attack_simulation",
        scope={"target": target.target_id},
        status=status,
        environment_id=env.id,
        scenario_id=scenario.id,
        tool_id=tool.id,
        target=target.target_id,
        priority=5,
        evidence_requirements=scenario.evidence_requirements or {},
        created_by=owner.id,
        created_at=now,
        updated_at=now,
        approved_by=owner.id if approved else None,
        approved_at=now if approved else None,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task
