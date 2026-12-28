from app import storage, youtube_brain


def test_channel_brain_is_unavailable_without_connected_channel(monkeypatch):
    monkeypatch.setattr(youtube_brain.youtube_integration, "status", lambda owner: {"connected": False})
    assert youtube_brain.build_context("owner-a") is None


def test_channel_brain_builds_private_recommendations_from_owner_snapshots(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "brain.sqlite3")
    storage.initialize()
    monkeypatch.setattr(youtube_brain.youtube_integration, "status", lambda owner: {"connected": True})
    with storage.connect() as db:
        db.executemany("""INSERT INTO youtube_video_snapshots
            (owner_id,video_id,title,published_at,views,likes,comments,observed_at)
            VALUES(?,?,?,?,?,?,?,?)""", [
            ("owner-a","v1","How to Build Tiny Robots","2026-12-01T00:00:00Z",100,10,2,"2026-12-20T10:00:00Z"),
            ("owner-a","v1","How to Build Tiny Robots","2026-12-01T00:00:00Z",180,16,4,"2026-12-21T10:00:00Z"),
            ("owner-b","private","Private video title","2026-12-01T00:00:00Z",999,99,9,"2026-12-21T10:00:00Z"),
        ])
    context = youtube_brain.build_context("owner-a")
    assert context["ready"] is True
    assert context["tracked_video_count"] == 1
    assert "How to Build Tiny Robots" in str(context)
    assert "Private video title" not in str(context)
    prompt = youtube_brain.prompt_context(context)
    assert "Use patterns as hypotheses" in prompt
    assert "Private video title" not in prompt


def test_channel_brain_prompts_nothing_without_enough_history():
    assert youtube_brain.prompt_context({"ready": False}) == ""

from fastapi.testclient import TestClient
from app.main import app


def test_channel_brain_endpoint_is_authenticated_and_owner_scoped(monkeypatch):
    seen = []
    monkeypatch.setattr(youtube_brain, "build_context", lambda owner: seen.append(owner) or {"ready": True})
    response = TestClient(app).get("/api/youtube/brain")
    assert response.status_code == 200
    assert response.json() == {"ready": True}
    assert seen == ["test-user"]
