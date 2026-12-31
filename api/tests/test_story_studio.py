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
