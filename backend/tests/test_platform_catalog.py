"""平台结构目录测试（四工作台 / 全部模块 / 真实核对）。

只验证真实行为：
- 声明的接口必须能在 `api_endpoints` 快照里命中，声明错的会被降级为 CLAIM_UNVERIFIED；
- 声明的表是否真实存在由 `sqlite_master` 现场决定，声明不存在的表不会被当成存在；
- 管理员可见四个工作台，observer 只看到观察方；
- 统一 API 表只统计目录声明过的接口，并给出注册/缺失计数。
"""

import uuid

from backend.core.security import hash_password
from backend.db.models import Users
from backend.platform import catalog as catalog_service
from backend.tests.factories import auth_headers


def _observer(db) -> Users:
    suffix = uuid.uuid4().hex[:8]
    user = Users(
        id=str(uuid.uuid4()),
        username=f"observer-{suffix}",
        email=f"{suffix}@test.local",
        password_hash=hash_password("Test@123456"),
        is_superuser=False,
        role="observer",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_catalog_returns_four_workspaces_for_superuser(client, superuser):
    resp = client.get("/api/v1/platform/catalog", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    assert [w["key"] for w in payload["workspaces"]] == ["yeling", "redteam", "blueteam", "observer"]
    assert all(w["visible"] for w in payload["workspaces"])
    assert payload["summary"]["module_total"] == len(payload["modules"]) == 59
    # 蓝方在库里确实是 0 表 0 接口，必须如实登记为未实现
    blue = [m for m in payload["modules"] if m["workspace"] == "blueteam"]
    assert len(blue) == 15
    assert all(m["declared_status"] == catalog_service.PLANNED for m in blue)
    assert all(m["counts"]["endpoints_registered"] == 0 for m in blue)


def test_catalog_verifies_declared_endpoints_against_registry(client, superuser, db):
    resp = client.get("/api/v1/platform/catalog", headers=auth_headers(superuser))
    payload = resp.json()

    # 目录里声明过的接口必须全部能在真实注册表里找到（声明错了这里会失败）
    missing = [
        (m["key"], e["identity"])
        for m in payload["modules"]
        for e in m["endpoint_checks"]
        if not e["registered"]
    ]
    assert missing == [], f"目录声明了不存在于注册表的接口: {missing[:5]}"

    dev = next(m for m in payload["modules"] if m["key"] == "yl_developer")
    assert dev["status"] == "VERIFIED"
    assert dev["counts"]["tables_present"] == dev["counts"]["tables_declared"] == 3

    # 表是否存在由 sqlite_master 决定：蓝方表声明了但不存在
    blue_assets = next(m for m in payload["modules"] if m["key"] == "bt_assets")
    assert blue_assets["table_checks"], "蓝方模块必须带表声明"
    assert all(t["exists"] is False for t in blue_assets["table_checks"])
    assert all(t["rows"] is None for t in blue_assets["table_checks"])


def test_catalog_downgrades_unverified_claims(db):
    """声明已实现但接口不存在时，必须降级为 CLAIM_UNVERIFIED，不能显示成已完成。"""
    fake = catalog_service._m(
        "fake_module",
        "yeling",
        "全局权限",
        "伪造模块",
        "仅用于验证降级逻辑",
        catalog_service.IMPLEMENTED,
        tables=["no_such_table_for_test"],
        endpoints=["GET /api/v1/definitely-not-registered"],
    )
    status, reason = catalog_service._summarize_status(
        fake["declared_status"], 0, len(fake["endpoints"]), 0, len(fake["tables"])
    )
    assert status == "CLAIM_UNVERIFIED"
    assert "接口" in reason and "表" in reason


def test_observer_only_sees_observer_workspace(client, db):
    observer = _observer(db)
    resp = client.get("/api/v1/platform/catalog", headers=auth_headers(observer))
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    assert payload["viewer_workspaces"] == ["observer"]
    assert {m["workspace"] for m in payload["modules"]} == {"observer"}
    assert "按对象共享尚未实现" in payload["viewer_note"]


def test_api_matrix_counts_registered_and_missing(client, superuser, db):
    resp = client.get("/api/v1/platform/api-matrix", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    rows = payload["rows"]
    assert payload["summary"]["rows"] == len(rows) > 0
    assert payload["summary"]["registered"] + payload["summary"]["missing"] == len(rows)

    dev_rows = [r for r in rows if r["module_key"] == "yl_developer"]
    assert dev_rows and all(r["registered"] for r in dev_rows)
    assert all(r["permission_level"] in {"SUPERUSER", "ADMIN", "AUTHENTICATED", "DEVICE_TOKEN", "PUBLIC", "UNKNOWN"} for r in dev_rows)

    # 方法 + 路径是身份：同一路径的 GET/PATCH 必须是两行
    limits = [r for r in rows if r["path"] == "/api/v1/admin/limits"]
    assert {r["method"] for r in limits} == {"GET", "PATCH"}


def test_platform_endpoints_require_authentication(client):
    assert client.get("/api/v1/platform/catalog").status_code == 401
    assert client.get("/api/v1/platform/api-matrix").status_code == 401
    assert client.get("/api/v1/platform/approval-policy").status_code == 401
    assert client.post("/api/v1/platform/approval-policy/preview", json={}).status_code == 401
    assert client.get("/api/v1/redteam/activity-ledger").status_code == 401



