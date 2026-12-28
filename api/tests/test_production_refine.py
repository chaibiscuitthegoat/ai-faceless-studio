import json

from fastapi.testclient import TestClient

from app import main


def _board():
    return {
        "project_id": "project-a", "owner_id": "test-user", "title": "Original",
        "status": "planning", "notes": "Original notes",
        "items": [
            {"title": "Scene 1", "description": "Intro", "duration_seconds": 8,
             "transition": "cut", "asset_ids": ["owned-asset"], "narration": "Hello"}
        ],
    }


def test_natural_language_refinement_previews_without_mutating(monkeypatch):
    saved = []
    monkeypatch.setattr(main, "get_project", lambda project_id, owner: {"id": project_id, "name": "Project"})
    monkeypatch.setattr(main, "get_production_board", lambda project_id, owner: _board())

    async def fake_reply(messages):
        return json.dumps({
            "title": "Refined title", "notes": "Better pacing",
            "items": [{"title": "Opening", "description": "A clearer opening",
                       "duration_seconds": 10, "transition": "crossfade",
                       "narration": "Welcome"}]
        }), "test-provider"

    monkeypatch.setattr(main, "chat_reply", fake_reply)
    monkeypatch.setattr(main, "save_production_board", lambda *args: saved.append(args) or {"saved": True})
    response = TestClient(main.app).post(
        "/api/projects/project-a/refine",
        json={"instruction": "Make the opening more compelling and improve pacing."},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["applied"] is False
    assert data["preview"]["items"][0]["title"] == "Opening"
    assert data["preview"]["items"][0]["asset_ids"] == ["owned-asset"]
    assert saved == []


def test_natural_language_refinement_requires_explicit_apply(monkeypatch):
    saved = []
    monkeypatch.setattr(main, "get_project", lambda project_id, owner: {"id": project_id, "name": "Project"})
    monkeypatch.setattr(main, "get_production_board", lambda project_id, owner: _board())

    async def fake_reply(messages):
        return json.dumps({"title": "Updated", "notes": "Notes",
                           "items": [{"title": "Scene 1", "duration_seconds": 12}]}), "test-provider"

    monkeypatch.setattr(main, "chat_reply", fake_reply)
    monkeypatch.setattr(main, "save_production_board", lambda *args: saved.append(args) or {"title": args[2]})
    response = TestClient(main.app).post(
        "/api/projects/project-a/refine",
        json={"instruction": "Extend the opening slightly.", "apply": True},
    )
    assert response.status_code == 200
    assert response.json()["applied"] is True
    assert saved and saved[0][2] == "Updated"


def test_natural_language_refinement_rejects_scene_count_changes(monkeypatch):
    monkeypatch.setattr(main, "get_project", lambda project_id, owner: {"id": project_id, "name": "Project"})
    monkeypatch.setattr(main, "get_production_board", lambda project_id, owner: _board())

    async def fake_reply(messages):
        return json.dumps({"title": "Bad", "items": []}), "test-provider"

    monkeypatch.setattr(main, "chat_reply", fake_reply)
    response = TestClient(main.app).post(
        "/api/projects/project-a/refine",
        json={"instruction": "Remove the opening scene."},
    )
    assert response.status_code == 502
    assert "scene count" in response.json()["detail"]


def test_natural_language_refinement_applies_exact_approved_preview(monkeypatch):
    saved = []
    monkeypatch.setattr(main, "get_project", lambda project_id, owner: {"id": project_id, "name": "Project"})
    monkeypatch.setattr(main, "get_production_board", lambda project_id, owner: _board())

    async def unexpected_reply(messages):
        raise AssertionError("Approved preview should not call the model again.")

    monkeypatch.setattr(main, "chat_reply", unexpected_reply)
    monkeypatch.setattr(main, "save_production_board", lambda *args: saved.append(args) or {"title": args[2]})
    preview = {"title": "Exact approved title", "notes": "Approved",
               "items": [{"title": "Exact scene", "duration_seconds": 11,
                          "transition": "fade"}]}
    response = TestClient(main.app).post(
        "/api/projects/project-a/refine",
        json={"instruction": "Make the scene title clearer.", "apply": True, "revision": preview},
    )
    assert response.status_code == 200
    assert response.json()["provider"] == "approved-preview"
    assert saved[0][2] == "Exact approved title"
    assert saved[0][4][0]["asset_ids"] == ["owned-asset"]
