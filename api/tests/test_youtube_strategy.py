import asyncio

from fastapi.testclient import TestClient

from app import main, youtube_brain


def test_unified_youtube_strategy_uses_private_context_and_public_trends(monkeypatch):
    async def fake_context(owner_id):
        assert owner_id == "test-user"
        return {
            "connected": True, "ready": True, "tracked_video_count": 8,
            "performance_sample_count": 5, "style_profile": {},
            "retention_leaders": [{"title": "Private internal title", "average_view_percentage": 72}],
            "retention_laggards": [], "performance_note": "descriptive signals only"
        }

    async def fake_trends(query, region):
        assert query == "animation storytelling"
        assert region == "IN"
        return {"videos": [{"title": "Public trend example", "views_per_day": 100}]}

    async def fake_reply(messages):
        prompt = messages[0]["content"]
        assert "Private internal title" in prompt
        assert "Public trend example" in prompt
        assert "never reveal private analytics" in prompt
        return "A channel strategy and production brief.", "test-provider"

    monkeypatch.setattr(youtube_brain, "build_feedback_context", fake_context)
    monkeypatch.setattr(main.youtube, "trends", fake_trends)
    monkeypatch.setattr(main, "chat_reply", fake_reply)

    response = TestClient(main.app).post(
        "/api/youtube/strategy",
        json={"topic": "animation storytelling", "region": "IN"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["strategy"] == "A channel strategy and production brief."
    assert data["channel_feedback_used"] is True
    assert data["tracked_video_count"] == 8
    assert data["retention_sample_count"] == 5
    assert data["trend_sample_count"] == 1
    assert "not included in public-facing copy" in data["privacy"]


def test_unified_youtube_strategy_requires_connected_channel(monkeypatch):
    async def no_context(owner_id):
        return None

    monkeypatch.setattr(youtube_brain, "build_feedback_context", no_context)
    response = TestClient(main.app).post("/api/youtube/strategy", json={})
    assert response.status_code == 409
