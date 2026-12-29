"""Opt-in daily YouTube channel monitoring.

A deployment scheduler calls the internal cron endpoint once per day. Monitoring
only runs for channels whose signed-in owner explicitly enabled it.
"""
import hmac
import os
import time
from datetime import datetime, timezone

from .storage import connect
from . import youtube_integration as youtube


def _ensure_table():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS youtube_monitoring (
            owner_id TEXT PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 0,
            last_attempt_at TEXT,
            last_success_at TEXT,
            last_error TEXT,
            updated_at TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_youtube_monitoring_enabled ON youtube_monitoring(enabled)")


def settings(owner_id: str):
    _ensure_table()
    with connect() as db:
        row = db.execute("SELECT enabled,last_attempt_at,last_success_at,last_error,updated_at FROM youtube_monitoring WHERE owner_id=?", (owner_id,)).fetchone()
    if not row:
        return {"enabled": False, "last_attempt_at": None, "last_success_at": None, "last_error": None}
    result = dict(row)
    result["enabled"] = bool(result["enabled"])
    return result


def set_enabled(owner_id: str, enabled: bool):
    _ensure_table()
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        # Enabling is conditional on a live connection in the same SQL statement.
        # This closes the disconnect/enable race after any earlier UI status check.
        cur = db.execute("""INSERT INTO youtube_monitoring(owner_id,enabled,updated_at)
            SELECT ?,?,?
            WHERE ?=1 OR EXISTS (SELECT 1 FROM youtube_connections WHERE owner_id=?)
            ON CONFLICT(owner_id) DO UPDATE SET enabled=excluded.enabled,
                updated_at=excluded.updated_at,
                last_error=CASE WHEN excluded.enabled=0 THEN NULL ELSE youtube_monitoring.last_error END""",
            (owner_id, int(enabled), now, int(not enabled), owner_id))
        if enabled and cur.rowcount != 1:
            raise LookupError("Connect a YouTube channel before enabling scheduled monitoring.")
    return settings(owner_id)


def _cron_authorized(secret: str | None):
    expected = os.getenv("YOUTUBE_MONITOR_CRON_SECRET", "").strip()
    return bool(expected and secret and hmac.compare_digest(expected, secret))


async def run_daily(secret: str | None):
    if not _cron_authorized(secret):
        raise PermissionError("Scheduled monitor authorization failed.")
    _ensure_table()
    now_epoch = time.time()
    now = datetime.now(timezone.utc).isoformat()
    cutoff = datetime.fromtimestamp(now_epoch - 23 * 3600, timezone.utc).isoformat()
    with connect() as db:
        owners = [r["owner_id"] for r in db.execute(
            "SELECT owner_id FROM youtube_monitoring WHERE enabled=1 AND (last_attempt_at IS NULL OR last_attempt_at<?)",
            (cutoff,)).fetchall()]
    succeeded = 0
    failed = 0
    skipped = 0
    for owner_id in owners:
        # Claim before the network request so overlapping cron invocations do not
        # run the same channel twice in the daily window.
        with connect() as db:
            cur = db.execute("""UPDATE youtube_monitoring SET last_attempt_at=?,last_error=NULL,updated_at=?
                WHERE owner_id=? AND enabled=1 AND (last_attempt_at IS NULL OR last_attempt_at<?)""",
                (now, now, owner_id, cutoff))
            if cur.rowcount != 1:
                skipped += 1
                continue
        try:
            await youtube.overview(owner_id)
            with connect() as db:
                db.execute("UPDATE youtube_monitoring SET last_success_at=?,last_error=NULL,updated_at=? WHERE owner_id=? AND enabled=1",
                           (datetime.now(timezone.utc).isoformat(), datetime.now(timezone.utc).isoformat(), owner_id))
            succeeded += 1
        except Exception as exc:
            # Store a short, sanitized diagnostic; never persist tokens or response bodies.
            message = type(exc).__name__[:80]
            with connect() as db:
                db.execute("UPDATE youtube_monitoring SET last_error=?,updated_at=? WHERE owner_id=? AND enabled=1",
                           (message, datetime.now(timezone.utc).isoformat(), owner_id))
            failed += 1
    return {"checked": len(owners), "succeeded": succeeded, "failed": failed, "skipped": skipped}
