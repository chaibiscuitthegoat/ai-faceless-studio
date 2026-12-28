import asyncio

from fastapi.testclient import TestClient

from app import storage, youtube_content
from app.main import app


def test_content_performance_maps_video_metrics_and_owner_titles(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "content.sqlite3")
    storage.initialize()
    with storage.connect() as db:
        db.executemany(
            """INSERT INTO youtube_video_snapshots
               (owner_id,video_id,title,published_at,views,likes,comments,observed_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            [
                ("owner-a", "video-a", "My best tutorial", "2026-12-01", 10, 2, 1, "2026-12-20T00:00:00Z"),
                ("owner-b", "video-a", "Other owner's private title", "2026-12-01", 20, 3, 1, "2026-12-21T00:00:00Z"),
            ],
        )

    async def fake_refresh(owner):
        assert owner == "owner-a"
        return "access-token", {"channel_id": "channel-a"}

    async def fake_report(token, params):
        assert token == "access-token"
        assert params["dimensions"] == "video"
        assert params["sort"] == "-views"
        return {
            "columnHeaders": [{"name": name} for name in (
                "video", "views", "estimatedMinutesWatched", "averageViewDuration",
                "averageViewPercentage", "subscribersGained", "likes", "comments", "shares"
            )],
            "rows": [["video-a", 100, 240, 144, 52.5, 3, 12, 4, 2]],
        }

    monkeypatch.setattr(youtube_content.youtube, "_refresh", fake_refresh)
    monkeypatch.setattr(youtube_content, "_fetch_report", fake_report)
    result = asyncio.run(youtube_content.content_performance("owner-a", 28, 20))
    assert result["available"] is True
    assert result["videos"][0]["title"] == "My best tutorial"
    assert result["videos"][0]["views"] == 100
    assert result["videos"][0]["watch_minutes"] == 240
    assert result["videos"][0]["average_view_percentage"] == 52.5
    assert result["videos"][0]["engagement_per_view_percent"] == 18
    assert "Other owner's private title" not in str(result)


def test_content_performance_clamps_internal_window_and_limit(monkeypatch):
    async def fake_refresh(owner):
        return "token", {"channel_id": "channel-a"}

    captured = {}

    async def fake_report(token, params):
        captured.update(params)
        return {"columnHeaders": [], "rows": []}

    monkeypatch.setattr(youtube_content.youtube, "_refresh", fake_refresh)
    monkeypatch.setattr(youtube_content, "_fetch_report", fake_report)
    result = asyncio.run(youtube_content.content_performance("owner-a", 999, 999))
    assert result["window_days"] == 90
    assert captured["maxResults"] == 50


def test_content_performance_endpoint_is_authenticated_and_validates(monkeypatch):
    calls = []

    async def fake(owner, days, limit):
        calls.append((owner, days, limit))
        return {"available": True, "sample_size": 0}

    monkeypatch.setattr(youtube_content, "content_performance", fake)
    client = TestClient(app)
    response = client.get("/api/youtube/content-performance?days=28&limit=15")
    assert response.status_code == 200
    assert response.json() == {"available": True, "sample_size": 0}
    assert calls == [("test-user", 28, 15)]
    assert client.get("/api/youtube/content-performance?days=6").status_code == 422
    assert client.get("/api/youtube/content-performance?limit=51").status_code == 422
