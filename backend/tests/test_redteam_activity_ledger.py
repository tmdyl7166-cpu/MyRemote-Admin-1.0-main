"""红方测试活动全链路台账 + 预先授权自动批准策略。

只验证真实行为：
- 台账七个维度必须来自真实表，字段缺失就是缺失（不补示例值）；
- 六态分开：已下发 ≠ 已执行 ≠ 已获得结果 ≠ 已保存证据；
- 授权依据区分设备逐项同意与项目授权，没有依据就是 none；
- 策略：范围内自动批准、敏感/超范围/新对象人工审核、过期或已撤销直接拒绝；
- 预演接口只评估，不写 task_approvals。
"""

import uuid
from datetime import datetime, timedelta, timezone

from backend.db.models import (
    EvidenceRecords,
    LabConsents,
    LabDevices,
    LabEvents,
    LabTasks,
    TaskApprovals,
    TestCampaigns as CampaignModel,
    TestTasks as TaskModel,
)
from backend.platform import approval_policy
from backend.redteam import activity_ledger
from backend.tests.factories import auth_headers


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _device(db, *, scopes=None, ref=None) -> LabDevices:
    device = LabDevices(
        id=str(uuid.uuid4()),
        device_ref=ref or f"RT-{_suffix()}",
        os_family="windows",
        model="Lab VM",
        status="ONLINE",
        scopes=scopes if scopes is not None else ["file_sample"],
        device_token_hash="0" * 64,
        owner="redteam",
        last_heartbeat=datetime.now(timezone.utc),
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    return device


def _consent(db, device, scope, action="grant", actor="redteam") -> LabConsents:
    row = LabConsents(
        id=str(uuid.uuid4()),
        device_id=device.id,
        scope=scope,
        action=action,
        actor=actor,
        reason="测试内造的真实授权变更记录",
    )
    db.add(row)
    db.commit()
    return row


def _campaign(db, *, authorization=None, targets=None) -> CampaignModel:
    scope = {"targets": targets if targets is not None else ["127.0.0.1"]}
    if authorization is not None:
        scope["authorization"] = authorization
    campaign = CampaignModel(
        id=str(uuid.uuid4()),
        campaign_id=f"PRJ-{_suffix()}",
        name="台账测试项目",
        scope=scope,
        status="active",
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


def _authorized(targets=None, expires_at=None) -> dict:
    return {
        "status": "authorized",
        "authorized_by": "业务负责人",
        "reference": f"AUTH-{_suffix()}",
        "expires_at": expires_at or "2099-12-31",
        "targets": targets or ["127.0.0.1"],
    }


def _project_task(db, campaign, *, status="COMPLETED", technique="SQL 注入验证") -> TaskModel:
    task = TaskModel(
        id=str(uuid.uuid4()),
        task_id=f"T-{_suffix()}",
        campaign_id=campaign.id,
        name="台账测试任务",
        platform="web",
        technique=technique,
        status=status,
        target="127.0.0.1",
        approved_at=None if status == "PLANNED" else datetime.now(timezone.utc),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _evidence(db, task, *, data_type="synthetic_file") -> EvidenceRecords:
    row = EvidenceRecords(
        id=str(uuid.uuid4()),
        evidence_id=f"EV-{_suffix()}",
        task_id=task.id,
        event_id=f"EVT-{_suffix()}",
        file_hash="a" * 64,
        original_hash_at_capture="a" * 64,
        file_size=1024,
        data_type=data_type,
        source_platform="windows",
        source_device_id="LAB-DEVICE",
        captured_by="redteam",
        storage_location="evidence/synthetic",
        storage_path="evidence/synthetic/sample.bin",
        hash_verification_status="verified",
        access_status="synthetic_only",
        transfer_status="stored",
    )
    db.add(row)
    db.commit()
    return row


def test_device_task_ledger_keeps_states_separate(db, client, superuser):
    device = _device(db, scopes=["file_sample"])
    _consent(db, device, "file_sample", "grant")
    task = LabTasks(
        id=str(uuid.uuid4()),
        task_ref=f"LT-{_suffix()}",
        device_id=device.id,
        kind="file_sample",
        status="QUEUED",
        payload={"synthetic": True},
    )
    db.add(task)
    db.commit()
    db.add(
        LabEvents(
            id=str(uuid.uuid4()),
            device_id=device.id,
            event_type="task_queued",
            message="已下发合成文件样本任务",
        )
    )
    db.commit()

    resp = client.get("/api/v1/redteam/activity-ledger?source=device_task&limit=200", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    row = next(item for item in payload["items"] if item["activity_id"] == f"LAB-{task.task_ref}")

    # 已下发但未执行：不能因为“批准过”就显示成已执行
    assert row["status"]["label"] == "已下发"
    assert row["status"]["flags"]["dispatched"] is True
    assert row["status"]["flags"]["executed"] is False
    assert row["status"]["flags"]["result_received"] is False
    assert row["status"]["flags"]["evidence_saved"] is False

    assert row["technique_category"] == "合成样本 · 文件"
    assert row["device"]["ref"] == device.device_ref
    assert row["device_impact"]["recorded"] is False
    assert row["device_impact"]["summary"] == "未上报"
    assert row["authorization"]["basis"] == "device_consent"
    assert row["authorization"]["active_scopes"] == ["file_sample"]
    assert row["retention"]["evidence_stored"] == 0
    assert any("设备影响未上报" in item for item in row["missing_dimensions"])
    assert row["timeline"] and row["timeline"][-1]["event_type"] == "task_queued"


def test_project_task_ledger_reads_evidence_and_authorization(db, client, superuser):
    campaign = _campaign(db, authorization=_authorized())
    task = _project_task(db, campaign)
    _evidence(db, task)
    db.add(
        TaskApprovals(
            id=str(uuid.uuid4()),
            approval_id=f"AP-{_suffix()}",
            task_id=task.id,
            action="approved",
            actor_id=str(superuser.id),
            comment="人工审核通过",
        )
    )
    db.commit()

    resp = client.get("/api/v1/redteam/activity-ledger?source=project_task&limit=200", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    row = next(item for item in resp.json()["items"] if item["activity_id"] == task.task_id)

    assert row["status"]["label"] == "已保存证据"
    assert row["status"]["reached"] == ["计划执行", "申请获批", "已下发", "已执行", "已获得结果", "已保存证据"]
    assert row["data_produced"]["evidence_count"] == 1
    assert row["data_produced"]["data_types"] == ["synthetic_file"]
    assert row["retention"]["storage_locations"] == ["evidence/synthetic"]
    assert row["retention"]["hash_status"] == ["verified"]
    assert row["authorization"]["basis"] == "project_authorization"
    assert row["authorization"]["status"] == "authorized"
    assert len(row["authorization"]["approvals"]) == 1
    assert row["missing_dimensions"] == []


def test_project_task_without_authorization_is_not_dressed_up(db, client, superuser):
    campaign = _campaign(db, authorization=None)
    task = _project_task(db, campaign, status="PLANNED", technique=None)

    resp = client.get("/api/v1/redteam/activity-ledger?source=project_task&limit=200", headers=auth_headers(superuser))
    row = next(item for item in resp.json()["items"] if item["activity_id"] == task.task_id)

    assert row["authorization"]["basis"] == "none"
    assert row["status"]["label"] == "计划执行"
    assert row["status"]["flags"]["approved"] is False
    assert row["device_impact"]["recorded"] is False
    assert "未登记测试手段类别（technique 为空）" in row["missing_dimensions"]
    assert row["retention"]["summary"] == "没有证据入库，未保存任何缓存"


def test_ledger_summary_counts_only_real_facts(db, client, superuser):
    campaign = _campaign(db, authorization=_authorized())
    task = _project_task(db, campaign)
    _evidence(db, task)

    resp = client.get("/api/v1/redteam/activity-ledger?limit=200", headers=auth_headers(superuser))
    payload = resp.json()
    assert resp.status_code == 200
    assert payload["summary"]["by_source"].get("project_task", 0) >= 1
    assert payload["summary"]["with_evidence"] >= 1
    assert payload["summary"]["with_authorization_basis"] >= 1
    assert payload["total"] == len(payload["items"]) or payload["limit"] < payload["total"]
    assert payload["note"].startswith("六态严格分开")

    filtered = client.get(
        "/api/v1/redteam/activity-ledger?source=device_task&limit=200", headers=auth_headers(superuser)
    ).json()
    assert all(item["source"] == "device_task" for item in filtered["items"])


def test_policy_auto_approves_inside_existing_authorization(db):
    campaign = _campaign(db, authorization=_authorized(targets=["127.0.0.1", "demo.local"]))
    result = approval_policy.evaluate(
        db,
        project_id=campaign.campaign_id,
        targets=["127.0.0.1"],
        data_categories=["system_info", "synthetic_file"],
    )
    assert result["decision"] == "AUTO_APPROVE"
    assert result["writes_performed"] is False
    assert [rule["rule"] for rule in result["matched_rules"]] == ["R7"]
    assert result["evidence"]["outside_targets"] == []


def test_policy_requires_manual_review_for_sensitive_and_out_of_scope(db):
    campaign = _campaign(db, authorization=_authorized(targets=["127.0.0.1"]))

    sensitive = approval_policy.evaluate(
        db, project_id=campaign.campaign_id, targets=["127.0.0.1"], data_categories=["photo"]
    )
    assert sensitive["decision"] == "MANUAL_REVIEW"
    assert sensitive["evidence"]["sensitive_categories"] == ["photo"]
    assert any(rule["rule"] == "R1" for rule in sensitive["matched_rules"])

    outside = approval_policy.evaluate(
        db, project_id=campaign.campaign_id, targets=["127.0.0.1", "8.8.8.8"], data_categories=["system_info"]
    )
    assert outside["decision"] == "MANUAL_REVIEW"
    assert outside["evidence"]["outside_targets"] == ["8.8.8.8"]

    new_subject = approval_policy.evaluate(
        db,
        project_id=campaign.campaign_id,
        targets=["127.0.0.1"],
        data_categories=["system_info"],
        is_new_subject=True,
    )
    assert new_subject["decision"] == "MANUAL_REVIEW"
    assert any(rule["rule"] == "R5" for rule in new_subject["matched_rules"])

    no_project = approval_policy.evaluate(db, targets=["127.0.0.1"], data_categories=["system_info"])
    assert no_project["decision"] == "MANUAL_REVIEW"
    assert any(rule["rule"] == "R2" for rule in no_project["matched_rules"])

    # 授权登记了但没有 targets：不能据此自动放行任何目标
    empty_targets = _campaign(db, authorization=_authorized(), targets=[])
    no_target_scope = approval_policy.evaluate(
        db, project_id=empty_targets.campaign_id, targets=["127.0.0.1"], data_categories=["system_info"]
    )
    assert no_target_scope["decision"] == "MANUAL_REVIEW"
    assert any("没有登记任何 targets" in rule["reason"] for rule in no_target_scope["matched_rules"])


def test_policy_denies_expired_and_revoked(db):
    expired = _campaign(
        db,
        authorization=_authorized(expires_at=(datetime.now(timezone.utc).date() - timedelta(days=3)).isoformat()),
    )
    denied = approval_policy.evaluate(
        db, project_id=expired.campaign_id, targets=["127.0.0.1"], data_categories=["system_info"]
    )
    assert denied["decision"] == "DENY"
    assert any(rule["rule"] == "R3" for rule in denied["matched_rules"])

    device = _device(db, scopes=["file_sample"])
    _consent(db, device, "photo_sample", "revoke", actor="设备持有人")
    campaign = _campaign(db, authorization=_authorized())
    revoked = approval_policy.evaluate(
        db,
        project_id=campaign.campaign_id,
        targets=["127.0.0.1"],
        data_categories=["photo_sample"],
        device_ref=device.device_ref,
    )
    assert revoked["decision"] == "DENY"
    assert revoked["evidence"]["revoked_scopes"] == ["photo_sample"]
    assert any(rule["rule"] == "R6" for rule in revoked["matched_rules"])
    # 撤销是最终动作，人工审核也不能把它变成自动批准
    assert revoked["evidence"]["device_found"] is True


def test_policy_preview_endpoint_does_not_write(db, client, superuser):
    campaign = _campaign(db, authorization=_authorized())
    before = db.query(TaskApprovals).count()

    resp = client.post(
        "/api/v1/platform/approval-policy/preview",
        headers=auth_headers(superuser),
        json={
            "project_id": campaign.campaign_id,
            "targets": ["127.0.0.1"],
            "data_categories": ["system_info"],
            "is_new_subject": False,
        },
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["decision"] == "AUTO_APPROVE"
    assert payload["writes_performed"] is False
    assert "audit_log" in payload["write_path_note"]
    assert db.query(TaskApprovals).count() == before


def test_policy_description_endpoint_lists_rules(client, superuser):
    resp = client.get("/api/v1/platform/approval-policy", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["policy_version"] == approval_policy.POLICY_VERSION
    assert payload["precedence"] == ["DENY", "MANUAL_REVIEW", "AUTO_APPROVE"]
    assert [rule["id"] for rule in payload["rules"]] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]
    assert {item["key"] for item in payload["sensitive_categories"]} == set(
        approval_policy.SENSITIVE_CATEGORIES
    )
    assert any("知情同意" in item for item in payload["boundary"])


def test_ledger_and_policy_require_authentication(client):
    assert client.get("/api/v1/redteam/activity-ledger").status_code == 401
    assert client.get("/api/v1/platform/approval-policy").status_code == 401
    assert client.post("/api/v1/platform/approval-policy/preview", json={}).status_code == 401


def test_ledger_service_is_read_only(db):
    """直接调服务层：多次调用结果一致，且不新增任何行。"""
    campaign = _campaign(db, authorization=_authorized())
    task = _project_task(db, campaign)
    _evidence(db, task)

    first = activity_ledger.build_ledger(db)
    second = activity_ledger.build_ledger(db)
    assert first["total"] == second["total"]
    assert first["summary"]["by_source"] == second["summary"]["by_source"]
    assert set(first["summary"]["stage_counts"]) == {
        "计划执行",
        "申请获批",
        "已下发",
        "已执行",
        "已获得结果",
        "已保存证据",
    }
