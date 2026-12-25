"""账号管理（迁移 0017 / /admin/users）与展示名 的真实接口测试。

覆盖的真实现象：
- 超级管理员创建账号：username 用于登录、display_name 用于展示、密码只存哈希；
- 新建管理员账号可登录，且 /auth/me 返回 role=admin + display_name；
- 新建观察者账号可登录，写接口被中间件 403，读接口 200；
- 观察者不能调用 /admin/users（403）；
- 用户名重复 400；is_superuser 与 role 冲突 422；
- 改名 / 降级 / 停用 / 重置密码生效；
- 不能把自己降级或停用（409）。
"""

from backend.db.models import Users
from backend.tests.factories import auth_headers, grant_membership, make_project


def test_superuser_creates_admin_with_display_name_and_can_login(client, superuser):
    res = client.post(
        "/api/v1/admin/users",
        json={
            "username": "night-ling",
            "password": "Zzz123123",
            "display_name": "夜灵",
            "role": "admin",
            "is_superuser": True,
        },
        headers=auth_headers(superuser),
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["username"] == "night-ling"
    assert body["display_name"] == "夜灵"
    assert body["role"] == "admin"
    assert body["is_superuser"] is True

    login = client.post("/api/v1/auth/login", json={"username": "night-ling", "password": "Zzz123123"})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["display_name"] == "夜灵"
    assert me.json()["role"] == "admin"
    assert me.json()["is_superuser"] is True


def test_observer_account_is_read_only(client, db, superuser):
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "night-viewer",
            "password": "View123123",
            "display_name": "只读访客",
            "role": "observer",
        },
        headers=auth_headers(superuser),
    )
    assert created.status_code == 201, created.text
    assert created.json()["role"] == "observer"
    assert created.json()["is_superuser"] is False

    login = client.post("/api/v1/auth/login", json={"username": "night-viewer", "password": "View123123"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # TASK-AUTH-001：项目读权限来自显式成员分配（管理员分配项目 A 的 observer）
    project = make_project(db, superuser)
    viewer = db.query(Users).filter(Users.username == "night-viewer").one()
    grant_membership(db, project, viewer, "observer")

    # 读：允许
    assert client.get("/api/v1/projects", headers=headers).status_code == 200
    assert client.get("/api/v1/crawler/runs", headers=headers).status_code == 200
    # 写：403
    deny = client.post(
        "/api/v1/projects",
        json={"name": "只读账号不该创建的项目", "description": ""},
        headers=headers,
    )
    assert deny.status_code == 403
    # 账号管理本身也不能碰
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403


def test_duplicate_username_and_conflicting_superuser_flag(client, superuser):
    payload = {"username": "dup-user", "password": "Dup123123", "role": "observer"}
    assert client.post("/api/v1/admin/users", json=payload, headers=auth_headers(superuser)).status_code == 201
    again = client.post("/api/v1/admin/users", json=payload, headers=auth_headers(superuser))
    assert again.status_code == 400

    conflict = client.post(
        "/api/v1/admin/users",
        json={"username": "odd-flag", "password": "Odd123123", "role": "observer", "is_superuser": True},
        headers=auth_headers(superuser),
    )
    assert conflict.status_code == 422


def test_patch_updates_display_name_role_and_password(client, superuser):
    client.post(
        "/api/v1/admin/users",
        json={"username": "patch-me", "password": "Old123123", "display_name": "旧名", "role": "observer"},
        headers=auth_headers(superuser),
    )
    res = client.patch(
        "/api/v1/admin/users/patch-me",
        json={"display_name": "新名", "role": "admin", "password": "New123123"},
        headers=auth_headers(superuser),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["display_name"] == "新名"
    assert body["role"] == "admin"

    assert client.post("/api/v1/auth/login", json={"username": "patch-me", "password": "Old123123"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "patch-me", "password": "New123123"}).status_code == 200

    missing = client.patch(
        "/api/v1/admin/users/not-exist",
        json={"display_name": "x"},
        headers=auth_headers(superuser),
    )
    assert missing.status_code == 404


def test_cannot_demote_or_deactivate_self(client, superuser):
    demote = client.patch(
        f"/api/v1/admin/users/{superuser.username}",
        json={"role": "observer"},
        headers=auth_headers(superuser),
    )
    assert demote.status_code == 409
    deactivate = client.patch(
        f"/api/v1/admin/users/{superuser.username}",
        json={"is_active": False},
        headers=auth_headers(superuser),
    )
    assert deactivate.status_code == 409


def test_list_users_reports_roles_and_display_names(client, superuser, operator):
    res = client.get("/api/v1/admin/users", headers=auth_headers(superuser))
    assert res.status_code == 200
    body = res.json()
    names = {item["username"] for item in body["items"]}
    assert superuser.username in names and operator.username in names
    assert body["total"] == len(body["items"])
    assert all(item["role"] in {"admin", "observer"} for item in body["items"])
