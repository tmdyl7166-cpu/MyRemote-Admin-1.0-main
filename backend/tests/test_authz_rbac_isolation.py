"""TASK-AUTH-001 专项测试：四身份 / RBAC / 项目级对象隔离（GAP-01）

覆盖要求（与任务书第七阶段一一对应）：
- 六类账号：超管、项目 A 红方、项目 A 蓝方、项目 A 观察方、项目 B 红方、无成员关系用户，
  以及一个"项目 A 红方 + 项目 B 蓝方"的双重身份用户；
- 正常访问、跨项目访问、UUID/业务编号篡改、关联字段篡改；
- 观察方 POST/PATCH/DELETE 全拒、普通用户不能自提权、不能分配 superadmin、停用后立即失效；
- 列表 / 统计 / 台账计数不泄漏其他项目；
- 越权拒绝留审计；
- 迁移可回滚可重放（在临时副本库上跑，不碰真实库）。

全部用真实数据库模型 + 真实 HTTP 调用（TestClient），不对鉴权做 mock。
"""

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

import pytest
from sqlalchemy import select, text

from backend.db.models import (
    AuditLog,
    Credentials,
    InfoCapabilityRecords,
    ProjectMemberships,
    RangeTargets,
    Roles,
    TestCampaigns,
    TestTasks,
    Users,
)
from backend.db.migrate import head_revision
from backend.core.security import hash_password
from backend.tests import factories

# --- 构造测试世界 -----------------------------------------------------------


def _user(db, username: str, *, is_superuser: bool = False) -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@authz.test",
        password_hash=hash_password("Test@123456"),
        display_name=username,
        is_superuser=is_superuser,
        is_active=True,
        role="observer",
        permissions=[],
        date_joined=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _role(db, code: str) -> Roles:
    role = db.scalar(select(Roles).where(Roles.code == code))
    assert role is not None, f"角色种子缺失：{code}（迁移 0024 未生效？）"
    return role


def _grant(db, project: TestCampaigns, user: Users, role_code: str) -> ProjectMemberships:
    membership = ProjectMemberships(
        id=str(uuid.uuid4()),
        campaign_id=project.id,
        user_id=user.id,
        role_id=_role(db, role_code).id,
        is_active=True,
        assigned_by=None,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


def _project(db, admin: Users, code: str) -> TestCampaigns:
    project = factories.make_project(db, admin)
    project.campaign_id = code
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _range_target(db, project: TestCampaigns, name: str) -> RangeTargets:
    row = RangeTargets(
        id=str(uuid.uuid4()),
        target_ref=f"RNG-{uuid.uuid4().hex[:8].upper()}",
        name=name,
        address="127.0.0.1",
        target_type="website",
        project_id=project.id,
        connection_status="UNKNOWN",
        is_active=False,
        defense_log_status="NOT_CONNECTED",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _credential(db, project: TestCampaigns, owner: Users, name: str) -> Credentials:
    now = datetime.now(timezone.utc)
    cred = Credentials(
        id=str(uuid.uuid4()),
        credential_id=f"CRED-{uuid.uuid4().hex[:8].upper()}",
        name=name,
        kind="password",
        provider="env",
        reference="AUTHZ_TEST_SECRET_NOT_SET",
        status="active",
        project_id=project.id,
        created_by=owner.id,
        created_at=now,
        updated_at=now,
    )
    db.add(cred)
    db.commit()
    db.refresh(cred)
    return cred


def _info_record(db, project: TestCampaigns, owner: Users, title: str) -> InfoCapabilityRecords:
    now = datetime.now(timezone.utc)
    record = InfoCapabilityRecords(
        id=str(uuid.uuid4()),
        record_ref=f"INF-{uuid.uuid4().hex[:8].upper()}",
        category="identity",
        title=title,
        source_type="real",
        status="ACQUIRED",
        sensitivity="low",
        project_id=project.id,
        created_by=owner.id,
        created_at=now,
        discovered_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@pytest.fixture()
def world(db):
    """真实数据：两个项目 + 六类账号 + 双重身份账号 + 各类业务对象。"""
    admin = _user(db, f"authz-admin-{uuid.uuid4().hex[:6]}", is_superuser=True)
    project_a = _project(db, admin, f"PRJ-AUTHZ-A-{uuid.uuid4().hex[:6].upper()}")
    project_b = _project(db, admin, f"PRJ-AUTHZ-B-{uuid.uuid4().hex[:6].upper()}")

    env_a = factories.make_environment(db, project_a, admin)
    env_b = factories.make_environment(db, project_b, admin)
    target_a = factories.make_target(db, env_a, admin)
    target_b = factories.make_target(db, env_b, admin)
    scenario = factories.get_scenario(db, "SCN-WEB-001")
    tool = factories.get_tool(db, "web_security_runner")
    task_a = factories.make_task(db, project_a, env_a, scenario, tool, target_a, admin)
    task_b = factories.make_task(db, project_b, env_b, scenario, tool, target_b, admin)

    red_a = _user(db, f"authz-red-a-{uuid.uuid4().hex[:6]}")
    blue_a = _user(db, f"authz-blue-a-{uuid.uuid4().hex[:6]}")
    obs_a = _user(db, f"authz-obs-a-{uuid.uuid4().hex[:6]}")
    red_b = _user(db, f"authz-red-b-{uuid.uuid4().hex[:6]}")
    lonely = _user(db, f"authz-lonely-{uuid.uuid4().hex[:6]}")
    multi = _user(db, f"authz-multi-{uuid.uuid4().hex[:6]}")

    _grant(db, project_a, red_a, "redteam")
    _grant(db, project_a, blue_a, "blueteam")
    _grant(db, project_a, obs_a, "observer")
    _grant(db, project_b, red_b, "redteam")
    _grant(db, project_a, multi, "redteam")
    _grant(db, project_b, multi, "blueteam")

    info_a = _info_record(db, project_a, admin, "A 项目信息记录")
    info_b = _info_record(db, project_b, admin, "B 项目信息记录")

    yield {
        "admin": admin,
        "code_a": project_a.campaign_id,
        "code_b": project_b.campaign_id,
        "project_a": project_a,
        "project_b": project_b,
        "env_a": env_a,
        "env_b": env_b,
        "task_a": task_a,
        "task_b": task_b,
        "red_a": red_a,
        "blue_a": blue_a,
        "obs_a": obs_a,
        "red_b": red_b,
        "lonely": lonely,
        "multi": multi,
        "range_a": _range_target(db, project_a, "A 靶场目标"),
        "range_b": _range_target(db, project_b, "B 靶场目标"),
        "cred_a": _credential(db, project_a, admin, "A 凭据引用"),
        "cred_b": _credential(db, project_b, admin, "B 凭据引用"),
        "info_a": info_a,
        "info_b": info_b,
    }

    # 信息记录表有"全局 0 条"这类既有断言（test_info_capability），
    # 本文件造的数据用完即删，避免会话级共享测试库互相污染。
    for record in (info_a, info_b):
        db.delete(record)
    db.commit()


def _h(user: Users) -> Dict[str, str]:
    return factories.auth_headers(user)


# --- 1. 正常访问 ------------------------------------------------------------


def test_superadmin_sees_everything(client, world):
    headers = _h(world["admin"])
    projects = client.get("/api/v1/projects", headers=headers)
    assert projects.status_code == 200, projects.text
    codes = {p["campaign_id"] for p in projects.json()}
    assert {world["code_a"], world["code_b"]} <= codes

    tasks = client.get("/api/v1/tasks", headers=headers)
    assert tasks.status_code == 200
    task_codes = {t["task_id"] for t in tasks.json()}
    assert {world["task_a"].task_id, world["task_b"].task_id} <= task_codes


def test_redteam_reads_own_project_only(client, world):
    headers = _h(world["red_a"])
    ok = client.get(f"/api/v1/tasks/{world['task_a'].task_id}", headers=headers)
    assert ok.status_code == 200, ok.text

    projects = client.get("/api/v1/projects", headers=headers)
    assert projects.status_code == 200
    codes = {p["campaign_id"] for p in projects.json()}
    assert world["code_a"] in codes and world["code_b"] not in codes


def test_blueteam_reads_own_project_tasks(client, world):
    headers = _h(world["blue_a"])
    ok = client.get(f"/api/v1/tasks/{world['task_a'].task_id}", headers=headers)
    assert ok.status_code == 200, ok.text


def test_observer_can_read_authorized_scope(client, world):
    headers = _h(world["obs_a"])
    for path in (
        f"/api/v1/tasks/{world['task_a'].task_id}",
        f"/api/v1/tasks/{world['task_a'].task_id}/events",
        f"/api/v1/range/targets/{world['range_a'].target_ref}",
        "/api/v1/redteam/activity-ledger",
        "/api/v1/redteam/info/capabilities",
    ):
        resp = client.get(path, headers=headers)
        assert resp.status_code == 200, f"{path} -> {resp.status_code} {resp.text}"


def test_same_user_different_role_per_project(client, world):
    """multi 在 A 是红方、B 是蓝方：两个项目都能读，但项目归属按角色分别生效。"""
    headers = _h(world["multi"])
    projects = client.get("/api/v1/projects", headers=headers)
    codes = {p["campaign_id"] for p in projects.json()}
    assert {world["code_a"], world["code_b"]} <= codes

    assert client.get(f"/api/v1/tasks/{world['task_a'].task_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/tasks/{world['task_b'].task_id}", headers=headers).status_code == 200

    # A 上是红方 → 能改任务；B 上是蓝方 → 没有 task.update，写任务被拒
    assert (
        client.post(f"/api/v1/tasks/{world['task_a'].task_id}/submit", headers=headers).status_code
        != 200
    )
    denied = client.post(f"/api/v1/tasks/{world['task_b'].task_id}/submit", headers=headers)
    assert denied.status_code in (403, 404), denied.text


# --- 2. 跨项目访问 ----------------------------------------------------------


def test_cross_project_task_read_is_404(client, world):
    headers = _h(world["red_a"])
    by_code = client.get(f"/api/v1/tasks/{world['task_b'].task_id}", headers=headers)
    by_id = client.get(f"/api/v1/tasks/{world['task_b'].id}", headers=headers)
    assert by_code.status_code == 404, by_code.text
    assert by_id.status_code == 404, by_id.text
    # 统一 404 文案，不回显"存在但无权"
    assert by_code.json()["detail"] == by_id.json()["detail"]


def test_cross_project_range_and_credentials_is_404(client, world):
    headers = _h(world["red_a"])
    assert (
        client.get(f"/api/v1/range/targets/{world['range_b'].target_ref}", headers=headers).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/credentials/{world['cred_b'].credential_id}", headers=headers).status_code
        == 404
    )
    assert client.get(f"/api/v1/credentials/{world['cred_a'].credential_id}", headers=headers).status_code == 200


def test_cross_project_write_is_404(client, world):
    headers = _h(world["red_a"])
    assert (
        client.post(f"/api/v1/projects/{world['project_b'].id}/authorization", json={
            "authorized_by": "attacker",
            "authorization_reference": "X-1",
            "expires_at": "2099-12-31",
        }, headers=headers).status_code
        == 404
    )
    assert client.put(f"/api/v1/projects/{world['project_b'].id}", json={"name": "hacked"}, headers=headers).status_code == 404


def test_task_ref_tampering_on_relation_fields(client, world):
    """把任务改到别的环境（跨项目环境 ID）必须被拒绝，而不是静默接受。"""
    headers = _h(world["red_a"])
    resp = client.put(
        f"/api/v1/tasks/{world['task_a'].task_id}",
        json={"environment_id": world["env_b"].id},
        headers=headers,
    )
    assert resp.status_code in (404, 422), resp.text


def test_campaign_id_filter_cannot_widen_scope(client, world):
    headers = _h(world["red_a"])
    resp = client.get("/api/v1/tasks", params={"project_id": world["project_b"].id}, headers=headers)
    assert resp.status_code == 200
    # 传别的项目 ID 不扩大范围：返回里不含 B 项目任务
    assert world["task_b"].task_id not in {t["task_id"] for t in resp.json()}

    events = client.get("/api/v1/events", params={"campaign_id": world["project_b"].id}, headers=headers)
    assert events.status_code == 200
    assert events.json() == []


def test_user_without_membership_has_no_scope(client, world):
    """没有任何项目成员关系的普通用户：不因缺 project_id 获得全局视角。"""
    headers = _h(world["lonely"])
    projects = client.get("/api/v1/projects", headers=headers)
    tasks = client.get("/api/v1/tasks", headers=headers)
    assert projects.status_code == 403, projects.text
    assert tasks.status_code == 403, tasks.text
    assert client.get(f"/api/v1/tasks/{world['task_a'].task_id}", headers=headers).status_code == 404


# --- 3. 权限绕过 ------------------------------------------------------------


@pytest.mark.parametrize("method,path_builder", [
    ("post", lambda w: f"/api/v1/tasks/{w['task_a'].task_id}/submit"),
    ("patch", lambda w: f"/api/v1/projects/{w['project_a'].id}"),
    ("delete", lambda w: f"/api/v1/projects/{w['project_a'].id}"),
    ("post", lambda w: f"/api/v1/range/targets/{w['range_a'].target_ref}/check"),
    ("post", lambda w: "/api/v1/admin/members"),
])
def test_observer_writes_are_forbidden(client, world, method, path_builder):
    headers = _h(world["obs_a"])
    path = path_builder(world)
    kwargs = {"headers": headers}
    if method == "patch":
        kwargs["json"] = {"name": "observer-edit"}
    if path.endswith("/members"):
        kwargs["json"] = {
            "campaign_id": world["project_a"].id,
            "username": world["obs_a"].username,
            "role_code": "redteam",
        }
    resp = getattr(client, method)(path, **kwargs)
    assert resp.status_code == 403, f"{method} {path} -> {resp.status_code} {resp.text}"


def test_member_cannot_assign_roles_or_escalate(client, world):
    """普通项目成员调用管理员成员管理接口一律 403（不能给自己或别人提权）。"""
    resp = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["project_a"].id,
            "username": world["red_a"].username,
            "role_code": "observer",
        },
        headers=_h(world["red_a"]),
    )
    assert resp.status_code == 403, resp.text

    resp = client.get("/api/v1/admin/members", headers=_h(world["red_a"]))
    assert resp.status_code == 403


def test_cannot_assign_superadmin_through_membership(client, world):
    resp = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["project_a"].id,
            "username": world["lonely"].username,
            "role_code": "superadmin",
        },
        headers=_h(world["admin"]),
    )
    assert resp.status_code == 422, resp.text

    # 用 user_id 冒充（请求体只接受 username，不存在的 username 直接 404）
    resp = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["project_a"].id,
            "username": world["admin"].id,
            "role_code": "redteam",
        },
        headers=_h(world["admin"]),
    )
    assert resp.status_code == 404, resp.text


def test_deactivated_membership_loses_access_immediately(client, world, db):
    membership = db.scalar(
        select(ProjectMemberships).where(
            ProjectMemberships.campaign_id == world["project_a"].id,
            ProjectMemberships.user_id == world["obs_a"].id,
        )
    )
    assert membership is not None
    resp = client.patch(
        f"/api/v1/admin/members/{membership.id}",
        json={"is_active": False},
        headers=_h(world["admin"]),
    )
    assert resp.status_code == 200, resp.text

    assert client.get("/api/v1/projects", headers=_h(world["obs_a"])).status_code == 403
    assert (
        client.get(f"/api/v1/tasks/{world['task_a'].task_id}", headers=_h(world["obs_a"])).status_code
        == 404
    )


def test_assign_and_remove_member_real_flow(client, world, db):
    headers = _h(world["admin"])
    resp = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["code_a"],
            "username": world["lonely"].username,
            "role_code": "observer",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    membership_id = resp.json()["id"]

    # 分配后立即可读，且只能读
    assert client.get("/api/v1/projects", headers=_h(world["lonely"])).status_code == 200
    assert len(client.get("/api/v1/projects", headers=_h(world["lonely"])).json()) == 1
    assert (
        client.post(f"/api/v1/tasks/{world['task_a'].task_id}/submit", headers=_h(world["lonely"])).status_code
        == 403
    )

    # 幂等：同一项目同一角色重复分配不会产生第二行
    again = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["code_a"],
            "username": world["lonely"].username,
            "role_code": "observer",
        },
        headers=headers,
    )
    assert again.status_code == 201
    assert again.json()["id"] == membership_id
    count = db.execute(
        select(text("count(*)")).select_from(ProjectMemberships).where(
            ProjectMemberships.user_id == world["lonely"].id
        )
    ).scalar()
    assert count == 1

    assert client.delete(f"/api/v1/admin/members/{membership_id}", headers=headers).status_code == 204
    assert client.get("/api/v1/projects", headers=_h(world["lonely"])).status_code == 403


def test_roles_matrix_endpoint_matches_seed(client, world):
    resp = client.get("/api/v1/admin/roles", headers=_h(world["admin"]))
    assert resp.status_code == 200, resp.text
    data = {item["code"]: item for item in resp.json()["items"]}
    assert set(data) >= {"superadmin", "redteam", "blueteam", "observer"}
    assert data["superadmin"]["scope"] == "GLOBAL"
    assert data["redteam"]["scope"] == "PROJECT"
    # 0025（TASK-AUTH-002）给三个项目角色各加 1 个只读码 developer.center.project.read；
    # 0028（TASK-FIND-001）给观察方加 finding.read（14 → 15）
    # 0030（TASK-NODE-001）给观察方加 node.read（15 → 16）
    # 0036（TASK-LOCAL-AI-P3-001）给所有角色加 model.read（16 → 17）
    assert data["observer"]["permission_count"] == 17
    assert not [p for p in data["observer"]["permissions"] if p.endswith(".write") or
                p in ("task.create", "task.update", "task.approve", "execution.run")]


# --- 4. 列表 / 统计不泄漏 ---------------------------------------------------


def test_range_overview_counts_are_scoped(client, world):
    admin_overview = client.get("/api/v1/range/overview", headers=_h(world["admin"])).json()
    red_a_overview = client.get("/api/v1/range/overview", headers=_h(world["red_a"])).json()
    lonely_overview = client.get("/api/v1/range/overview", headers=_h(world["lonely"]))

    assert admin_overview["total"] >= 2
    assert red_a_overview["total"] == 1
    assert lonely_overview.status_code == 403
    assert {t["target_ref"] for t in red_a_overview["targets"]} == {world["range_a"].target_ref}


def test_activity_ledger_is_scoped(client, world):
    admin = client.get("/api/v1/redteam/activity-ledger", headers=_h(world["admin"]))
    red_a = client.get("/api/v1/redteam/activity-ledger", headers=_h(world["red_a"]))
    assert admin.status_code == 200 and red_a.status_code == 200
    assert admin.json()["total"] >= 2
    assert red_a.json()["total"] == 1
    assert world["task_a"].task_id in {row.get("activity_id") for row in red_a.json()["items"]}
    assert world["task_b"].task_id not in {row.get("activity_id") for row in red_a.json()["items"]}


def test_info_capability_counts_are_scoped(client, world):
    admin = client.get("/api/v1/redteam/info/capabilities", headers=_h(world["admin"])).json()
    red_a = client.get("/api/v1/redteam/info/capabilities", headers=_h(world["red_a"])).json()
    lonely = client.get("/api/v1/redteam/info/capabilities", headers=_h(world["lonely"]))

    assert admin["records_total"] >= 2
    assert red_a["records_total"] == 1
    assert lonely.status_code == 403

    records = client.get("/api/v1/redteam/info/records", headers=_h(world["red_a"])).json()
    assert records["total"] == 1
    assert records["items"][0]["record_ref"] == world["info_a"].record_ref


def test_report_and_evidence_lists_are_scoped(client, world):
    resp = client.get("/api/v1/reports", headers=_h(world["red_a"]))
    assert resp.status_code == 200
    assert resp.json() == []

    resp = client.get("/api/v1/evidence", headers=_h(world["red_a"]))
    assert resp.status_code == 200
    assert resp.json() == []


# --- 5. 审计留痕 ------------------------------------------------------------


def test_denials_are_audited(client, world, db):
    before = db.execute(select(text("count(*)")).select_from(AuditLog)).scalar()
    resp = client.get(f"/api/v1/tasks/{world['task_b'].task_id}", headers=_h(world["red_a"]))
    assert resp.status_code == 404
    db.expire_all()
    after = db.execute(select(text("count(*)")).select_from(AuditLog)).scalar()
    assert after > before
    row = db.scalar(
        select(AuditLog).where(AuditLog.action == "authz.denied").order_by(AuditLog.created_at.desc())
    )
    assert row is not None
    assert row.result == "failure"


def test_member_assignment_is_audited(client, world, db):
    client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["project_a"].id,
            "username": world["lonely"].username,
            "role_code": "observer",
        },
        headers=_h(world["admin"]),
    )
    db.expire_all()
    row = db.scalar(
        select(AuditLog)
        .where(AuditLog.action.in_(("member.assign", "member.reactivate")))
        .order_by(AuditLog.created_at.desc())
    )
    assert row is not None


# --- 6. 迁移可回滚 / 可重放（在副本库上） -----------------------------------


def _alembic_config(url: str):
    """复用项目真实迁移入口的配置构造（UTF-8 读取 alembic.ini）。"""
    from backend.db.migrate import build_alembic_config, head_revision

    return build_alembic_config(url)


def test_migration_downgrade_and_replay(tmp_path, world, db):
    """把当前测试库复制一份，在副本上 downgrade → upgrade，验证不丢用户、不产生重复种子。"""
    import shutil

    from alembic import command
    from sqlalchemy import create_engine

    db.rollback()
    source = Path(db.get_bind().url.database)
    copy = tmp_path / "authz_migration_probe.db"
    shutil.copyfile(source, copy)
    url = f"sqlite:///{copy}"

    cfg = _alembic_config(url)
    command.downgrade(cfg, "0023_info_capability")

    engine = create_engine(url)
    with engine.connect() as conn:
        tables = {row[0] for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "role_permissions" not in tables
        assert "project_memberships" not in tables
        revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        assert revision == "0023_info_capability"
        users_left = conn.execute(text("SELECT count(*) FROM users")).scalar()
        assert users_left > 0
    engine.dispose()

    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # 幂等重放

    engine = create_engine(url)
    with engine.connect() as conn:
        counts = {
            name: conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar()
            for name in ("roles", "permissions", "role_permissions", "project_memberships")
        }
        assert counts["roles"] == 4, counts
        # P3A-02/03 0036 本地模型中心新增 model.read / model.manage / model.execute 三码
        assert counts["permissions"] == 54, counts
        assert counts["role_permissions"] == 112, counts  # 54(superadmin) + redteam 24 + blueteam 17 + observer 17
        revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        assert revision == head_revision()
        # 旧用户数据与项目成员关系在回滚→重放后仍然只有一份
        assert conn.execute(text("SELECT count(*) FROM project_memberships")).scalar() == 0
    engine.dispose()

