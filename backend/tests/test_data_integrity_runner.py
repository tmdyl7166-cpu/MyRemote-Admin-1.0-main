"""Data Integrity Runner 测试：虚构文件上传 / 下载 / SHA-256 回环校验与证据字节"""

import hashlib
import json

import pytest

from backend.services.runners import RunnerBlocked
from backend.services.runners.data_integrity import DataIntegrityRunner
from backend.tests.factories import make_runner_context


def _di_ctx(db, owner, http_target, *, max_requests=4, max_file_bytes=4096, config=None):
    return make_runner_context(
        db,
        owner,
        http_target,
        runner_key="data_integrity_runner",
        scenario_id="SCN-DATA-001",
        env_config=config or {"execution_node": "local-restricted"},
        target_type="receiver_endpoint",
        max_requests=max_requests,
        max_file_bytes=max_file_bytes,
    )


def test_data_integrity_runner_roundtrip_hash_matches(db, superuser, http_target):
    ctx = _di_ctx(db, superuser, http_target)

    result = DataIntegrityRunner().run(ctx)

    assert result.status == "executed"
    assert result.error is None
    output = result.output
    assert output["requests_sent"] == 2
    assert output["upload_status"] == 200
    assert output["download_status"] == 200
    assert output["access_status"] == "accessible"
    assert output["transfer_status"] == "verified"
    assert output["received_hash"] == output["file_sha256"]
    assert output["downloaded_hash"] == output["file_sha256"]
    checks = {c["name"]: c for c in output["checks"]}
    assert all(c["passed"] for c in checks.values()), checks
    assert {"upload_accepted", "received_hash_match", "download_hash_match", "marker_roundtrip"} <= set(checks)

    assert [e.data_type for e in result.evidence] == ["transfer_record", "test_artifact"]
    record, artifact = result.evidence
    record_payload = json.loads(record.content.decode("utf-8"))
    assert record_payload["sent_sha256"] == output["file_sha256"]
    assert record_payload["marker_id"] == output["marker_id"]
    assert record.marker_id == artifact.marker_id == output["marker_id"]
    # 虚构测试文件证据字节与声明哈希一致，且大小受限
    assert hashlib.sha256(artifact.content).hexdigest() == output["file_sha256"]
    assert len(artifact.content) <= 4096
    assert b"synthetic test artifact" in artifact.content
    assert artifact.content.startswith(b"AI Red Team synthetic test artifact")


def test_data_integrity_runner_rejects_oversized_file(db, superuser, http_target):
    ctx = _di_ctx(db, superuser, http_target, max_file_bytes=16)
    with pytest.raises(ValueError):
        DataIntegrityRunner().run(ctx)


def test_data_integrity_runner_blocks_unverified_environment(db, superuser, http_target):
    ctx = _di_ctx(db, superuser, http_target)
    ctx.environment.isolation_verified = False
    with pytest.raises(RunnerBlocked):
        DataIntegrityRunner().run(ctx)


def test_data_integrity_runner_respects_smaller_file_size_limit(db, superuser, http_target):
    ctx = _di_ctx(db, superuser, http_target, max_file_bytes=256)
    result = DataIntegrityRunner().run(ctx)
    assert result.status == "executed"
    assert result.output["file_size"] <= 256
