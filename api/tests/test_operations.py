from datetime import datetime, timezone

from app import storage


def _job(job_id: str, owner_id: str, status: str):
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": job_id, "owner_id": owner_id, "prompt": "A short original film",
        "style": "cinematic", "output_format": "youtube-short",
        "status": status, "stage": status, "progress": 0,
        "message": "test", "details": {}, "created_at": now, "updated_at": now,
    }


def test_operations_summary_is_owner_scoped_and_counts_queue_states(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "operations.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    storage.create_auto_job(_job("queued-a", "owner-a", "queued"))
    storage.create_auto_job(_job("running-a", "owner-a", "running"))
    storage.create_auto_job(_job("done-b", "owner-b", "completed"))
    storage.record_worker_heartbeat("worker-test", "running", "running-a")

    summary = storage.get_owner_operations_summary("owner-a")

    assert summary["jobs"]["queued"] == 1
    assert summary["jobs"]["running"] == 1
    assert summary["jobs"]["completed"] == 0
    assert summary["total_jobs"] == 2
    assert summary["workers"]["active"] == 1
    assert summary["workers"]["running"] == 1
    assert summary["oldest_queued_age_seconds"] is not None


def test_stale_worker_heartbeat_is_not_counted_as_active(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "stale.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    storage.record_worker_heartbeat("worker-old", "idle")
    with storage.connect() as db:
        db.execute(
            "UPDATE worker_heartbeats SET last_seen_at=? WHERE worker_id=?",
            ("2000-01-01T00:00:00+00:00", "worker-old"),
        )

    summary = storage.get_owner_operations_summary("owner-a")

    assert summary["workers"]["active"] == 0
    assert summary["workers"]["running"] == 0


def test_operations_summary_reports_queue_and_worker_health(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "health.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    storage.create_auto_job(_job("queued-health", "owner-a", "queued"))

    summary = storage.get_owner_operations_summary("owner-a")

    assert summary["queue_health"] == "waiting_for_worker"
    assert summary["workers"]["health"] == "offline"
    assert summary["jobs"]["queued"] == 1

    storage.record_worker_heartbeat("worker-health", "idle")
    summary = storage.get_owner_operations_summary("owner-a")
    assert summary["queue_health"] == "queued"
    assert summary["workers"]["health"] == "online"


def test_operations_summary_emits_worker_backlog_and_expired_lease_alerts(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "alerts.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    storage.create_auto_job(_job("queued-alert", "owner-a", "queued"))
    storage.create_auto_job(_job("running-alert", "owner-a", "running"))

    with storage.connect() as db:
        db.execute(
            "UPDATE auto_studio_jobs SET lease_expires_at=? WHERE id=?",
            ("2000-01-01T00:00:00+00:00", "running-alert"),
        )

    summary = storage.get_owner_operations_summary("owner-a")
    codes = {alert["code"] for alert in summary["alerts"]}

    assert "worker_offline" in codes
    assert "expired_job_lease" in codes
    assert summary["stale_running_jobs"] == 1
