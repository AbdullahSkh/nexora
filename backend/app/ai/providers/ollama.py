"""Ollama provider: runs open models locally (free, private, no API key)."""
from __future__ import annotations

from typing import Sequence

import httpx

from app.ai.providers.base import LLMMessage, LLMProvider, ProviderError


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 120.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    async def installed_models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                return [m["name"] for m in resp.json().get("models", [])]
        except (httpx.HTTPError, ValueError, KeyError):
            return []

    async def is_available(self) -> bool:
        names = await self.installed_models()
        # "llama3.2" matches the installed tag "llama3.2:latest"
        return any(n == self.model or n.split(":")[0] == self.model for n in names)

    async def complete(self, system: str, messages: Sequence[LLMMessage], max_tokens: int = 1024) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"num_predict": max_tokens, "temperature": 0.4},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=body)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Could not reach Ollama at {self.base_url}: {exc}") from exc

        if resp.status_code != 200:
            raise ProviderError(f"Ollama returned {resp.status_code}: {resp.text[:200]}")
        text = (resp.json().get("message") or {}).get("content", "").strip()
        if not text:
            raise ProviderError("Ollama returned an empty reply")
        return text
