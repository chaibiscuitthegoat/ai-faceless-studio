from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app import storage
from app.main import app
import app.main as main_module


def _project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "phase6.db")
    storage.initialize()
    return storage.create_project("phase6-project", "Continuity project", "A short animated story", datetime.now(timezone.utc).isoformat(), "test-user")


def test_storyboard_uses_saved_project_references(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch)
    storage.save_project_reference("phase6-project", "character", {"name": "Mira", "brief": "Explorer with a red scarf", "continuity_rules": ["Keep the red scarf"]}, "test-user")
    storage.save_project_reference("phase6-project", "world", {"name": "Cloud Harbor", "brief": "Floating city above the sea"}, "test-user")
    captured = {}
    async def fake_plan(brief):
        captured["brief"] = brief
        return {"project_title": "Cloud Harbor", "summary": "A discovery story", "workflow": [{"step": "Arrival", "action": "Mira arrives"}], "creative_directions": ["Wide cinematic view"]}, "test-model"
    monkeypatch.setattr(main_module, "create_plan", fake_plan)
    with TestClient(app) as client:
        response = client.post("/api/storyboard/generate", json={"brief": "Mira discovers a floating city", "scene_count": 3, "project_id": "phase6-project"})
    assert response.status_code == 200
    assert response.json()["continuity"] == {"character": True, "world": True}
    assert "Keep the red scarf" in captured["brief"]
    assert "Cloud Harbor" in captured["brief"]


def test_storyboard_rejects_project_not_owned_before_planning(monkeypatch):
    called = {"value": False}
    async def fake_plan(brief):
        called["value"] = True
        return {}, "fake"
    monkeypatch.setattr(main_module, "create_plan", fake_plan)
    with TestClient(app) as client:
        response = client.post("/api/storyboard/generate", json={"brief": "A story about a hidden city", "project_id": "not-owned"})
    assert response.status_code == 404
    assert called["value"] is False


def test_scene_image_uses_saved_references_and_registers_external_asset(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch)
    storage.save_project_reference("phase6-project", "character", {"name": "Mira", "brief": "Explorer with a red scarf", "continuity_rules": ["Keep the red scarf"]}, "test-user")
    captured = {}
    async def fake_generate(prompt, size):
        captured["prompt"] = prompt
        captured["size"] = size
        return "https://images.example.test/frame-1.png", "test-image-provider"
    monkeypatch.setattr(main_module, "generate_image", fake_generate)
    monkeypatch.setattr(main_module, "storage_status", lambda: {"configured": False})
    with TestClient(app) as client:
        response = client.post("/api/storyboard/scene-image", json={
            "scene_number": 1, "title": "Arrival", "visual": "Mira steps onto a lantern-lit bridge",
            "project_id": "phase6-project", "style": "illustration",
        })
        assets = client.get("/api/assets").json()["assets"]
    assert response.status_code == 200
    assert response.json()["scene_number"] == 1
    assert response.json()["stored"] is False
    assert "Keep the red scarf" in captured["prompt"]
    assert "Mira" in captured["prompt"]
    assert "single storyboard frame" in captured["prompt"]
    assert len(assets) == 1
    assert assets[0]["metadata"]["role"] == "storyboard-frame"
    assert assets[0]["metadata"]["scene_number"] == 1


def test_scene_image_rejects_unowned_project_before_provider_call(monkeypatch):
    called = {"value": False}
    async def fake_generate(*args):
        called["value"] = True
        return "https://images.example.test/frame.png", "fake"
    monkeypatch.setattr(main_module, "generate_image", fake_generate)
    with TestClient(app) as client:
        response = client.post("/api/storyboard/scene-image", json={
            "scene_number": 1, "title": "Arrival", "visual": "A character enters a bright hall",
            "project_id": "not-owned",
        })
    assert response.status_code == 404
    assert called["value"] is False
