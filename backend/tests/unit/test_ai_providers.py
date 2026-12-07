"""Request/response handling of the real provider classes, with HTTP mocked."""
import json

import httpx
import pytest

from app.ai.providers import gemini as gemini_mod, ollama as ollama_mod
from app.ai.providers.base import LLMMessage, ProviderError


def _patch_transport(monkeypatch, module, handler):
    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real(*args, **kwargs)

    monkeypatch.setattr(module.httpx, "AsyncClient", factory)


MSGS = [LLMMessage("user", "hi"), LLMMessage("assistant", "hello"), LLMMessage("user", "deals?")]


@pytest.mark.asyncio
async def test_gemini_request_and_parse(monkeypatch):
    seen = {}

    def handler(req: httpx.Request):
        seen["url"], seen["key"], seen["body"] = str(req.url), req.headers.get("x-goog-api-key"), json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Two "}, {"text": "deals."}]}}]})

    _patch_transport(monkeypatch, gemini_mod, handler)
    out = await gemini_mod.GeminiProvider("k123", "gemini-x").complete("SYS", MSGS)
    assert out == "Two deals."
    assert seen["url"].endswith("/models/gemini-x:generateContent") and "k123" not in seen["url"]
    assert seen["key"] == "k123"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert [c["role"] for c in seen["body"]["contents"]] == ["user", "model", "user"]


@pytest.mark.asyncio
async def test_gemini_error_surfaces_message(monkeypatch):
    _patch_transport(monkeypatch, gemini_mod, lambda r: httpx.Response(400, json={"error": {"message": "API key not valid"}}))
    with pytest.raises(ProviderError, match="API key not valid"):
        await gemini_mod.GeminiProvider("bad", "m").complete("s", MSGS)


@pytest.mark.asyncio
async def test_ollama_request_parse_and_availability(monkeypatch):
    seen = {}

    def handler(req: httpx.Request):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": " ok "}})

    _patch_transport(monkeypatch, ollama_mod, handler)
    p = ollama_mod.OllamaProvider("http://ollama:11434/", "llama3.2")
    assert await p.is_available() is True
    assert await ollama_mod.OllamaProvider("http://ollama:11434", "mistral").is_available() is False
    assert await p.complete("SYS", MSGS) == "ok"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "SYS"}
    assert seen["body"]["stream"] is False
