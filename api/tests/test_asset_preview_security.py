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
    from app.auth import require_user
    from app import main

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "private-render-download.db")
    monkeypatch.setenv("S3_BUCKET", "private-media")
    monkeypatch.setattr(main, "create_download_url", lambda key, *args: f"https://signed.example.test/{key}")
    app_user = {"sub": "render-owner"}
    from app.main import app
    app.dependency_overrides[require_user] = lambda: app_user
    try:
        with TestClient(app) as client:
            project = client.post("/api/projects", json={"brief": "A private rendered video project"})
            assert project.status_code == 201
            project_id = project.json()["project"]["id"]
            asset_id = "render-export-123"
            key = f"projects/{project_id}/renders/{asset_id}.mp4"
            created = client.post("/api/assets", json={
                "name": "Auto Studio final export", "asset_type": "video",
                "source_url": f"s3://private-media/{key}", "project_id": project_id,
                "provider": "auto-studio-render",
                "metadata": {"storage_key": key, "content_type": "video/mp4", "durable": True},
            })
            assert created.status_code == 201
            assert created.json()["asset"]["id"] == asset_id
            preview = client.get(f"/api/assets/{asset_id}/preview")
            assert preview.status_code == 200
            assert preview.json() == {"url": f"https://signed.example.test/{key}", "expires_in": 300}
            download = client.get(f"/api/assets/{asset_id}/download", follow_redirects=False)
            assert download.status_code == 307
            assert download.headers["location"] == f"https://signed.example.test/{key}"
    finally:
        app.dependency_overrides.pop(require_user, None)
