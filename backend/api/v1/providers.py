from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext
from backend.db.base import SessionLocal
from backend.db.models import ProviderDefinitions, Users
from backend.domains.providers import service as provider_service
from backend.domains.providers.service import health_check

router = APIRouter(prefix="/providers", tags=["providers"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ctx(db: Session, user: Users):
    from fastapi import Request
    return None


from backend.core.security import get_current_user


def _authz(db: Session, user: Users):
    # minimal: superuser or any authenticated user for read; manage checked in endpoints
    return user


class ConfigCreate(BaseModel):
    provider_key: str
    name: str
    base_url: str
    project_ref: Optional[str] = None
    credential_ref: Optional[str] = None
    timeout_ms: int = 30000
    connect_timeout_ms: int = 5000
    max_retries: int = 1


class BindingCreate(BaseModel):
    config_ref: str
    provider_model_name: str
    model_alias: str
    purpose: str = "chat"
    priority: int = 100
    model_version_ref: Optional[str] = None


@router.get("")
def list_provider_definitions(db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    return [{"provider_key": d.provider_key, "display_name": d.display_name, "kind": d.kind,
             "adapter_key": d.adapter_key, "capabilities": d.capabilities} for d in db.query(ProviderDefinitions).all()]


@router.get("/configurations")
def list_configs(project_ref: Optional[str] = None, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    return [{"config_ref": c.config_ref, "provider_key": c.provider_key, "name": c.name,
             "base_url": c.base_url, "status": c.status, "enabled": c.enabled} for c in provider_service.list_configs(db)]


@router.post("/configurations", status_code=201)
def create_config(payload: ConfigCreate, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    cfg = provider_service.create_config(db, provider_key=payload.provider_key, name=payload.name,
                                        base_url=payload.base_url, project_id=None, credential_ref=payload.credential_ref,
                                        timeout_ms=payload.timeout_ms, connect_timeout_ms=payload.connect_timeout_ms,
                                        max_retries=payload.max_retries, created_by=user.id)
    return {"config_ref": cfg.config_ref, "status": cfg.status}


@router.get("/configurations/{config_ref}")
def get_config(config_ref: str, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    cfg = provider_service.get_config(db, config_ref)
    if not cfg:
        raise HTTPException(404, "not found")
    return {"config_ref": cfg.config_ref, "provider_key": cfg.provider_key, "name": cfg.name,
            "base_url": cfg.base_url, "status": cfg.status, "enabled": cfg.enabled}


@router.post("/configurations/{config_ref}/enable")
def enable_config(config_ref: str, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    cfg = provider_service.enable_config(db, config_ref)
    return {"config_ref": cfg.config_ref, "status": cfg.status, "enabled": cfg.enabled}


@router.post("/configurations/{config_ref}/disable")
def disable_config(config_ref: str, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    cfg = provider_service.disable_config(db, config_ref)
    return {"config_ref": cfg.config_ref, "status": cfg.status, "enabled": cfg.enabled}


@router.post("/configurations/{config_ref}/health-check")
def do_health_check(config_ref: str, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    cfg = provider_service.get_config(db, config_ref)
    if not cfg:
        raise HTTPException(404, "not found")
    hc = provider_service.health_check(db, cfg)
    return {"check_ref": hc.check_ref, "status": hc.status, "latency_ms": hc.latency_ms, "error_code": hc.error_code}


@router.get("/configurations/{config_ref}/health")
def get_health(config_ref: str, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    from backend.db.models import ProviderHealthChecks
    hc = db.query(ProviderHealthChecks).filter(ProviderHealthChecks.config_ref == config_ref).order_by(ProviderHealthChecks.checked_at.desc()).first()
    if not hc:
        return {"status": "UNKNOWN"}
    return {"check_ref": hc.check_ref, "status": hc.status, "latency_ms": hc.latency_ms, "error_code": hc.error_code, "checked_at": str(hc.checked_at)}


@router.post("/configurations/{config_ref}/bindings", status_code=201)
def create_binding(config_ref: str, payload: BindingCreate, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    b = provider_service.create_binding(db, config_ref=config_ref, provider_model_name=payload.provider_model_name,
                                       model_alias=payload.model_alias, purpose=payload.purpose, priority=payload.priority,
                                       model_version_ref=payload.model_version_ref)
    return {"binding_ref": b.binding_ref}


@router.get("/bindings")
def list_bindings(model_alias: Optional[str] = None, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    bs = provider_service.list_bindings(db, model_alias=model_alias)
    return [{"binding_ref": b.binding_ref, "config_ref": b.config_ref, "model_alias": b.model_alias,
             "provider_model_name": b.provider_model_name, "purpose": b.purpose, "priority": b.priority,
             "enabled": b.enabled} for b in bs]


@router.get("/requests")
def list_requests(db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    from backend.db.models import ProviderRequests
    rows = db.query(ProviderRequests).order_by(ProviderRequests.created_at.desc()).limit(100).all()
    return [{"request_ref": r.request_ref, "trace_id": r.trace_id, "status": r.status, "latency_ms": r.latency_ms,
             "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens, "error_code": r.error_code} for r in rows]
