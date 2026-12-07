"""Common interface for LLM providers used by the AI copilot."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal, Sequence


@dataclass(frozen=True)
class LLMMessage:
    role: Literal["user", "assistant"]
    content: str


class ProviderError(Exception):
    """Raised when a provider is configured but the call fails (network, auth, quota…)."""


class LLMProvider(ABC):
    """A chat-completion backend. Implementations must not raise for 'not configured' — use is_available()."""

    name: str
    model: str

    @abstractmethod
    async def is_available(self) -> bool:
        """True when this provider is configured and reachable right now."""

    @abstractmethod
    async def complete(self, system: str, messages: Sequence[LLMMessage], max_tokens: int = 1024) -> str:
        """Return the assistant's reply text. Raise ProviderError on failure."""
