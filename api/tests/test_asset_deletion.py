from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app import main as main_module, storage
from app.auth import require_user
from app.main import app


def _stored_asset(asset_id: str, key: str):
    storage.initialize()
    return storage.create_asset({
        "id": asset_id,
        "project_id": None,
        "name": "Stored media",
        "asset_type": "video" if key.endswith(".mp4") else "image",
        "source_url": f"s3://studio-private/{key}",
        "provider": "test",
        "prompt": "",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "metadata": {"storage_key": key, "durable": True},
        "owner_id": "alice",
    })


def test_delete_asset_is_owner_scoped_and_removes_external_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-asset.db")
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        created = client.post("/api/assets", json={
            "name": "Reference image", "asset_type": "image",
            "source_url": "https://cdn.example.test/reference.png",
        })
        asset_id = created.json()["asset"]["id"]
    app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
    with TestClient(app) as client:
        assert client.delete(f"/api/assets/{asset_id}").status_code == 404
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        deleted = client.delete(f"/api/assets/{asset_id}")
        assert deleted.status_code == 200
        assert deleted.json() == {
            "deleted": True, "asset_id": asset_id, "stored_file_deleted": False
        }
        assert client.get("/api/assets").json()["assets"] == []
        assert client.delete(f"/api/assets/{asset_id}").status_code == 404


def test_delete_asset_removes_private_object_before_database_record(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-stored-asset.db")
    monkeypatch.setenv("S3_BUCKET", "studio-private")
    key = "projects/unassigned/images/asset-uuid-123.png"
    asset = _stored_asset("asset-uuid-123", key)
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    calls = []
    monkeypatch.setattr(main_module, "delete_object", lambda object_key: calls.append(object_key))
    with TestClient(app) as client:
        response = client.delete(f"/api/assets/{asset['id']}")
        assert response.status_code == 200
        assert response.json()["stored_file_deleted"] is True
        assert calls == [key]
        assert client.get("/api/assets").json()["assets"] == []


def test_delete_asset_rejects_unsafe_storage_key_without_deleting(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-unsafe-asset.db")
    monkeypatch.setenv("S3_BUCKET", "studio-private")
    asset = _stored_asset(
        "asset-uuid-789",
        "projects/unassigned/images/someone-elses-asset.png",
    )
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    calls = []
    monkeypatch.setattr(main_module, "delete_object", lambda key: calls.append(key))
    with TestClient(app) as client:
        response = client.delete(f"/api/assets/{asset['id']}")
        assert response.status_code == 409
        assert calls == []
        assert len(client.get("/api/assets").json()["assets"]) == 1


def test_delete_asset_preserves_record_when_storage_delete_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-storage-failure.db")
    monkeypatch.setenv("S3_BUCKET", "studio-private")
    key = "projects/unassigned/videos/asset-uuid-456.mp4"
    asset = _stored_asset("asset-uuid-456", key)
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    def fail_delete(_key):
        raise RuntimeError("storage unavailable")
    monkeypatch.setattr(main_module, "delete_object", fail_delete)
    with TestClient(app) as client:
        response = client.delete(f"/api/assets/{asset['id']}")
        assert response.status_code == 502
        assert len(client.get("/api/assets").json()["assets"]) == 1
