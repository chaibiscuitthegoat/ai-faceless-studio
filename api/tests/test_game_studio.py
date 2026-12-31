from fastapi.testclient import TestClient

from app.auth import require_user

from app import storage
from app.main import app


def game_plan(project_id=None):
    return {
        "title": "Lantern Isles", "brief": "Explore islands by following lanterns.",
        "genre": "Adventure", "platform": "Web", "visual_direction": "Illustrated",
        "design_document": "Explore and map a chain of islands.",
        "mechanics": "Move, inspect, and map.", "progression": "Unlock new routes.",
        "levels": [{"name": "Harbor", "notes": "Introduce the map."}],
        "scenes": [{"name": "Arrival", "notes": "Show the harbor."}],
        "asset_plan": [{"name": "Lantern", "notes": "A warm light reference."}],
        "asset_ids": [], "project_id": project_id,
    }


def test_game_plan_save_load_and_update(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_HOST", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "games.db"))
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "games.db")
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"brief": "A game about islands"}).json()["project"]
        plan = game_plan(project["id"])
        saved = client.post("/api/game-documents", json=plan)
        assert saved.status_code == 201
        document = saved.json()["document"]
        assert document["plan"] == plan
        assert client.get(f"/api/game-documents/{document['id']}").json()["document"]["plan"] == plan
        assert len(client.get("/api/game-documents").json()["documents"]) == 1
        plan["progression"] = "Unlock routes and landmarks."
        updated = client.put(f"/api/game-documents/{document['id']}", json=plan)
        assert updated.status_code == 200
        assert updated.json()["document"]["plan"]["progression"] == plan["progression"]
        assert client.delete(f"/api/projects/{project['id']}").status_code == 200
        assert client.get(f"/api/game-documents/{document['id']}").json()["document"]["plan"]["project_id"] is None


def test_game_plan_rejects_invalid_fields_and_missing_links(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_HOST", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "games.db"))
    with TestClient(app) as client:
        invalid = game_plan()
        invalid["title"] = ""
        assert client.post("/api/game-documents", json=invalid).status_code == 422
        assert client.post("/api/game-documents", json=game_plan("missing-project")).status_code == 404
        invalid = game_plan()
        invalid["asset_ids"] = ["missing-asset"]
        assert client.post("/api/game-documents", json=invalid).status_code == 404


def test_game_documents_enforce_cross_account_ownership(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_HOST", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "ownership.db"))
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "ownership.db")

    previous = app.dependency_overrides.get(require_user)

    try:
        app.dependency_overrides[require_user] = lambda: {"sub": "alice"}

        with TestClient(app) as client:
            project_response = client.post(
                "/api/projects", json={"brief": "Alice's private game"}
            )
            assert project_response.status_code == 201
            project_id = project_response.json()["project"]["id"]

            asset_response = client.post("/api/assets", json={
                "name": "Alice game asset",
                "asset_type": "image",
                "source_url": "https://cdn.example.test/alice-game.png",
                "project_id": project_id,
            })
            assert asset_response.status_code == 201
            asset_id = asset_response.json()["asset"]["id"]

            plan = game_plan(project_id)
            plan["asset_ids"] = [asset_id]

            created = client.post("/api/game-documents", json=plan)
            assert created.status_code == 201
            document_id = created.json()["document"]["id"]

            assert client.get(
                f"/api/game-documents/{document_id}"
            ).status_code == 200

            tampered = game_plan()
            tampered["owner_id"] = "bob"
            assert client.post(
                "/api/game-documents", json=tampered
            ).status_code == 422

        app.dependency_overrides[require_user] = lambda: {"sub": "bob"}

        with TestClient(app) as client:
            assert client.get("/api/game-documents").json()["documents"] == []
            assert client.get(
                f"/api/game-documents/{document_id}"
            ).status_code == 404

            updated = game_plan()
            assert client.put(
                f"/api/game-documents/{document_id}", json=updated
            ).status_code == 404

            cross_project = game_plan(project_id)
            assert client.post(
                "/api/game-documents", json=cross_project
            ).status_code == 404

            cross_asset = game_plan()
            cross_asset["asset_ids"] = [asset_id]
            assert client.post(
                "/api/game-documents", json=cross_asset
            ).status_code == 404

        app.dependency_overrides[require_user] = lambda: {"sub": "alice"}

        with TestClient(app) as client:
            assert client.get(
                f"/api/game-documents/{document_id}"
            ).status_code == 200
            assert len(
                client.get("/api/game-documents").json()["documents"]
            ) == 1

    finally:
        if previous is None:
            app.dependency_overrides.pop(require_user, None)
        else:
            app.dependency_overrides[require_user] = previous
