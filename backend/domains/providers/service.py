from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import (
    ProviderConfigurations, ProviderModelBindings, ProviderHealthChecks, ProviderRequests,
    ProviderDefinitions, Credentials, TestCampaigns,
)
from backend.domains.providers.adapters.llama_cpp import LocalLlamaCppAdapter
from backend.domains.providers.adapters.openai_compatible import OpenAICompatibleAdapter
from backend.domains.providers.credential_resolver import resolve_credential, check_credential

ADAPTERS = {
    "llama_cpp": LocalLlamaCppAdapter(),
    "openai_compatible": OpenAICompatibleAdapter(),
}


def _utcnow():
    return datetime.now(timezone.utc)


def _new_ref(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"


def get_adapter(provider_key: str, adapter_key: str):
    return ADAPTERS.get(adapter_key)


def create_config(db: Session, *, provider_key: str, name: str, base_url: str, project_id: Optional[str] = None,
                  credential_ref: Optional[str] = None, timeout_ms: int = 30000, connect_timeout_ms: int = 5000,
                  max_retries: int = 1, extra_config: Optional[dict] = None, created_by: Optional[str] = None) -> ProviderConfigurations:
    cfg = ProviderConfigurations(
        config_ref=_new_ref("PCF"),
        provider_key=provider_key,
        name=name,
        project_id=project_id,
        base_url=base_url,
        credential_ref=credential_ref,
        timeout_ms=timeout_ms,
        connect_timeout_ms=connect_timeout_ms,
        max_retries=max_retries,
        status="DRAFT",
        extra_config=extra_config,
        created_by=created_by,
    )
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg


def list_configs(db: Session, project_id: Optional[str] = None) -> list[ProviderConfigurations]:
    q = db.query(ProviderConfigurations)
    if project_id:
        q = q.filter(ProviderConfigurations.project_id == project_id)
    return q.order_by(ProviderConfigurations.created_at.desc()).all()


def get_config(db: Session, config_ref: str) -> Optional[ProviderConfigurations]:
    return db.query(ProviderConfigurations).filter(ProviderConfigurations.config_ref == config_ref).first()


def update_config(db: Session, config_ref: str, **kwargs) -> Optional[ProviderConfigurations]:
    cfg = get_config(db, config_ref)
    if not cfg:
        return None
    for k, v in kwargs.items():
        if v is not None and hasattr(cfg, k):
            setattr(cfg, k, v)
    cfg.updated_at = _utcnow()
    db.commit()
    db.refresh(cfg)
    return cfg


def enable_config(db: Session, config_ref: str) -> Optional[ProviderConfigurations]:
    return update_config(db, config_ref, enabled=True, status="ENABLED")


def disable_config(db: Session, config_ref: str) -> Optional[ProviderConfigurations]:
    return update_config(db, config_ref, enabled=False, status="DISABLED")


def create_binding(db: Session, *, config_ref: str, provider_model_name: str, model_alias: str,
                  purpose: str = "chat", priority: int = 100, model_version_ref: Optional[str] = None,
                  capabilities: Optional[dict] = None, context_length: Optional[int] = None) -> ProviderModelBindings:
    b = ProviderModelBindings(
        binding_ref=_new_ref("PMB"),
        config_ref=config_ref,
        provider_model_name=provider_model_name,
        model_alias=model_alias,
        purpose=purpose,
        priority=priority,
        model_version_ref=model_version_ref,
        capabilities=capabilities,
        context_length=context_length,
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    return b


def list_bindings(db: Session, model_alias: Optional[str] = None) -> list[ProviderModelBindings]:
    q = db.query(ProviderModelBindings).filter(ProviderModelBindings.enabled == True)
    if model_alias:
        q = q.filter(ProviderModelBindings.model_alias == model_alias)
    return q.order_by(ProviderModelBindings.priority.asc()).all()


def health_check(db: Session, config: ProviderConfigurations) -> ProviderHealthChecks:
    adapter = None
    # find adapter by provider_key
    pd = db.query(ProviderDefinitions).filter(ProviderDefinitions.provider_key == config.provider_key).first()
    adapter_key = pd.adapter_key if pd else "openai_compatible"
    adapter = ADAPTERS.get(adapter_key, ADAPTERS["openai_compatible"])
    # resolve credential
    cfg_dict = {
        "base_url": config.base_url,
        "timeout_ms": config.timeout_ms,
        "connect_timeout_ms": config.connect_timeout_ms,
    }
    if config.credential_ref:
        cred = db.query(Credentials).filter(
            (Credentials.id == config.credential_ref) | (Credentials.credential_id == config.credential_ref)
        ).first()
        if cred:
            secret = resolve_credential(cred.provider, cred.reference)
            if secret:
                cfg_dict["_api_key"] = secret
    result = adapter.health_check(cfg_dict)
    hc = ProviderHealthChecks(
        check_ref=_new_ref("PHC"),
        config_ref=config.config_ref,
        status=result.get("status", "UNKNOWN"),
        latency_ms=result.get("latency_ms"),
        error_code=result.get("error_code"),
        error_summary=result.get("error_summary"),
    )
    db.add(hc)
    # update config status
    config.status = result.get("status", "UNKNOWN")
    if result.get("status") == "HEALTHY":
        config.status = "ENABLED"
    db.commit()
    db.refresh(hc)
    return hc


def create_request(db: Session, *, trace_id: str, project_id: Optional[str], config_ref: Optional[str],
                   binding_ref: Optional[str], model_version_ref: Optional[str], request_kind: str = "chat") -> ProviderRequests:
    r = ProviderRequests(
        request_ref=_new_ref("PRQ"),
        trace_id=trace_id,
        project_id=project_id,
        config_ref=config_ref,
        binding_ref=binding_ref,
        model_version_ref=model_version_ref,
        request_kind=request_kind,
        status="RUNNING",
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


def complete_request(db: Session, req: ProviderRequests, *, status: str, latency_ms: int,
                     prompt_tokens: Optional[int] = None, completion_tokens: Optional[int] = None,
                     total_tokens: Optional[int] = None, error_code: Optional[str] = None,
                     payload_summary: Optional[dict] = None):
    req.status = status
    req.latency_ms = latency_ms
    req.prompt_tokens = prompt_tokens
    req.completion_tokens = completion_tokens
    req.total_tokens = total_tokens
    req.error_code = error_code
    req.payload_summary = payload_summary
    req.completed_at = _utcnow()
    db.commit()
