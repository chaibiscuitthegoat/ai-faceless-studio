import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import main, storage, auto_runner


def _completed_job(owner="test-user"):
    now = "2026-12-28T00:00:00+00:00"
    return storage.create_auto_job({
        "id": "retry-job", "owner_id": owner, "prompt": "A short original story about a floating library.",
        "style": "cinematic", "output_format": "youtube-short", "status": "completed",
        "stage": "complete", "progress": 100, "message": "Done.", "created_at": now,
        "updated_at": now, "details": {
            "project_id": "project-1", "asset_ids": ["asset-1"],
            "visual_review": {"status": "completed", "targeted_retry_plan": [
                {"scene_number": 1, "reason": ["The library is not clearly visible."],
                 "proposed_prompt_adjustment": "Make the floating library clearly visible."}
            ]},
        },
    })


def test_scene_retry_requires_explicit_approval(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry.db")
    storage.initialize()
    _completed_job()
    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "video_provider_status", lambda: {"runway": {"configured": True}})
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs/retry-job/scene-retry",
                               json={"scene_number": 1, "approved": False})
    assert response.status_code == 422
    assert storage.get_auto_job("retry-job", "test-user")["details"].get("scene_retries") is None


def test_scene_retry_queues_only_a_flagged_scene_after_approval(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-approved.db")
    storage.initialize()
    _completed_job()
    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "video_provider_status", lambda: {"runway": {"configured": True}})

    async def fake_retry(job_id, owner_id, scene_number):
        return None

    monkeypatch.setattr(auto_runner, "run_approved_scene_retry", fake_retry)
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs/retry-job/scene-retry",
                               json={"scene_number": 1, "approved": True})
    assert response.status_code == 202
    assert response.json()["accepted"] is True
    updated = storage.get_auto_job("retry-job", "test-user")
    assert updated["details"]["scene_retries"]["1"]["status"] == "queued"


def test_scene_retry_rejects_unflagged_scene(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-unflagged.db")
    storage.initialize()
    _completed_job()
    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "video_provider_status", lambda: {"runway": {"configured": True}})
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs/retry-job/scene-retry",
                               json={"scene_number": 2, "approved": True})
    assert response.status_code == 404


def test_scene_retry_blocks_reapproval_after_uncertain_provider_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-uncertain.db")
    storage.initialize()
    job = _completed_job()
    details = job["details"]
    details["scene_retries"] = {"1": {"status": "interrupted_review_required", "safe_to_retry": False}}
    storage.update_auto_job("retry-job", "test-user", {"details": details})
    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "video_provider_status", lambda: {"runway": {"configured": True}})
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs/retry-job/scene-retry",
                               json={"scene_number": 1, "approved": True})
    assert response.status_code == 409
    assert storage.get_auto_job("retry-job", "test-user")["details"]["scene_retries"]["1"]["status"] == "interrupted_review_required"


def test_scene_retry_is_owner_scoped(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-owner.db")
    storage.initialize()
    _completed_job(owner="another-user")
    monkeypatch.setenv("AUTO_STUDIO_GENERATION_ENABLED", "true")
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "video_provider_status", lambda: {"runway": {"configured": True}})
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs/retry-job/scene-retry",
                               json={"scene_number": 1, "approved": True})
    assert response.status_code == 404


def test_scene_retry_asset_validation_is_project_scoped(monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "private-media")
    asset = {
        "project_id": "project-1", "asset_type": "video", "provider": "runway",
        "source_url": "s3://private-media/projects/project-1/videos/asset-1.mp4",
        "metadata": {"storage_key": "projects/project-1/videos/asset-1.mp4"},
    }
    assert auto_runner._is_archived_project_video_asset(asset, "project-1") is True
    assert auto_runner._is_archived_project_video_asset(asset, "project-2") is False


def test_scene_retry_asset_validation_rejects_wrong_bucket_or_asset_type(monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "private-media")
    asset = {
        "project_id": "project-1", "asset_type": "image", "provider": "runway",
        "source_url": "s3://other-bucket/projects/project-1/videos/asset-1.mp4",
        "metadata": {"storage_key": "projects/project-1/videos/asset-1.mp4"},
    }
    assert auto_runner._is_archived_project_video_asset(asset, "project-1") is False
