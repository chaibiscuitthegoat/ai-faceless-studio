import asyncio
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




def test_scene_retry_reconciliation_flags_submission_without_task_id_for_manual_review(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-no-task-id.db")
    storage.initialize()
    job = _completed_job()
    details = job["details"]
    details["scene_retries"] = {"1": {
        "status": "provider_submission_started", "safe_to_retry": False
    }}
    storage.update_auto_job("retry-job", "test-user", {"details": details})
    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("retry-job", "test-user"))
    assert result["status"] == "manual_review_required"
    assert result["scene_retries_pending"] == 1
    assert storage.get_auto_job("retry-job", "test-user")["details"]["scene_retries"]["1"]["status"] == "provider_submission_started"

def test_scene_retry_reconciliation_archives_existing_provider_task_without_resubmitting(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-reconcile.db")
    storage.initialize()
    job = _completed_job()
    details = job["details"]
    details["scene_retries"] = {"1": {
        "status": "provider_task_pending", "provider_task_id": "task-existing",
        "provider": "runway", "prompt": "Correct the floating library visibility."
    }}
    storage.update_auto_job("retry-job", "test-user", {"details": details})
    monkeypatch.setenv("S3_BUCKET", "private-media")
    rebuilt = []
    async def fake_rebuild(job_id, owner_id, scene_number):
        rebuilt.append(scene_number)
        return {"status": "completed", "final_asset_id": "final-new"}
    monkeypatch.setattr(auto_runner, "rebuild_final_after_scene_retry", fake_rebuild)
    monkeypatch.setattr(auto_runner, "get_production_board", lambda project_id, owner_id: {
        "title": "Board", "status": "active", "items": [
            {"scene_number": 1, "asset_ids": ["asset-1"], "status": "review"}
        ], "notes": ""
    })
    saved = {}
    monkeypatch.setattr(auto_runner, "save_production_board",
                        lambda project_id, owner_id, title, status, items, notes, updated_at: saved.update(items=items))
    async def fake_get(task_id, provider):
        assert task_id == "task-existing"
        return {"status": "SUCCEEDED", "output_url": "https://provider.example/output.mp4"}
    async def fake_download(url):
        assert url.endswith("output.mp4")
        return b"recovered-video-bytes"
    monkeypatch.setattr(auto_runner, "get_video_task", fake_get)
    monkeypatch.setattr(auto_runner, "download_runway_output", fake_download)
    monkeypatch.setattr(auto_runner, "upload_bytes", lambda *args: None)
    created = {}
    monkeypatch.setattr(auto_runner, "create_asset", lambda payload: created.update(payload) or payload)
    monkeypatch.setattr(auto_runner, "get_asset", lambda asset_id, owner_id: None)
    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("retry-job", "test-user"))
    assert result["scene_retries_recovered"] == 1
    assert result["scene_retries_pending"] == 0
    assert saved["items"][0]["asset_ids"] == [created["id"]]
    updated = storage.get_auto_job("retry-job", "test-user")
    retry = updated["details"]["scene_retries"]["1"]
    assert retry["status"] == "completed"
    assert retry["final_video_rebuild_required"] is True
    assert rebuilt == [1]
    assert result["final_exports"] == [{"status": "completed", "final_asset_id": "final-new"}]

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


def test_scene_retry_reconciliation_retries_export_without_polling_provider(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-export-only.db")
    storage.initialize()
    job = _completed_job()
    details = job["details"]
    details["scene_retries"] = {"1": {
        "status": "completed", "asset_id": "replacement-asset",
        "final_video_rebuild_required": True
    }}
    storage.update_auto_job("retry-job", "test-user", {"details": details})
    rebuilt = []

    async def fake_rebuild(job_id, owner_id, scene_number):
        rebuilt.append((job_id, owner_id, scene_number))
        return {"status": "completed", "final_asset_id": "new-final"}

    async def forbidden_provider_poll(*args, **kwargs):
        raise AssertionError("A completed scene retry must not poll or resubmit a provider task.")

    monkeypatch.setattr(auto_runner, "rebuild_final_after_scene_retry", fake_rebuild)
    monkeypatch.setattr(auto_runner, "get_video_task", forbidden_provider_poll)
    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("retry-job", "test-user"))

    assert rebuilt == [("retry-job", "test-user", 1)]
    assert result["final_exports"] == [{"status": "completed", "final_asset_id": "new-final"}]
    assert result["status"] == "scene_retry_reconciled"


def test_reconcile_route_accepts_completed_job_with_pending_final_scene_export(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "retry-export-route.db")
    storage.initialize()
    job = _completed_job()
    details = job["details"]
    details["scene_retries"] = {"1": {
        "status": "completed", "asset_id": "replacement-asset",
        "final_video_rebuild_required": True
    }}
    storage.update_auto_job("retry-job", "test-user", {"details": details})

    async def fake_reconcile(job_id, owner_id):
        return {"status": "scene_retry_reconciled", "final_exports": [{"status": "completed"}]}

    monkeypatch.setattr(auto_runner, "reconcile_archived_provider_tasks", fake_reconcile)
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs/retry-job/reconcile")

    assert response.status_code == 200
    assert response.json()["reconciliation"]["status"] == "scene_retry_reconciled"
