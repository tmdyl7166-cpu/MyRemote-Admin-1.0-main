"""统一发现项（TASK-FIND-001 / 迁移 0028）专项测试

覆盖四层：

1. 服务语义：去重指纹、occurrences、事件、跳过通过的检查、无项目不落库；
2. 状态机：白名单流转、非法流转拒绝、复现重开、严重级只升不降；
3. API 与对象级隔离：红方只看自己项目、蓝方/观察方只读、跨项目 404、非法流转 422；
4. 执行器联动：真实执行一次受限 Web 检查后，`output["findings_persisted"]` 存在，
   且库里的行数与 persisted 一致（证明接线，不用 Mock 伪造 findings）。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from backend.db.models import Findings, TestCampaigns, Users
from backend.services import findings as find_svc
from backend.tests import factories

# --- 构造数据 ---------------------------------------------------------------


def _user(db, name: str, *, is_superuser: bool = False) -> Users:
    from backend.core.security import hash_password

    suffix = uuid.uuid4().hex[:6]
    user = Users(
        id=str(uuid.uuid4()),
        username=f"{name}-{suffix}",
        email=f"{name}-{suffix}@find.test",
        password_hash=hash_password("Test@123456"),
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


def _project(db, admin, code_prefix: str = "PRJ-FIND") -> TestCampaigns:
    project = factories.make_project(db, admin)
    project.campaign_id = f"{code_prefix}-{uuid.uuid4().hex[:6].upper()}"
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _finding_payload(**overrides):
    payload = {
        "kind": "open_port",
        "severity": "medium",
        "summary": "开放端口 8020/tcp",
        "subject": "127.0.0.1:8020",
        "detail": "nmap 报告该端口处于 open 状态",
        "recommendation": "确认是否需要对外暴露该端口",
    }
    payload.update(overrides)
    return payload


@pytest.fixture()
def world(db):
    admin = _user(db, "find-admin", is_superuser=True)
    project_a = _project(db, admin)
    project_b = _project(db, admin)
    red_a = _user(db, "find-red-a")
    blue_a = _user(db, "find-blue-a")
    obs_a = _user(db, "find-obs-a")
    red_b = _user(db, "find-red-b")
    factories.grant_membership(db, project_a, red_a, "redteam")
    factories.grant_membership(db, project_a, blue_a, "blueteam")
    factories.grant_membership(db, project_a, obs_a, "observer")
    factories.grant_membership(db, project_b, red_b, "redteam")

    created = find_svc.record_findings(
        db,
        project=project_a,
        tool_key="nmap",
        raw_findings=[_finding_payload()],
        execution_id="EXE-FIND-A1",
        target_id="TGT-FIND-A",
        tool_version="7.94",
        evidence_ids=["EV-FIND-A1"],
        actor=red_a,
    )
    db.commit()
    finding_a = db.query(Findings).filter(Findings.execution_id == "EXE-FIND-A1").one()

    other = find_svc.record_findings(
        db,
        project=project_b,
        tool_key="grype",
        raw_findings=[
            {
                "kind": "dependency_vulnerability",
                "severity": "high",
                "summary": "CVE-2024-0001 出现在 lodash 4.17.20",
                "subject": "lodash@4.17.20",
            }
        ],
        execution_id="EXE-FIND-B1",
        actor=red_b,
    )
    db.commit()
    finding_b = db.query(Findings).filter(Findings.execution_id == "EXE-FIND-B1").one()

    yield {
        "admin": admin,
        "project_a": project_a,
        "project_b": project_b,
        "red_a": red_a,
        "blue_a": blue_a,
        "obs_a": obs_a,
        "red_b": red_b,
        "finding_a": finding_a,
        "finding_b": finding_b,
        "created": created,
        "other": other,
    }

    # 会话级共享测试库：本文件造的行用完删除，避免污染其它文件的"0 条"断言
    db.query(Findings).filter(Findings.project_id.in_([project_a.id, project_b.id])).delete(
        synchronize_session=False
    )
    for project in (project_a, project_b):
        db.query(TestCampaigns).filter(TestCampaigns.id == project.id).delete(synchronize_session=False)
    db.commit()


def _h(user) -> dict:
    return factories.auth_headers(user)


# --- 1. 服务语义 ------------------------------------------------------------


def test_created_once_and_deduped_on_repeat(db, world):
    project = world["project_a"]
    first = world["finding_a"]
    assert first.fingerprint == find_svc.compute_fingerprint(project.id, "nmap", "open_port", "127.0.0.1:8020")
    assert first.occurrences == 1
    assert first.status == "open"

    again = find_svc.record_findings(
        db,
        project=project,
        tool_key="nmap",
        raw_findings=[_finding_payload(detail="第二次扫描仍然开放")],
        execution_id="EXE-FIND-A2",
        target_id="TGT-FIND-A",
        evidence_ids=["EV-FIND-A2"],
        actor=world["red_a"],
    )
    db.commit()

    assert again["persisted"][0]["status"] == "reproduced"
    db.refresh(first)
    assert first.occurrences == 2
    assert first.execution_id == "EXE-FIND-A2"
    assert first.detail == "第二次扫描仍然开放"
    assert first.evidence_ids == ["EV-FIND-A1", "EV-FIND-A2"]
    assert db.query(Findings).filter(Findings.fingerprint == first.fingerprint).count() == 1

    events = db.query(find_svc.FindingEvents).filter(find_svc.FindingEvents.finding_pk == first.id).all()
    kinds = [event.event_type for event in events]
    assert kinds.count("created") == 1
    assert kinds.count("reproduced") == 1


def test_passed_checks_are_not_persisted(db, world):
    project = world["project_a"]
    before = db.query(Findings).filter(Findings.project_id == project.id).count()
    result = find_svc.record_findings(
        db,
        project=project,
        tool_key="web_security_runner",
        raw_findings=[
            {"name": "X-Frame-Options", "passed": True, "detail": "已设置"},
            {"name": "CSP", "passed": False, "detail": "缺失 Content-Security-Policy"},
        ],
        execution_id="EXE-FIND-CHECKS",
        actor=world["red_a"],
    )
    db.commit()
    assert result["skipped_checks"] == 1
    assert len(result["persisted"]) == 1
    assert db.query(Findings).filter(Findings.project_id == project.id).count() == before + 1


def test_no_project_means_no_persistence(db, world):
    result = find_svc.record_findings(
        db,
        project=None,
        tool_key="nmap",
        raw_findings=[_finding_payload()],
        execution_id="EXE-NO-PROJECT",
    )
    db.commit()
    assert result["persisted"] == []
    assert "未关联项目" in (result["skipped_reason"] or "")
    assert db.query(Findings).filter(Findings.execution_id == "EXE-NO-PROJECT").count() == 0


def test_severity_only_escalates(db, world):
    project = world["project_a"]
    finding = world["finding_a"]
    assert finding.severity == "medium"
    find_svc.record_findings(
        db,
        project=project,
        tool_key="nmap",
        raw_findings=[_finding_payload(severity="critical")],
        execution_id="EXE-FIND-A3",
    )
    db.commit()
    db.refresh(finding)
    assert finding.severity == "critical"

    find_svc.record_findings(
        db,
        project=project,
        tool_key="nmap",
        raw_findings=[_finding_payload(severity="low")],
        execution_id="EXE-FIND-A4",
    )
    db.commit()
    db.refresh(finding)
    assert finding.severity == "critical"  # 不会被一次更宽松的解析降级


# --- 2. 状态机 --------------------------------------------------------------


def test_status_transitions_follow_whitelist(db, world):
    finding = world["finding_a"]
    find_svc.change_status(db, finding=finding, to_status="triaged", actor=world["red_a"], note="确认存在")
    db.commit()
    assert finding.status == "triaged"

    find_svc.change_status(db, finding=finding, to_status="fixed", actor=world["red_a"], note="已加白名单")
    db.commit()
    assert finding.status == "fixed" and finding.resolved_at is not None

    find_svc.change_status(db, finding=finding, to_status="verified", actor=world["red_a"], note="复测未复现")
    db.commit()
    assert finding.status == "verified" and finding.verified_at is not None

    with pytest.raises(find_svc.InvalidTransition):
        find_svc.change_status(db, finding=finding, to_status="triaged", actor=world["red_a"])
    with pytest.raises(find_svc.InvalidTransition):
        find_svc.change_status(db, finding=finding, to_status="unknown-status", actor=world["red_a"])


def test_reproduce_reopens_fixed_finding(db, world):
    project = world["project_a"]
    finding = world["finding_a"]
    find_svc.change_status(db, finding=finding, to_status="fixed", actor=world["red_a"])
    db.commit()

    result = find_svc.record_findings(
        db,
        project=project,
        tool_key="nmap",
        raw_findings=[_finding_payload()],
        execution_id="EXE-FIND-REOPEN",
    )
    db.commit()
    db.refresh(finding)
    assert result["persisted"][0]["status"] == "reproduced"
    assert finding.status == "open"
    assert finding.resolved_at is None

    reopen_events = (
        db.query(find_svc.FindingEvents)
        .filter(
            find_svc.FindingEvents.finding_pk == finding.id,
            find_svc.FindingEvents.event_type == "status_changed",
            find_svc.FindingEvents.to_status == "open",
        )
        .all()
    )
    assert len(reopen_events) == 1


# --- 3. API 与对象级隔离 ----------------------------------------------------


def test_list_and_detail_are_project_scoped(client, world):
    a = world["finding_a"]
    b = world["finding_b"]

    resp = client.get("/api/v1/findings", headers=_h(world["red_a"]))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    ids = {item["finding_id"] for item in body["items"]}
    assert a.finding_id in ids
    assert b.finding_id not in ids
    assert body["counts"]["total"] == len(body["items"])
    assert sum(body["counts"]["by_severity"].values()) == body["counts"]["total"]

    detail = client.get(f"/api/v1/findings/{a.finding_id}", headers=_h(world["blue_a"]))
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["finding_id"] == a.finding_id
    assert payload["project_code"] == world["project_a"].campaign_id
    assert payload["evidence_ids"] == ["EV-FIND-A1"]
    assert [event["event_type"] for event in payload["events"]][0] == "created"
    assert "fixed" in payload["allowed_transitions"]

    cross = client.get(f"/api/v1/findings/{b.finding_id}", headers=_h(world["red_a"]))
    assert cross.status_code == 404


def test_observer_and_blueteam_cannot_triage(client, world):
    a = world["finding_a"]
    # 观察方没有任何写权限码 → 中间件直接 403（不进入路由）
    obs = client.patch(
        f"/api/v1/findings/{a.finding_id}", json={"status": "triaged"}, headers=_h(world["obs_a"])
    )
    assert obs.status_code == 403, obs.text
    # 蓝方有写权限码但缺 finding.manage → 路由级项目鉴权 404（不泄露对象存在性）
    blue = client.patch(
        f"/api/v1/findings/{a.finding_id}", json={"status": "triaged"}, headers=_h(world["blue_a"])
    )
    assert blue.status_code == 404, blue.text


def test_redteam_can_triage_and_events_are_recorded(client, world, db):
    a = world["finding_a"]
    resp = client.patch(
        f"/api/v1/findings/{a.finding_id}",
        json={"status": "triaged", "note": "确认端口确需对外开放，转加固"},
        headers=_h(world["red_a"]),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "triaged"

    events = client.get(f"/api/v1/findings/{a.finding_id}/events", headers=_h(world["red_a"]))
    assert events.status_code == 200
    types = [item["event_type"] for item in events.json()]
    assert "status_changed" in types

    bad = client.patch(
        f"/api/v1/findings/{a.finding_id}",
        json={"status": "verified"},
        headers=_h(world["red_a"]),
    )
    assert bad.status_code == 422

    unknown_assignee = client.patch(
        f"/api/v1/findings/{a.finding_id}",
        json={"status": "fixed", "assignee_id": "not-a-user"},
        headers=_h(world["red_a"]),
    )
    assert unknown_assignee.status_code == 422


def test_superadmin_sees_all_projects(client, world):
    resp = client.get("/api/v1/findings?limit=500", headers=_h(world["admin"]))
    assert resp.status_code == 200
    ids = {item["finding_id"] for item in resp.json()["items"]}
    assert {world["finding_a"].finding_id, world["finding_b"].finding_id} <= ids


def test_member_without_permission_gets_404(client, world, db):
    stranger = _user(db, "find-stranger")
    resp = client.get(f"/api/v1/findings/{world['finding_a'].finding_id}", headers=_h(stranger))
    assert resp.status_code == 404
    listing = client.get("/api/v1/findings", headers=_h(stranger))
    assert listing.status_code == 403  # 无项目上下文 → 403（不泄露项目信息）


# --- 4. 执行器联动 ----------------------------------------------------------


def test_executor_writes_findings_persisted_output(db, http_target):
    owner = _user(db, "find-exec")
    project = _project(db, owner)
    env = factories.make_environment(db, project, owner)
    target = factories.make_target(db, env, owner, port=http_target["port"])
    scenario = factories.get_scenario(db, "SCN-WEB-001")
    tool = factories.get_tool(db, "web_security_runner")
    task = factories.make_task(db, project, env, scenario, tool, target, owner, status="APPROVED", approved=True)
    factories.grant_membership(db, project, owner, "redteam")

    from backend.services.executor import execute_task

    execution = execute_task(db, task, owner)
    output = execution.output or {}
    assert "tool_result" in output
    assert "findings_persisted" in output
    persisted = output["findings_persisted"]
    assert set(persisted) >= {"persisted", "skipped_checks", "errors", "skipped_reason"}

    rows = db.query(Findings).filter(Findings.execution_id == execution.execution_id).all()
    assert len(rows) == len(persisted["persisted"])
    for row in rows:
        assert row.project_id == project.id

    db.query(Findings).filter(Findings.project_id == project.id).delete(synchronize_session=False)
    db.query(TestCampaigns).filter(TestCampaigns.id == project.id).delete(synchronize_session=False)
    db.commit()
