"""Integration tests for the AI module."""
import pytest

REGISTER_URL = "/api/v1/auth/register"
AI_BASE = "/api/v1/ai"


async def _register_and_token(client, email="aiuser@co.com", org="AIOrg", password="Pass123!"):
    resp = await client.post(
        REGISTER_URL,
        json={
            "organization_name": org,
            "user_email": email,
            "password": password,
            "first_name": "AI",
            "last_name": "User",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_ai_chat_and_tools(async_client):
    token = await _register_and_token(async_client, email="prompt@co.com", org="PromptCorp")

    # 1. Chat endpoint
    chat_resp = await async_client.post(
        f"{AI_BASE}/chat",
        json={
            "messages": [{"role": "user", "content": "How do I optimize our sales funnel?"}],
            "context_module": "crm",
        },
        headers=auth(token),
    )
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert "reply" in chat_data
    assert "model_used" in chat_data

    # 2. Summarize endpoint
    doc_text = """# Executive Meeting Minutes
- Finalized Q3 budget allocations for engineering team.
- Approved hiring of two backend senior developers.
- Discussed marketing roadmap for product launch in December."""
    sum_resp = await async_client.post(
        f"{AI_BASE}/summarize",
        json={"content": doc_text},
        headers=auth(token),
    )
    assert sum_resp.status_code == 200
    sum_data = sum_resp.json()
    assert "summary" in sum_data
    assert len(sum_data["key_points"]) > 0

    # 3. Generate copy endpoint
    copy_resp = await async_client.post(
        f"{AI_BASE}/generate-copy",
        json={
            "topic": "Feature Release v2.0",
            "copy_type": "email",
            "tone": "professional",
        },
        headers=auth(token),
    )
    assert copy_resp.status_code == 200
    copy_data = copy_resp.json()
    assert "Feature Release v2.0" in copy_data["generated_text"]


# ---------------------------------------------------------------------------
# Provider behaviour (fake provider; no network)
# ---------------------------------------------------------------------------

from app.ai import service as ai_service  # noqa: E402
from app.ai.providers.base import LLMProvider, ProviderError  # noqa: E402


class FakeProvider(LLMProvider):
    name = "fake"
    model = "fake-1"

    def __init__(self, reply="Hello from the model", fail=False):
        self.reply, self.fail, self.calls = reply, fail, []

    async def is_available(self):
        return True

    async def complete(self, system, messages, max_tokens=1024):
        self.calls.append((system, list(messages)))
        if self.fail:
            raise ProviderError("quota exceeded")
        return self.reply


def _use(monkeypatch, provider):
    async def _get():
        return provider
    monkeypatch.setattr(ai_service, "get_provider", _get)


@pytest.mark.asyncio
async def test_offline_status_and_reply(async_client):
    token = await _register_and_token(async_client, email="off@co.com", org="OffOrg")
    st = (await async_client.get(f"{AI_BASE}/status", headers=auth(token))).json()
    assert st["available"] is False and "GEMINI_API_KEY" in st["setup_hint"]
    chat = (await async_client.post(f"{AI_BASE}/chat", json={"messages": [{"role": "user", "content": "hi"}]}, headers=auth(token))).json()
    assert chat["model_used"] == "offline" and "GEMINI_API_KEY" in chat["reply"]


@pytest.mark.asyncio
async def test_chat_is_grounded_in_workspace_data(async_client, monkeypatch):
    token = await _register_and_token(async_client, email="ground@co.com", org="GroundOrg")
    await async_client.post("/api/v1/crm/deals", json={"title": "Acme renewal", "value": 42000, "stage": "proposal"}, headers=auth(token))
    fake = FakeProvider()
    _use(monkeypatch, fake)

    resp = await async_client.post(
        f"{AI_BASE}/chat",
        json={
            "messages": [
                {"role": "assistant", "content": "Hi! I am your copilot."},  # UI greeting: must be dropped
                {"role": "user", "content": "What is our biggest deal?"},
            ],
            "context_module": "crm",
        },
        headers=auth(token),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"reply": "Hello from the model", "model_used": "fake:fake-1"}
    system, messages = fake.calls[0]
    assert "Acme renewal" in system and "$42,000" in system and "CRM page" in system
    assert [m.role for m in messages] == ["user"]


@pytest.mark.asyncio
async def test_workspace_data_is_scoped_to_own_org(async_client, monkeypatch):
    other = await _register_and_token(async_client, email="other@co.com", org="OtherAIOrg")
    await async_client.post("/api/v1/crm/deals", json={"title": "Secret Deal", "value": 1, "stage": "lead"}, headers=auth(other))
    token = await _register_and_token(async_client, email="mine@co.com", org="MineAIOrg")
    fake = FakeProvider()
    _use(monkeypatch, fake)
    await async_client.post(f"{AI_BASE}/chat", json={"messages": [{"role": "user", "content": "deals?"}]}, headers=auth(token))
    assert "Secret Deal" not in fake.calls[0][0]


@pytest.mark.asyncio
async def test_provider_failure_returns_502(async_client, monkeypatch):
    token = await _register_and_token(async_client, email="fail@co.com", org="FailOrg")
    _use(monkeypatch, FakeProvider(fail=True))
    resp = await async_client.post(f"{AI_BASE}/chat", json={"messages": [{"role": "user", "content": "hi"}]}, headers=auth(token))
    assert resp.status_code == 502
    assert "quota exceeded" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_summarize_uses_model_output(async_client, monkeypatch):
    token = await _register_and_token(async_client, email="sum@co.com", org="SumOrg")
    _use(monkeypatch, FakeProvider(reply="SUMMARY: Budget approved.\nPOINTS:\n- Hire two devs\n- Launch in Dec"))
    resp = (await async_client.post(f"{AI_BASE}/summarize", json={"content": "long text"}, headers=auth(token))).json()
    assert resp == {"summary": "Budget approved.", "key_points": ["Hire two devs", "Launch in Dec"]}
