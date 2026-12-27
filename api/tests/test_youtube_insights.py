from app import storage, youtube_insights


def test_insights_build_daily_history_and_style_profile(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "insights.sqlite3")
    storage.initialize()
    with storage.connect() as db:
        db.executemany("""INSERT INTO youtube_video_snapshots
            (owner_id,video_id,title,published_at,views,likes,comments,observed_at)
            VALUES(?,?,?,?,?,?,?,?)""", [
            ("owner-a","v1","How I Built a Tiny Robot: Full Guide","2026-12-01T00:00:00Z",100,10,2,"2026-12-20T10:00:00Z"),
            ("owner-a","v1","How I Built a Tiny Robot: Full Guide","2026-12-01T00:00:00Z",180,16,4,"2026-12-21T10:00:00Z"),
            ("owner-a","v2","5 Amazing Robot Projects [Beginner]","2026-12-02T00:00:00Z",250,30,5,"2026-12-21T10:00:00Z"),
            ("owner-b","secret","Private channel title","2026-12-01T00:00:00Z",9999,500,50,"2026-12-21T10:00:00Z"),
        ])
    result = youtube_insights.insights("owner-a", 30)
    assert result["tracked_video_count"] == 2
    assert result["sample_count"] == 3
    assert result["daily_series"][-1]["views"] == 430
    assert result["top_videos"][0]["video_id"] == "v2"
    assert result["top_videos"][1]["view_change"] == 80
    assert result["style_profile"]["based_on_top_videos"] == 2
    assert "Private channel title" not in str(result)


def test_insights_clamps_requested_window(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "insights-window.sqlite3")
    storage.initialize()
    result = youtube_insights.insights("owner-a", 500)
    assert result["window_days"] == 90
    assert result["daily_series"] == []

from fastapi.testclient import TestClient
from app.main import app


def test_insights_endpoint_is_authenticated_and_validates_window(monkeypatch):
    monkeypatch.setattr(youtube_insights, "insights", lambda owner, days: {"owner": owner, "window_days": days})
    client = TestClient(app)
    response = client.get("/api/youtube/insights?days=30")
    assert response.status_code == 200
    assert response.json() == {"owner": "test-user", "window_days": 30}
    invalid = client.get("/api/youtube/insights?days=120")
    assert invalid.status_code == 422
