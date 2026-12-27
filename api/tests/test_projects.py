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


def test_storyboard_generates_requested_number_of_scenes(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "storyboard-test.db")
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    with TestClient(app) as client:
        response = client.post("/api/storyboard/generate", json={"brief": "A documentary about mysterious deep sea creatures", "scene_count": 5})
    assert response.status_code == 200
    data = response.json()
    assert len(data["scenes"]) == 5
    assert data["scenes"][0]["scene_number"] == 1
    assert data["scenes"][0]["shot"]
    assert data["provider"] == "starter-planner"


def test_project_references_persist_and_load(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "references-test.db")
    with TestClient(app) as client:
        created = client.post("/api/projects", json={"brief": "A fantasy animation about a sky city"})
        project_id = created.json()["project"]["id"]
        character = {"name": "Mira", "brief": "A curious explorer", "continuity_rules": ["Keep the compass"]}
        saved = client.put(f"/api/projects/{project_id}/references", json={"reference_kind": "character", "profile": character})
        assert saved.status_code == 200
        assert saved.json()["project"]["character_reference"] == character
        loaded = client.get(f"/api/projects/{project_id}")
        assert loaded.status_code == 200
        assert loaded.json()["project"]["character_reference"] == character
        assert loaded.json()["project"]["world_reference"] is None


def test_project_reference_returns_404_for_unknown_project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "missing-reference.db")
    with TestClient(app) as client:
        response = client.put("/api/projects/missing/references", json={"reference_kind": "world", "profile": {"name": "Sky City"}})
    assert response.status_code == 404
