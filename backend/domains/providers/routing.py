from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.db.models import ProviderConfigurations, ProviderModelBindings, ProviderDefinitions
from backend.domains.providers.service import list_bindings, get_config, ADAPTERS


def resolve_route(db: Session, *, model_alias: str, purpose: str = "chat",
                  project_id: Optional[str] = None) -> tuple[ProviderConfigurations, ProviderModelBindings, Any] | None:
    bindings = list_bindings(db, model_alias=model_alias)
    # filter by purpose
    candidates = [b for b in bindings if b.purpose == purpose and b.enabled]
    if not candidates:
        candidates = [b for b in bindings if b.enabled]
    if not candidates:
        return None
    # sort by priority asc
    candidates.sort(key=lambda b: b.priority)
    for b in candidates:
        cfg = get_config(db, b.config_ref)
        if not cfg or not cfg.enabled:
            continue
        if cfg.status not in ("ENABLED", "HEALTHY", "DRAFT"):
            continue
        if project_id and cfg.project_id and cfg.project_id != project_id:
            continue
        pd = db.query(ProviderDefinitions).filter(ProviderDefinitions.provider_key == cfg.provider_key).first()
        adapter = ADAPTERS.get(pd.adapter_key if pd else "openai_compatible")
        if adapter is None:
            continue
        return cfg, b, adapter
    return None
