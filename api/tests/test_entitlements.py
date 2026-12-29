import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app import entitlements, storage


def setup_db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "entitlements.db")
    storage.initialize()
    entitlements.initialize()


def add_queued_job(owner, job_id, now):
    storage.create_auto_job({
        "id": job_id, "owner_id": owner, "prompt": "A sufficiently detailed video prompt",
        "style": "cinematic", "output_format": "youtube-video", "status": "queued",
        "stage": "queued", "progress": 0, "message": "queued",
        "created_at": now, "updated_at": now, "details": {},
    })


def test_free_plan_allows_three_videos_and_blocks_fourth(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    owner = "free-owner"
    now = datetime.now(timezone.utc).isoformat()
    for index in range(3):
        job_id = f"free-job-{index}"
        entitlements.reserve_video(owner, job_id)
        add_queued_job(owner, job_id, now)
    current = entitlements.status(owner)
    assert current["plan"] == "free"
    assert current["video_limit"] == 3
    assert current["videos_used"] == 3
    assert current["videos_remaining"] == 0
    with pytest.raises(HTTPException) as error:
        entitlements.reserve_video(owner, "free-job-over-limit")
    assert error.value.status_code == 402
    assert error.value.detail["code"] == "VIDEO_LIMIT_REACHED"
    assert any(item["kind"] == "limit_reached" for item in entitlements.notifications(owner))


def test_trial_is_opt_in_single_use_and_expires_to_free(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    owner = "trial-owner"
    assert entitlements.status(owner)["trial_eligible"] is True
    active = entitlements.accept_trial(owner)
    assert active["plan"] == "trial"
    assert active["trial_eligible"] is False
    assert active["trial_ends_at"] is not None
    with pytest.raises(HTTPException) as error:
        entitlements.accept_trial(owner)
    assert error.value.status_code == 409

    expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    with storage.connect() as db:
        db.execute("UPDATE entitlement_accounts SET trial_ends_at=? WHERE owner_id=?", (expired, owner))
    after = entitlements.status(owner)
    assert after["plan"] == "free"
    assert after["paid_active"] is False
    assert any(item["kind"] == "trial_expired" for item in entitlements.notifications(owner))


def test_paid_tiers_require_configured_quota_and_explicit_activation(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    owner = "paid-owner"
    with pytest.raises(HTTPException) as error:
        entitlements.activate_paid_plan(owner, "jupiter", "external-payment-123")
    assert error.value.status_code == 409

    entitlements.configure_plan("jupiter", video_limit=20, period_days=30)
    paid = entitlements.activate_paid_plan(owner, "jupiter", "verified-reference-123")
    assert paid["plan"] == "jupiter"
    assert paid["video_limit"] == 20
    assert paid["paid_active"] is True
    assert paid["payment_enabled"] is False


def test_upgrade_request_does_not_activate_or_charge(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    result = entitlements.request_upgrade("request-owner", "saturn")
    assert result["requested_plan"] == "saturn"
    assert result["payment_enabled"] is False
    assert "no charge" in result["message"]
    assert entitlements.status("request-owner")["plan"] == "free"
    assert any(item["kind"] == "upgrade_requested"
               for item in entitlements.notifications("request-owner"))


def test_paid_plan_returns_to_free_without_auto_renewal(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    owner = "paid-expiry-owner"
    entitlements.configure_plan("saturn", video_limit=40, period_days=30)
    entitlements.activate_paid_plan(owner, "saturn", "verified-payment-reference")
    expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    with storage.connect() as db:
        db.execute("UPDATE entitlement_accounts SET period_ends_at=? WHERE owner_id=?", (expired, owner))
    current = entitlements.status(owner)
    assert current["plan"] == "free"
    assert current["paid_active"] is False
    assert any(item["kind"] == "paid_period_ended" for item in entitlements.notifications(owner))


def test_idempotent_reservation_does_not_consume_an_extra_video(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    owner = "idempotent-owner"
    now = datetime.now(timezone.utc).isoformat()
    first = entitlements.reserve_video(owner, "idempotent-job-1", "same-request-key")
    add_queued_job(owner, first["job_id"], now)
    replay = entitlements.reserve_video(owner, "idempotent-job-2", "same-request-key")
    assert replay["job_id"] == "idempotent-job-1"
    assert replay["idempotent"] is True
    assert entitlements.status(owner)["videos_used"] == 1


def test_video_studio_reservations_count_without_auto_studio_jobs(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    owner = "video-studio-owner"
    for index in range(3):
        entitlements.reserve_video(owner, f"provider-task-reservation-{index}")
    assert entitlements.status(owner)["videos_used"] == 3
    with pytest.raises(HTTPException) as error:
        entitlements.reserve_video(owner, "provider-task-reservation-over-limit")
    assert error.value.status_code == 402


def test_releasing_provider_rejection_restores_quota(tmp_path, monkeypatch):
    setup_db(tmp_path, monkeypatch)
    owner = "provider-rejected-owner"
    entitlements.reserve_video(owner, "rejected-task")
    assert entitlements.status(owner)["videos_used"] == 1
    entitlements.release_video_reservation(owner, "rejected-task")
    assert entitlements.status(owner)["videos_used"] == 0


def test_admin_paid_activation_endpoint_stays_offline_by_default(tmp_path, monkeypatch):
    import asyncio
    from app.main import PaidPlanActivation, admin_activate_paid_plan

    setup_db(tmp_path, monkeypatch)
    monkeypatch.delenv("STUDIO_PAYMENTS_ENABLED", raising=False)
    payload = PaidPlanActivation(
        owner_id="offline-owner",
        plan="jupiter",
        payment_reference="test-reference",
    )
    with pytest.raises(HTTPException) as error:
        asyncio.run(admin_activate_paid_plan(payload, None))
    assert error.value.status_code == 503
    assert entitlements.status("offline-owner")["plan"] == "free"
