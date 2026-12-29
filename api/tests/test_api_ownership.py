from fastapi.testclient import TestClient

from app.auth import require_user
from app.main import app


def test_saved_work_routes_require_bearer_identity():
    app.dependency_overrides.pop(require_user, None)
    with TestClient(app) as client:
        assert client.get("/api/projects").status_code == 401
        assert client.get("/api/assets").status_code == 401
        assert client.post("/api/projects", json={"brief": "A private project brief"}).status_code == 401


def test_project_and_asset_routes_enforce_account_ownership(tmp_path, monkeypatch):
    from app import storage
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "api-ownership.db")

    app.dependency_overrides[require_user] = lambda: {"sub": "alice"}
    with TestClient(app) as client:
        created = client.post("/api/projects", json={"brief": "Alice private project"})
        assert created.status_code == 201
        project_id = created.json()["project"]["id"]
        asset_response = client.post("/api/assets", json={
            "name": "Alice image", "asset_type": "image",
            "source_url": "https://cdn.example.test/alice.png",
            "project_id": project_id,
        })
        assert asset_response.status_code == 201
        asset_id = asset_response.json()["asset"]["id"]

    app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
    with TestClient(app) as client:
        assert client.get("/api/projects").json()["projects"] == []
        assert client.get(f"/api/projects/{project_id}").status_code == 404
        assert client.get("/api/assets").json()["assets"] == []
        assert client.get(f"/api/assets/{asset_id}/preview").status_code == 404
        assert client.get(f"/api/assets/{asset_id}/download").status_code == 404
        assert client.patch(f"/api/assets/{asset_id}", json={"name": "Stolen"}).status_code == 404
        cross_link = client.post("/api/assets", json={
            "name": "Cross-account link", "asset_type": "image",
            "source_url": "https://cdn.example.test/other.png",
            "project_id": project_id,
        })
        assert cross_link.status_code == 404
