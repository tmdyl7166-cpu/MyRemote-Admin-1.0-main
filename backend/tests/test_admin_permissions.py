"""管理员 / 观察用户权限 + 管理员控制台聚合

覆盖：
1. 观察用户写操作被全局拦截（中间件），读操作正常；
2. 观察用户可以登录、可以读控制台；
3. 管理员写操作不受影响；
4. `/admin/dashboard` 的数字来自真实表（建了多少就显示多少），未实现模块显式 implemented=false。
"""

import uuid

from backend.tests.factories import (
    auth_headers,
    grant_membership,
    make_environment,
    make_project,
    make_target,
)


def test_observer_cannot_write_but_can_read(client, db, superuser, operator):
    # TASK-AUTH-001：读权限来自项目成员关系，不再来自"登录即可读"
    project = make_project(db, superuser)
    grant_membership(db, project, operator, "observer")
    headers = auth_headers(operator)

    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200, listed.text
    assert project.campaign_id in {p["campaign_id"] for p in listed.json()}

    created = client.post(
        "/api/v1/projects",
        json={"name": "观察者越权项目", "campaign_id": f"PRJ-{uuid.uuid4().hex[:6].upper()}"},
        headers=headers,
    )
    assert created.status_code == 403, created.text
    # TASK-AUTH-001：中间件文案改为"观察方仅有查看权限"（角色语义已由 RBAC 承接）
    assert "观察方" in created.json()["detail"]

    cred = client.post(
        "/api/v1/credentials",
        json={"name": "越权凭据", "kind": "password", "provider": "env", "reference": "X"},
        headers=headers,
    )
    assert cred.status_code == 403

    env_write = client.post(
        "/api/v1/environments",
        json={
            "name": "越权环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": "missing",
            "network_cidr": "127.0.0.0/8",
        },
        headers=headers,
    )
    assert env_write.status_code == 403


def test_observer_can_login(client, operator):
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": operator.username, "password": "Test@123456"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["access_token"]


def test_admin_can_write(client, superuser):
    headers = auth_headers(superuser)
    created = client.post(
        "/api/v1/projects",
        json={"name": "管理员项目", "campaign_id": f"PRJ-{uuid.uuid4().hex[:6].upper()}"},
        headers=headers,
    )
    assert created.status_code in (200, 201), created.text


def test_dashboard_counts_come_from_real_tables(client, db, superuser, operator):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=True)
    make_target(db, env, superuser, port=8000)

    admin_view = client.get("/api/v1/admin/dashboard", headers=auth_headers(superuser))
    assert admin_view.status_code == 200, admin_view.text
    body = admin_view.json()

    assert body["viewer"]["role"] == "admin"
    assert body["projects"]["total"] >= 1
    assert body["environments"]["total"] >= 1
    assert body["environments"]["isolation_verified"] >= 1
    assert body["environments"]["targets"] >= 1
    assert body["environments"]["last_checks"] >= 0
    assert body["tasks"]["total"] >= 0
    assert body["findings"]["implemented"] is False
    # 第 10 步报告中心已落地：计数来自 reports 表，不再返回"未实现"
    assert body["reports"]["implemented"] is True
    assert isinstance(body["reports"]["total"], int)
    assert "test_campaigns" in body["data_sources"]
    assert body["recent_events"] is not None

    observer_view = client.get("/api/v1/admin/dashboard", headers=auth_headers(operator))
    assert observer_view.status_code == 200
    assert observer_view.json()["viewer"]["role"] == "observer"


def test_system_counts_users(client, superuser):
    resp = client.get("/api/v1/admin/system", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["users"]["total"] >= 1
    assert body["users"]["admins"] >= 1
    assert body["users"]["observers"] >= 0
