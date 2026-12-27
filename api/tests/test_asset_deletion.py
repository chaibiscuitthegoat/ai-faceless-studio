from fastapi.testclient import TestClient

from app import main as main_module, storage
from app.auth import require_user
from app.main import app


def _create_asset(client, **overrides):
    payload = {
        "name": "Reference image",
        "asset_type": "image",
        "source_url": "https://cdn.example.test/reference.png",
    }
    payload.update(overrides)
    response = client.post("/api/assets", json=payload)
    assert response.status_code == 201
    return response.json()["asset"]


def test_delete_asset_is_owner_scoped_and_removes_external_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-asset.db")
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        asset = _create_asset(client)
    app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
    with TestClient(app) as client:
        assert client.delete(f"/api/assets/{asset['id']}").status_code == 404
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        deleted = client.delete(f"/api/assets/{asset['id']}")
        assert deleted.status_code == 200
        assert deleted.json() == {
            "deleted": True, "asset_id": asset["id"], "stored_file_deleted": False
        }
        assert client.get("/api/assets").json()["assets"] == []
        assert client.delete(f"/api/assets/{asset['id']}").status_code == 404


def test_delete_asset_removes_private_object_before_database_record(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-stored-asset.db")
    monkeypatch.setenv("S3_BUCKET", "studio-private")
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    monkeypatch.setattr(main_module, "uuid4", lambda: "asset-uuid-123")
    with TestClient(app) as client:
        asset_id = "asset-uuid-123"
        key = f"projects/unassigned/images/{asset_id}.png"
        asset = _create_asset(client, source_url=f"s3://studio-private/{key}", metadata={
            "storage_key": key, "durable": True
        })
        calls = []
        monkeypatch.setattr(main_module, "delete_object", lambda object_key: calls.append(object_key))
        response = client.delete(f"/api/assets/{asset['id']}")
        assert response.status_code == 200
        assert response.json()["stored_file_deleted"] is True
        assert calls == [key]
        assert client.get("/api/assets").json()["assets"] == []


def test_delete_asset_rejects_unsafe_storage_key_without_deleting(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-unsafe-asset.db")
    monkeypatch.setenv("S3_BUCKET", "studio-private")
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        asset = _create_asset(client, metadata={
            "storage_key": "projects/unassigned/images/someone-elses-asset.png",
            "durable": True,
        })
        calls = []
        monkeypatch.setattr(main_module, "delete_object", lambda key: calls.append(key))
        response = client.delete(f"/api/assets/{asset['id']}")
        assert response.status_code == 409
        assert calls == []
        assert len(client.get("/api/assets").json()["assets"]) == 1


def test_delete_asset_preserves_record_when_storage_delete_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "delete-storage-failure.db")
    monkeypatch.setenv("S3_BUCKET", "studio-private")
    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    monkeypatch.setattr(main_module, "uuid4", lambda: "asset-uuid-456")
    with TestClient(app) as client:
        asset_id = "asset-uuid-456"
        key = f"projects/unassigned/videos/{asset_id}.mp4"
        asset = _create_asset(client, asset_type="video", source_url=f"s3://studio-private/{key}", metadata={
            "storage_key": key, "durable": True
        })
        def fail_delete(_key):
            raise RuntimeError("storage unavailable")
        monkeypatch.setattr(main_module, "delete_object", fail_delete)
        response = client.delete(f"/api/assets/{asset['id']}")
        assert response.status_code == 502
        assert len(client.get("/api/assets").json()["assets"]) == 1
