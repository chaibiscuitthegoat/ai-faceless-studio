import asyncio\n\nfrom fastapi.testclient import TestClient\n\nfrom app import chat_studio

from app import storage
from app.main import app


def test_chat_conversations_persist_messages_and_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "chat-test.db")
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    with TestClient(app) as client:
        created = client.post("/api/chat/conversations", json={"title": "New conversation"})
        assert created.status_code == 201
        conversation_id = created.json()["conversation"]["id"]

        sent = client.post(
            f"/api/chat/conversations/{conversation_id}/messages",
            json={"content": "Help me plan a Roblox adventure game."},
        )
        assert sent.status_code == 200
        assert sent.json()["message"]["role"] == "assistant"
        assert sent.json()["provider"] == "starter-chat"

        detail = client.get(f"/api/chat/conversations/{conversation_id}")
        assert detail.status_code == 200
        assert [message["role"] for message in detail.json()["messages"]] == ["user", "assistant"]

        listed = client.get("/api/chat/conversations")
        assert listed.status_code == 200
        assert listed.json()["conversations"][0]["title"] == "Help me plan a Roblox adventure game."

        deleted = client.delete(f"/api/chat/conversations/{conversation_id}")
        assert deleted.status_code == 200
        assert client.get(f"/api/chat/conversations/{conversation_id}").status_code == 404


def test_chat_conversation_is_private_to_owner(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "chat-owner-test.db")
    from app.auth import require_user

    with TestClient(app) as client:
        app.dependency_overrides[require_user] = lambda: {"sub": "owner-a"}
        created = client.post("/api/chat/conversations", json={"title": "Private"})
        conversation_id = created.json()["conversation"]["id"]

        app.dependency_overrides[require_user] = lambda: {"sub": "owner-b"}
        assert client.get(f"/api/chat/conversations/{conversation_id}").status_code == 404
        assert client.delete(f"/api/chat/conversations/{conversation_id}").status_code == 404
        app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}



def test_chat_setup_mode_is_explicit_and_does_not_echo_user_message(monkeypatch):
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    answer, provider = asyncio.run(chat_studio.reply([{"role": "user", "content": "private draft"}]))
    assert provider == "starter-chat"
    assert "not configured yet" in answer
    assert "private draft" not in answer
    assert chat_studio.provider_status()["configured"] is False


def test_chat_provider_status_never_exposes_credentials(monkeypatch):
    monkeypatch.setenv("AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("AI_API_KEY", "do-not-return-this")
    monkeypatch.setenv("AI_MODEL", "creative-model")
    status = chat_studio.provider_status()
    assert status == {
        "configured": True,
        "provider": "OpenAI-compatible",
        "model": "creative-model",
        "mode": "provider",
    }
    assert "do-not-return-this" not in str(status)


def test_chat_provider_receives_system_prompt_and_recent_context(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "A useful creative answer."}}]}

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers, json):
            captured.update({"url": url, "headers": headers, "payload": json})
            return FakeResponse()

    monkeypatch.setenv("AI_BASE_URL", "https://provider.example/v1/")
    monkeypatch.setenv("AI_API_KEY", "test-secret")
    monkeypatch.setenv("AI_MODEL", "creative-model")
    monkeypatch.setattr(chat_studio.httpx, "AsyncClient", FakeClient)
    messages = [
        {"role": "user", "content": f"message-{index}"}
        for index in range(25)
    ]
    answer, provider = asyncio.run(chat_studio.reply(messages))
    assert answer == "A useful creative answer."
    assert provider == "creative-model"
    assert captured["url"] == "https://provider.example/v1/chat/completions"
    sent = captured["payload"]["messages"]
    assert sent[0]["role"] == "system"
    assert len(sent) == 21
    assert sent[1]["content"] == "message-5"
    assert sent[-1]["content"] == "message-24"
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
