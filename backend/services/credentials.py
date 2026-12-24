"""凭据引用服务 —— 环境连接中心的秘密管理边界。

设计底线（不可妥协）：
1. 数据库只保存"到哪里取秘密"的引用，不保存秘密本身；
2. 任何 API 输入都不接受 password / private_key / token 等明文字段（由接口层的严格模型保证）；
3. 任何 API 输出都不回显秘密，只返回引用、掩码提示和"引用是否可用"的布尔判定；
4. 服务不会读取并返回秘密内容给调用方，也不会把它写进日志；`check_reference_available`
   只判断"环境变量是否已设置 / 文件是否存在"，返回布尔与原因。

`check_reference_available` 用于告诉管理员"这条引用现在能不能用"，而不是把秘密取出来展示。
"""

import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Credentials, TestEnvironments

ALLOWED_KINDS = {"ssh_key", "password", "api_token", "agent_token"}
ALLOWED_PROVIDERS = {"windows_credential_manager", "env", "file", "external"}
ALLOWED_STATUSES = {"active", "disabled"}
FINGERPRINT_RE = r"^[a-fA-F0-9]{64}$"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def mask_reference(reference: str) -> str:
    """引用本身不是秘密，但对非管理员仍做提示性遮罩，避免泄露内部命名规范。"""
    text = str(reference or "")
    if len(text) <= 4:
        return "*" * len(text)
    return f"{text[:3]}{'*' * max(3, len(text) - 6)}{text[-3:]}"


def reference_available(provider: str, reference: str) -> Dict[str, Any]:
    """判断引用当前是否可用；绝不返回秘密内容。"""
    provider = (provider or "").lower()
    reference = str(reference or "").strip()
    if provider == "env":
        present = bool(reference) and reference in os.environ
        return {
            "available": present,
            "detail": "环境变量已设置" if present else "环境变量未设置",
        }
    if provider == "file":
        path = Path(reference)
        exists = bool(reference) and path.exists()
        readable = exists and os.access(path, os.R_OK)
        if not exists:
            detail = "引用文件不存在"
        elif not readable:
            detail = "引用文件存在但当前进程无读取权限"
        else:
            detail = "引用文件存在且可读（内容不回显）"
        return {"available": bool(exists and readable), "detail": detail}
    if provider == "windows_credential_manager":
        # 读取 Windows 凭据管理器需要使用 Win32 API；此处只核对引用登记是否合法，
        # 真实验证在 `POST /environments/{id}/connect-test` 之后由 Phase S10 的连接器完成。
        return {
            "available": bool(reference),
            "detail": "已登记凭据管理器目标名；密钥内容不在本服务读取（由连接器在授权后使用）",
            "verified_by": "connector_pending",
        }
    if provider == "external":
        return {
            "available": bool(reference),
            "detail": "外部凭据：由外部模块按其自身机制管理，平台仅保存引用说明",
            "verified_by": "external_module",
        }
    return {"available": False, "detail": f"未知凭据提供方: {provider}"}


def credential_to_dict(cred: Credentials, *, masked: bool = False) -> Dict[str, Any]:
    reference = cred.reference or ""
    return {
        "id": cred.id,
        "credential_id": cred.credential_id,
        "name": cred.name,
        "kind": cred.kind,
        "provider": cred.provider,
        "reference": mask_reference(reference) if masked else reference,
        "reference_masked": masked,
        "username": cred.username,
        "description": cred.description,
        "secret_fingerprint": cred.secret_fingerprint,
        "status": cred.status,
        "project_id": cred.project_id,
        "created_by": cred.created_by,
        "created_at": cred.created_at,
        "updated_at": cred.updated_at,
        "rotated_at": cred.rotated_at,
        "last_used_at": cred.last_used_at,
        "last_used_by": cred.last_used_by,
    }


def get_credential(db: Session, ref: str) -> Optional[Credentials]:
    return db.scalar(
        select(Credentials).where(
            (Credentials.id == ref) | (Credentials.credential_id == ref)
        )
    )


def environment_credential(db: Session, env: TestEnvironments) -> Optional[Credentials]:
    if not env.credential_ref:
        return None
    return db.get(Credentials, env.credential_ref)


def mark_used(db: Session, cred: Credentials, user_id: Optional[str]) -> None:
    cred.last_used_at = _utcnow()
    cred.last_used_by = user_id
    db.add(cred)


def fingerprint_of(secret_bytes: bytes) -> str:
    """由调用方（管理员）在受控环境下计算指纹；服务端不接触明文也能比对轮换是否生效。"""
    return hashlib.sha256(secret_bytes).hexdigest()
