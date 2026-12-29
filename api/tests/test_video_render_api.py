from fastapi.testclient import TestClient

from app import storage
from app.main import app


def _seed_project_and_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "render.db")
    storage.initialize()
    project = storage.create_project("project-1", "Demo", "A short film", "2026-12-27T00:00:00Z", "test-user")
    for asset_id, asset_type, key, extension in [
        ("video-1", "video", "projects/project-1/videos/video-1.mp4", "mp4"),
        ("audio-1", "audio", "projects/project-1/audio/audio-1.mp3", "mp3"),
        ("music-1", "audio", "projects/project-1/audio/music-1.mp3", "mp3"),
    ]:
        storage.create_asset({
            "id": asset_id, "project_id": project["id"], "name": asset_id,
            "asset_type": asset_type, "source_url": f"s3://test-bucket/{key}",
            "provider": "test", "prompt": "", "created_at": "2026-12-27T00:00:00Z",
            "metadata": {"storage_key": key, "content_type": "video/mp4" if extension == "mp4" else "audio/mpeg"},
            "owner_id": "test-user",
        })
    return project


def test_project_render_creates_durable_mp4_asset(tmp_path, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    _seed_project_and_assets(tmp_path, monkeypatch)
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": True})
    monkeypatch.setattr("app.main.download_bytes", lambda key, *args: b"source:" + key.encode())
    monkeypatch.setattr("app.main.upload_bytes", lambda key, body, content_type: key)
    monkeypatch.setattr("app.main.create_download_url", lambda key: "https://signed.example/final.mp4")
    monkeypatch.setattr("app.video_render.render_video", lambda clips, ratio, audio, subtitles=None, music=None: b"rendered-mp4")
    monkeypatch.setattr("app.video_render.validate_rendered_mp4", lambda data, expected_scenes: {"status": "passed", "scene_count": expected_scenes})

    with TestClient(app) as client:
        response = client.post("/api/projects/project-1/render", json={
            "asset_ids": ["video-1"], "audio_asset_id": "audio-1", "ratio": "1280:720"
        })
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    assert data["format"] == "mp4"
    assert data["download_url"] == "https://signed.example/final.mp4"
    assert data["asset"]["metadata"]["rendered"] is True
    assert data["asset"]["metadata"]["source_asset_ids"] == ["video-1"]


def test_project_render_rejects_foreign_or_external_assets(tmp_path, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    _seed_project_and_assets(tmp_path, monkeypatch)
    storage.create_asset({
        "id": "external-video", "project_id": "project-1", "name": "External",
        "asset_type": "video", "source_url": "https://temporary.example/video.mp4",
        "provider": "external", "prompt": "", "created_at": "2026-12-27T00:00:00Z",
        "metadata": {}, "owner_id": "test-user",
    })
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": True})
    with TestClient(app) as client:
        response = client.post("/api/projects/project-1/render", json={"asset_ids": ["external-video"]})
        foreign_project = client.post("/api/projects/not-owned/render", json={"asset_ids": ["video-1"]})
    assert response.status_code == 409
    assert foreign_project.status_code == 404


def test_project_render_requires_private_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    _seed_project_and_assets(tmp_path, monkeypatch)
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": False})
    with TestClient(app) as client:
        response = client.post("/api/projects/project-1/render", json={"asset_ids": ["video-1"]})
    assert response.status_code == 503


def test_project_render_accepts_owner_scoped_background_music(tmp_path, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    _seed_project_and_assets(tmp_path, monkeypatch)
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": True})
    monkeypatch.setattr("app.main.download_bytes", lambda key, *args: b"source:" + key.encode())
    monkeypatch.setattr("app.main.upload_bytes", lambda key, body, content_type: key)
    monkeypatch.setattr("app.main.create_download_url", lambda key: "https://signed.example/final.mp4")
    calls = []
    monkeypatch.setattr("app.video_render.render_video", lambda clips, ratio, audio, subtitles=None, music=None: calls.append((audio, music)) or b"rendered-mp4")
    monkeypatch.setattr("app.video_render.validate_rendered_mp4", lambda data, expected_scenes: {"status": "passed", "scene_count": expected_scenes})

    with TestClient(app) as client:
        response = client.post("/api/projects/project-1/render", json={
            "asset_ids": ["video-1"], "music_asset_id": "music-1", "ratio": "1280:720"
        })
    assert response.status_code == 200
    assert calls and calls[0][1].startswith(b"source:projects/project-1/audio/music-1.mp3")


def test_project_render_rejects_unarchived_background_music(tmp_path, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    _seed_project_and_assets(tmp_path, monkeypatch)
    storage.create_asset({
        "id": "external-audio", "project_id": "project-1", "name": "External audio",
        "asset_type": "audio", "source_url": "https://temporary.example/music.mp3",
        "provider": "external", "prompt": "", "created_at": "2026-12-27T00:00:00Z",
        "metadata": {}, "owner_id": "test-user",
    })
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": True})
    with TestClient(app) as client:
        response = client.post("/api/projects/project-1/render", json={
            "asset_ids": ["video-1"], "music_asset_id": "external-audio"
        })
    assert response.status_code == 409
