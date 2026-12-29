import asyncio
import hashlib

import pytest

from app import auto_runner


def _pending_export(data: bytes) -> dict:
    return {
        "asset_id": "final-1",
        "storage_key": "projects/project-1/renders/final-1.mp4",
        "project_id": "project-1",
        "title": "Final",
        "prompt": "A test video",
        "source_asset_ids": ["scene-1", "scene-2"],
        "sha256": hashlib.sha256(data).hexdigest(),
        "quality_report": {"status": "passed"},
        "final_sync_report": {"status": "passed"},
    }


def test_recovery_verifies_private_bytes_even_when_asset_record_exists(monkeypatch):
    data = b"valid-mp4-test-payload" * 100
    pending = _pending_export(data)
    existing_asset = {
        "id": "final-1",
        "project_id": "project-1",
        "source_url": "s3://test-bucket/projects/project-1/renders/final-1.mp4",
        "metadata": {
            "storage_key": pending["storage_key"],
            "content_type": "video/mp4",
            "size_bytes": len(data),
            "quality_report": {"status": "passed"},
        },
    }
    calls = {"download": [], "validate": [], "updated": []}
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    monkeypatch.setattr(auto_runner, "get_auto_job", lambda job_id, owner: {
        "id": job_id, "details": {"project_id": "project-1", "final_export_pending": pending},
    })
    monkeypatch.setattr(auto_runner, "get_asset", lambda asset_id, owner: existing_asset)
    monkeypatch.setattr(auto_runner, "download_bytes", lambda key: calls["download"].append(key) or data)
    monkeypatch.setattr(auto_runner, "validate_rendered_mp4",
                        lambda payload, count: calls["validate"].append((payload, count)) or {"status": "passed"})
    monkeypatch.setattr(auto_runner, "create_download_url", lambda key: "https://signed.example/fresh")
    monkeypatch.setattr(auto_runner, "update_auto_job",
                        lambda job_id, owner, update: calls["updated"].append(update))

    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-1", "owner-1"))

    assert result["status"] == "recovered_final_export"
    assert calls["download"] == [pending["storage_key"]]
    assert calls["validate"] == [(data, 2)]
    assert calls["updated"][0]["status"] == "completed"
    assert "final_export_pending" not in calls["updated"][0]["details"]


def test_recovery_rejects_private_object_with_wrong_checksum(monkeypatch):
    data = b"valid-mp4-test-payload" * 100
    pending = _pending_export(data)
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    monkeypatch.setattr(auto_runner, "get_auto_job", lambda job_id, owner: {
        "id": job_id, "details": {"project_id": "project-1", "final_export_pending": pending},
    })
    monkeypatch.setattr(auto_runner, "get_asset", lambda asset_id, owner: None)
    monkeypatch.setattr(auto_runner, "download_bytes", lambda key: b"corrupted-private-object" * 100)

    with pytest.raises(ValueError, match="checksum"):
        asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-1", "owner-1"))



def test_uncertain_provider_submission_requires_manual_review_without_resubmitting(monkeypatch):
    updates = []
    submission = {
        "scene_number": 2,
        "provider": "runway",
        "task_id": None,
        "prompt": "Detailed scene prompt",
        "status": "provider_submission_started",
    }
    monkeypatch.setattr(auto_runner, "get_auto_job", lambda job_id, owner: {
        "id": job_id,
        "details": {"project_id": "project-1", "provider_tasks": [submission]},
    })
    monkeypatch.setattr(auto_runner, "update_auto_job",
                        lambda job_id, owner, values: updates.append(values))

    async def no_provider_poll(*_args, **_kwargs):
        raise AssertionError("uncertain submissions must not be polled or resubmitted")

    monkeypatch.setattr(auto_runner, "get_video_task", no_provider_poll)
    monkeypatch.setattr(auto_runner, "create_video_task", no_provider_poll)

    result = asyncio.run(auto_runner.reconcile_archived_provider_tasks("job-1", "owner-1"))

    assert result == {"recovered": 0, "pending": 1, "status": "manual_review_required"}
    assert updates[0]["stage"] == "provider_submission_uncertain"
    assert updates[0]["details"]["provider_tasks"][0]["recovery_status"] == "manual_review_required"
