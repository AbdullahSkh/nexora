"""AI Assistant API router."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.schemas import (
    AIStatusResponse,
    ChatRequest,
    ChatResponse,
    GenerateCopyRequest,
    GenerateCopyResponse,
    SummarizeRequest,
    SummarizeResponse,
)
from app.ai.service import AIService
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.users.models import User

router = APIRouter()


def _svc(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> AIService:
    return AIService(db, current_user)


@router.get("/status", response_model=AIStatusResponse)
async def ai_status(svc: AIService = Depends(_svc)):
    """Which AI provider/model is active, or how to enable one."""
    return await svc.status()


@router.post("/chat", response_model=ChatResponse)
async def chat_with_assistant(request: ChatRequest, svc: AIService = Depends(_svc)):
    return await svc.chat(request)


@router.post("/summarize", response_model=SummarizeResponse)
async def summarize_content(request: SummarizeRequest, svc: AIService = Depends(_svc)):
    return await svc.summarize(request)


@router.post("/generate-copy", response_model=GenerateCopyResponse)
async def generate_copy(request: GenerateCopyRequest, svc: AIService = Depends(_svc)):
    return await svc.generate_copy(request)
