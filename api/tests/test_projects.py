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


def test_ai_director_returns_starter_plan_without_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "director-test.db")
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/director/plan",
            json={"brief": "Create a Roblox adventure game about exploring a floating island"},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "starter-planner"
    assert payload["plan"]["project_title"].startswith("Create a Roblox")
    assert any("Game Development Studio" == step["studio"] for step in payload["plan"]["workflow"])


def test_image_generation_reports_missing_provider_configuration(monkeypatch):
    monkeypatch.delenv("IMAGE_API_BASE_URL", raising=False)
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)
    monkeypatch.delenv("IMAGE_MODEL", raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/image/generate",
            json={"prompt": "A bright paper-cut illustration of a treehouse"},
        )
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()
