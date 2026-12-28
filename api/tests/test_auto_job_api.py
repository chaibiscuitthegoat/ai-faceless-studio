import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import storage


def test_auto_job_generation_is_disabled_without_account_owner_gate(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "auto-gate.db")
    storage.initialize()
    monkeypatch.delenv("AUTO_STUDIO_GENERATION_ENABLED", raising=False)
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs", json={
            "prompt": "A short original story about a floating library.",
            "style": "cinematic",
            "output_format": "youtube-short",
        })
    assert response.status_code == 503
    assert "account owner" in response.json()["detail"].lower()
    assert storage.list_auto_jobs("test-user") == []


def test_auto_job_uses_connected_channel_retention_feedback(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "auto-channel-feedback.db")
    storage.initialize()
    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setenv("RUNWAY_OUTPUT_HOSTS", "example.runway.com")
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": True})
    monkeypatch.setattr("app.main.video_provider_status", lambda: {"runway": {"configured": True}})
    monkeypatch.setattr("app.main.youtube.status", lambda owner: {"connected": True})

    async def feedback(owner):
        assert owner == "test-user"
        return {"ready": True, "tracked_video_count": 8, "performance_sample_count": 5,
                "retention_leaders": [{"title": "Strong watch-time subject", "average_view_percentage": 74}],
                "performance_note": "Descriptive signals only."}

    monkeypatch.setattr("app.main.youtube_brain.build_feedback_context", feedback)
    monkeypatch.setattr("app.main.youtube_brain.prompt_context", lambda context:
        "\nPRIVATE CREATOR CHANNEL CONTEXT\nRetention leaders: " + str(context["retention_leaders"]))
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs", json={
            "prompt": "Create an original educational short about ocean exploration.",
            "style": "documentary",
            "output_format": "youtube-short",
        })
    assert response.status_code == 202
    data = response.json()
    assert data["channel_feedback"]["channel_feedback_used"] is True
    assert data["channel_feedback"]["channel_feedback_video_count"] == 8
    job = storage.get_auto_job(data["job"]["id"], "test-user")
    assert "Strong watch-time subject" in job["prompt"]
