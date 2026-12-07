"""Google Gemini provider (REST generateContent API)."""
from __future__ import annotations

from typing import Sequence

import httpx

from app.ai.providers.base import LLMMessage, LLMProvider, ProviderError
from app.core.logging import get_logger

logger = get_logger(__name__)

_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float = 60.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def is_available(self) -> bool:
        return bool(self.api_key)

    async def complete(self, system: str, messages: Sequence[LLMMessage], max_tokens: int = 1024) -> str:
        if not self.api_key:
            raise ProviderError("GEMINI_API_KEY is not set")

        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [
                {"role": "user" if m.role == "user" else "model", "parts": [{"text": m.content}]}
                for m in messages
            ],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.4},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                # Key goes in a header, not the URL, so it never lands in access logs.
                resp = await client.post(
                    f"{_BASE_URL}/{self.model}:generateContent",
                    json=body,
                    headers={"x-goog-api-key": self.api_key},
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Could not reach Gemini: {exc}") from exc

        if resp.status_code != 200:
            try:
                message = resp.json().get("error", {}).get("message", resp.text)
            except ValueError:
                message = resp.text
            logger.warning("Gemini error %s: %s", resp.status_code, message[:300])
            raise ProviderError(f"Gemini returned {resp.status_code}: {message[:200]}")

        data = resp.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError):
            reason = (data.get("promptFeedback") or {}).get("blockReason") or "empty response"
            raise ProviderError(f"Gemini returned no text ({reason})")
        if not text:
            raise ProviderError("Gemini returned an empty reply")
        return text
