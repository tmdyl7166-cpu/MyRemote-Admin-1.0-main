"""工具注册表只读接口的回归测试

背景（真机暴露）：浏览器在 /blockchain 页加载时请求 GET /api/v1/tools/runners 返回 500，
后端异常栈为 `AttributeError: 'RunnerMetadata' object has no attribute 'authorization_requirement'`。
原因是 RunnerMetadata 没有该字段，而接口直接按属性取；浏览器端因此拿不到 Runner 列表。
"""

from backend.services.runners import list_runners
from backend.tests.factories import auth_headers


def test_registered_runners_returns_real_metadata(client, superuser):
    res = client.get("/api/v1/tools/runners", headers=auth_headers(superuser))
    assert res.status_code == 200

    rows = res.json()
    assert rows, "注册表里至少要有真实注册的 Runner"
    expected_keys = {m.runner_key for m in list_runners()}
    assert {row["runner_key"] for row in rows} == expected_keys

    for row in rows:
        assert row["name"] and row["version"] and row["purpose"]
        # 授权要求必须是明确文案，不能是空串或 None（否则前端只能瞎猜）
        assert isinstance(row["authorization_requirement"], str)
        assert row["authorization_requirement"].strip()
        assert row["default_max_requests"] >= 1
        assert row["runtime"] == "python-restricted-http"


def test_registered_runners_matches_runner_metadata_fields(client, superuser):
    """接口字段与 RunnerMetadata 真实字段一一对应，防止再出现“取不存在的属性”。"""
    res = client.get("/api/v1/tools/runners", headers=auth_headers(superuser))
    assert res.status_code == 200
    rows = {row["runner_key"]: row for row in res.json()}

    for meta in list_runners():
        row = rows[meta.runner_key]
        assert row["name"] == meta.name
        assert row["version"] == meta.version
        assert row["category"] == meta.category
        assert row["default_max_requests"] == meta.default_max_requests
        assert row["default_max_file_bytes"] == meta.default_max_file_bytes
        assert row["authorization_requirement"] == meta.authorization_requirement


def test_registered_runners_requires_login(client):
    res = client.get("/api/v1/tools/runners")
    assert res.status_code == 401
