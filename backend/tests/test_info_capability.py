"""红方信息获取能力目录（真实行为测试）。

- 12 类信息必须齐全，字段结构必须能展开；
- 状态必须现场推导：表不存在=未开发、表在无记录=已预留、有记录=按最新结果；
- 记录表为空时，页面数据必须是 0 条，不允许出现样例数据；
- 写入一条记录后（模拟未来采集器），同一接口必须直接反映出该类已获取/待审核；
- 高敏类别（联系人/账号/密钥）必须带授权与留存口径。
"""

import uuid
from datetime import datetime, timezone

import pytest

from backend.db.models import InfoCapabilityRecords
from backend.redteam import info_capability as service
from backend.tests.factories import auth_headers


def _record(db, *, category="image", status="ACQUIRED", **kwargs) -> InfoCapabilityRecords:
    record = InfoCapabilityRecords(
        id=str(uuid.uuid4()),
        record_ref=f"INF-{uuid.uuid4().hex[:8].upper()}",
        category=category,
        title=kwargs.pop("title", "测试媒体文件"),
        source_type=kwargs.pop("source_type", "SAMPLE"),
        status=status,
        sensitivity=kwargs.pop("sensitivity", "MEDIUM"),
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        **kwargs,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def test_taxonomy_has_nine_states():
    codes = [item["code"] for item in service.STATUS_TAXONOMY]
    assert len(codes) == 9
    assert codes == [
        "NOT_DEVELOPED", "RESERVED", "CONNECTED", "TESTABLE",
        "IDENTIFIED", "ACQUIRED", "NOT_FOUND", "FAILED", "NEEDS_REVIEW",
    ]
    capability = [i for i in service.STATUS_TAXONOMY if i["level"] == "capability"]
    result = [i for i in service.STATUS_TAXONOMY if i["level"] == "result"]
    assert len(capability) == 4 and len(result) == 5


def test_categories_are_twelve_and_complete():
    keys = [item["key"] for item in service.CATEGORIES]
    assert keys == [
        "image", "contact", "identity", "credential", "document", "device",
        "network", "website", "application", "security", "runtime", "business",
    ]
    for item in service.CATEGORIES:
        assert item["fields"], f"{item['key']} 必须有字段结构"
        assert item["authorization"], f"{item['key']} 必须有授权口径"
        assert item["retention"], f"{item['key']} 必须有留存口径"


def test_overview_reports_zero_records_and_reserved_status(client, superuser, db):
    resp = client.get("/api/v1/redteam/info/capabilities", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["categories_total"] == 12
    assert payload["records_total"] == 0
    assert all(value == 0 for value in payload["by_result_status"].values())
    # 网络/网站/设备等类别有真实数据来源表 → 已预留；联系人/密钥无来源表 → 未开发
    by_key = {item["key"]: item for item in payload["categories"]}
    assert by_key["network"]["capability_status"] == "RESERVED"
    assert by_key["website"]["capability_status"] == "RESERVED"
    assert by_key["contact"]["capability_status"] == "NOT_DEVELOPED"
    assert by_key["credential"]["capability_status"] == "NOT_DEVELOPED"
    # 已预留的类别必须能指到真实存在的表
    assert all(src["exists"] for src in by_key["network"]["sources"])
    assert by_key["network"]["result_status"] is None


def test_overview_counts_reserved_and_not_developed(client, superuser, db):
    payload = client.get("/api/v1/redteam/info/capabilities", headers=auth_headers(superuser)).json()
    by_status = payload["by_capability_status"]
    assert by_status.get("RESERVED", 0) + by_status.get("NOT_DEVELOPED", 0) == 12
    assert by_status.get("CONNECTED", 0) == 0
    assert by_status.get("TESTABLE", 0) == 0


def test_category_detail_has_unified_structure_and_no_data(client, superuser, db):
    resp = client.get("/api/v1/redteam/info/capabilities/image", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["name"] == "图片与媒体"
    assert payload["field_count"] == len(payload["fields"]) >= 5
    assert {field["key"] for field in payload["fields"]} >= {"info_type", "file_name", "file_format"}
    # 结构示例只有字段位，不能有值
    sample = payload["sample_structure"]
    assert sample["record_ref"] is None and sample["title"] is None
    assert all(value is None for value in sample["fields"].values())
    assert "结构示例" in sample["note"]
    assert payload["records"] == []


def test_unknown_category_returns_404(client, superuser, db):
    resp = client.get("/api/v1/redteam/info/capabilities/not-exist", headers=auth_headers(superuser))
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "category_not_found"


def test_records_endpoint_is_empty_before_collectors(client, superuser, db):
    payload = client.get("/api/v1/redteam/info/records", headers=auth_headers(superuser)).json()
    assert payload["total"] == 0 and payload["items"] == []


def test_record_written_by_future_collector_shows_up_immediately(client, superuser, db):
    """模拟未来采集器写入一条记录：同一接口必须立刻反映，页面不需要重做。"""
    _record(
        db,
        category="website",
        status="ACQUIRED",
        title="示例页面 /index.html",
        payload={"url": "https://lab.example.com/index.html", "page_title": "示例站点", "http_meta": {"status_code": 200}},
        evidence_id="EVD-DEMO-001",
        authorization_ref="PRJ-DEMO scope",
        is_stored=True,
        storage_location="evidence/demo/index.meta.json",
        review_status="PENDING",
    )

    overview = client.get("/api/v1/redteam/info/capabilities", headers=auth_headers(superuser)).json()
    website = next(item for item in overview["categories"] if item["key"] == "website")
    assert website["records_total"] == 1
    assert website["capability_status"] == "CONNECTED"
    assert website["result_status"] == "ACQUIRED"
    assert overview["records_total"] == 1
    assert overview["by_result_status"]["ACQUIRED"] == 1

    detail = client.get("/api/v1/redteam/info/capabilities/website", headers=auth_headers(superuser)).json()
    assert len(detail["records"]) == 1
    record = detail["records"][0]
    assert record["status_label"] == "已获取"
    assert record["source_type_label"] == "合成样本"
    assert record["payload"]["http_meta"]["status_code"] == 200
    assert record["review_status_label"] == "待审核"
    assert record["is_stored"] is True

    filtered = client.get(
        "/api/v1/redteam/info/records?category=website", headers=auth_headers(superuser)
    ).json()
    assert filtered["total"] == 1
    other = client.get("/api/v1/redteam/info/records?category=image", headers=auth_headers(superuser)).json()
    assert other["total"] == 0


def test_high_sensitivity_categories_require_sample_or_redaction(db):
    for key in service.HIGH_SENSITIVITY_CATEGORIES:
        view = service.get_category(db, key)
        assert view["high_sensitivity"] is True
        assert view["sensitivity"] in ("HIGH", "CRITICAL")
        assert "合成样本" in view["retention"] or "脱敏" in view["retention"]


def test_page_requires_login(client, db):
    assert client.get("/api/v1/redteam/info/capabilities").status_code == 401
    assert client.get("/api/v1/redteam/info/records").status_code == 401
