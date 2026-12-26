from __future__ import annotations

import os
from pathlib import Path
from typing import Any

CREDENTIAL_ROOT = Path(os.environ.get("CREDENTIAL_STORAGE_ROOT", "/tmp/kilo/credentials")).resolve()

from backend.services.credentials import reference_available


def _safe_path(reference: str) -> Path | None:
    try:
        p = Path(reference).resolve()
    except Exception:
        return None
    # must be under CREDENTIAL_ROOT
    try:
        p.relative_to(CREDENTIAL_ROOT)
    except ValueError:
        return None
    if p.is_dir():
        return None
    # prevent symlink escape
    if p.is_symlink():
        try:
            real = p.resolve(strict=True)
            real.relative_to(CREDENTIAL_ROOT)
        except Exception:
            return None
    return p


def resolve_credential(provider: str, reference: str) -> str | None:
    provider = (provider or "").lower()
    reference = (reference or "").strip()
    if provider == "env":
        return os.environ.get(reference)
    if provider == "file":
        p = _safe_path(reference)
        if p is None:
            return None
        if not p.exists() or not p.is_file():
            return None
        try:
            return p.read_text().strip()
        except Exception:
            return None
    return None


def check_credential(provider: str, reference: str) -> dict[str, Any]:
    return reference_available(provider, reference)
