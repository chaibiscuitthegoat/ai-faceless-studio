from fastapi.testclient import TestClient

from app import storage
from app.main import app


def test_preview_and_download_reject_forged_private_storage_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "forged-preview.db")
    monkeypatch.setenv("S3_BUCKET", "private-media")
    with TestClient(app) as client:
        created = client.post("/api/assets", json={
            "name": "Forged metadata", "asset_type": "image",
            "source_url": "https://example.com/placeholder.png",
            "metadata": {"storage_key": "projects/unassigned/images/another-users-file.png"},
        })
        assert created.status_code == 201
        asset_id = created.json()["asset"]["id"]
        assert client.get(f"/api/assets/{asset_id}/preview").status_code == 409
        assert client.get(f"/api/assets/{asset_id}/download").status_code == 409

def test_private_render_asset_preview_and_download_are_available(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from app.auth import require_user
    from app import main

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "private-render-download.db")
    monkeypatch.setenv("S3_BUCKET", "private-media")
    monkeypatch.setattr(main, "create_download_url", lambda key, *args: f"https://signed.example.test/{key}")
    owner_id = "render-owner"
    now = datetime.now(timezone.utc).isoformat()
    storage.initialize()
    storage.create_project("project-render", "Rendered video", "A private rendered video project", now, owner_id)
    asset_id = "render-export-123"
    key = f"projects/project-render/renders/{asset_id}.mp4"
    storage.create_asset({
        "id": asset_id, "project_id": "project-render", "owner_id": owner_id,
        "name": "Auto Studio final export", "asset_type": "video",
        "source_url": f"s3://private-media/{key}", "provider": "auto-studio-render",
        "prompt": "", "created_at": now,
        "metadata": {"storage_key": key, "content_type": "video/mp4", "durable": True},
    })
    from app.main import app
    app.dependency_overrides[require_user] = lambda: {"sub": owner_id}
    try:
        with TestClient(app) as client:
            preview = client.get(f"/api/assets/{asset_id}/preview")
            assert preview.status_code == 200
            assert preview.json() == {"url": f"https://signed.example.test/{key}", "expires_in": 300}
            download = client.get(f"/api/assets/{asset_id}/download", follow_redirects=False)
            assert download.status_code == 307
            assert download.headers["location"] == f"https://signed.example.test/{key}"
    finally:
        app.dependency_overrides.pop(require_user, None)



def test_external_asset_download_rejects_cleartext_http(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "http-external-asset.db")
    with TestClient(app) as client:
        created = client.post("/api/assets", json={
            "name": "Insecure external asset", "asset_type": "image",
            "source_url": "http://example.com/image.png",
        })
        assert created.status_code == 201
        asset_id = created.json()["asset"]["id"]
        assert client.get(f"/api/assets/{asset_id}/preview").status_code == 404
        assert client.get(f"/api/assets/{asset_id}/download", follow_redirects=False).status_code == 404



def test_private_audio_asset_preview_and_download_are_supported(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from app.auth import require_user
    from app import main

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "private-audio-download.db")
    monkeypatch.setenv("S3_BUCKET", "private-media")
    monkeypatch.setattr(main, "create_download_url", lambda key, *args: f"https://signed.example.test/{key}")
    owner_id = "audio-owner"
    now = datetime.now(timezone.utc).isoformat()
    storage.initialize()
    asset_id = "private-audio-123"
    key = f"projects/unassigned/audio/{asset_id}.mp3"
    storage.create_asset({
        "id": asset_id, "project_id": None, "owner_id": owner_id,
        "name": "Private narration", "asset_type": "audio",
        "source_url": f"s3://private-media/{key}", "provider": "test",
        "prompt": "", "created_at": now,
        "metadata": {"storage_key": key, "content_type": "audio/mpeg", "durable": True},
    })
    app.dependency_overrides[require_user] = lambda: {"sub": owner_id}
    try:
        with TestClient(app) as client:
            preview = client.get(f"/api/assets/{asset_id}/preview")
            assert preview.status_code == 200
            assert preview.json() == {"url": f"https://signed.example.test/{key}", "expires_in": 300}
            download = client.get(f"/api/assets/{asset_id}/download", follow_redirects=False)
            assert download.status_code == 307
            assert download.headers["location"] == f"https://signed.example.test/{key}"
    finally:
        app.dependency_overrides.pop(require_user, None)


def test_private_asset_key_must_match_its_project(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from app.auth import require_user

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "wrong-project-key.db")
    monkeypatch.setenv("S3_BUCKET", "private-media")
    owner_id = "project-owner"
    now = datetime.now(timezone.utc).isoformat()
    storage.initialize()
    storage.create_project("project-owned", "Owned project", "Private", now, owner_id)
    asset_id = "wrong-project-asset"
    key = f"projects/another-project/images/{asset_id}.png"
    storage.create_asset({
        "id": asset_id, "project_id": "project-owned", "owner_id": owner_id,
        "name": "Mismatched private asset", "asset_type": "image",
        "source_url": f"s3://private-media/{key}", "provider": "test",
        "prompt": "", "created_at": now,
        "metadata": {"storage_key": key, "content_type": "image/png", "durable": True},
    })
    app.dependency_overrides[require_user] = lambda: {"sub": owner_id}
    try:
        with TestClient(app) as client:
            assert client.get(f"/api/assets/{asset_id}/preview").status_code == 409
            assert client.get(f"/api/assets/{asset_id}/download").status_code == 409
    finally:
        app.dependency_overrides.pop(require_user, None)



def test_private_render_documents_can_be_downloaded(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from app.auth import require_user
    from app import main

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "private-render-document.db")
    monkeypatch.setenv("S3_BUCKET", "private-media")
    monkeypatch.setattr(main, "create_download_url", lambda key, *args: f"https://signed.example.test/{key}")
    owner_id = "document-owner"
    now = datetime.now(timezone.utc).isoformat()
    storage.initialize()
    storage.create_project("document-project", "Project", "Private", now, owner_id)
    asset_id = "sound-design-doc"
    key = f"projects/document-project/renders/{asset_id}.sound-design.json"
    storage.create_asset({
        "id": asset_id, "project_id": "document-project", "owner_id": owner_id,
        "name": "Sound design cues", "asset_type": "document",
        "source_url": f"s3://private-media/{key}", "provider": "test",
        "prompt": "", "created_at": now,
        "metadata": {"storage_key": key, "content_type": "application/json", "durable": True},
    })
    app.dependency_overrides[require_user] = lambda: {"sub": owner_id}
    try:
        with TestClient(app) as client:
            response = client.get(f"/api/assets/{asset_id}/download", follow_redirects=False)
            assert response.status_code == 307
            assert response.headers["location"] == f"https://signed.example.test/{key}"
    finally:
        app.dependency_overrides.pop(require_user, None)
