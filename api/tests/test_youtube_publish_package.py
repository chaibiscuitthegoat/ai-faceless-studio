from fastapi.testclient import TestClient

from app import main


def test_youtube_publish_package_is_prepared_without_upload(monkeypatch):
    video = {"id": "final-1", "asset_type": "video", "project_id": "project-1",
             "source_url": "s3://private-bucket/projects/project-1/renders/final.mp4",
             "metadata": {"storage_key": "projects/project-1/renders/final.mp4"}}
    monkeypatch.setenv("S3_BUCKET", "private-bucket")
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "get_asset", lambda asset_id, owner: video if asset_id == "final-1" else None)
    monkeypatch.setattr(main, "create_download_url", lambda key: "https://storage.example/signed-final.mp4")
    monkeypatch.setattr(main.youtube, "status", lambda owner: {"connected": True})
    response = TestClient(main.app).post("/api/youtube/publish-package", json={
        "video_asset_id": "final-1", "title": "A finished original video",
        "description": "Description", "tags": ["animation", "story"],
        "privacy_status": "private"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["upload_enabled"] is False
    assert data["published"] is False
    assert data["package"]["title"] == "A finished original video"
    assert data["package"]["tags"] == ["animation", "story"]
    assert "read-only" in data["blocked_reason"]


def test_youtube_publish_package_rejects_non_final_video_asset(monkeypatch):
    monkeypatch.setattr(main, "get_asset", lambda asset_id, owner: {
        "id": asset_id, "asset_type": "video", "project_id": "project-1",
        "source_url": "https://temporary.example/clip.mp4", "metadata": {}
    })
    response = TestClient(main.app).post("/api/youtube/publish-package", json={
        "video_asset_id": "temporary-clip", "title": "Test"
    })
    assert response.status_code == 409
