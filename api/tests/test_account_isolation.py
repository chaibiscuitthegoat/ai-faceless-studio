from app import entitlements, storage
from app.auth import require_user
from app.main import app
from fastapi.testclient import TestClient


def test_auto_jobs_and_operations_are_isolated_between_accounts(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "account-job-isolation.db")
    storage.initialize()
    storage.create_auto_job({
        "id": "alice-private-job",
        "owner_id": "alice",
        "prompt": "Alice's private production prompt",
        "style": "cinematic",
        "output_format": "youtube-short",
        "status": "queued",
        "stage": "queued",
        "progress": 0,
        "message": "Queued",
        "details": {"private_marker": "alice-only"},
        "created_at": "2026-12-29T00:00:00Z",
        "updated_at": "2026-12-29T00:00:00Z",
    })

    try:
        app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
        with TestClient(app) as client:
            assert client.get("/api/auto/jobs").json()["jobs"] == []
            assert client.get("/api/auto/jobs/alice-private-job").status_code == 404
            assert client.post("/api/auto/jobs/alice-private-job/cancel").status_code == 404
            assert client.post("/api/auto/jobs/alice-private-job/reconcile").status_code == 404
            analytics = client.get("/api/operations/analytics")
            assert analytics.status_code == 200
            assert "alice-private-job" not in analytics.text
            assert "alice-only" not in analytics.text
            overview = client.get("/api/operations/overview")
            assert overview.status_code == 200
            assert overview.json()["total_jobs"] == 0
    finally:
        app.dependency_overrides.pop(require_user, None)


def test_entitlement_notifications_are_private_between_accounts(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "account-notification-isolation.db")
    storage.initialize()
    entitlements.initialize()
    entitlements.status("alice")  # Initialize entitlement-owned tables before creating the notification.
    entitlements.request_upgrade("alice", "jupiter")
    with storage.connect() as db:
        notification = db.execute(
            "SELECT id FROM entitlement_notifications WHERE owner_id=? ORDER BY created_at DESC LIMIT 1",
            ("alice",),
        ).fetchone()
    assert notification is not None

    try:
        app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
        with TestClient(app) as client:
            listed = client.get("/api/entitlements/notifications")
            assert listed.status_code == 200
            assert listed.json()["notifications"] == []
            read = client.post(f"/api/entitlements/notifications/{notification['id']}/read")
            assert read.status_code == 404
    finally:
        app.dependency_overrides.pop(require_user, None)
