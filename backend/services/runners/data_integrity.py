"""虚构测试文件数据完整性验证执行器（上传 / 下载受限 HTTP 请求）"""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from backend.core.config import settings
from backend.services.environment_service import target_base_url
from backend.services.runners.base import (
    BaseRunner,
    HttpBudget,
    RunnerBlocked,
    RunnerContext,
    RunnerEvidence,
    RunnerMetadata,
    RunnerResult,
)


def _join_url(base: str, path: str) -> str:
    p = (path or "/").strip()
    if not p.startswith("/"):
        p = "/" + p
    return base.rstrip("/") + p


class DataIntegrityRunner(BaseRunner):
    metadata = RunnerMetadata(
        runner_key="data_integrity_runner",
        name="Data Integrity Runner",
        version="1.0.0",
        purpose="使用虚构测试文件与唯一测试标记，验证自建接收端的数据接收、访问控制与 SHA-256 完整性。",
        category="data_integrity",
        default_max_requests=4,
        default_max_file_bytes=settings.EXECUTION_MAX_FILE_BYTES,
    )

    def execute(self, ctx: RunnerContext) -> RunnerResult:
        config = ctx.environment.config if isinstance(ctx.environment.config, dict) else {}
        marker_id = f"ART-{uuid.uuid4().hex[:10].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()
        filename = f"art-test-{marker_id}.txt"
        content = (
            "AI Red Team synthetic test artifact\n"
            f"marker={marker_id}\n"
            f"created_at={created_at}\n"
            "note=fictional data for integrity verification only\n"
        ).encode("utf-8")
        raw_limit = ctx.max_file_bytes or settings.EXECUTION_MAX_FILE_BYTES
        max_bytes = max(1, min(int(raw_limit), settings.EXECUTION_MAX_FILE_BYTES))
        if len(content) > max_bytes:
            raise ValueError(f"测试文件超过大小限制 {max_bytes} 字节")
        digest = hashlib.sha256(content).hexdigest()

        base = target_base_url(ctx.target)
        upload_path = config.get("upload_path") or (ctx.target.path if ctx.target.path else "/upload")
        download_path = config.get("download_path") or f"/received/{marker_id}"
        upload_url = _join_url(base, upload_path)
        download_url = _join_url(base, download_path)

        requests_sent = 0
        upload_status: Optional[int] = None
        received_hash: Optional[str] = None
        received_marker: Optional[str] = None
        download_status: Optional[int] = None
        downloaded_hash: Optional[str] = None
        access_status = "unknown"
        transfer_status = "failed"
        error: Optional[str] = None

        try:
            with HttpBudget(
                max_requests=ctx.max_requests,
                timeout_seconds=ctx.timeout_seconds,
                expected_ips=list(ctx.target.verified_ips or []),
                max_response_bytes=ctx.max_response_bytes,
                max_file_bytes=ctx.max_file_bytes,
            ) as budget:
                resp = budget.post_files(
                    upload_url,
                    files={"file": (filename, content, "text/plain")},
                    data={"marker_id": marker_id, "sha256": digest},
                )
                upload_status = resp.status_code
                if 200 <= resp.status_code < 300:
                    try:
                        payload = resp.json()
                    except Exception:  # noqa: BLE001
                        payload = {}
                    if isinstance(payload, dict):
                        received_hash = payload.get("received_hash") or payload.get("sha256") or payload.get("file_hash")
                        received_marker = payload.get("marker_id")
                    transfer_status = "verified" if received_hash == digest else "unverified"

                dl = budget.get(
                    download_url,
                    params={"marker_id": marker_id},
                    max_response_bytes=max_bytes,
                )
                download_status = dl.status_code
                if dl.status_code == 200:
                    access_status = "accessible"
                    downloaded_hash = hashlib.sha256(dl.content or b"").hexdigest()
                elif dl.status_code in (401, 403):
                    access_status = "restricted"
                else:
                    access_status = "unknown"
                requests_sent = budget.requests_sent
        except RunnerBlocked:
            raise
        except Exception as exc:  # noqa: BLE001
            error = f"{exc.__class__.__name__}: {exc}"

        upload_accepted = upload_status is not None and 200 <= upload_status < 300
        checks: List[Dict[str, Any]] = []
        if error is None:
            checks.append({
                "name": "upload_accepted",
                "passed": upload_accepted,
                "detail": f"上传返回 {upload_status}",
            })
            checks.append({
                "name": "received_hash_match",
                "passed": bool(received_hash) and received_hash == digest,
                "detail": "接收端返回哈希与发送端一致" if received_hash == digest else f"接收端哈希不匹配或未返回（{received_hash}）",
            })
            if download_status == 200:
                checks.append({
                    "name": "download_hash_match",
                    "passed": downloaded_hash == digest,
                    "detail": "下载内容哈希与原始一致" if downloaded_hash == digest else "下载内容哈希与原始不一致",
                })
            else:
                checks.append({
                    "name": "download_access_status",
                    "passed": download_status in (401, 403),
                    "detail": f"下载返回 {download_status}，访问状态 {access_status}",
                })
            checks.append({
                "name": "marker_roundtrip",
                "passed": received_marker in (None, marker_id),
                "detail": f"标记 {marker_id} 回传一致" if received_marker in (None, marker_id) else f"标记不一致: {received_marker}",
            })

        passed = sum(1 for c in checks if c["passed"])
        failed = sum(1 for c in checks if not c["passed"])
        output: Dict[str, Any] = {
            "marker_id": marker_id,
            "upload_url": upload_url,
            "download_url": download_url,
            "requests_sent": requests_sent,
            "filename": filename,
            "file_size": len(content),
            "file_sha256": digest,
            "upload_status": upload_status,
            "received_hash": received_hash,
            "download_status": download_status,
            "downloaded_hash": downloaded_hash,
            "access_status": access_status,
            "transfer_status": transfer_status,
            "checks": checks,
            "checks_passed": passed,
            "checks_failed": failed,
        }
        if error:
            output["error"] = error

        transfer_record = {
            "marker_id": marker_id,
            "filename": filename,
            "file_size": len(content),
            "sent_sha256": digest,
            "upload_status": upload_status,
            "received_hash": received_hash,
            "download_status": download_status,
            "downloaded_hash": downloaded_hash,
            "access_status": access_status,
            "transfer_status": transfer_status,
            "checks": checks,
        }
        evidence = [
            RunnerEvidence(
                data_type="transfer_record",
                content=json.dumps(transfer_record, ensure_ascii=False, indent=2).encode("utf-8"),
                source=f"data_transfer {upload_url}",
                marker_id=marker_id,
                access_status=access_status,
                transfer_status=transfer_status,
                received_at=datetime.now(timezone.utc) if upload_accepted else None,
            ),
            RunnerEvidence(
                data_type="test_artifact",
                content=content,
                source="synthetic_test_file",
                marker_id=marker_id,
                access_status=access_status,
                transfer_status=transfer_status,
            ),
        ]

        if error or not upload_accepted:
            return RunnerResult(
                status="failed",
                summary=f"数据完整性验证失败：{error or f'上传未被接收（{upload_status}）'}",
                output=output,
                evidence=evidence,
                error=error or f"上传返回 {upload_status}",
            )
        return RunnerResult(
            status="executed",
            summary=f"数据完整性验证完成：{passed} 项通过，{failed} 项未通过（标记 {marker_id}，{requests_sent} 次请求）",
            output=output,
            evidence=evidence,
        )
