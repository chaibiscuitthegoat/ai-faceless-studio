import asyncio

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
