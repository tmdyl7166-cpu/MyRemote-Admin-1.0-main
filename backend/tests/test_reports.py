"""第 10 步报告中心测试

覆盖：报告内容必须与真实执行记录/证据一致、未执行任务拒绝生成、
观察者与越权用户被拒、列表按项目隔离、Markdown/HTML 导出可解析、
重复生成保留历史、content_hash 与内容自洽。
所有执行都跑在本机合成回环目标上。
"""

import hashlib
import json
import uuid

from backend.db.models import EvidenceRecords, Reports, TaskExecutions
from backend.tests.factories import auth_headers


def _setup_project(client, headers, port):
    code = f"RPT-{uuid.uuid4().hex[:8].upper()}"
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": f"报告项目 {code}",
            "campaign_id": code,
            "scope": {
                "targets": ["127.0.0.1"],
                "authorization": {
                    "status": "authorized",
                    "authorized_by": "pytest",
                    "reference": f"AUTH-{code}",
                    "expires_at": "2099-12-31",
                },
            },
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    project = resp.json()

    env = client.post(
        "/api/v1/environments",
        json={
            "name": "报告隔离环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project["id"],
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": "pytest",
            "authorization_reference": "RPT-ENV-AUTH",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=headers,
    )
    assert env.status_code == 201, env.text
    environment = env.json()

    target = client.post(
        f"/api/v1/environments/{environment['id']}/targets",
        json={
            "name": "报告本地目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": port,
            "protocol": "http",
        },
        headers=headers,
    )
    return project, environment, target


def _create_task(client, headers, project_id, env_id, target_ref, port):
    return client.post(
        "/api/v1/tasks",
        json={
            "name": "报告链路任务",
            "description": "第 10 步报告中心验证",
            "campaign_id": project_id,
            "environment_id": env_id,
            "scenario_id": "SCN-WEB-001",
            "tool_id": "web_security_runner",
            "target": target_ref,
            "priority": 5,
        },
        headers=headers,
    )


def _executed_task(client, headers, http_target):
    """走完 检查 → 创建 → 提交 → 批准 → 执行，返回 (project, task)。"""
    project, env, target = _setup_project(client, headers, http_target["port"])
    target_id = target.json()["target_id"]

    checked = client.post(f"/api/v1/environments/{env['id']}/check", headers=headers)
    assert checked.status_code == 200, checked.text

    created = _create_task(client, headers, project["id"], env["id"], target_id, http_target["port"])
    assert created.status_code == 201, created.text
    task = created.json()

    assert client.post(f"/api/v1/tasks/{task['id']}/submit", json={}, headers=headers).status_code == 200
    assert client.post(f"/api/v1/tasks/{task['id']}/approve", json={}, headers=headers).status_code == 200
    executed = client.post(f"/api/v1/tasks/{task['id']}/execute", headers=headers)
    assert executed.status_code == 200, executed.text
    assert executed.json()["task"]["status"] == "EXECUTED"
    return project, task, executed.json()["execution"]


def test_generate_report_matches_real_execution_and_evidence(client, superuser, db, http_target):
    admin = auth_headers(superuser)
    project, task, execution = _executed_task(client, admin, http_target)

    res = client.post(f"/api/v1/tasks/{task['task_id']}/reports", json={}, headers=admin)
    assert res.status_code == 201, res.text
    report = res.json()

    assert report["report_id"].startswith("RPT-")
    assert report["status"] == "generated"
    assert report["project_id"] == project["id"]
    assert report["task_id"] == task["id"]
    assert report["execution_id"] == execution["execution_id"]
    assert report["generated_by"] == superuser.username
    assert report["generated_at"]

    # 计数必须与数据库真实记录一致
    db.rollback()
    ev_count = db.query(EvidenceRecords).filter(EvidenceRecords.execution_id == execution["execution_id"]).count()
    step_count = len(client.get(f"/api/v1/tasks/{task['task_id']}/steps", headers=admin).json())
    assert ev_count > 0
    assert report["evidence_count"] == ev_count
    assert report["step_count"] == step_count

    content = report["content"]
    assert content["task"]["task_id"] == task["task_id"]
    assert content["execution"]["execution_id"] == execution["execution_id"]
    assert content["execution"]["summary"]
    assert len(content["steps"]) == step_count
    assert len(content["evidence"]) == ev_count
    assert {e["evidence_id"] for e in content["evidence"]} == {
        e["evidence_id"] for e in client.get(f"/api/v1/tasks/{task['task_id']}/evidence", headers=admin).json()
    }
    for item in content["evidence"]:
        assert len(item["file_hash"]) == 64
        assert "storage_path" not in item  # 报告只引用证据，不复制原文/内部路径
    assert content["integrity"]["passed"] is True
    assert content["integrity"]["execution_linked_to_task"] is True
    assert content["integrity"]["evidence_hashes_present"] is True
    assert content["data_sources"]

    # content_hash 与内容自洽
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert report["content_hash"] == hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_download_markdown_and_html(client, superuser, http_target):
    admin = auth_headers(superuser)
    _, task, _ = _executed_task(client, admin, http_target)
    report = client.post(f"/api/v1/tasks/{task['task_id']}/reports", json={}, headers=admin).json()

    md = client.get(f"/api/v1/reports/{report['report_id']}/download", params={"format": "markdown"}, headers=admin)
    assert md.status_code == 200
    assert md.headers["content-type"].startswith("text/markdown")
    assert f"{report['report_id']}.md" in md.headers["content-disposition"]
    text = md.text
    assert task["task_id"] in text
    assert "## 5. 数据完整性校验" in text
    for item in report["content"]["evidence"]:
        assert item["evidence_id"] in text

    html = client.get(f"/api/v1/reports/{report['report_id']}/download", params={"format": "html"}, headers=admin)
    assert html.status_code == 200
    assert html.headers["content-type"].startswith("text/html")
    assert report["report_id"] in html.text
    assert "@media print" in html.text

    bad = client.get(f"/api/v1/reports/{report['report_id']}/download", params={"format": "pdf"}, headers=admin)
    assert bad.status_code == 422


def test_create_report_requires_executed_task(client, superuser, http_target):
    admin = auth_headers(superuser)
    project, env, target = _setup_project(client, admin, http_target["port"])
    target_id = target.json()["target_id"]
    assert client.post(f"/api/v1/environments/{env['id']}/check", headers=admin).status_code == 200
    task = _create_task(client, admin, project["id"], env["id"], target_id, http_target["port"]).json()
    assert task["status"] == "PLANNED"

    res = client.post(f"/api/v1/tasks/{task['task_id']}/reports", json={}, headers=admin)
    assert res.status_code == 409, res.text
    assert "EXECUTED" in res.json()["detail"]

    missing = client.post("/api/v1/tasks/TASK-NOT-EXIST/reports", json={}, headers=admin)
    assert missing.status_code == 404


def test_observer_cannot_generate_or_read_others_report(client, superuser, operator, http_target):
    admin = auth_headers(superuser)
    observer = auth_headers(operator)
    _, task, _ = _executed_task(client, admin, http_target)
    report = client.post(f"/api/v1/tasks/{task['task_id']}/reports", json={}, headers=admin).json()

    denied = client.post(f"/api/v1/tasks/{task['task_id']}/reports", json={}, headers=observer)
    assert denied.status_code == 403

    # TASK-AUTH-001：无项目成员关系的账号拿不到报告列表；详情/下载统一 404 防枚举
    detail = client.get(f"/api/v1/reports/{report['report_id']}", headers=observer)
    assert detail.status_code == 404
    download = client.get(f"/api/v1/reports/{report['report_id']}/download", headers=observer)
    assert download.status_code == 404
    assert client.get("/api/v1/reports", headers=observer).status_code == 403

    assert client.get(f"/api/v1/reports/{report['report_id']}", headers=admin).status_code == 200


def test_regeneration_keeps_history_and_isolates_projects(client, superuser, db, http_target):
    admin = auth_headers(superuser)
    project_a, task_a, _ = _executed_task(client, admin, http_target)
    first = client.post(f"/api/v1/tasks/{task_a['task_id']}/reports", json={}, headers=admin).json()
    second = client.post(f"/api/v1/tasks/{task_a['task_id']}/reports", json={}, headers=admin).json()
    assert first["report_id"] != second["report_id"]

    db.rollback()
    assert db.query(Reports).filter(Reports.task_id == task_a["id"]).count() == 2

    project_b, task_b, _ = _executed_task(client, admin, http_target)
    other = client.post(f"/api/v1/tasks/{task_b['task_id']}/reports", json={}, headers=admin).json()

    only_a = client.get("/api/v1/reports", params={"project_id": project_a["campaign_id"]}, headers=admin).json()
    assert {r["report_id"] for r in only_a} == {first["report_id"], second["report_id"]}
    only_b = client.get("/api/v1/reports", params={"project_id": project_b["id"]}, headers=admin).json()
    assert [r["report_id"] for r in only_b] == [other["report_id"]]
    by_task = client.get("/api/v1/reports", params={"task_id": task_b["task_id"]}, headers=admin).json()
    assert [r["report_id"] for r in by_task] == [other["report_id"]]

    listed = client.get("/api/v1/reports", headers=admin).json()
    assert "content" not in listed[0]  # 列表不返回大字段
    detail = client.get(f"/api/v1/reports/{first['report_id']}", headers=admin).json()
    assert detail["content"]["task"]["task_id"] == task_a["task_id"]


def test_report_records_execution_failure_state(client, superuser, db, http_target):
    """执行器失败时不得生成报告（状态非 executed）。"""
    admin = auth_headers(superuser)
    _, task, execution = _executed_task(client, admin, http_target)
    db.rollback()
    row = db.query(TaskExecutions).filter(TaskExecutions.execution_id == execution["execution_id"]).one()
    row.status = "failed"
    db.commit()

    res = client.post(f"/api/v1/tasks/{task['task_id']}/reports", json={}, headers=admin)
    assert res.status_code == 409, res.text
    assert "executed" in res.json()["detail"] or "执行" in res.json()["detail"]
