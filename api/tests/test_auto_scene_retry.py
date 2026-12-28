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


def _prepare_final_rebuild_case(monkeypatch, tmp_path, *, semantic_available=False):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "final-rebuild.db")
    storage.initialize()
    job = _completed_job()
    details = job["details"]
    details["final_asset"] = {
        "id": "old-final", "name": "Original final",
        "project_id": "project-1",
        "source_url": "s3://private-media/projects/project-1/renders/old-final.mp4",
        "metadata": {"storage_key": "projects/project-1/renders/old-final.mp4"},
    }
    details["subtitle_asset"] = {
        "id": "captions", "project_id": "project-1",
        "source_url": "s3://private-media/projects/project-1/renders/captions.srt",
        "metadata": {"storage_key": "projects/project-1/renders/captions.srt"},
    }
    details["scene_retries"] = {"1": {
        "status": "completed", "final_video_rebuild_required": True
    }}
    storage.update_auto_job("retry-job", "test-user", {"details": details})
    monkeypatch.setenv("S3_BUCKET", "private-media")
    monkeypatch.setattr(auto_runner, "visual_review_status",
                        lambda: {"available": semantic_available})
    monkeypatch.setattr(auto_runner, "get_production_board", lambda project_id, owner_id: {
        "items": [{"scene_number": 1, "title": "Floating library",
                   "description": "A library floats above a quiet sea.",
                   "asset_ids": ["scene-asset"]}]
    })
    scene_asset = {
        "id": "scene-asset", "project_id": "project-1", "asset_type": "video",
        "provider": "runway",
        "source_url": "s3://private-media/projects/project-1/videos/scene-asset.mp4",
        "metadata": {"storage_key": "projects/project-1/videos/scene-asset.mp4"},
    }
    monkeypatch.setattr(auto_runner, "get_asset", lambda asset_id, owner_id: scene_asset)
    monkeypatch.setattr(auto_runner, "download_bytes", lambda key: b"fixture-bytes")


def test_final_scene_rebuild_preserves_audio_and_subtitles_and_archives_valid_mp4(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    downloaded = []

    def fake_download(key):
        downloaded.append(key)
        return {
            "projects/project-1/videos/scene-asset.mp4": b"scene-clip",
            "projects/project-1/renders/old-final.mp4": b"old-final-mp4",
            "projects/project-1/renders/captions.srt": b"1\\n00:00:00,000 --> 00:00:01,000\\nHello there\\n",
        }[key]

    monkeypatch.setattr(auto_runner, "download_bytes", fake_download)
    monkeypatch.setattr(auto_runner, "extract_audio_track", lambda data: b"preserved-audio")
    rendered = {}

    def fake_render(clips, ratio, audio, subtitles, **kwargs):
        rendered.update(clips=clips, ratio=ratio, audio=audio, subtitles=subtitles, kwargs=kwargs)
        return b"rebuilt-valid-mp4"

    monkeypatch.setattr(auto_runner, "render_video", fake_render)
    monkeypatch.setattr(auto_runner, "validate_rendered_mp4",
                        lambda data, count: {"status": "passed", "scene_count": count})
    uploaded = {}
    monkeypatch.setattr(auto_runner, "upload_bytes",
                        lambda key, data, content_type: uploaded.update(key=key, data=data, content_type=content_type))
    created = {}
    monkeypatch.setattr(auto_runner, "create_asset", lambda payload: created.update(payload) or payload)
    monkeypatch.setattr(auto_runner, "create_download_url", lambda key: "https://media.example/final.mp4")

    result = asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))

    assert result["status"] == "completed"
    assert rendered["clips"] == [b"scene-clip"]
    assert rendered["audio"] == b"preserved-audio"
    assert "Hello there" in rendered["subtitles"]
    assert rendered["ratio"] == "720:1280"
    assert downloaded == [
        "projects/project-1/videos/scene-asset.mp4",
        "projects/project-1/renders/old-final.mp4",
        "projects/project-1/renders/captions.srt",
    ]
    assert uploaded["data"] == b"rebuilt-valid-mp4"
    assert uploaded["content_type"] == "video/mp4"
    assert created["metadata"]["sha256"]
    updated = storage.get_auto_job("retry-job", "test-user")
    assert updated["details"]["scene_retries"]["1"]["final_video_rebuild_required"] is False
    assert updated["details"]["final_asset_id"] == result["final_asset_id"]


def test_final_scene_rebuild_rejects_untrusted_previous_final_storage_key(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    job = storage.get_auto_job("retry-job", "test-user")
    job["details"]["final_asset"]["metadata"]["storage_key"] = "projects/project-2/renders/old.mp4"
    storage.update_auto_job("retry-job", "test-user", {"details": job["details"]})

    with pytest.raises(ValueError, match="previous final export"):
        asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))


def test_final_scene_rebuild_blocks_export_when_semantic_review_does_not_pass(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path, semantic_available=True)

    async def failed_review(*args, **kwargs):
        return {"status": "completed", "export_recommendation": "human_review"}

    monkeypatch.setattr(auto_runner, "review_scenes", failed_review)
    monkeypatch.setattr(auto_runner, "download_bytes", lambda key: b"scene-clip")
    monkeypatch.setattr(auto_runner, "render_video",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("render must be blocked")))

    result = asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))

    assert result["status"] == "blocked_pending_review"
    updated = storage.get_auto_job("retry-job", "test-user")
    assert updated["details"]["scene_retries"]["1"]["final_video_rebuild_required"] is True
    assert updated["details"]["scene_retries"]["1"]["semantic_gate"] == "blocked_pending_review"


def test_final_scene_rebuild_keeps_rebuild_pending_when_render_or_upload_fails(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    monkeypatch.setattr(auto_runner, "download_bytes", lambda key: b"scene-clip" if "/videos/" in key else b"old-final")
    monkeypatch.setattr(auto_runner, "extract_audio_track", lambda data: b"audio")
    monkeypatch.setattr(auto_runner, "render_video", lambda *args, **kwargs: b"rebuilt-mp4")
    monkeypatch.setattr(auto_runner, "validate_rendered_mp4", lambda data, count: {"status": "passed"})
    monkeypatch.setattr(auto_runner, "upload_bytes",
                        lambda *args: (_ for _ in ()).throw(RuntimeError("storage temporarily unavailable")))

    with pytest.raises(RuntimeError, match="storage temporarily unavailable"):
        asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))

    updated = storage.get_auto_job("retry-job", "test-user")
    assert updated["details"]["scene_retries"]["1"]["final_video_rebuild_required"] is True


def test_final_scene_rebuild_reuses_archived_asset_after_url_creation_interruption(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    scene_asset = {
        "id": "scene-asset", "project_id": "project-1", "asset_type": "video",
        "provider": "runway",
        "source_url": "s3://private-media/projects/project-1/videos/scene-asset.mp4",
        "metadata": {"storage_key": "projects/project-1/videos/scene-asset.mp4"},
    }
    assets = {"scene-asset": scene_asset}
    monkeypatch.setattr(auto_runner, "get_asset", lambda asset_id, owner_id: assets.get(asset_id))
    monkeypatch.setattr(auto_runner, "download_bytes", lambda key: b"scene-clip" if "/videos/" in key else b"old-final")
    monkeypatch.setattr(auto_runner, "extract_audio_track", lambda data: b"audio")
    render_calls, upload_calls, create_calls, url_calls = [], [], [], []

    def fake_render(*args, **kwargs):
        render_calls.append(True)
        return b"rebuilt-mp4-once"

    monkeypatch.setattr(auto_runner, "render_video", fake_render)
    monkeypatch.setattr(auto_runner, "validate_rendered_mp4", lambda data, count: {"status": "passed"})
    monkeypatch.setattr(auto_runner, "upload_bytes",
                        lambda key, data, content_type: upload_calls.append((key, data, content_type)))

    def fake_create_asset(payload):
        create_calls.append(payload)
        assets[payload["id"]] = payload
        return payload

    monkeypatch.setattr(auto_runner, "create_asset", fake_create_asset)

    def flaky_url(key):
        url_calls.append(key)
        if len(url_calls) == 1:
            raise RuntimeError("temporary URL service failure")
        return "https://media.example/recovered.mp4"

    monkeypatch.setattr(auto_runner, "create_download_url", flaky_url)

    with pytest.raises(RuntimeError, match="temporary URL service failure"):
        asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))

    checkpoint = storage.get_auto_job("retry-job", "test-user")["details"]["scene_retries"]["1"]["final_rebuild_checkpoint"]
    assert checkpoint["sha256"]
    result = asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))

    assert result["status"] == "completed"
    assert len(render_calls) == 1
    assert len(upload_calls) == 1
    assert len(create_calls) == 1
    assert url_calls[0] == url_calls[1]
    updated = storage.get_auto_job("retry-job", "test-user")
    assert updated["details"]["scene_retries"]["1"]["final_video_rebuild_required"] is False
    assert updated["details"]["final_asset_id"] == checkpoint["asset_id"]


def test_final_scene_rebuild_recovers_uploaded_bytes_before_asset_creation(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    scene_asset = {
        "id": "scene-asset", "project_id": "project-1", "asset_type": "video",
        "provider": "runway",
        "source_url": "s3://private-media/projects/project-1/videos/scene-asset.mp4",
        "metadata": {"storage_key": "projects/project-1/videos/scene-asset.mp4"},
    }
    monkeypatch.setattr(auto_runner, "get_asset",
                        lambda asset_id, owner_id: scene_asset if asset_id == "scene-asset" else None)
    stored = {}
    monkeypatch.setattr(auto_runner, "download_bytes", lambda key: (
        b"scene-clip" if "/videos/" in key else
        b"old-final" if key.endswith("old-final.mp4") else
        b"1\\n00:00:00,000 --> 00:00:01,000\\nCaption\\n" if key.endswith("captions.srt") else stored[key]
    ))
    monkeypatch.setattr(auto_runner, "extract_audio_track", lambda data: b"audio")
    render_calls, upload_calls, create_calls = [], [], []

    def fake_render(*args, **kwargs):
        render_calls.append(True)
        return b"durably-uploaded-mp4"

    monkeypatch.setattr(auto_runner, "render_video", fake_render)
    monkeypatch.setattr(auto_runner, "validate_rendered_mp4", lambda data, count: {"status": "passed"})

    def fake_upload(key, data, content_type):
        upload_calls.append(key)
        stored[key] = data

    monkeypatch.setattr(auto_runner, "upload_bytes", fake_upload)

    def fail_asset_once(payload):
        create_calls.append(payload)
        raise RuntimeError("asset database temporarily unavailable")

    monkeypatch.setattr(auto_runner, "create_asset", fail_asset_once)
    with pytest.raises(RuntimeError, match="asset database temporarily unavailable"):
        asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))

    checkpoint = storage.get_auto_job("retry-job", "test-user")["details"]["scene_retries"]["1"]["final_rebuild_checkpoint"]
    monkeypatch.setattr(auto_runner, "create_asset", lambda payload: create_calls.append(payload) or payload)
    monkeypatch.setattr(auto_runner, "create_download_url", lambda key: "https://media.example/recovered.mp4")

    result = asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))

    assert result["status"] == "completed"
    assert len(render_calls) == 1
    assert upload_calls == [checkpoint["storage_key"]]
    assert len(create_calls) == 2
    assert create_calls[-1]["id"] == checkpoint["asset_id"]


def test_final_scene_rebuild_uses_cross_process_database_lease(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    held_token = "other-worker-token"
    assert storage.acquire_final_rebuild_lock("retry-job", "test-user", held_token, lease_seconds=1800)
    result = asyncio.run(auto_runner.rebuild_final_after_scene_retry("retry-job", "test-user", 1))
    assert result["status"] == "in_progress"
    assert storage.release_final_rebuild_lock("retry-job", "test-user", held_token)


def test_final_scene_rebuild_lock_is_owner_and_token_scoped(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    assert storage.acquire_final_rebuild_lock("retry-job", "test-user", "worker-a", lease_seconds=1800)
    assert not storage.acquire_final_rebuild_lock("retry-job", "test-user", "worker-b", lease_seconds=1800)
    assert not storage.release_final_rebuild_lock("retry-job", "another-user", "worker-a")
    assert not storage.release_final_rebuild_lock("retry-job", "test-user", "worker-b")
    assert storage.release_final_rebuild_lock("retry-job", "test-user", "worker-a")
    assert storage.acquire_final_rebuild_lock("retry-job", "test-user", "worker-b", lease_seconds=1800)


def test_final_scene_rebuild_expired_lease_can_be_taken_over_safely(monkeypatch, tmp_path):
    _prepare_final_rebuild_case(monkeypatch, tmp_path)
    assert storage.acquire_final_rebuild_lock("retry-job", "test-user", "stale-worker", lease_seconds=60)
    with storage.connect() as db:
        db.execute(
            "UPDATE auto_job_rebuild_locks SET lease_expires_at=? WHERE job_id=?",
            ("2000-01-01T00:00:00+00:00", "retry-job"),
        )
    assert storage.acquire_final_rebuild_lock("retry-job", "test-user", "replacement-worker", lease_seconds=1800)
    assert not storage.release_final_rebuild_lock("retry-job", "test-user", "stale-worker")
    assert storage.release_final_rebuild_lock("retry-job", "test-user", "replacement-worker")
