from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from backend.services.credentials import reference_available


def resolve_credential(provider: str, reference: str) -> str | None:
    """Resolve a secret from a credential reference. Returns secret string or None. Never logs."""
    provider = (provider or "").lower()
    reference = (reference or "").strip()
    if provider == "env":
        return os.environ.get(reference)
    if provider == "file":
        p = Path(reference)
        if p.exists() and p.is_file():
            try:
                return p.read_text().strip()
            except Exception:
                return None
        return None
    return None


def check_credential(provider: str, reference: str) -> dict[str, Any]:
    return reference_available(provider, reference)
