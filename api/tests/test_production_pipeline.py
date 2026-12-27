from fastapi.testclient import TestClient

from app import storage
from app.auth import require_user
from app.main import app


def test_production_board_persists_timeline_and_links_owned_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "production.db")
    storage.initialize()
    with TestClient(app) as client:
        project = client.post("/api/projects", json={
            "name": "Launch film", "brief": "A short launch film project"
        }).json()["project"]
        asset = client.post("/api/assets", json={
            "name": "Opening frame", "asset_type": "image",
            "source_url": "https://cdn.example.test/frame.png",
            "project_id": project["id"],
        }).json()["asset"]
        payload = {
            "title": "Launch film production",
            "status": "in-production",
            "notes": "Review narration before final export.",
            "items": [{
                "id": "scene-1", "scene_number": 1, "title": "Opening",
                "description": "Introduce the world.", "duration_seconds": 12,
                "transition": "fade", "status": "in-progress",
                "asset_ids": [asset["id"]], "narration": "A new story begins."
            }]
        }
        saved = client.put(f"/api/projects/{project['id']}/production", json=payload)
        assert saved.status_code == 200
        board = saved.json()["board"]
        assert board["items"][0]["asset_ids"] == [asset["id"]]
        loaded = client.get(f"/api/projects/{project['id']}/production")
        assert loaded.status_code == 200
        assert loaded.json()["board"]["title"] == "Launch film production"


def test_production_board_rejects_foreign_assets_and_foreign_projects(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "production-ownership.db")
    storage.initialize()
    with TestClient(app) as client:
        project = client.post("/api/projects", json={
            "name": "Private project", "brief": "Private production brief"
        }).json()["project"]
        app.dependency_overrides[require_user] = lambda: {"sub": "other-owner"}
        asset = client.post("/api/assets", json={
            "name": "Private asset", "asset_type": "image",
            "source_url": "https://cdn.example.test/private.png"
        }).json()["asset"]
        app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}
        payload = {
            "title": "Board", "items": [{
                "id": "scene-1", "scene_number": 1, "title": "Scene",
                "asset_ids": [asset["id"]]
            }]
        }
        assert client.put(f"/api/projects/{project['id']}/production", json=payload).status_code == 422

    app.dependency_overrides[require_user] = lambda: {"sub": "another-user"}
    try:
        with TestClient(app) as client:
            assert client.get(f"/api/projects/{project['id']}/production").status_code == 404
            assert client.put(f"/api/projects/{project['id']}/production", json={
                "title": "Intrusion"
            }).status_code == 404
    finally:
        app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}


def test_production_board_rejects_duplicate_timeline_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "production-ids.db")
    storage.initialize()
    with TestClient(app) as client:
        project = client.post("/api/projects", json={
            "name": "Duplicate test", "brief": "Test duplicate timeline identifiers"
        }).json()["project"]
        item = {"id": "same", "scene_number": 1, "title": "Scene"}
        response = client.put(f"/api/projects/{project['id']}/production", json={
            "title": "Board", "items": [item, {**item, "scene_number": 2}]
        })
        assert response.status_code == 422
