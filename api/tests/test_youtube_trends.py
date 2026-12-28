import asyncio
from datetime import datetime, timezone, timedelta

from fastapi.testclient import TestClient

from app import youtube_integration as youtube
from app.main import app


class FakeResponse:
    def __init__(self, data):
        self.data = data
    def raise_for_status(self):
        return None
    def json(self):
        return self.data


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.calls = []
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        return None
    async def get(self, url, params=None, **kwargs):
        self.calls.append((url, params))
        if url.endswith("/search"):
            published = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat().replace("+00:00", "Z")
            return FakeResponse({"items":[
                {"id":{"videoId":"fast"},"snippet":{"title":"Fast topic","channelTitle":"Channel A","publishedAt":published}},
                {"id":{"videoId":"slow"},"snippet":{"title":"Slow topic","channelTitle":"Channel B","publishedAt":published}},
            ]})
        return FakeResponse({"items":[
            {"id":"fast","statistics":{"viewCount":"5000","likeCount":"100","commentCount":"20"}},
            {"id":"slow","statistics":{"viewCount":"1000","likeCount":"50","commentCount":"5"}},
        ]})


def test_trends_rank_by_views_per_day_and_include_caveat(monkeypatch):
    monkeypatch.setenv("YOUTUBE_DATA_API_KEY", "test-key")
    monkeypatch.setattr(youtube.httpx, "AsyncClient", FakeClient)
    result = asyncio.run(youtube.trends("animation", "IN"))
    assert result["videos"][0]["id"] == "fast"
    assert result["videos"][0]["views_per_day"] > result["videos"][1]["views_per_day"]
    assert result["signals"]["sample_size"] == 2
    assert "not a complete category census" in result["signals"]["caveat"]


def test_trend_brief_is_authenticated_and_returns_originality_note(monkeypatch):
    async def fake_trends(query, region):
        assert query == "storytelling"
        assert region == "IN"
        return {"videos":[{"id":"sample","title":"Evidence title","views_per_day":50}]}

    async def fake_chat(messages):
        assert "Do not copy titles" in messages[0]["content"]
        return "Five fresh concepts.", "test-model"

    monkeypatch.setattr("app.main.youtube.trends", fake_trends)
    monkeypatch.setattr("app.main.chat_reply", fake_chat)
    client = TestClient(app)
    response = client.post("/api/youtube/trend-brief", json={"query":"storytelling","region":"IN"})
    assert response.status_code == 200
    assert response.json()["brief"] == "Five fresh concepts."
    assert response.json()["concept_count"] == 5
    assert "newly written" in response.json()["originality"]
