from fastapi.testclient import TestClient

from app import storage
from app.main import app


def test_project_creation_and_listing(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test-studio.db")
    with TestClient(app) as client:
        created = client.post(
            "/api/projects",
            json={"brief": "A short documentary about deep sea exploration"},
        )
        assert created.status_code == 201
        project = created.json()["project"]
        assert project["name"] == "A short documentary about deep sea exploration"
        assert project["status"] == "draft"

        listed = client.get("/api/projects")
        assert listed.status_code == 200
        assert len(listed.json()["projects"]) == 1
        assert listed.json()["projects"][0]["id"] == project["id"]


def test_project_brief_validation():
    with TestClient(app) as client:
        response = client.post("/api/projects", json={"brief": "x"})
        assert response.status_code == 422
