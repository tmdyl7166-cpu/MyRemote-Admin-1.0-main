from __future__ import annotations

import time
import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import ProviderConfigurations, ProviderModelBindings, ProviderRequests
from backend.domains.providers.service import create_request, complete_request, get_adapter
from backend.domains.providers.routing import resolve_route
from backend.domains.providers.credential_resolver import resolve_credential
from backend.db.models import Credentials


async def generate(db: Session, *, model_alias: str, project_id: Optional[str] = None,
                   purpose: str = "chat", messages: list, max_tokens: int = 64,
                   temperature: float = 0.2, trace_id: Optional[str] = None) -> dict[str, Any]:
    trace_id = trace_id or f"trc-{uuid.uuid4().hex[:12]}"
    route = resolve_route(db, model_alias=model_alias, purpose=purpose, project_id=project_id)
    if route is None:
        return {"ok": False, "error_code": "NO_ROUTE", "trace_id": trace_id}
    cfg, binding, adapter = route
    # resolve credential
    cfg_dict = {"base_url": cfg.base_url, "timeout_ms": cfg.timeout_ms, "connect_timeout_ms": cfg.connect_timeout_ms}
    if cfg.credential_ref:
        cred = db.query(Credentials).filter(
            (Credentials.id == cfg.credential_ref) | (Credentials.credential_id == cfg.credential_ref)
        ).first()
        if cred:
            secret = resolve_credential(cred.provider, cred.reference)
            if secret:
                cfg_dict["_api_key"] = secret
    req_record = create_request(db, trace_id=trace_id, project_id=project_id, config_ref=cfg.config_ref,
                               binding_ref=binding.binding_ref, model_version_ref=binding.model_version_ref,
                               request_kind="chat")
    t0 = time.perf_counter()
    try:
        result = adapter.chat_completion(cfg_dict, {
            "model": binding.provider_model_name,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        })
        latency = int((time.perf_counter() - t0) * 1000)
        complete_request(db, req_record, status="SUCCEEDED", latency_ms=latency,
                         prompt_tokens=result.get("prompt_tokens"),
                         completion_tokens=result.get("completion_tokens"),
                         total_tokens=result.get("total_tokens"),
                         payload_summary={"finish_reason": result.get("finish_reason"), "model_alias": model_alias})
        result["trace_id"] = trace_id
        result["request_ref"] = req_record.request_ref
        result["ok"] = True
        return result
    except Exception as e:
        latency = int((time.perf_counter() - t0) * 1000)
        complete_request(db, req_record, status="FAILED", latency_ms=latency, error_code="PROVIDER_ERROR")
        return {"ok": False, "error_code": "PROVIDER_ERROR", "error_message": str(e)[:200], "trace_id": trace_id}


async def create_embeddings(db: Session, *, model_alias: str, project_id: Optional[str] = None,
                           inputs: list[str], trace_id: Optional[str] = None) -> dict[str, Any]:
    trace_id = trace_id or f"trc-{uuid.uuid4().hex[:12]}"
    route = resolve_route(db, model_alias=model_alias, purpose="embedding", project_id=project_id)
    if route is None:
        return {"ok": False, "error_code": "NO_ROUTE", "trace_id": trace_id}
    cfg, binding, adapter = route
    cfg_dict = {"base_url": cfg.base_url, "timeout_ms": cfg.timeout_ms, "connect_timeout_ms": cfg.connect_timeout_ms}
    if cfg.credential_ref:
        from backend.db.models import Credentials
        cred = db.query(Credentials).filter(
            (Credentials.id == cfg.credential_ref) | (Credentials.credential_id == cfg.credential_ref)
        ).first()
        if cred:
            secret = resolve_credential(cred.provider, cred.reference)
            if secret:
                cfg_dict["_api_key"] = secret
    req_record = create_request(db, trace_id=trace_id, project_id=project_id, config_ref=cfg.config_ref,
                               binding_ref=binding.binding_ref, model_version_ref=binding.model_version_ref,
                               request_kind="embedding")
    t0 = time.perf_counter()
    try:
        result = adapter.embeddings(cfg_dict, {"model": binding.provider_model_name, "input": inputs})
        latency = int((time.perf_counter() - t0) * 1000)
        complete_request(db, req_record, status="SUCCEEDED", latency_ms=latency)
        return {"ok": True, "result": result, "trace_id": trace_id, "request_ref": req_record.request_ref}
    except Exception as e:
        latency = int((time.perf_counter() - t0) * 1000)
        complete_request(db, req_record, status="FAILED", latency_ms=latency, error_code="PROVIDER_ERROR")
        return {"ok": False, "error_code": "PROVIDER_ERROR", "error_message": str(e)[:200], "trace_id": trace_id}
