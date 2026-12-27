from fastapi.testclient import TestClient

from app import storage
from app.auth import require_user
from app.main import app


def test_project_update_and_delete_are_owner_scoped_and_preserve_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "project-management.db")
    storage.initialize()

    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        created = client.post("/api/projects", json={
            "name": "First project",
            "brief": "A private creative project",
        })
        assert created.status_code == 201
        project_id = created.json()["project"]["id"]

        asset = client.post("/api/assets", json={
            "name": "Saved reference",
            "asset_type": "image",
            "source_url": "https://cdn.example.test/reference.png",
            "project_id": project_id,
        })
        assert asset.status_code == 201
        asset_id = asset.json()["asset"]["id"]

        updated = client.patch(f"/api/projects/{project_id}", json={
            "name": "Renamed project",
            "brief": "An updated creative brief",
        })
        assert updated.status_code == 200
        assert updated.json()["project"]["name"] == "Renamed project"

    app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
    with TestClient(app) as client:
        assert client.patch(f"/api/projects/{project_id}", json={"name": "Hijacked"}).status_code == 404
        assert client.delete(f"/api/projects/{project_id}").status_code == 404

    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        deleted = client.delete(f"/api/projects/{project_id}")
        assert deleted.status_code == 200
        assert deleted.json()["assets_preserved"] is True
        assert client.get(f"/api/projects/{project_id}").status_code == 404
        assets = client.get("/api/assets").json()["assets"]
        assert len(assets) == 1
        assert assets[0]["id"] == asset_id
        assert assets[0]["project_id"] is None
