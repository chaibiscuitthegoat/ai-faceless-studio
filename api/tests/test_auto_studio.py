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

def test_auto_jobs_are_private_to_creating_account(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "auto-owner-isolation.db")
    storage.initialize()
    created_at = "2026-12-28T12:00:00+00:00"
    job = storage.create_auto_job({
        "id": "alice-private-job",
        "owner_id": "auto-alice",
        "prompt": "An original story",
        "style": "cinematic",
        "output_format": "youtube-short",
        "created_at": created_at,
        "updated_at": created_at,
    })

    app.dependency_overrides[require_user] = lambda: {"sub": "auto-alice"}
    with TestClient(app) as alice:
        assert alice.get("/api/auto/jobs").json()["jobs"][0]["id"] == job["id"]
        assert alice.get(f"/api/auto/jobs/{job['id']}").status_code == 200

    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setenv("RUNWAY_OUTPUT_HOSTS", "cdn.example.com")
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": True})
    monkeypatch.setattr("app.main.video_provider_status", lambda: {"runway": {"configured": True}})
    app.dependency_overrides[require_user] = lambda: {"sub": "auto-bob"}
    with TestClient(app) as bob:
        assert bob.get("/api/auto/jobs").json()["jobs"] == []
        assert bob.get(f"/api/auto/jobs/{job['id']}").status_code == 404
        assert bob.post(f"/api/auto/jobs/{job['id']}/cancel").status_code == 404
        assert bob.post(f"/api/auto/jobs/{job['id']}/reconcile").status_code == 404
        assert bob.post(
            f"/api/auto/jobs/{job['id']}/scene-retry",
            json={"scene_number": 1, "approved": True},
        ).status_code == 404



def test_auto_job_endpoint_replays_same_idempotency_key_without_queuing_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "auto-idempotency-api.db")
    storage.initialize()
    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setenv("RUNWAY_OUTPUT_HOSTS", "cdn.example.com")
    monkeypatch.setattr("app.main.storage_status", lambda: {"configured": True})
    monkeypatch.setattr("app.main.video_provider_status", lambda: {"runway": {"configured": True}})
    monkeypatch.setattr("app.main.youtube.status", lambda owner_id: {"connected": False})
    app.dependency_overrides[require_user] = lambda: {"sub": "idempotent-owner"}
    headers = {"Idempotency-Key": "client-request-12345"}
    try:
        with TestClient(app) as client:
            first = client.post("/api/auto/jobs", headers=headers, json={
                "prompt": "An original cinematic story about a floating library.",
                "style": "cinematic", "output_format": "youtube-short",
            })
            replay = client.post("/api/auto/jobs", headers=headers, json={
                "prompt": "A different prompt from a retried request.",
                "style": "anime", "output_format": "youtube-video",
            })
            assert first.status_code == replay.status_code == 202
            assert first.json()["job"]["id"] == replay.json()["job"]["id"]
            assert replay.json()["job"]["prompt"] == first.json()["job"]["prompt"]
            assert len(storage.list_auto_jobs("idempotent-owner")) == 1
    finally:
        app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}


def test_auto_job_submission_stays_disabled_without_explicit_provider_opt_in(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "auto-disabled-gate.db")
    storage.initialize()
    monkeypatch.delenv("AUTO_STUDIO_GENERATION_ENABLED", raising=False)

    def unexpected_provider_check():
        raise AssertionError("provider checks must not run while generation is disabled")

    monkeypatch.setattr("app.main.storage_status", unexpected_provider_check)
    monkeypatch.setattr("app.main.video_provider_status", unexpected_provider_check)
    app.dependency_overrides[require_user] = lambda: {"sub": "disabled-owner"}
    try:
        with TestClient(app) as client:
            response = client.post("/api/auto/jobs", json={
                "prompt": "An original cinematic story about a floating library.",
                "style": "cinematic",
                "output_format": "youtube-short",
            })
        assert response.status_code == 503
        assert "explicitly enables provider usage" in response.json()["detail"]
        assert storage.list_auto_jobs("disabled-owner") == []
    finally:
        app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}
