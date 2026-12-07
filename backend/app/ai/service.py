"""AI copilot: picks an LLM provider, grounds it in live workspace data, and answers.

Provider selection (settings.AI_PROVIDER):
  - "gemini": Google Gemini (needs GEMINI_API_KEY)
  - "ollama": a local model via Ollama (needs `ollama pull <OLLAMA_MODEL>`)
  - "auto" (default): Gemini if a key is set, else Ollama if the model is installed, else offline.
When no provider is available the endpoints still respond: chat explains how to
enable AI, and summarize / generate-copy fall back to simple templates.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.providers.base import LLMMessage, LLMProvider, ProviderError
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.schemas import (
    AIStatusResponse,
    ChatRequest,
    ChatResponse,
    GenerateCopyRequest,
    GenerateCopyResponse,
    SummarizeRequest,
    SummarizeResponse,
)
from app.core.config import settings
from app.core.logging import get_logger
from app.users.models import User

logger = get_logger(__name__)

MAX_HISTORY_MESSAGES = 20
MAX_MESSAGE_CHARS = 8000

SETUP_HINT = (
    "Either run a free local model with `ollama pull {model}` (picked up automatically), "
    "or set GEMINI_API_KEY in backend/.env (free key at https://aistudio.google.com/apikey) and restart the backend."
).format(model=settings.OLLAMA_MODEL)


def _candidates() -> list[LLMProvider]:
    gemini = GeminiProvider(settings.GEMINI_API_KEY, settings.GEMINI_MODEL)
    ollama = OllamaProvider(settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL)
    choice = settings.AI_PROVIDER.lower()
    if choice == "gemini":
        return [gemini]
    if choice == "ollama":
        return [ollama]
    return [gemini, ollama]  # auto


async def get_provider() -> Optional[LLMProvider]:
    """The first configured and reachable provider, or None (offline). Patched in tests."""
    for provider in _candidates():
        if await provider.is_available():
            return provider
    return None


class AIService:
    def __init__(self, session: AsyncSession, current_user: User) -> None:
        self.session = session
        self.user = current_user

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    async def status(self) -> AIStatusResponse:
        provider = await get_provider()
        if provider:
            return AIStatusResponse(available=True, provider=provider.name, model=provider.model)
        return AIStatusResponse(available=False, provider="offline", model=None, setup_hint=SETUP_HINT)

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------

    async def chat(self, request: ChatRequest) -> ChatResponse:
        messages = self._to_llm_messages(request)
        if not messages:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Send at least one user message")

        provider = await get_provider()
        if provider is None:
            return ChatResponse(
                reply=(
                    "I'm not connected to an AI model yet, so I can't answer that.\n\n"
                    f"**To enable me:** {SETUP_HINT}"
                ),
                model_used="offline",
            )

        system = await self._system_prompt(request.context_module)
        reply = await self._complete(provider, system, messages)
        return ChatResponse(reply=reply, model_used=f"{provider.name}:{provider.model}")

    def _to_llm_messages(self, request: ChatRequest) -> list[LLMMessage]:
        """Keep only user/assistant turns, trim history, and make sure it starts with a user turn."""
        turns = [
            LLMMessage(role=m.role, content=m.content.strip()[:MAX_MESSAGE_CHARS])  # type: ignore[arg-type]
            for m in request.messages
            if m.role in ("user", "assistant") and m.content.strip()
        ][-MAX_HISTORY_MESSAGES:]
        while turns and turns[0].role != "user":  # drop the UI's canned greeting etc.
            turns.pop(0)
        return turns

    async def _complete(self, provider: LLMProvider, system: str, messages: list[LLMMessage], max_tokens: int = 1024) -> str:
        try:
            return await provider.complete(system, messages, max_tokens=max_tokens)
        except ProviderError as exc:
            logger.warning("AI provider %s failed: %s", provider.name, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"The AI provider ({provider.name}) failed: {exc}",
            )

    # ------------------------------------------------------------------
    # Workspace grounding
    # ------------------------------------------------------------------

    async def _system_prompt(self, context_module: Optional[str]) -> str:
        name = " ".join(filter(None, [self.user.first_name, self.user.last_name])) or self.user.email
        role = "admin" if self.user.is_superuser else "member"
        try:
            snapshot = await self._workspace_snapshot()
        except Exception as exc:  # noqa: BLE001 - grounding is best effort
            logger.warning("Could not build workspace snapshot for AI: %s", exc)
            snapshot = "(workspace data unavailable right now)"

        page = f"They are currently on the {context_module.upper()} page.\n" if context_module and context_module != "general" else ""
        return (
            "You are Nexora Copilot, the AI assistant inside Nexora, an all-in-one startup workspace "
            "(CRM, projects, finance, HR, documents, meetings, support, marketing).\n"
            f"You are talking to {name} ({role}). {page}"
            "Be concise and practical. Use short paragraphs or bullet lists; use **bold** sparingly.\n"
            "When the user asks about their company, answer ONLY from the workspace data below. "
            "If the data doesn't contain the answer, say so and suggest where in Nexora to find or add it. "
            "Never invent numbers, names or records. You cannot create or change records yourself; "
            "tell the user which page to use instead.\n"
            f"{_workflow_vocabulary()}\n\n"
            f"=== Live workspace data ===\n{snapshot}\n=== End of workspace data ==="
        )

    async def _workspace_snapshot(self) -> str:
        from app.analytics.service import AnalyticsService
        from app.crm.models import Deal, DealStage
        from app.projects.models import Task, TaskStatus
        from app.support.models import Ticket, TicketStatus

        org_id = self.user.organization_id
        m = await AnalyticsService(self.session, self.user).get_overview()
        lines = [
            f"Revenue collected: ${m.total_revenue:,.0f} | Expenses: ${m.total_expenses:,.0f} | Net profit: ${m.net_profit:,.0f}",
            f"Open deals: {m.open_deals_count} worth ${m.pipeline_value:,.0f}",
            f"Active projects: {m.active_projects} | Open tasks: {m.open_tasks}",
            f"Open support tickets: {m.open_tickets_count}",
            f"Marketing: {m.active_campaigns_count} active campaigns, {m.total_leads_count} leads",
            f"Employees on record: {m.total_employees}",
        ]

        deals = (
            await self.session.execute(
                select(Deal)
                .where(Deal.organization_id == org_id, Deal.stage.notin_([DealStage.CLOSED_WON, DealStage.CLOSED_LOST]))
                .order_by(Deal.value.desc())
                .limit(8)
            )
        ).scalars().all()
        if deals:
            lines.append("Largest open deals:")
            lines += [f"  - {d.title} — ${float(d.value or 0):,.0f} ({_label(d.stage)})" for d in deals]

        tasks = (
            await self.session.execute(
                select(Task)
                .where(Task.organization_id == org_id, Task.status.notin_([TaskStatus.DONE, TaskStatus.CANCELLED]))
                .order_by(Task.created_at.desc())
                .limit(8)
            )
        ).scalars().all()
        if tasks:
            lines.append("Recent open tasks:")
            lines += [
                f"  - {t.title} ({_label(t.status)}, {_label(t.priority)} priority"
                + (f", due {t.due_date}" if t.due_date else "")
                + ")"
                for t in tasks
            ]

        tickets = (
            await self.session.execute(
                select(Ticket)
                .where(Ticket.organization_id == org_id, Ticket.status.in_([TicketStatus.OPEN, TicketStatus.IN_PROGRESS]))
                .order_by(Ticket.created_at.desc())
                .limit(8)
            )
        ).scalars().all()
        if tickets:
            lines.append("Open support tickets:")
            lines += [
                f"  - {t.subject} ({_label(t.priority)} priority"
                + (f", from {t.customer_name}" if t.customer_name else "")
                + ")"
                for t in tickets
            ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Summarize / generate copy (LLM when available, template otherwise)
    # ------------------------------------------------------------------

    async def summarize(self, request: SummarizeRequest) -> SummarizeResponse:
        provider = await get_provider()
        if provider is not None:
            prompt = (
                f"Summarize the text below in at most {request.max_words or 150} words, then list 3-5 key points.\n"
                "Format exactly:\nSUMMARY: <summary>\nPOINTS:\n- <point>\n- <point>\n\n"
                f"Text:\n{request.content[:20000]}"
            )
            raw = await self._complete(
                provider, "You summarize business documents accurately and concisely.", [LLMMessage("user", prompt)]
            )
            summary, points = _parse_summary(raw)
            return SummarizeResponse(summary=summary, key_points=points)
        return _template_summary(request.content)

    async def generate_copy(self, request: GenerateCopyRequest) -> GenerateCopyResponse:
        provider = await get_provider()
        if provider is not None:
            kinds = {"email": "an email (with a Subject line)", "announcement": "a short team announcement",
                     "task_description": "a clear task description with acceptance criteria"}
            prompt = (
                f"Write {kinds.get(request.copy_type, request.copy_type)} about: {request.topic}\n"
                f"Tone: {request.tone}. Keep it under 200 words. Output only the text."
            )
            text = await self._complete(
                provider, "You write clear, professional business copy for a startup.", [LLMMessage("user", prompt)]
            )
            return GenerateCopyResponse(generated_text=text)
        return _template_copy(request)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------


def _workflow_vocabulary() -> str:
    """Nexora's real stage names, built from the enums so the model never suggests stages that don't exist."""
    from app.crm.models import DealStage
    from app.projects.models import TaskStatus
    from app.support.models import TicketStatus

    def chain(enum) -> str:
        return " → ".join(_label(v) for v in enum)

    return (
        "Use only Nexora's real workflow names: "
        f"deal stages: {chain(DealStage)}; task statuses: {chain(TaskStatus)}; ticket statuses: {chain(TicketStatus)}."
    )


def _label(value) -> str:
    return str(getattr(value, "value", value)).replace("_", " ")


def _parse_summary(raw: str) -> tuple[str, List[str]]:
    summary, points, in_points = [], [], False
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("SUMMARY:"):
            summary.append(stripped[8:].strip())
        elif stripped.upper().startswith("POINTS"):
            in_points = True
        elif in_points and stripped.startswith(("-", "*", "•")):
            points.append(stripped.lstrip("-*• ").strip())
        elif not in_points and stripped:
            summary.append(stripped)
    return (" ".join(summary).strip() or raw.strip()), points


def _template_summary(content: str) -> SummarizeResponse:
    lines = [line.strip() for line in content.strip().split("\n") if line.strip()]
    key_points = [
        line.lstrip("-*# ").strip() if line.startswith(("-", "*", "#")) else line[:100] + ("..." if len(line) > 100 else "")
        for line in lines[:3]
    ] or ["Overview of document or interaction provided."]
    summary = (
        f"Summary ({len(content.split())} words condensed): "
        + " ".join(lines[:2])[:200]
        + ("..." if len(content) > 200 else "")
    )
    return SummarizeResponse(summary=summary, key_points=key_points)


def _template_copy(request: GenerateCopyRequest) -> GenerateCopyResponse:
    tone_prefix = f"[{request.tone.capitalize()}] "
    if request.copy_type == "email":
        copy = (
            f"{tone_prefix}Subject: Update regarding {request.topic}\n\n"
            f"Hi Team,\n\nI am writing to share a brief update on {request.topic}. "
            "Please review the attached details and let me know if you have any questions.\n\n"
            "Best regards,\nNexora Workspace"
        )
    elif request.copy_type == "announcement":
        copy = (
            f"{tone_prefix}📢 Announcement: {request.topic}\n\n"
            f"We are excited to announce new progress on {request.topic}! "
            "Check our dashboard for updated milestones and next steps."
        )
    else:
        copy = f"{tone_prefix}Task: Implement and review {request.topic}. Ensure proper validation and QA."
    return GenerateCopyResponse(generated_text=copy)
