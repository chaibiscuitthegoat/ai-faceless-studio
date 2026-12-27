from fastapi.testclient import TestClient

from app import storage
from app.auth import require_user
from app.main import app


def test_asset_folders_tags_favorites_bulk_and_safe_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "asset-folders.db")
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        folder_response = client.post("/api/asset-folders", json={"name": "Campaign assets"})
        assert folder_response.status_code == 201
        folder = folder_response.json()["folder"]
        created = client.post("/api/assets", json={
            "name": "Hero frame", "asset_type": "image",
            "source_url": "https://example.com/hero.png",
            "folder_id": folder["id"], "metadata": {"size_bytes": 1024},
        })
        assert created.status_code == 201
        asset = created.json()["asset"]
        assert asset["folder_id"] == folder["id"]
        assert asset["tags"] == []
        assert asset["is_favorite"] is False

        patched = client.patch(f"/api/assets/{asset['id']}", json={
            "tags": ["Campaign", "Hero", "campaign"], "is_favorite": True,
        })
        assert patched.status_code == 200
        assert patched.json()["asset"]["tags"] == ["campaign", "hero"]
        assert patched.json()["asset"]["is_favorite"] is True

        second = client.post("/api/assets", json={
            "name": "Second frame", "asset_type": "image",
            "source_url": "https://example.com/second.png",
        }).json()["asset"]
        bulk = client.patch("/api/assets/bulk-update", json={
            "asset_ids": [asset["id"], second["id"]], "folder_id": folder["id"],
        })
        assert bulk.status_code == 200
        assert bulk.json()["updated_count"] == 2

        listed_folders = client.get("/api/asset-folders").json()["folders"]
        assert listed_folders[0]["asset_count"] == 2
        stats = client.get("/api/assets/stats").json()
        assert stats["total_assets"] == 2
        assert stats["estimated_bytes"] == 1024
        assert stats["by_type"]["image"] == 2

        deleted = client.delete(f"/api/asset-folders/{folder['id']}")
        assert deleted.status_code == 200
        assert deleted.json()["assets_preserved"] is True
        remaining = client.get("/api/assets").json()["assets"]
        assert len(remaining) == 2
        assert all(item["folder_id"] is None for item in remaining)


def test_asset_folders_are_private_and_cross_owner_assignment_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "asset-folder-ownership.db")
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        folder = client.post("/api/asset-folders", json={"name": "Private"}).json()["folder"]
        asset = client.post("/api/assets", json={
            "name": "Private image", "asset_type": "image",
            "source_url": "https://example.com/private.png",
        }).json()["asset"]

        app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
        assert client.get("/api/asset-folders").json()["folders"] == []
        assert client.patch(f"/api/asset-folders/{folder['id']}", json={"name": "Stolen"}).status_code == 404
        assert client.delete(f"/api/asset-folders/{folder['id']}").status_code == 404
        assert client.patch(f"/api/assets/{asset['id']}", json={"folder_id": folder["id"]}).status_code == 404
        assert client.post("/api/assets", json={
            "name": "Cross-owner assignment", "asset_type": "image",
            "source_url": "https://example.com/other.png", "folder_id": folder["id"],
        }).status_code == 404
    app.dependency_overrides.pop(require_user, None)


def test_folder_name_validation_and_duplicate_name(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "asset-folder-names.db")
    with TestClient(app) as client:
        assert client.post("/api/asset-folders", json={"name": "   "}).status_code == 422
        assert client.post("/api/asset-folders", json={"name": "Research"}).status_code == 201
        assert client.post("/api/asset-folders", json={"name": "Research"}).status_code == 409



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
