"""工具台账 + 目标分析执行 测试

全部真实执行：
- 工具探测真的去 `shutil.which` 与本机进程；
- 方案执行真的发 HTTP 请求到本地回环测试目标；
- 不可执行的步骤只允许给“为什么不能跑”，不允许伪造结果。
"""

import pytest

from backend.db.models import AttackTools
from backend.services import plan_analysis, recon_probes
from backend.tests.factories import auth_headers, make_environment, make_project, make_target

URL_INPUT = "/api/v1/analysis/plans"
RUN_INPUT = "/api/v1/analysis/runs"


def test_tool_catalog_seeded_with_plain_language(client, superuser):
    res = client.get("/api/v1/attack-tools", headers=auth_headers(superuser))
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) >= 30
    keys = {row["tool_key"] for row in rows}
    for expected in {"nmap", "zaproxy", "nuclei", "wazuh", "docker", "ghidra"}:
        assert expected in keys
    # 每条都必须有“干什么 / 能拿到什么”，执行页面只靠这两句话
    assert all(row["plain_purpose"] and row["plain_results"] for row in rows)
    assert all(row["status"] in {"installed", "not_installed"} for row in rows)


def test_detect_refreshes_status_from_real_probe(client, superuser):
    res = client.post("/api/v1/attack-tools/detect", headers=auth_headers(superuser))
    assert res.status_code == 200
    body = res.json()
    assert body["checked"] >= 30
    assert set(body["installed"]).isdisjoint(body["not_installed"])

    rows = client.get("/api/v1/attack-tools", headers=auth_headers(superuser)).json()
    for row in rows:
        if row["status"] == "installed":
            assert row["detected_path"], f"{row['tool_key']} 说已安装但没有路径"
            assert row["last_probe_at"]
        else:
            assert row["detected_path"] is None
    # 本机确定没有 Docker 时，靶场镜像必须是未安装（不能因为装了 Docker 就算就绪）
    juice = next(row for row in rows if row["tool_key"] == "juice_shop")
    docker = next(row for row in rows if row["tool_key"] == "docker")
    if docker["status"] == "not_installed":
        assert juice["status"] == "not_installed"


def test_observer_cannot_trigger_detect(client, operator):
    assert client.post("/api/v1/attack-tools/detect", headers=auth_headers(operator)).status_code == 403


def test_capability_catalog_exposes_plain_language_and_probes(client, superuser):
    rows = client.get("/api/v1/capabilities", headers=auth_headers(superuser)).json()
    assert all(row["plain_purpose"] for row in rows)
    probes = [row for row in rows if row["probe_key"]]
    assert {row["capability_key"] for row in probes} >= {
        "recon.dns_profile",
        "recon.tls_certificate",
        "web.http_security_headers",
        "web.policy_files",
        "network.port_surface",
    }
    assert all(row["executable"] for row in probes)


def test_plan_for_url_is_plain_language_and_executable(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    res = client.post(
        URL_INPUT,
        headers=auth_headers(superuser),
        json={"input_value": http_target["url"] + "/", "environment_id": env.environment_id},
    )
    assert res.status_code == 200
    plan = res.json()
    assert plan["input_type"] == "url"
    assert plan["step_total"] >= 3
    assert plan["executable_steps"] >= 3
    keys = [step["capability_key"] for step in plan["steps"]]
    assert "web.http_baseline" in keys and "web.http_security_headers" in keys
    for step in plan["steps"]:
        assert step["plain_purpose"] and step["plain_results"]
    assert plan["gate"]["env_ok"] is True
    assert plan["gate"]["target_registered"] is True


def test_plan_for_region_is_blocked_with_honest_reason(client, superuser):
    res = client.post(URL_INPUT, headers=auth_headers(superuser), json={"input_value": "菲律宾 马尼拉"})
    assert res.status_code == 200
    plan = res.json()
    assert plan["input_type"] == "region"
    assert plan["executable_steps"] == 0
    assert any("数据源" in (step["blocked_reason"] or "") for step in plan["steps"])
    assert "不能执行" in plan["summary"] or "都不能执行" in plan["summary"]


def test_plan_for_cidr_requires_nmap(client, superuser):
    plan = client.post(
        URL_INPUT, headers=auth_headers(superuser), json={"input_value": "192.168.1.0/24"}
    ).json()
    assert plan["input_type"] == "cidr"
    assert plan["executable_steps"] == 0
    assert any("nmap" in step["requires_tools"] for step in plan["steps"])


def test_run_executes_real_probes_and_records_evidence(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    res = client.post(
        RUN_INPUT,
        headers=auth_headers(superuser),
        json={"input_value": http_target["url"] + "/", "environment_id": env.environment_id},
    )
    assert res.status_code == 200
    run = res.json()
    assert run["status"] == "EXECUTED"
    assert run["step_executed"] >= 3
    assert len(run["results"]) == run["step_total"]
    headers_step = next(r for r in run["results"] if r["capability_key"] == "web.http_security_headers")
    assert headers_step["status"] == "executed"
    assert headers_step["evidence"], "响应头检查必须带真实证据"
    baseline = next(r for r in run["results"] if r["capability_key"] == "web.http_baseline")
    assert "200" in baseline["summary"]
    assert len(run["results_hash"]) == 64

    detail = client.get(f"/api/v1/analysis/runs/{run['run_id']}", headers=auth_headers(superuser))
    assert detail.status_code == 200
    assert detail.json()["status"] == "EXECUTED"


def test_run_blocked_when_environment_not_authorized(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, authorization_status="pending")
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    run = client.post(
        RUN_INPUT,
        headers=auth_headers(superuser),
        json={"input_value": http_target["url"] + "/", "environment_id": env.environment_id},
    ).json()
    assert run["status"] == "BLOCKED"
    assert run["step_executed"] == 0
    assert "闸门未通过" in run["summary"]


def test_run_blocked_when_target_not_registered(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    # 不登记目标，方案必须明确说“未登记”，而不是偷偷执行
    run = client.post(
        RUN_INPUT,
        headers=auth_headers(superuser),
        json={"input_value": http_target["url"] + "/", "environment_id": env.environment_id},
    ).json()
    assert run["step_executed"] == 0
    assert any("未在该环境登记" in (r["summary"] or "") for r in run["results"])


def test_observer_is_read_only_for_plan_and_run(client, operator, db, http_target):
    """观察者角色由全局中间件统一只读：只能看目录与历史，不能生成方案或执行。"""
    project = make_project(db, operator)
    env = make_environment(db, project, operator)
    make_target(db, env, operator, address="127.0.0.1", port=http_target["port"])

    plan = client.post(
        URL_INPUT,
        headers=auth_headers(operator),
        json={"input_value": http_target["url"] + "/", "environment_id": env.environment_id},
    )
    assert plan.status_code == 403

    run = client.post(
        RUN_INPUT,
        headers=auth_headers(operator),
        json={"input_value": http_target["url"] + "/", "environment_id": env.environment_id},
    )
    assert run.status_code == 403

    # 只读查询仍然可用
    assert client.get("/api/v1/analysis/inputs", headers=auth_headers(operator)).status_code == 200
    assert client.get("/api/v1/analysis/runs", headers=auth_headers(operator)).status_code == 200


def test_malformed_host_is_rejected_with_422(client, superuser, db, http_target):
    """真机发现：`.0.0.1` 这类非法主机名曾在 DNS 解析阶段抛 500，现在必须 422 并且不落运行记录。"""
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    bad = "http://.0.0.1:8020/"
    plan = client.post(
        URL_INPUT,
        headers=auth_headers(superuser),
        json={"input_value": bad, "environment_id": env.environment_id},
    )
    assert plan.status_code == 422
    assert "无法识别" in plan.json()["detail"]

    run = client.post(
        RUN_INPUT,
        headers=auth_headers(superuser),
        json={"input_value": bad, "environment_id": env.environment_id},
    )
    assert run.status_code == 422
    assert "无法识别" in run.json()["detail"]


def test_resolve_host_ips_never_raises_on_illegal_name():
    from backend.services.environment_service import resolve_host_ips

    assert resolve_host_ips(".0.0.1") == []
    assert resolve_host_ips("") == []
    assert resolve_host_ips("127.0.0.1") == ["127.0.0.1"]


def test_dns_probe_reports_failure_honestly():
    outcome = recon_probes.dns_profile("no-such-host.invalid")
    assert outcome["status"] == "error"
    assert outcome["findings"] == []
    assert outcome["error"]


def test_port_surface_rejects_domain_input():
    outcome = recon_probes.port_surface("example.com")
    assert outcome["status"] == "error"
    assert "IP" in outcome["summary"]


def test_input_type_detection_covers_all_supported_kinds():
    assert plan_analysis.detect_input_type("http://127.0.0.1:8020/") == "url"
    assert plan_analysis.detect_input_type("example.com") == "domain"
    assert plan_analysis.detect_input_type("127.0.0.1:8020") == "ip"
    assert plan_analysis.detect_input_type("10.0.0.0/24") == "cidr"
    assert plan_analysis.detect_input_type("新加坡") == "region"


def test_tool_detection_states_are_consistent(client, superuser, db):
    client.post("/api/v1/attack-tools/detect", headers=auth_headers(superuser))
    rows = db.query(AttackTools).all()
    for row in rows:
        if row.status == "installed":
            assert row.detected_path
        else:
            assert row.status == "not_installed"
