from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select

from backend.core.authz import AuthzContext
from backend.core.security import get_current_user
from backend.db.base import SessionLocal
from backend.db.models import Users, TestCampaigns
from backend.domains.providers.request_service import generate, create_embeddings

router = APIRouter(prefix="/model-router", tags=["model-router"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _internal_project_id(db: Session, project_ref: Optional[str]) -> Optional[str]:
    if not project_ref:
        return None
    row = db.scalar(select(TestCampaigns.id).where((TestCampaigns.id == project_ref) | (TestCampaigns.campaign_id == project_ref)))
    return row


class ChatRequest(BaseModel):
    model_alias: str
    messages: list
    project_ref: Optional[str] = None
    purpose: str = "chat"
    max_tokens: int = 64
    temperature: float = 0.2


class EmbeddingRequest(BaseModel):
    model_alias: str
    input: list[str]
    project_ref: Optional[str] = None


@router.post("/chat/completions")
async def chat_completions(payload: ChatRequest, db: Session = Depends(get_db), user: Users = Depends(get_current_user), request: Request = None):
    pid = _internal_project_id(db, payload.project_ref)
    ctx = AuthzContext(db=db, user=user, request=request)
    ctx.require("model.execute", pid)
    result = await generate(db, model_alias=payload.model_alias, project_id=pid, purpose=payload.purpose,
                            messages=payload.messages, max_tokens=payload.max_tokens, temperature=payload.temperature)
    if not result.get("ok"):
        raise HTTPException(503, result.get("error_code", "PROVIDER_ERROR"))
    return result


@router.post("/embeddings")
async def embeddings(payload: EmbeddingRequest, db: Session = Depends(get_db), user: Users = Depends(get_current_user), request: Request = None):
    pid = _internal_project_id(db, payload.project_ref)
    ctx = AuthzContext(db=db, user=user, request=request)
    ctx.require("model.execute", pid)
    result = await create_embeddings(db, model_alias=payload.model_alias, project_id=pid, inputs=payload.input)
    if not result.get("ok"):
        raise HTTPException(503, result.get("error_code", "PROVIDER_ERROR"))
    return result
