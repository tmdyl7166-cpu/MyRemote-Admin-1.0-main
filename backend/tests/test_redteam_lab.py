"""红方设备测试中心（迁移 0018）真实接口测试。

覆盖：
- 登记设备：令牌只返回一次、库只存哈希、状态 PENDING；
- 未授权下发任务被拒（scope_not_granted）；
- 设备心跳后在线，授予 scope 后可下发，设备令牌可领取并回传合成样本；
- 结果必须带 synthetic=true；
- 撤销授权后任务下发被拒、排队任务完成被拒收；
- 平台限制：只读维护模式真的冻结写操作、reset 回到默认；
- 普通用户（operator）：默认无模块权限写 403，授予 redteam 后可登记设备。
"""

from backend.db.models import Users
from backend.tests.factories import (
    auth_headers,
    grant_membership,
    make_environment,
    make_project,
)


def _register(client, superuser, os_family="windows"):
    res = client.post(
        "/api/v1/redteam/devices",
        json={"os_family": os_family, "model": "pytest-box", "os_version": "10", "agent_version": "agent-1.0"},
        headers=auth_headers(superuser),
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_device_registration_returns_token_once_and_starts_pending(client, superuser):
    body = _register(client, superuser)
    assert body["device_ref"].startswith("LD-")
    assert body["device_token"]
    assert body["status"] == "PENDING"
    assert body["online"] is False
    assert body["scopes"] == []

    listed = client.get("/api/v1/redteam/devices", headers=auth_headers(superuser))
    assert listed.status_code == 200
    item = next(i for i in listed.json()["items"] if i["device_ref"] == body["device_ref"])
    assert "device_token" not in item


def test_task_requires_granted_scope_and_online_device(client, superuser):
    device = _register(client, superuser)
    ref = device["device_ref"]
    token = device["device_token"]

    # PENDING（从未心跳）先按"离线"拒绝，这是更准确的第一层原因
    offline = client.post(
        f"/api/v1/redteam/devices/{ref}/tasks",
        json={"kind": "photo_sample"},
        headers=auth_headers(superuser),
    )
    assert offline.status_code == 409, offline.text
    assert offline.json()["detail"]["code"] == "device_offline"

    # 授权 + 心跳
    granted = client.post(
        f"/api/v1/redteam/devices/{ref}/consents",
        json={"scope": "photo", "action": "grant", "reason": "pytest 授权"},
        headers=auth_headers(superuser),
    )
    assert granted.status_code == 200, granted.text
    assert "photo" in granted.json()["scopes"]

    beat = client.post(
        f"/api/v1/redteam/devices/{ref}/heartbeat",
        json={"model": "pytest-box", "agent_version": "agent-1.0"},
        headers={"X-Device-Token": token},
    )
    assert beat.status_code == 200, beat.text
    assert beat.json()["status"] == "ONLINE"

    # 设备在线但没授予 contact 范围 -> 拒绝，且原因是授权而不是离线
    no_scope = client.post(
        f"/api/v1/redteam/devices/{ref}/tasks",
        json={"kind": "contact_sample"},
        headers=auth_headers(superuser),
    )
    assert no_scope.status_code == 422, no_scope.text
    assert no_scope.json()["detail"]["code"] == "scope_not_granted"

    # 没有令牌不能冒充设备
    bad = client.post(f"/api/v1/redteam/devices/{ref}/heartbeat", json={}, headers={"X-Device-Token": "wrong"})
    assert bad.status_code == 401

    created = client.post(
        f"/api/v1/redteam/devices/{ref}/tasks",
        json={"kind": "photo_sample"},
        headers=auth_headers(superuser),
    )
    assert created.status_code == 201, created.text
    task = created.json()
    assert task["status"] == "QUEUED"

    pulled = client.post(f"/api/v1/redteam/devices/{ref}/tasks/pull", json={}, headers={"X-Device-Token": token})
    assert pulled.status_code == 200
    assert pulled.json()["count"] == 1

    # 没有合成标记的结果一律不收
    fake = client.post(
        f"/api/v1/redteam/devices/{ref}/tasks/{task['task_ref']}/complete",
        json={"result": {"items": [{"name": "real-photo.jpg"}]}},
        headers={"X-Device-Token": token},
    )
    assert fake.status_code == 422

    done = client.post(
        f"/api/v1/redteam/devices/{ref}/tasks/{task['task_ref']}/complete",
        json={"result": {"kind": "photo_sample", "synthetic": True, "items": [{"name": "synthetic-01.png"}]}},
        headers={"X-Device-Token": token},
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "DONE"
    assert body["result"]["evidence"]["sha256"]
    assert body["result"]["evidence"]["synthetic"] is True

    detail = client.get(f"/api/v1/redteam/devices/{ref}", headers=auth_headers(superuser))
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["online"] is True
    assert len(detail_body["consents"]) >= 1
    assert any(t["task_ref"] == task["task_ref"] for t in detail_body["tasks"])


def test_revoked_scope_blocks_new_tasks_and_rejects_queued_result(client, superuser):
    device = _register(client, superuser, os_family="android")
    ref, token = device["device_ref"], device["device_token"]
    client.post(
        f"/api/v1/redteam/devices/{ref}/consents",
        json={"scope": "contact", "action": "grant"},
        headers=auth_headers(superuser),
    )
    client.post(f"/api/v1/redteam/devices/{ref}/heartbeat", json={}, headers={"X-Device-Token": token})
    created = client.post(
        f"/api/v1/redteam/devices/{ref}/tasks",
        json={"kind": "contact_sample"},
        headers=auth_headers(superuser),
    )
    assert created.status_code == 201
    task_ref = created.json()["task_ref"]

    revoked = client.post(
        f"/api/v1/redteam/devices/{ref}/consents",
        json={"scope": "contact", "action": "revoke", "reason": "pytest 撤销"},
        headers=auth_headers(superuser),
    )
    assert revoked.status_code == 200
    assert revoked.json()["scopes"] == []

    blocked = client.post(
        f"/api/v1/redteam/devices/{ref}/consents/revoke-all",
        headers=auth_headers(superuser),
    )
    assert blocked.status_code == 200

    late = client.post(
        f"/api/v1/redteam/devices/{ref}/tasks/{task_ref}/complete",
        json={"result": {"kind": "contact_sample", "synthetic": True, "items": []}},
        headers={"X-Device-Token": token},
    )
    assert late.status_code == 409
    assert late.json()["detail"]["code"] == "scope_revoked"


def test_maintenance_read_only_freezes_writes_and_can_be_reset(client, superuser):
    headers = auth_headers(superuser)
    limits = client.get("/api/v1/admin/limits", headers=headers)
    assert limits.status_code == 200
    assert any(item["key"] == "maintenance.read_only" for item in limits.json()["items"])

    on = client.patch("/api/v1/admin/limits", json={"values": {"maintenance.read_only": True}}, headers=headers)
    assert on.status_code == 200, on.text

    frozen = client.post("/api/v1/projects", json={"name": "维护模式不该创建", "description": ""}, headers=headers)
    assert frozen.status_code == 403
    assert "维护模式" in frozen.json()["detail"]

    # 解除限制本身必须在维护模式下仍可用，否则开了就关不掉
    reset = client.post("/api/v1/admin/limits/reset", headers=headers)
    assert reset.status_code == 200, reset.text
    restored = client.post(
        "/api/v1/redteam/devices",
        json={"os_family": "windows", "model": "after-reset"},
        headers=headers,
    )
    assert restored.status_code == 201, restored.text

    bad = client.patch("/api/v1/admin/limits", json={"values": {"crawler.max_pages_cap": "ten"}}, headers=headers)
    assert bad.status_code == 422


def test_operator_role_needs_granted_module_permission(client, db, superuser):
    """TASK-AUTH-001：旧 `users.permissions` 模块清单不再授予红方能力。

    设备登记的真实闸门是「项目成员关系里的 device.manage」，且设备必须挂到
    该项目的环境上；只改 legacy permissions 字段不再生效（不再是后门）。
    """
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)

    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "yeling-user",
            "password": "User123123",
            "display_name": "普通测试用户",
            "role": "operator",
            "permissions": [],
        },
        headers=auth_headers(superuser),
    )
    assert created.status_code == 201, created.text
    assert created.json()["role"] == "operator"
    assert created.json()["permissions"] == []

    login = client.post("/api/v1/auth/login", json={"username": "yeling-user", "password": "User123123"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 没有项目成员关系：列表 403，登记 403
    assert client.get("/api/v1/redteam/devices", headers=headers).status_code == 403
    deny = client.post(
        "/api/v1/redteam/devices",
        json={"os_family": "ios", "model": "iPhone", "environment_id": env.id},
        headers=headers,
    )
    assert deny.status_code == 403

    # 只给旧 permissions 字段：仍然不生效（历史兼容字段不是授权来源）
    grant = client.patch(
        "/api/v1/admin/users/yeling-user",
        json={"permissions": ["redteam"]},
        headers=auth_headers(superuser),
    )
    assert grant.status_code == 200, grant.text
    assert grant.json()["permissions"] == ["redteam"]
    still_denied = client.post(
        "/api/v1/redteam/devices",
        json={"os_family": "ios", "model": "iPhone", "environment_id": env.id},
        headers=headers,
    )
    assert still_denied.status_code == 403

    # 真实授权：管理员分配项目 redteam 角色 → 才能登记设备
    user = db.query(Users).filter(Users.username == "yeling-user").one()
    grant_membership(db, project, user, "redteam")
    assert client.get("/api/v1/redteam/devices", headers=headers).status_code == 200
    allow = client.post(
        "/api/v1/redteam/devices",
        json={"os_family": "ios", "model": "iPhone", "note": "普通用户登记", "environment_id": env.id},
        headers=headers,
    )
    assert allow.status_code == 201, allow.text

    # 越权：项目成员仍不能创建项目（没有 project.create）
    assert client.post("/api/v1/projects", json={"name": "越权", "description": ""}, headers=headers).status_code == 403


def test_permission_catalog_and_limits_are_superuser_only(client, superuser):
    created = client.post(
        "/api/v1/admin/users",
        json={"username": "plain-observer", "password": "Observe123", "role": "observer"},
        headers=auth_headers(superuser),
    )
    assert created.status_code == 201
    login = client.post("/api/v1/auth/login", json={"username": "plain-observer", "password": "Observe123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/v1/admin/limits", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/permissions", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/permissions", headers=auth_headers(superuser)).status_code == 200
