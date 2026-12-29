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
    for alert in summary["alerts"]:
        assert alert["severity"] in {"warning", "critical"}
        assert alert["recommended_action"]


def test_stale_job_recovery_creates_owner_scoped_incident_and_review_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "incidents.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    storage.create_auto_job(_job("safe-job", "owner-a", "running"))
    storage.create_auto_job(_job("paid-job", "owner-a", "running"))
    storage.create_auto_job(_job("other-owner-job", "owner-b", "running"))
    with storage.connect() as db:
        db.execute("UPDATE auto_studio_jobs SET stage='planning',lease_expires_at=? WHERE id='safe-job'", ("2000-01-01T00:00:00+00:00",))
        db.execute("UPDATE auto_studio_jobs SET stage='generating_video',lease_expires_at=? WHERE id='paid-job'", ("2000-01-01T00:00:00+00:00",))
        db.execute("UPDATE auto_studio_jobs SET stage='generating_video',lease_expires_at=? WHERE id='other-owner-job'", ("2000-01-01T00:00:00+00:00",))

    result = storage.recover_stale_auto_jobs()
    incidents = storage.list_owner_auto_incidents("owner-a")

    assert result == {"requeued_before_generation": 1, "interrupted_after_generation_started": 2}
    assert {item["recommendation"] for item in incidents} == {"safe_to_resume", "review_before_retry"}
    assert len(storage.list_owner_auto_incidents("owner-b")) == 1
    incident = next(item for item in incidents if item["job_id"] == "safe-job")
    reviewed = storage.review_auto_incident(incident["id"], "owner-a", "Checked queue state.")
    assert reviewed["status"] == "reviewed"
    assert storage.review_auto_incident(incident["id"], "owner-a")["status"] == "reviewed"
    assert storage.review_auto_incident(incident["id"], "owner-b") is None


def test_stale_recovery_incident_creation_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "incident-idempotent.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    storage.create_auto_job(_job("once-job", "owner-a", "running"))
    with storage.connect() as db:
        db.execute("UPDATE auto_studio_jobs SET stage='rendering',lease_expires_at=? WHERE id='once-job'", ("2000-01-01T00:00:00+00:00",))
    storage.recover_stale_auto_jobs()
    storage.recover_stale_auto_jobs()
    assert len(storage.list_owner_auto_incidents("owner-a")) == 1


def test_auto_analytics_are_owner_scoped_and_summarize_terminal_jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "analytics.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    storage.create_auto_job(_job("done-a", "owner-a", "completed") | {"style": "cinematic", "output_format": "youtube-short"})
    storage.create_auto_job(_job("failed-a", "owner-a", "failed") | {"style": "cinematic", "output_format": "youtube-short"})
    storage.create_auto_job(_job("running-a", "owner-a", "running") | {"style": "anime", "output_format": "youtube-video"})
    storage.create_auto_job(_job("other-done", "owner-b", "completed"))
    with storage.connect() as db:
        db.execute("UPDATE auto_studio_jobs SET created_at=?,updated_at=? WHERE id='done-a'",
                   ("2026-12-28T10:00:00+00:00", "2026-12-28T10:02:00+00:00"))
        db.execute("UPDATE auto_studio_jobs SET created_at=?,updated_at=? WHERE id='failed-a'",
                   ("2026-12-28T10:00:00+00:00", "2026-12-28T10:04:00+00:00"))

    analytics = storage.get_owner_auto_analytics("owner-a")

    assert analytics["sample_size"] == 3
    assert analytics["completed"] == 1
    assert analytics["failed"] == 1
    assert analytics["terminal_jobs"] == 2
    assert analytics["failure_rate_percent"] == 50.0
    assert analytics["average_terminal_duration_seconds"] == 180.0
    assert analytics["by_style"]["cinematic"]["total"] == 2
    assert "other-done" not in str(analytics)


def test_auto_analytics_handles_empty_history(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "analytics-empty.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    storage.initialize()
    analytics = storage.get_owner_auto_analytics("owner-empty")
    assert analytics["sample_size"] == 0
    assert analytics["failure_rate_percent"] is None
    assert analytics["average_terminal_duration_seconds"] is None


def test_admin_operations_health_requires_admin_secret_and_exposes_no_credentials(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "admin-health.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("STUDIO_ADMIN_SECRET", "test-admin-secret")
    monkeypatch.setenv("SUPABASE_URL", "https://auth.example.test")
    monkeypatch.setenv("STUDIO_PAYMENTS_ENABLED", "false")
    monkeypatch.setenv("S3_BUCKET", "private-bucket")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "never-return-this")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "never-return-this-either")
    storage.initialize()
    storage.record_worker_heartbeat("health-worker", "idle")

    with TestClient(app) as client:
        denied = client.get("/api/admin/operations/health")
        assert denied.status_code == 401
        response = client.get(
            "/api/admin/operations/health",
            headers={"Authorization": "Bearer test-admin-secret"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["database"]["status"] == "healthy"
    assert payload["workers"]["active"] >= 1
    assert payload["checks"]["payments_offline"] is True
    serialized = str(payload)
    assert "never-return-this" not in serialized
    assert "test-admin-secret" not in serialized
    assert "private-bucket" not in serialized


def test_admin_operations_health_reports_database_failure_without_secrets(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_module
    from app.main import app

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "admin-health-failure.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("STUDIO_ADMIN_SECRET", "health-secret")
    monkeypatch.setattr(
        main_module,
        "connect",
        lambda: (_ for _ in ()).throw(RuntimeError("database unavailable")),
    )
    with TestClient(app) as client:
        response = client.get(
            "/api/admin/operations/health",
            headers={"Authorization": "Bearer health-secret"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["database"]["status"] == "unavailable"
    assert "database unavailable" not in str(payload)
