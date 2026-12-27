import pytest
from fastapi.testclient import TestClient

from app import storage
from app.auth import require_user
from app.main import app


@pytest.mark.asyncio
async def test_auto_create_builds_owned_project_and_persistent_blueprint(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "auto-studio.db")
    storage.initialize()

    async def fake_plan(brief):
        assert "cinematic" in brief
        return ({
            "project_title": "Moonlit Journey",
            "summary": "A short atmospheric story.",
            "audience": "General audience",
            "creative_directions": ["Atmospheric"],
            "workflow": [
                {"step": "Write the story", "studio": "AI Director", "action": "Create a concise script."},
                {"step": "Build scene visuals", "studio": "Image Studio", "action": "Create consistent scene frames."},
            ],
            "deliverables": ["Script", "Scene plan"],
        }, "test-model")

    monkeypatch.setattr("app.main.create_plan", fake_plan)
    with TestClient(app) as client:
        response = client.post("/api/auto/create", json={
            "prompt": "A curious explorer discovers a hidden garden.",
            "style": "cinematic",
            "output_format": "youtube-short",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "blueprint_ready"
        assert data["media_generated"] is False
        project_id = data["project"]["id"]
        assert data["board"]["project_id"] == project_id
        assert len(data["board"]["items"]) == 2
        assert client.get(f"/api/projects/{project_id}/production").status_code == 200


def test_auto_create_requires_authentication():
    app.dependency_overrides.pop(require_user, None)
    try:
        with TestClient(app) as client:
            response = client.post("/api/auto/create", json={
                "prompt": "A short original story about a floating library."
            })
            assert response.status_code == 401
    finally:
        app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}
