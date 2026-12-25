"""项目源码档案服务（TASK-PI-001）

职责：档案读写、扫描编排、结果持久化、证据留存、审计留痕。

边界：

- 写操作由路由层完成权限校验（`developer.center.project.manage` + 项目成员关系），
  本模块不重复实现鉴权，但也不接受来自外部的 `campaign_id` 覆盖；
- 一次扫描 = 一条 `project_source_scans`（先 PENDING 再落结果），结果同时写
  `evidence_records`（仓库内不存在"只写数据库不写证据"的扫描）；
- 扫描失败 / 前置条件不满足同样落库（`FAILED` / `BLOCKED`），不吞异常；
- 只保存 `credential_ref`（引用标识），任何情况下都不写凭据明文。
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import EvidenceRecords, ProjectProfiles, ProjectSourceScans, TestCampaigns, Users
from backend.developer_center.security import audit as audit_service
from backend.services.project_profile import scanner

SOURCE_KINDS = {"local_repo", "remote_git", "archive", "external_system"}
PROFILE_STATUSES = {"draft", "scanned", "pending_owner", "failed"}
#: 只读扫描不会产生"执行中"的持久状态；RUNNING 仅用于请求内中间态
SCAN_TERMINAL = {"SUCCEEDED", "FAILED", "BLOCKED"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def get_profile(db: Session, campaign_id: str) -> Optional[ProjectProfiles]:
    return db.scalar(select(ProjectProfiles).where(ProjectProfiles.project_id == campaign_id))


def profile_to_dict(profile: Optional[ProjectProfiles], project: TestCampaigns) -> Dict[str, Any]:
    """档案视图。没有档案时返回 `exists=false`，不伪造空字段值。"""
    base = {
        "project": {
            "id": project.id,
            "campaign_id": project.campaign_id,
            "name": project.name,
            "status": project.status,
        },
        "exists": profile is not None,
    }
    if profile is None:
        base.update(
            {
                "source_kind": None,
                "repo_url": None,
                "repo_path": None,
                "branch": None,
                "commit_sha": None,
                "has_credential_ref": False,
                "tech_stack": None,
                "entrypoints": None,
                "build_hint": None,
                "run_hint": None,
                "profile_status": "absent",
                "pending_reason": None,
                "last_scan_id": None,
                "last_scanned_at": None,
                "updated_at": None,
            }
        )
        return base
    base.update(
        {
            "source_kind": profile.source_kind,
            "repo_url": profile.repo_url,
            "repo_path": profile.repo_path,
            "branch": profile.branch,
            "commit_sha": profile.commit_sha,
            # 只暴露"是否配置了凭据引用"，绝不回显引用值本身以外的任何内容
            "has_credential_ref": bool(profile.credential_ref),
            "tech_stack": profile.tech_stack or [],
            "entrypoints": profile.entrypoints or [],
            "build_hint": profile.build_hint,
            "run_hint": profile.run_hint,
            "profile_status": profile.profile_status,
            "pending_reason": profile.pending_reason,
            "last_scan_id": profile.last_scan_id,
            "last_scanned_at": _iso(profile.last_scanned_at),
            "updated_at": _iso(profile.updated_at),
        }
    )
    return base


def scan_to_dict(scan: ProjectSourceScans, *, include_detail: bool = True) -> Dict[str, Any]:
    payload = {
        "id": scan.id,
        "scan_id": scan.scan_id,
        "project_id": scan.project_id,
        "trigger": scan.trigger,
        "status": scan.status,
        "source_path": scan.source_path,
        "branch": scan.branch,
        "commit_sha": scan.commit_sha,
        "file_total": scan.file_total,
        "evidence_id": scan.evidence_id,
        "error": scan.error,
        "created_by": scan.created_by,
        "started_at": _iso(scan.started_at),
        "finished_at": _iso(scan.finished_at),
        "created_at": _iso(scan.created_at),
    }
    if include_detail:
        payload.update(
            {
                "languages": scan.languages or [],
                "dependencies": scan.dependencies or [],
                "configs": scan.configs or [],
                "entrypoints": scan.entrypoints or [],
                "modules": scan.modules or [],
                "risks": scan.risks or [],
                "build_hint": scan.build_hint,
                "run_hint": scan.run_hint,
            }
        )
    return payload


def upsert_profile(
    db: Session,
    *,
    project: TestCampaigns,
    payload: Dict[str, Any],
    actor: Users,
) -> ProjectProfiles:
    """新建或更新档案；只接受白名单字段，`project_id` 由项目对象决定，不接受外部覆盖。"""
    profile = get_profile(db, project.id)
    before = (
        {
            "source_kind": profile.source_kind,
            "repo_path": profile.repo_path,
            "repo_url": profile.repo_url,
            "profile_status": profile.profile_status,
        }
        if profile is not None
        else None
    )
    if profile is None:
        profile = ProjectProfiles(
            id=str(uuid.uuid4()),
            project_id=project.id,
            created_by=actor.username,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        db.add(profile)

    source_kind = payload.get("source_kind") or profile.source_kind or "local_repo"
    if source_kind not in SOURCE_KINDS:
        raise ValueError(f"不支持的项目来源类型：{source_kind}")
    profile.source_kind = source_kind

    if "repo_url" in payload:
        profile.repo_url = (payload.get("repo_url") or "").strip() or None
    if "repo_path" in payload:
        profile.repo_path = (payload.get("repo_path") or "").strip() or None
    if "branch" in payload:
        profile.branch = (payload.get("branch") or "").strip() or None
    if "credential_ref" in payload:
        profile.credential_ref = (payload.get("credential_ref") or "").strip() or None
    if "tech_stack" in payload and payload.get("tech_stack") is not None:
        if not isinstance(payload["tech_stack"], list):
            raise ValueError("tech_stack 必须是数组")
        profile.tech_stack = payload["tech_stack"]
    if "entrypoints" in payload and payload.get("entrypoints") is not None:
        if not isinstance(payload["entrypoints"], list):
            raise ValueError("entrypoints 必须是数组")
        profile.entrypoints = payload["entrypoints"]
    if "build_hint" in payload:
        profile.build_hint = (payload.get("build_hint") or "").strip()[:256] or None
    if "run_hint" in payload:
        profile.run_hint = (payload.get("run_hint") or "").strip()[:256] or None

    profile.updated_at = utcnow()
    if profile.profile_status in ("absent", None, ""):
        profile.profile_status = "draft"

    db.add(profile)
    db.commit()
    db.refresh(profile)

    audit_service.write_audit(
        action="project.profile.update",
        target_type="project_profile",
        target_ref=project.campaign_id,
        actor=actor,
        before=before,
        after={
            "source_kind": profile.source_kind,
            "repo_path": profile.repo_path,
            "repo_url": profile.repo_url,
            "has_credential_ref": bool(profile.credential_ref),
            "profile_status": profile.profile_status,
        },
        result="success",
        risk="medium",
        campaign_id=project.id,
    )
    return profile


def _evidence_root() -> Path:
    root = Path(settings.EVIDENCE_STORAGE_PATH)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_segment(value: str) -> str:
    cleaned = "".join(ch for ch in str(value) if ch.isalnum() or ch in "-_")
    return cleaned or "unknown"


def _store_scan_evidence(
    db: Session, *, project: TestCampaigns, scan: ProjectSourceScans, result: Dict[str, Any], actor: Users
) -> EvidenceRecords:
    """把扫描结果作为证据文件落盘 + 写元数据（同一事务内由调用方 commit）。"""
    raw = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    evidence_id = f"EV-{uuid.uuid4().hex[:12].upper()}"
    rel_path = Path("project_scans") / _safe_segment(project.campaign_id) / f"{scan.scan_id}.json"
    full_path = _evidence_root() / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    if full_path.exists():
        raise FileExistsError(f"证据文件已存在，拒绝覆盖: {rel_path}")
    full_path.write_bytes(raw)
    record = EvidenceRecords(
        id=str(uuid.uuid4()),
        evidence_id=evidence_id,
        task_id=None,
        event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
        file_hash=hashlib.sha256(raw).hexdigest(),
        file_size=len(raw),
        data_type="project_source_scan",
        access_status="read_only",
        transfer_status="none",
        received_at=utcnow(),
        original_hash_at_capture=hashlib.sha256(raw).hexdigest(),
        hash_verification_status="verified",
        source_platform="project_profile",
        source_device_id="local",
        captured_at=utcnow(),
        captured_by=actor.username,
        storage_location="local_evidence_store",
        storage_path=str(rel_path).replace("\\", "/"),
    )
    db.add(record)
    return record


def run_scan(
    db: Session,
    *,
    project: TestCampaigns,
    actor: Users,
    trigger: str = "manual",
    path_override: Optional[str] = None,
    request: Any = None,
) -> ProjectSourceScans:
    """执行一次静态扫描：PENDING → 结果落库 → 证据 → 档案回填 → 审计。"""
    profile = get_profile(db, project.id)
    target_path = (path_override or (profile.repo_path if profile else None) or "").strip() or None

    scan = ProjectSourceScans(
        id=str(uuid.uuid4()),
        project_id=project.id,
        scan_id=f"PSS-{uuid.uuid4().hex[:10].upper()}",
        trigger=trigger if trigger in {"manual", "task"} else "manual",
        status="PENDING",
        source_path=target_path,
        created_by=actor.username,
        started_at=utcnow(),
        created_at=utcnow(),
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)

    try:
        result = scanner.scan_source(target_path)
    except Exception as exc:  # noqa: BLE001 - 扫描失败必须落库，不静默
        result = {
            "status": "FAILED",
            "error": f"{type(exc).__name__}: {exc}",
            "started_at": _iso(scan.started_at),
            "finished_at": _iso(utcnow()),
        }

    status = str(result.get("status") or "FAILED")
    if status not in SCAN_TERMINAL:
        status = "FAILED"
    git_block = result.get("git") or {}
    scan.status = status
    scan.source_path = result.get("source_path") or target_path
    scan.branch = git_block.get("branch")
    scan.commit_sha = git_block.get("commit_sha")
    scan.file_total = result.get("file_total")
    scan.languages = result.get("languages")
    scan.dependencies = result.get("dependencies")
    scan.configs = result.get("configs")
    scan.entrypoints = result.get("entrypoints")
    scan.modules = result.get("modules")
    scan.risks = result.get("risks")
    scan.build_hint = (result.get("build_hint") or "")[:256] or None
    scan.run_hint = (result.get("run_hint") or "")[:256] or None
    scan.error = (result.get("error") or None)
    scan.finished_at = utcnow()

    evidence = _store_scan_evidence(db, project=project, scan=scan, result=result, actor=actor)
    scan.evidence_id = evidence.evidence_id
    db.add(scan)

    if profile is not None:
        profile.last_scan_id = scan.scan_id
        profile.last_scanned_at = scan.finished_at
        profile.updated_at = utcnow()
        if status == "SUCCEEDED":
            profile.profile_status = "scanned"
            profile.pending_reason = None
            profile.tech_stack = result.get("tech_stack") or profile.tech_stack
            profile.entrypoints = result.get("entrypoints") or profile.entrypoints
            profile.build_hint = scan.build_hint or profile.build_hint
            profile.run_hint = scan.run_hint or profile.run_hint
            profile.branch = scan.branch or profile.branch
            profile.commit_sha = scan.commit_sha or profile.commit_sha
        elif status == "BLOCKED":
            profile.profile_status = "pending_owner"
            profile.pending_reason = (scan.error or "扫描前置条件不满足")[:1000]
        else:
            profile.profile_status = "failed"
            profile.pending_reason = (scan.error or "扫描失败")[:1000]
        db.add(profile)

    db.commit()
    db.refresh(scan)

    audit_service.write_audit(
        action="project.source_scan",
        target_type="project_source_scan",
        target_ref=scan.scan_id,
        actor=actor,
        after={
            "project": project.campaign_id,
            "status": status,
            "file_total": scan.file_total,
            "commit_sha": scan.commit_sha,
            "risk_types": [item.get("type") for item in (scan.risks or [])][:10],
            "evidence_id": scan.evidence_id,
        },
        result="success" if status == "SUCCEEDED" else "failure",
        risk="low" if status == "SUCCEEDED" else "medium",
        request=request,
        campaign_id=project.id,
    )
    return scan


def list_scans(db: Session, campaign_id: str, *, limit: int = 20) -> List[ProjectSourceScans]:
    rows = db.execute(
        select(ProjectSourceScans)
        .where(ProjectSourceScans.project_id == campaign_id)
        .order_by(ProjectSourceScans.created_at.desc())
        .limit(max(1, min(limit, 100)))
    ).scalars().all()
    return list(rows)


def get_scan(db: Session, campaign_id: str, scan_ref: str) -> Optional[ProjectSourceScans]:
    return db.scalar(
        select(ProjectSourceScans).where(
            ProjectSourceScans.project_id == campaign_id,
            (ProjectSourceScans.scan_id == scan_ref) | (ProjectSourceScans.id == scan_ref),
        )
    )
