import asyncio

from app import story_studio


def test_story_setup_mode_returns_clear_structured_scaffold(monkeypatch):
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)

    story, provider = asyncio.run(
        story_studio.generate_story(
            "A young cartographer discovers a hidden island.",
            "Adventure",
            "Hopeful",
            "Family",
            "Short film",
            "5–10 minutes",
        )
    )

    assert provider == "starter-story"
    assert story["mode"] == "setup"
    assert story["title"] == "A young cartographer discovers a hidden island."
    assert len(story["acts"]) == 3
    assert story["characters"]
    assert "not a finished AI-written script" in story["script"]


def test_story_provider_receives_constraints_and_validates_response(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": (
                            '{"title":"The Hidden Island","logline":"A mapmaker follows a clue.",'
                            '"synopsis":"A young mapmaker discovers an island and learns to trust a team.",'
                            '"genre":"Adventure","tone":"Hopeful",'
                            '"characters":[{"name":"Mira","role":"Lead","description":"A curious mapmaker."}],'
                            '"acts":[{"name":"Act I","summary":"A clue appears.","beats":["Mira finds a map."]},'
                            '{"name":"Act II","summary":"The journey tests the team.","beats":["They cross the bay."]},'
                            '{"name":"Act III","summary":"The island is revealed.","beats":["Mira shares the discovery."]}],'
                            '"script":"Mira unfolds the map."}'
                        )
                    }
                }]
            }

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers, json):
            captured.update({"url": url, "headers": headers, "payload": json})
            return FakeResponse()

    monkeypatch.setenv("AI_BASE_URL", "https://provider.example/v1/")
    monkeypatch.setenv("AI_API_KEY", "test-secret")
    monkeypatch.setenv("AI_MODEL", "creative-model")
    monkeypatch.setattr(story_studio.httpx, "AsyncClient", FakeClient)

    story, provider = asyncio.run(
        story_studio.generate_story(
            "A young cartographer discovers a hidden island.",
            "Adventure",
            "Hopeful",
            "Family",
            "Short film",
            "5–10 minutes",
        )
    )

    assert provider == "creative-model"
    assert story["title"] == "The Hidden Island"
    assert story["mode"] == "provider"
    assert len(story["acts"]) == 3
    assert captured["url"] == "https://provider.example/v1/chat/completions"
    assert captured["payload"]["response_format"] == {"type": "json_object"}
    assert "AUDIENCE: Family" in captured["payload"]["messages"][1]["content"]
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
    assert "test-secret" not in str(story)


def test_story_validation_rejects_incomplete_provider_response():
    import pytest

    with pytest.raises(ValueError):
        story_studio._validate_story({"title": "Incomplete"})


def test_story_generation_endpoint_returns_scaffold_for_authenticated_user(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)

    with TestClient(app) as client:
        response = client.post(
            "/api/story/generate",
            json={"concept": "A young cartographer discovers a hidden island."},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "starter-story"
    assert payload["story"]["title"] == "A young cartographer discovers a hidden island."
    assert payload["mode"] == "setup"



def test_story_documents_save_and_reload_with_project_scope(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import storage
    from app.main import app

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "story-documents.db")
    story = {
        "title": "The Hidden Island",
        "logline": "A mapmaker follows a clue.",
        "synopsis": "A young mapmaker discovers an island.",
        "genre": "Adventure",
        "tone": "Hopeful",
        "characters": [{"name": "Mira", "role": "Lead", "description": "A curious mapmaker."}],
        "acts": [{"name": "Act I", "summary": "A clue appears.", "beats": ["Mira finds a map."]}],
        "script": "Mira unfolds the map.",
        "provider": "test-model",
        "mode": "provider",
    }

    with TestClient(app) as client:
        project = client.post(
            "/api/projects",
            json={"brief": "A story project for saved drafts"},
        ).json()["project"]
        saved = client.post(
            "/api/story-documents",
            json={"title": story["title"], "project_id": project["id"], "story": story},
        )
        assert saved.status_code == 201
        document = saved.json()["document"]
        assert document["story"] == story
        assert document["project_id"] == project["id"]

        listed = client.get("/api/story-documents", params={"project_id": project["id"]})
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["documents"]] == [document["id"]]

        loaded = client.get(f"/api/story-documents/{document['id']}")
        assert loaded.status_code == 200
        assert loaded.json()["document"]["story"] == story


def test_story_documents_reject_unowned_project(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import storage
    from app.main import app

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "story-documents-owner.db")
    with TestClient(app) as client:
        response = client.post(
            "/api/story-documents",
            json={
                "title": "Private story",
                "project_id": "not-owned",
                "story": {"title": "Private story"},
            },
        )
    assert response.status_code == 404
