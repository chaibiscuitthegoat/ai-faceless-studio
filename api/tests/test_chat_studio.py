from fastapi.testclient import TestClient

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
