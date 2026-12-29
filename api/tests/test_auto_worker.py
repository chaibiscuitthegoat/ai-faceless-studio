import asyncio
import hashlib

import pytest

from app import worker


def test_dedicated_worker_claims_and_runs_one_persisted_job(monkeypatch):
    calls = []
    stop = asyncio.Event()
    claimed = {
        "id": "job-123", "owner_id": "owner-1", "prompt": "Original short film",
        "style": "cinematic", "output_format": "youtube-short",
    }

    def claim(worker_id, lease_seconds):
        calls.append(("claim", worker_id, lease_seconds))
        return claimed if len([item for item in calls if item[0] == "claim"]) == 1 else None

    async def run(job_id, owner_id, prompt, style, output_format):
        calls.append(("run", job_id, owner_id, prompt, style, output_format))
        stop.set()

    monkeypatch.setattr(worker, "claim_next_auto_job", claim)
    monkeypatch.setattr(worker, "record_worker_heartbeat", lambda *args, **kwargs: calls.append(("heartbeat", *args)))
    monkeypatch.setattr(worker, "run_auto_job", run)
    asyncio.run(worker.worker_loop(stop, worker_id="worker-test"))

    assert ("claim", "worker-test", 7200) in calls
    assert ("run", "job-123", "owner-1", "Original short film", "cinematic", "youtube-short") in calls
    assert any(item[0] == "heartbeat" and item[1] == "worker-test" for item in calls)


def test_worker_uses_bounded_poll_and_lease_configuration(monkeypatch):
    monkeypatch.setenv("AUTO_STUDIO_WORKER_POLL_SECONDS", "0")
    monkeypatch.setenv("AUTO_STUDIO_WORKER_LEASE_SECONDS", "99999")
    assert worker.worker_settings() == (1, 7200)



def test_reconcile_archives_completed_provider_task_without_duplicate_asset(tmp_path, monkeypatch):
    from app import auto_runner, storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "provider-reconcile.db")
    monkeypatch.setenv("S3_BUCKET", "private-test-bucket")
    storage.initialize()
    now = "2026-12-28T12:00:00+00:00"
    storage.create_project("project-recovery", "Recovery", "brief", now, "owner-recovery")
    storage.save_production_board(
        "project-recovery", "owner-recovery", "Recovery board", "in-production",
        [{"scene_number": 1, "title": "Scene 1", "asset_ids": [], "status": "planned"}],
        "", now,
    )
    storage.create_auto_job({
        "id": "job-recovery", "owner_id": "owner-recovery", "prompt": "brief",
        "style": "cinematic", "output_format": "youtube-short", "created_at": now,
        "updated_at": now, "stage": "interrupted",
        "details": {"project_id": "project-recovery", "provider_tasks": [{
            "scene_number": 1, "provider": "runway", "task_id": "provider-task-1",
            "prompt": "scene prompt", "status": "submitted", "asset_id": None,
        }]},
    })

    async def completed_task(task_id, provider):
        assert (task_id, provider) == ("provider-task-1", "runway")
        return {"status": "SUCCEEDED", "output_url": "https://cdn.example.com/output.mp4"}

    async def download(url):
        assert url.endswith("output.mp4")
        return b"video-bytes"

    uploads = []
    monkeypatch.setattr(auto_runner, "get_video_task", completed_task)
    monkeypatch.setattr(auto_runner, "download_runway_output", download)
    monkeypatch.setattr(auto_runner, "upload_bytes", lambda key, data, content_type: uploads.append((key, data, content_type)))

    first = asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-recovery", "owner-recovery"))
    second = asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-recovery", "owner-recovery"))

    job = storage.get_auto_job("job-recovery", "owner-recovery")
    board = storage.get_production_board("project-recovery", "owner-recovery")
    assert first == {"recovered": 1, "pending": 0, "status": "recovered"}
    assert second == {"recovered": 0, "pending": 0, "status": "nothing_to_archive"}
    assert len(uploads) == 1
    assert job["details"]["completed_scenes"] == 1
    assert board["items"][0]["status"] == "complete"
    assert len(board["items"][0]["asset_ids"]) == 1



def test_reconcile_recovers_uploaded_final_export_without_rerender(tmp_path, monkeypatch):
    from app import auto_runner, storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "final-export-recovery.db")
    monkeypatch.setenv("S3_BUCKET", "private-test-bucket")
    storage.initialize()
    now = "2026-12-28T12:00:00+00:00"
    storage.create_project("project-final", "Final Recovery", "brief", now, "owner-final")
    storage.create_auto_job({
        "id": "job-final", "owner_id": "owner-final", "prompt": "brief",
        "style": "cinematic", "output_format": "youtube-short",
        "status": "failed", "stage": "failed", "created_at": now, "updated_at": now,
        "details": {"project_id": "project-final", "final_export_pending": {
            "asset_id": "stable-final-asset", "storage_key": "projects/project-final/renders/stable-final-asset.mp4",
            "project_id": "project-final", "title": "Recovered final", "prompt": "brief",
            "size_bytes": 11, "source_asset_ids": ["scene-asset-1"],
            "quality_report": {"status": "passed"}, "final_sync_report": {"warnings": []},
            "sha256": hashlib.sha256(b"already-rendered-mp4").hexdigest(),
        }},
    })
    downloads = []
    monkeypatch.setattr(auto_runner, "download_bytes",
                        lambda key: downloads.append(key) or b"already-rendered-mp4")
    monkeypatch.setattr(auto_runner, "validate_rendered_mp4",
                        lambda data, count: {"status": "passed", "scene_count": count})
    monkeypatch.setattr(auto_runner, "create_download_url", lambda key: "https://private.example/download")
    monkeypatch.setattr(auto_runner, "render_video",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not rerender")))

    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-final", "owner-final"))
    job = storage.get_auto_job("job-final", "owner-final")
    asset = storage.get_asset("stable-final-asset", "owner-final")

    assert result == {"recovered": 0, "pending": 0, "status": "recovered_final_export"}
    assert downloads == ["projects/project-final/renders/stable-final-asset.mp4"]
    assert job["status"] == "completed"
    assert job["details"]["recovered_final_export"] is True
    assert asset["metadata"]["recovered_final_export"] is True

def test_scene_archive_upload_failure_remains_recoverable(tmp_path, monkeypatch):
    from app import auto_runner, storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "scene-upload-recovery.db")
    monkeypatch.setenv("S3_BUCKET", "private-test-bucket")
    storage.initialize()
    now = "2026-12-28T12:00:00+00:00"
    storage.create_project("project-upload", "Upload Recovery", "brief", now, "owner-upload")
    storage.save_production_board(
        "project-upload", "owner-upload", "Upload board", "in-production",
        [{"scene_number": 1, "title": "Scene 1", "asset_ids": [], "status": "planned"}],
        "", now,
    )
    storage.create_auto_job({
        "id": "job-upload", "owner_id": "owner-upload", "prompt": "brief",
        "style": "cinematic", "output_format": "youtube-short",
        "created_at": now, "updated_at": now, "stage": "interrupted",
        "details": {"project_id": "project-upload", "provider_tasks": [{
            "scene_number": 1, "provider": "runway", "task_id": "task-upload",
            "prompt": "scene prompt", "status": "submitted", "asset_id": None,
        }]},
    })

    async def completed_task(task_id, provider):
        return {"status": "SUCCEEDED", "output_url": "https://cdn.example.com/scene.mp4"}

    async def download(_url):
        return b"scene-video-bytes"

    attempts = {"count": 0}

    def flaky_upload(_key, _data, _content_type):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OSError("simulated interrupted storage write")

    monkeypatch.setattr(auto_runner, "get_video_task", completed_task)
    monkeypatch.setattr(auto_runner, "download_runway_output", download)
    monkeypatch.setattr(auto_runner, "upload_bytes", flaky_upload)

    with pytest.raises(OSError, match="interrupted storage write"):
        asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-upload", "owner-upload"))

    job = storage.get_auto_job("job-upload", "owner-upload")
    board = storage.get_production_board("project-upload", "owner-upload")
    assert job["details"]["provider_tasks"][0]["status"] == "submitted"
    assert storage.list_assets("project-upload", "owner-upload") == []
    assert board["items"][0]["status"] == "planned"

    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-upload", "owner-upload"))
    asset = storage.list_assets("project-upload", "owner-upload")[0]
    assert result == {"recovered": 1, "pending": 0, "status": "recovered"}
    assert asset["metadata"]["sha256"] == hashlib.sha256(b"scene-video-bytes").hexdigest()
    assert attempts["count"] == 2

def test_scene_recovery_rejects_checksum_mismatch(tmp_path, monkeypatch):
    from app import auto_runner, storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "scene-checksum-mismatch.db")
    monkeypatch.setenv("S3_BUCKET", "private-test-bucket")
    storage.initialize()
    now = "2026-12-28T12:00:00+00:00"
    storage.create_project("project-checksum", "Checksum", "brief", now, "owner-checksum")
    storage.save_production_board(
        "project-checksum", "owner-checksum", "Checksum board", "in-production",
        [{"scene_number": 1, "title": "Scene 1", "asset_ids": [], "status": "planned"}],
        "", now,
    )
    storage.create_auto_job({
        "id": "job-checksum", "owner_id": "owner-checksum", "prompt": "brief",
        "style": "cinematic", "output_format": "youtube-short",
        "created_at": now, "updated_at": now, "stage": "interrupted",
        "details": {"project_id": "project-checksum", "provider_tasks": [{
            "scene_number": 1, "provider": "runway", "task_id": "task-checksum",
            "prompt": "scene prompt", "status": "archiving", "asset_id": None,
            "sha256": hashlib.sha256(b"expected-scene-bytes").hexdigest(),
        }]},
    })

    async def completed_task(_task_id, _provider):
        return {"status": "SUCCEEDED", "output_url": "https://cdn.example.com/scene.mp4"}

    async def download(_url):
        return b"different-scene-bytes"

    uploads = []
    monkeypatch.setattr(auto_runner, "get_video_task", completed_task)
    monkeypatch.setattr(auto_runner, "download_runway_output", download)
    monkeypatch.setattr(auto_runner, "upload_bytes", lambda *args: uploads.append(args))

    with pytest.raises(ValueError, match="checksum"):
        asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-checksum", "owner-checksum"))

    assert uploads == []
    assert storage.list_assets("project-checksum", "owner-checksum") == []


def test_worker_stops_production_when_lease_renewal_is_lost(monkeypatch):
    calls = []
    stop = asyncio.Event()
    claimed = {
        "id": "job-lease-lost", "owner_id": "owner-1", "prompt": "Brief",
        "style": "cinematic", "output_format": "youtube-short",
    }
    claim_count = {"value": 0}

    def claim(_worker_id, *, lease_seconds):
        assert lease_seconds == 7200
        claim_count["value"] += 1
        if claim_count["value"] == 1:
            return claimed
        stop.set()
        return None

    async def lost_lease(*_args):
        await asyncio.sleep(0)
        return None

    async def run(*_args):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            calls.append("production_cancelled")
            raise

    monkeypatch.setattr(worker, "claim_next_auto_job", claim)
    monkeypatch.setattr(worker, "record_worker_heartbeat", lambda *args, **kwargs: None)
    monkeypatch.setattr(worker, "_renew_lease", lost_lease)
    monkeypatch.setattr(worker, "run_auto_job", run)

    asyncio.run(worker.worker_loop(stop, worker_id="worker-lease-test"))

    assert "production_cancelled" in calls
    assert claim_count["value"] == 2


def test_persisted_auto_job_is_claimed_once_with_owner_and_lease(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from app import storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "worker-queue-integration.db")
    storage.initialize()
    now = datetime.now(timezone.utc).isoformat()
    created = storage.create_auto_job({
        "id": "persisted-queue-job",
        "owner_id": "queue-owner",
        "prompt": "An original short story about a floating library.",
        "style": "cinematic",
        "output_format": "youtube-short",
        "status": "queued",
        "stage": "queued",
        "created_at": now,
        "updated_at": now,
    })

    assert created["status"] == "queued"
    claimed = storage.claim_next_auto_job("integration-worker", lease_seconds=900)

    assert claimed is not None
    assert claimed["id"] == created["id"]
    assert claimed["owner_id"] == "queue-owner"
    assert claimed["status"] == "running"
    assert claimed["stage"] == "starting"
    assert claimed["worker_id"] == "integration-worker"
    assert claimed["attempt_count"] == 1
    assert datetime.fromisoformat(claimed["lease_expires_at"]) > datetime.now(timezone.utc)
    assert storage.claim_next_auto_job("second-worker", lease_seconds=900) is None
    assert storage.get_auto_job(created["id"], "another-owner") is None

def test_worker_graceful_shutdown_cancels_active_production(tmp_path, monkeypatch):
    calls = []
    stop = asyncio.Event()
    started = asyncio.Event()
    claimed = {
        "id": "job-shutdown", "owner_id": "owner-shutdown", "prompt": "Brief",
        "style": "cinematic", "output_format": "youtube-short",
    }
    claim_count = {"value": 0}

    def claim(_worker_id, *, lease_seconds):
        claim_count["value"] += 1
        return claimed if claim_count["value"] == 1 else None

    async def renew(*_args):
        await asyncio.Event().wait()

    async def run(*_args):
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            calls.append("production_cancelled")
            raise

    async def request_shutdown():
        await started.wait()
        stop.set()

    monkeypatch.setattr(worker, "claim_next_auto_job", claim)
    monkeypatch.setattr(worker, "record_worker_heartbeat", lambda *args, **kwargs: None)
    monkeypatch.setattr(worker, "_renew_lease", renew)
    monkeypatch.setattr(worker, "run_auto_job", run)

    async def scenario():
        shutdown_request = asyncio.create_task(request_shutdown())
        await worker.worker_loop(stop, worker_id="worker-shutdown-test")
        await shutdown_request

    asyncio.run(scenario())

    assert calls == ["production_cancelled"]
    assert claim_count["value"] == 1

def test_reconcile_final_export_reuses_persisted_asset_after_url_failure(tmp_path, monkeypatch):
    from app import auto_runner, storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "final-url-recovery.db")
    monkeypatch.setenv("S3_BUCKET", "private-test-bucket")
    storage.initialize()
    now = "2026-12-28T12:00:00+00:00"
    storage.create_project("project-url", "URL Recovery", "brief", now, "owner-url")
    final_id = "stable-final-url-asset"
    final_key = f"projects/project-url/renders/{final_id}.mp4"
    stored_bytes = b"verified-final-mp4"
    expected_hash = hashlib.sha256(stored_bytes).hexdigest()
    existing = storage.create_asset({
        "id": final_id, "project_id": "project-url", "owner_id": "owner-url",
        "name": "Already archived final", "asset_type": "video",
        "source_url": f"s3://private-test-bucket/{final_key}",
        "provider": "auto-studio-render", "prompt": "brief", "created_at": now,
        "metadata": {"storage_key": final_key, "content_type": "video/mp4",
                     "size_bytes": len(stored_bytes), "durable": True, "rendered": True,
                     "sha256": expected_hash, "quality_report": {"status": "passed"}},
    })
    storage.create_auto_job({
        "id": "job-url", "owner_id": "owner-url", "prompt": "brief",
        "style": "cinematic", "output_format": "youtube-short",
        "status": "failed", "stage": "failed", "created_at": now, "updated_at": now,
        "details": {"project_id": "project-url", "final_export_pending": {
            "asset_id": final_id, "storage_key": final_key, "project_id": "project-url",
            "title": "Already archived final", "prompt": "brief",
            "size_bytes": len(stored_bytes), "source_asset_ids": ["scene-1"],
            "sha256": expected_hash,
            "quality_report": {"status": "passed"},
            "final_sync_report": {"warnings": []},
        }},
    })

    downloads = []
    monkeypatch.setattr(auto_runner, "download_bytes",
                        lambda key: downloads.append(key) or stored_bytes)
    monkeypatch.setattr(auto_runner, "validate_rendered_mp4",
                        lambda data, count: {"status": "passed", "scene_count": count})
    monkeypatch.setattr(auto_runner, "create_download_url",
                        lambda key: f"https://private.example/{key}")

    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-url", "owner-url"))
    job = storage.get_auto_job("job-url", "owner-url")
    assets = storage.list_assets("project-url", "owner-url")

    assert result == {"recovered": 0, "pending": 0, "status": "recovered_final_export"}
    assert downloads == [final_key]
    assert len(assets) == 1
    assert assets[0]["id"] == existing["id"]
    assert job["status"] == "completed"
    assert job["stage"] == "complete"
    assert job["details"]["final_asset"]["id"] == final_id
    assert job["details"]["final_asset_id"] == final_id
    assert job["details"]["download_url"] == f"https://private.example/{final_key}"
    assert "final_export_pending" not in job["details"]

def test_final_export_recovery_rejects_existing_asset_with_mismatched_storage_key(tmp_path, monkeypatch):
    from app import auto_runner, storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "final-mismatch.db")
    monkeypatch.setenv("S3_BUCKET", "private-test-bucket")
    storage.initialize()
    now = "2026-12-28T12:00:00+00:00"
    storage.create_project("project-mismatch", "Mismatch", "brief", now, "owner-mismatch")
    final_id = "expected-final-asset"
    expected_key = f"projects/project-mismatch/renders/{final_id}.mp4"
    storage.create_asset({
        "id": final_id, "project_id": "project-mismatch", "owner_id": "owner-mismatch",
        "name": "Mismatched asset", "asset_type": "video",
        "source_url": f"s3://private-test-bucket/{expected_key}",
        "provider": "auto-studio-render", "prompt": "brief", "created_at": now,
        "metadata": {"storage_key": "projects/another-project/renders/other.mp4",
                     "content_type": "video/mp4", "size_bytes": 123},
    })
    storage.create_auto_job({
        "id": "job-mismatch", "owner_id": "owner-mismatch", "prompt": "brief",
        "style": "cinematic", "output_format": "youtube-short",
        "status": "failed", "stage": "failed", "created_at": now, "updated_at": now,
        "details": {"project_id": "project-mismatch", "final_export_pending": {
            "asset_id": final_id, "storage_key": expected_key, "project_id": "project-mismatch",
            "title": "Expected final", "prompt": "brief", "source_asset_ids": [],
        }},
    })
    monkeypatch.setattr(auto_runner, "create_download_url",
                        lambda _key: (_ for _ in ()).throw(AssertionError("must not sign mismatched asset")))

    with pytest.raises(ValueError, match="does not match"):
        asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-mismatch", "owner-mismatch"))

    job = storage.get_auto_job("job-mismatch", "owner-mismatch")
    assert job["status"] == "failed"
    assert "final_export_pending" in job["details"]

def test_embedded_api_worker_uses_shared_lease_safe_worker_loop(monkeypatch):
    from app import main

    calls = []

    async def fake_worker_loop(stop, worker_id):
        calls.append((stop.is_set(), worker_id))

    monkeypatch.setattr(worker, "worker_loop", fake_worker_loop)
    asyncio.run(main._auto_job_worker("embedded-worker-test"))

    assert calls == [(False, "embedded-worker-test")]



def test_worker_periodically_checks_for_stale_jobs_without_restart(monkeypatch):
    recoveries = []
    claims = {"count": 0}
    monotonic_values = iter([0.0, 0.0, 31.0, 31.0])
    stop = asyncio.Event()

    def recover():
        recoveries.append("checked")
        return {"requeued_before_generation": 0, "interrupted_after_generation_started": 0}

    def claim(_worker_id, *, lease_seconds):
        claims["count"] += 1
        if claims["count"] == 2:
            stop.set()
        return None

    async def immediate_timeout(awaitable, timeout):
        if hasattr(awaitable, "close"):
            awaitable.close()
        raise asyncio.TimeoutError

    monkeypatch.setattr(worker, "recover_stale_auto_jobs", recover)
    monkeypatch.setattr(worker, "claim_next_auto_job", claim)
    monkeypatch.setattr(worker, "record_worker_heartbeat", lambda *args, **kwargs: None)
    monkeypatch.setattr(worker, "time", type("Clock", (), {"monotonic": staticmethod(lambda: next(monotonic_values))})())
    monkeypatch.setattr(worker.asyncio, "wait_for", immediate_timeout)

    asyncio.run(worker.worker_loop(stop, worker_id="worker-periodic-recovery"))

    assert recoveries == ["checked", "checked"]
    assert claims["count"] == 2


def test_worker_recovery_interval_is_bounded(monkeypatch):
    monkeypatch.setenv("AUTO_STUDIO_WORKER_RECOVERY_INTERVAL_SECONDS", "1")
    assert worker.recovery_interval_seconds() == 15
    monkeypatch.setenv("AUTO_STUDIO_WORKER_RECOVERY_INTERVAL_SECONDS", "9999")
    assert worker.recovery_interval_seconds() == 300
    monkeypatch.setenv("AUTO_STUDIO_WORKER_RECOVERY_INTERVAL_SECONDS", "invalid")
    assert worker.recovery_interval_seconds() == 30



def test_worker_survives_heartbeat_task_exception_after_stopping_job(monkeypatch):
    calls = []
    stop = asyncio.Event()
    claim_count = {"value": 0}

    def claim(_worker_id, *, lease_seconds):
        claim_count["value"] += 1
        if claim_count["value"] == 1:
            return {
                "id": "job-heartbeat-error", "owner_id": "owner-1",
                "prompt": "brief", "style": "cinematic", "output_format": "youtube-short",
            }
        stop.set()
        return None

    async def broken_heartbeat(*_args, **_kwargs):
        raise OSError("heartbeat database unavailable")

    async def production(*_args):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            calls.append("production_cancelled")
            raise

    monkeypatch.setattr(worker, "claim_next_auto_job", claim)
    monkeypatch.setattr(worker, "record_worker_heartbeat", lambda *args, **kwargs: None)
    monkeypatch.setattr(worker, "_renew_lease", broken_heartbeat)
    monkeypatch.setattr(worker, "run_auto_job", production)

    asyncio.run(worker.worker_loop(stop, worker_id="worker-heartbeat-error"))

    assert calls == ["production_cancelled"]
    assert claim_count["value"] == 2


def test_worker_continues_when_idle_heartbeat_telemetry_fails(monkeypatch):
    stop = asyncio.Event()
    claims = {"count": 0}
    heartbeat_calls = []

    def claim(_worker_id, *, lease_seconds):
        claims["count"] += 1
        if claims["count"] >= 2:
            stop.set()
        return None

    def heartbeat(_worker_id, status, *_args, **_kwargs):
        heartbeat_calls.append(status)
        if status == "idle" and heartbeat_calls.count("idle") >= 2:
            raise OSError("temporary heartbeat telemetry outage")

    async def immediate_timeout(awaitable, timeout):
        if hasattr(awaitable, "close"):
            awaitable.close()
        raise asyncio.TimeoutError

    monkeypatch.setattr(worker, "claim_next_auto_job", claim)
    monkeypatch.setattr(worker, "record_worker_heartbeat", heartbeat)
    monkeypatch.setattr(worker, "recover_stale_auto_jobs", lambda: {})
    monkeypatch.setattr(worker, "asyncio", worker.asyncio)
    monkeypatch.setattr(worker.asyncio, "wait_for", immediate_timeout)

    asyncio.run(worker.worker_loop(stop, worker_id="worker-idle-heartbeat-error"))

    assert claims["count"] == 2
    assert heartbeat_calls.count("idle") >= 2
    assert "stopping" in heartbeat_calls
