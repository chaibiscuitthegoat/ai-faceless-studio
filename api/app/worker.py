"""Dedicated Auto Studio worker process.

Run with: python -m app.worker
The worker must share the API's DATABASE_PATH and provider/storage environment.
"""
import asyncio
from datetime import datetime, timedelta, timezone
import logging
import os
import signal
import time
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from .auto_runner import run_auto_job
from .storage import claim_next_auto_job, heartbeat_auto_job, initialize, recover_stale_auto_jobs, record_worker_heartbeat

logger = logging.getLogger("auto_studio.worker")


async def _renew_lease(job_id: str, owner_id: str, worker_id: str, lease_seconds: int) -> None:
    interval = max(10, min(120, lease_seconds // 3))
    while True:
        await asyncio.sleep(interval)
        if not heartbeat_auto_job(job_id, owner_id, worker_id, lease_seconds):
            logger.warning("Lease renewal lost for Auto Studio job %s", job_id)
            return
        lease_expires_at = (datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)).isoformat()
        record_worker_heartbeat(worker_id, "running", job_id, lease_expires_at)


def worker_settings() -> tuple[int, int]:
    poll_seconds = max(1, min(30, int(os.getenv("AUTO_STUDIO_WORKER_POLL_SECONDS", "2"))))
    lease_seconds = max(120, min(7200, int(os.getenv("AUTO_STUDIO_WORKER_LEASE_SECONDS", "7200"))))
    return poll_seconds, lease_seconds


def recovery_interval_seconds() -> int:
    try:
        configured = int(os.getenv("AUTO_STUDIO_WORKER_RECOVERY_INTERVAL_SECONDS", "30"))
    except ValueError:
        configured = 30
    return max(15, min(300, configured))


def _safe_record_worker_heartbeat(worker_id: str, status: str) -> None:
    """Best-effort idle/stopping telemetry; never mask job outcome during cleanup."""
    try:
        record_worker_heartbeat(worker_id, status)
    except Exception:
        logger.exception("Could not record Auto Studio worker %s heartbeat", status)


async def worker_loop(stop: asyncio.Event, worker_id: str | None = None) -> None:
    worker_id = worker_id or str(uuid4())
    poll_seconds, lease_seconds = worker_settings()
    recovery_interval = recovery_interval_seconds()
    next_recovery_at = 0.0
    logger.info("Auto Studio worker %s started", worker_id)
    record_worker_heartbeat(worker_id, "idle")
    while not stop.is_set():
        now = time.monotonic()
        if now >= next_recovery_at:
            try:
                recovery = recover_stale_auto_jobs()
                if recovery.get("requeued_before_generation") or recovery.get("interrupted_after_generation_started"):
                    logger.warning("Auto Studio stale-job recovery: %s", recovery)
            except Exception:
                logger.exception("Auto Studio stale-job recovery check failed")
            next_recovery_at = time.monotonic() + recovery_interval
        job = claim_next_auto_job(worker_id, lease_seconds=lease_seconds)
        if job is None:
            _safe_record_worker_heartbeat(worker_id, "idle")
            try:
                await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
            except asyncio.TimeoutError:
                pass
            continue
        job_id, owner_id = job["id"], job["owner_id"]
        record_worker_heartbeat(worker_id, "running", job_id, job.get("lease_expires_at"))
        heartbeat = asyncio.create_task(_renew_lease(job_id, owner_id, worker_id, lease_seconds))
        production = asyncio.create_task(
            run_auto_job(job_id, owner_id, job["prompt"], job["style"], job["output_format"])
        )
        shutdown = asyncio.create_task(stop.wait())
        try:
            done, _pending = await asyncio.wait(
                (production, heartbeat, shutdown), return_when=asyncio.FIRST_COMPLETED
            )
            if shutdown in done and not production.done():
                # Leave the durable job for lease-based recovery; never start a
                # second local renderer while this worker is shutting down.
                logger.info("Stopping Auto Studio job %s for graceful worker shutdown", job_id)
                production.cancel()
                try:
                    await production
                except asyncio.CancelledError:
                    pass
            elif heartbeat in done and not production.done():
                # This process no longer owns the durable lease. Stop local work so
                # another worker cannot overlap an unowned provider/render operation.
                logger.error("Stopping Auto Studio job %s after losing its worker lease", job_id)
                production.cancel()
                try:
                    await production
                except asyncio.CancelledError:
                    pass
            else:
                await production
        except asyncio.CancelledError:
            production.cancel()
            raise
        except Exception:
            logger.exception("Auto Studio job %s failed unexpectedly", job_id)
        finally:
            if not production.done():
                production.cancel()
                try:
                    await production
                except asyncio.CancelledError:
                    pass
            heartbeat.cancel()
            shutdown.cancel()
            for background_task in (heartbeat, shutdown):
                try:
                    await background_task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    # A heartbeat backend error must not silently terminate the
                    # worker loop. Production was already stopped when the
                    # heartbeat task completed before the job task.
                    logger.exception("Auto Studio worker background task failed")
            _safe_record_worker_heartbeat(worker_id, "idle")
    _safe_record_worker_heartbeat(worker_id, "stopping")
    logger.info("Auto Studio worker %s stopped", worker_id)


async def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    initialize()
    recovery = recover_stale_auto_jobs()
    logger.info("Startup recovery: %s", recovery)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass
    await worker_loop(stop)


if __name__ == "__main__":
    asyncio.run(main())
