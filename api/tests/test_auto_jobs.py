import pytest

from app import storage


def test_auto_job_progress_is_persistent_and_owner_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "jobs.db")
    storage.initialize()
    job = storage.create_auto_job({
        "id": "job-1", "owner_id": "owner-a", "prompt": "A short original film",
        "style": "cinematic", "output_format": "youtube-short",
        "created_at": "2026-12-27T00:00:00Z", "updated_at": "2026-12-27T00:00:00Z",
    })
    assert job["status"] == "queued"
    assert storage.get_auto_job("job-1", "owner-b") is None
    updated = storage.update_auto_job("job-1", "owner-a", {
        "status": "running", "stage": "rendering", "progress": 80,
        "message": "Rendering", "details": {"project_id": "project-a"},
        "updated_at": "2026-12-27T00:01:00Z",
    })
    assert updated["progress"] == 80
    assert updated["details"]["project_id"] == "project-a"
    assert storage.list_auto_jobs("owner-a")[0]["id"] == "job-1"
    assert storage.list_auto_jobs("owner-b") == []


def test_auto_job_updates_cannot_change_owner_or_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "jobs-safe.db")
    storage.initialize()
    storage.create_auto_job({
        "id": "job-2", "owner_id": "owner-a", "prompt": "Original prompt",
        "style": "cinematic", "output_format": "youtube-video",
        "created_at": "now", "updated_at": "now",
    })
    updated = storage.update_auto_job("job-2", "owner-a", {
        "owner_id": "owner-b", "prompt": "Changed", "progress": 20,
    })
    assert updated["owner_id"] == "owner-a"
    assert updated["prompt"] == "Original prompt"
    assert updated["progress"] == 20
