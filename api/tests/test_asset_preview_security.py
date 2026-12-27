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
