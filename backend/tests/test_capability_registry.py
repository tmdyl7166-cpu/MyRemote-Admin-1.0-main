"""攻方能力统一接口 + 工具接入中心测试

全部使用真实数据库（临时库 + Alembic head）、真实 HTTP 回环目标与真实文件读写；
不 mock 业务逻辑，不执行上传脚本。
"""

import base64
import hashlib

import pytest

from backend.db.models import CapabilityCatalog, ToolImports
from backend.db.models import TestTools as ToolModel
from backend.services import tool_intake
from backend.tests.factories import auth_headers, make_environment, make_project, make_target


# --- 能力目录 ---

def test_catalog_seeded_with_real_and_planned_capabilities(client, superuser):
    res = client.get("/api/v1/capabilities", headers=auth_headers(superuser))
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) >= 15
    available = [r for r in rows if r["status"] == "available"]
    planned = [r for r in rows if r["status"] == "planned"]
    # 可执行能力只来自两条真实通道：内置 runner 或已注册的只读探针
    assert {r["runner_key"] for r in available if r["runner_key"]} == {
        "web_security_runner",
        "authz_runner",
        "data_integrity_runner",
    }
    assert {r["probe_key"] for r in available if r["probe_key"]} == {
        "dns_profile",
        "tls_certificate",
        "http_security_headers",
        "policy_files",
        "port_surface",
        "cookie_attributes",
        "redirect_behavior",
    }
    # 声明可执行的能力必须真的有 runner 或探针
    assert all((r["runner_available"] or r["probe_available"]) and r["executable"] for r in available)
    # planned 的能力不允许绑定 runner / 探针
    assert all(r["runner_key"] is None and r["probe_key"] is None and not r["executable"] for r in planned)
    assert all(r["plain_purpose"] and r["plain_results"] for r in rows)
    assert all(r["kind"] in {"static_check", "behavior_sim", "isolated_validation"} for r in rows)


def test_inventory_reports_counts_and_misconfiguration(client, superuser, db):
    res = client.get("/api/v1/capabilities/inventory", headers=auth_headers(superuser))
    assert res.status_code == 200
    data = res.json()
    assert data["misconfigured_available_capabilities"] == []
    assert data["available"] == 10
    assert data["planned"] >= 7
    assert sum(bucket["available"] for bucket in data["by_category"].values()) == 10
    assert "web_security_runner" in data["runners_registered"]
    assert len(data["probes_registered"]) >= 7


def test_inventory_flags_available_capability_without_runner(client, superuser, db):
    cap = CapabilityCatalog(
        capability_key="test.broken_capability",
        name="配置错误的能力",
        category="web",
        attack_stage="recon",
        kind="static_check",
        status="available",
        runner_key="runner_that_does_not_exist",
        requires_authorization=False,
    )
    db.add(cap)
    db.commit()
    try:
        data = client.get("/api/v1/capabilities/inventory", headers=auth_headers(superuser)).json()
        assert "test.broken_capability" in data["misconfigured_available_capabilities"]
    finally:
        db.delete(cap)
        db.commit()


# --- 能力调用 ---

def test_planned_capability_returns_not_implemented(client, superuser):
    res = client.post(
        "/api/v1/capabilities/web.asset_enum/invoke",
        headers=auth_headers(superuser),
        json={"environment_id": "ENV-NOT-EXIST"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "not_implemented"
    assert body["findings"] == [] and body["evidence"] == []
    assert body["capability_key"] == "web.asset_enum"


def test_web_capability_runs_real_probe_against_registered_target(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    res = client.post(
        "/api/v1/capabilities/web.http_baseline/invoke",
        headers=auth_headers(superuser),
        json={"environment_id": env.environment_id, "target_url": http_target["url"]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "executed", body
    assert body["metrics"]["requests_sent"] >= 1
    assert body["findings"][0]["kind"] == "http_status"
    assert "200" in body["findings"][0]["detail"]
    assert body["evidence"] and body["evidence"][0]["type"] == "http_response_excerpt"
    assert body["constraints"]["max_requests"] == 2


def test_capability_blocked_when_environment_not_authorized(client, superuser, db, http_target):
    project = make_project(db, superuser, authorized=False)
    env = make_environment(db, project, superuser, authorization_status="pending")
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    body = client.post(
        "/api/v1/capabilities/web.http_baseline/invoke",
        headers=auth_headers(superuser),
        json={"environment_id": env.environment_id, "target_url": http_target["url"]},
    ).json()
    assert body["status"] == "blocked"
    assert "授权状态" in body["summary"]


def test_capability_rejects_target_not_registered_in_environment(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    # 故意不登记目标
    res = client.post(
        "/api/v1/capabilities/web.http_baseline/invoke",
        headers=auth_headers(superuser),
        json={"environment_id": env.environment_id, "target_url": http_target["url"]},
    )
    assert res.status_code == 422
    assert "未在环境中登记" in res.json()["detail"]


def test_task_bound_capability_refuses_direct_invoke(client, superuser, db):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    body = client.post(
        "/api/v1/capabilities/identity.authz_matrix/invoke",
        headers=auth_headers(superuser),
        json={"environment_id": env.environment_id},
    ).json()
    assert body["status"] == "blocked"
    assert body["constraints"]["required_path"].startswith("/api/v1/tasks")


def test_dry_run_does_not_send_request(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])
    body = client.post(
        "/api/v1/capabilities/web.http_baseline/invoke",
        headers=auth_headers(superuser),
        json={"environment_id": env.environment_id, "target_url": http_target["url"], "dry_run": True},
    ).json()
    assert body["status"] == "dry_run"
    assert body["metrics"] == {}


def test_observer_cannot_invoke_capability(client, db, operator, http_target):
    project = make_project(db, operator)
    env = make_environment(db, project, operator)
    res = client.post(
        "/api/v1/capabilities/web.http_baseline/invoke",
        headers=auth_headers(operator),
        json={"environment_id": env.environment_id, "target_url": http_target["url"]},
    )
    # operator 非管理员：能力调用要求管理员
    assert res.status_code == 403


def test_network_failure_returns_error_result_not_500(client, superuser, db):
    """真实网络故障（连接被拒/超时）必须收敛为 error 结果，不能抛 500。"""
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    make_target(db, env, superuser, address="127.0.0.1", port=1)  # 1 端口必然连接失败

    res = client.post(
        "/api/v1/capabilities/web.http_baseline/invoke",
        headers=auth_headers(superuser),
        json={"environment_id": env.environment_id, "target_url": "http://127.0.0.1:1/"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "error"
    assert body["error"] and body["findings"] == []


# --- 工具接入中心 ---

import pytest as _pytest


@_pytest.fixture(autouse=True)
def _isolate_tool_storage(tmp_path, monkeypatch):
    """导入落盘必须写到临时目录，不能在仓库 var/ 里留测试产物。"""
    monkeypatch.setenv("TOOL_INTAKE_STORAGE_DIR", str(tmp_path / "tool_imports"))
    yield


PY_SCRIPT = b'''"""synthetic intake sample"""
import subprocess


def main():
    subprocess.run(["echo", "hello"], check=False)


if __name__ == "__main__":
    main()
'''


def _create_import(client, user, content=None, **overrides):
    payload = {
        "filename": "sample_tool.py",
        "content_base64": base64.b64encode(content if content is not None else PY_SCRIPT).decode(),
        "notes": "pytest 工具接入",
    }
    payload.update(overrides)
    return client.post("/api/v1/tools/imports", headers=auth_headers(user), json=payload)


def test_import_analyzes_real_content_and_flags_risk(client, superuser):
    res = _create_import(client, superuser)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["sha256"] == hashlib.sha256(PY_SCRIPT).hexdigest()
    assert body["size_bytes"] == len(PY_SCRIPT)
    assert body["language"] == "python"
    assert body["entrypoint"] == "python:__main__"
    assert body["status"] == "pending_review"
    assert any("subprocess" in flag["detail"] for flag in body["risk_flags"])
    assert "subprocess" in body["dependencies"]


def test_import_is_idempotent_by_content_hash(client, superuser):
    first = _create_import(client, superuser).json()
    second = _create_import(client, superuser).json()
    assert first["import_id"] == second["import_id"]


def test_import_rejects_oversized_and_missing_source(client, superuser):
    big = base64.b64encode(b"a" * (tool_intake.MAX_IMPORT_BYTES + 1)).decode()
    res = client.post(
        "/api/v1/tools/imports",
        headers=auth_headers(superuser),
        json={"filename": "big.py", "content_base64": big},
    )
    assert res.status_code == 422
    res = client.post(
        "/api/v1/tools/imports",
        headers=auth_headers(superuser),
        json={"filename": "x.py", "source_path": "D:/definitely/not/here.py"},
    )
    assert res.status_code == 422


def test_import_can_read_local_source_path_without_executing(client, superuser, tmp_path):
    script = tmp_path / "probe.ps1"
    script.write_text("param($Target)\nInvoke-Expression $Target\n", encoding="utf-8")
    res = client.post(
        "/api/v1/tools/imports",
        headers=auth_headers(superuser),
        json={"filename": "probe.ps1", "source_path": str(script)},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["language"] == "powershell"
    assert any("Invoke-Expression" in flag["detail"] for flag in body["risk_flags"])
    assert body["stored_path"] == str(script)


def test_health_check_and_approve_registers_tool(client, superuser, db):
    item = _create_import(
        client, superuser, content=PY_SCRIPT + b"\n# health-check case\n", declared_plugin_key="web_security_runner"
    ).json()
    check = client.post(
        f"/api/v1/tools/imports/{item['import_id']}/health-check", headers=auth_headers(superuser)
    ).json()["health_check"]
    assert check["status"] == "adapter_ok"
    assert check["plugin_key"] == "web_security_runner"

    res = client.post(
        f"/api/v1/tools/imports/{item['import_id']}/review",
        headers=auth_headers(superuser),
        json={"decision": "approve", "note": "pytest 审批"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "approved"
    assert body["registered_tool"]["plugin_key"] == "web_security_runner"

    tool = db.query(ToolModel).filter(ToolModel.plugin_key == "web_security_runner").first()
    assert tool is not None
    listing = client.get("/api/v1/tools", headers=auth_headers(superuser)).json()
    row = next(t for t in listing if t["plugin_key"] == "web_security_runner")
    assert row["runnable"] is True


def test_approve_refused_without_passing_health_check(client, superuser):
    item = _create_import(
        client, superuser, content=PY_SCRIPT + b"\n# unknown-runner case\n", declared_plugin_key="unknown_runner"
    ).json()
    check = client.post(
        f"/api/v1/tools/imports/{item['import_id']}/health-check", headers=auth_headers(superuser)
    ).json()["health_check"]
    assert check["status"] == "no_runner"
    res = client.post(
        f"/api/v1/tools/imports/{item['import_id']}/review",
        headers=auth_headers(superuser),
        json={"decision": "approve"},
    )
    assert res.status_code == 422
    assert "健康检查未通过" in res.json()["detail"]


def test_reject_import_and_no_tool_registered(client, superuser, db):
    item = _create_import(
        client, superuser, content=PY_SCRIPT + b"\n# reject case\n", declared_plugin_key="web_security_runner"
    ).json()
    res = client.post(
        f"/api/v1/tools/imports/{item['import_id']}/review",
        headers=auth_headers(superuser),
        json={"decision": "reject", "note": "风险过高"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "rejected"
    stored = db.query(ToolImports).filter(ToolImports.import_id == item["import_id"]).first()
    assert stored.status == "rejected"


def test_observer_cannot_import_tools(client, operator):
    res = _create_import(client, operator)
    assert res.status_code == 403


@pytest.mark.parametrize("filename,expect", [("binary.bin", "unknown"), ("tool.sh", "shell")])
def test_language_detection(client, superuser, filename, expect):
    content = b"\xff\xfe\x00\x01" if filename.endswith(".bin") else b"#!/bin/bash\necho hi\n"
    res = client.post(
        "/api/v1/tools/imports",
        headers=auth_headers(superuser),
        json={"filename": filename, "content_base64": base64.b64encode(content).decode()},
    )
    assert res.status_code == 201
    assert res.json()["language"] == expect
