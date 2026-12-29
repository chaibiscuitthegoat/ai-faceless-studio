"""Server-side plans, quota reservations, opt-in trials and account notifications.

Paid plan quotas intentionally start unconfigured. An administrator must set them
before activating a paid tier; this module never invents prices or auto-charges users.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from .storage import connect

PLANS = ("free", "trial", "jupiter", "saturn", "neptune")
PAID_PLANS = ("jupiter", "saturn", "neptune")
DEFAULTS = {
    "free": {"video_limit": 3, "period_days": 30, "trial_days": 0},
    "trial": {"video_limit": 3, "period_days": 7, "trial_days": 7},
    "jupiter": {"video_limit": None, "period_days": 30, "trial_days": 0},
    "saturn": {"video_limit": None, "period_days": 30, "trial_days": 0},
    "neptune": {"video_limit": None, "period_days": 30, "trial_days": 0},
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def initialize() -> None:
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS entitlement_accounts (
            owner_id TEXT PRIMARY KEY, plan TEXT NOT NULL DEFAULT 'free',
            period_started_at TEXT NOT NULL, period_ends_at TEXT NOT NULL,
            trial_used INTEGER NOT NULL DEFAULT 0, trial_started_at TEXT,
            trial_ends_at TEXT, paid_active INTEGER NOT NULL DEFAULT 0,
            payment_reference TEXT, updated_at TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS entitlement_plan_limits (
            plan TEXT PRIMARY KEY, video_limit INTEGER, period_days INTEGER NOT NULL,
            trial_days INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS entitlement_reservations (
            job_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, plan TEXT NOT NULL,
            period_started_at TEXT NOT NULL, idempotency_key TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(owner_id, idempotency_key)
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_entitlement_reservations_owner_period ON entitlement_reservations(owner_id, period_started_at)")
        db.execute("""CREATE TABLE IF NOT EXISTS entitlement_notifications (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kind TEXT NOT NULL,
            title TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL,
            read_at TEXT
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_entitlement_notifications_owner ON entitlement_notifications(owner_id, created_at DESC)")
        now = _iso(_now())
        for plan, config in DEFAULTS.items():
            db.execute("""INSERT INTO entitlement_plan_limits
                (plan,video_limit,period_days,trial_days,enabled,updated_at)
                VALUES(?,?,?,?,1,?) ON CONFLICT(plan) DO NOTHING""",
                (plan, config["video_limit"], config["period_days"], config["trial_days"], now))


def _notify(db: Any, owner_id: str, kind: str, title: str, message: str) -> None:
    import uuid
    db.execute("""INSERT INTO entitlement_notifications
        (id,owner_id,kind,title,message,created_at) VALUES(?,?,?,?,?,?)""",
        (str(uuid.uuid4()), owner_id, kind, title, message, _iso(_now())))


def _ensure_account(db: Any, owner_id: str) -> dict:
    now = _now()
    free_config = db.execute("SELECT period_days FROM entitlement_plan_limits WHERE plan='free'").fetchone()
    free_period_days = int(free_config["period_days"]) if free_config else 30
    row = db.execute("SELECT * FROM entitlement_accounts WHERE owner_id=?", (owner_id,)).fetchone()
    if row is None:
        db.execute("""INSERT INTO entitlement_accounts
            (owner_id,plan,period_started_at,period_ends_at,updated_at)
            VALUES(?,?,?,?,?) ON CONFLICT(owner_id) DO NOTHING""",
            (owner_id, "free", _iso(now), _iso(now + timedelta(days=free_period_days)), _iso(now)))
        row = db.execute("SELECT * FROM entitlement_accounts WHERE owner_id=?", (owner_id,)).fetchone()
    account = dict(row)
    if account["plan"] == "trial" and account.get("trial_ends_at"):
        if datetime.fromisoformat(account["trial_ends_at"]) <= now:
            db.execute("""UPDATE entitlement_accounts SET plan='free',paid_active=0,
                period_started_at=?,period_ends_at=?,updated_at=? WHERE owner_id=?""",
                (_iso(now), _iso(now + timedelta(days=free_period_days)), _iso(now), owner_id))
            _notify(db, owner_id, "trial_expired", "Your PRO trial has ended",
                    "Your account is now on the Free plan. Choose a paid plan only if you want to upgrade; no payment was taken.")
            account = dict(db.execute("SELECT * FROM entitlement_accounts WHERE owner_id=?", (owner_id,)).fetchone())
    elif datetime.fromisoformat(account["period_ends_at"]) <= now and account["plan"] in PAID_PLANS:
        db.execute("""UPDATE entitlement_accounts SET plan='free',paid_active=0,
            period_started_at=?,period_ends_at=?,updated_at=? WHERE owner_id=?""",
            (_iso(now), _iso(now + timedelta(days=free_period_days)), _iso(now), owner_id))
        _notify(db, owner_id, "paid_period_ended", "Your paid plan period has ended",
                "Your account has returned to Free. No automatic renewal or charge was made.")
        account = dict(db.execute("SELECT * FROM entitlement_accounts WHERE owner_id=?", (owner_id,)).fetchone())
    elif datetime.fromisoformat(account["period_ends_at"]) <= now and account["plan"] == "free":
        db.execute("""UPDATE entitlement_accounts SET period_started_at=?,period_ends_at=?,updated_at=?
            WHERE owner_id=?""", (_iso(now), _iso(now + timedelta(days=free_period_days)), _iso(now), owner_id))
        account = dict(db.execute("SELECT * FROM entitlement_accounts WHERE owner_id=?", (owner_id,)).fetchone())
    return account


def _lock_account(db: Any, owner_id: str) -> None:
    if getattr(db, "is_postgres", False):
        db.execute("SELECT owner_id FROM entitlement_accounts WHERE owner_id=? FOR UPDATE", (owner_id,)).fetchone()


def _plan_config(db: Any, plan: str) -> dict:
    row = db.execute("SELECT * FROM entitlement_plan_limits WHERE plan=?", (plan,)).fetchone()
    if row is None or not row["enabled"]:
        raise HTTPException(status_code=403, detail="This plan is currently unavailable.")
    return dict(row)


def _usage(db: Any, owner_id: str, period_start: str) -> int:
    # Count accepted generation submissions, not planning-only blueprints or renders.
    row = db.execute("""SELECT COUNT(*) AS total FROM entitlement_reservations
        WHERE owner_id=? AND period_started_at=?""", (owner_id, period_start)).fetchone()
    return int(row["total"] if row else 0)


def status(owner_id: str) -> dict:
    with connect() as db:
        account = _ensure_account(db, owner_id)
        config = _plan_config(db, account["plan"])
        used = _usage(db, owner_id, account["period_started_at"])
        return {"plan": account["plan"], "plan_label": account["plan"].title(),
                "video_limit": config["video_limit"], "videos_used": used,
                "videos_remaining": None if config["video_limit"] is None else max(0, config["video_limit"] - used),
                "period_started_at": account["period_started_at"], "period_ends_at": account["period_ends_at"],
                "trial_eligible": not bool(account["trial_used"]),
                "trial_ends_at": account.get("trial_ends_at"),
                "paid_active": bool(account["paid_active"]),
                "payment_enabled": False,
                "available_plans": ["free", "trial", "jupiter", "saturn", "neptune"]}


def reserve_video(owner_id: str, job_id: str, idempotency_key: str | None = None) -> dict:
    limit_error = None
    result = None
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        account = _ensure_account(db, owner_id)
        _lock_account(db, owner_id)
        account = _ensure_account(db, owner_id)
        if idempotency_key:
            existing = db.execute("""SELECT job_id FROM entitlement_reservations
                WHERE owner_id=? AND idempotency_key=?""", (owner_id, idempotency_key)).fetchone()
            if existing:
                return {"reserved": True, "job_id": existing["job_id"], "idempotent": True}
        config = _plan_config(db, account["plan"])
        used = _usage(db, owner_id, account["period_started_at"])
        limit = config["video_limit"]
        if limit is None:
            raise HTTPException(status_code=403, detail=f"{account['plan'].title()} video allowance is not configured yet.")
        if used >= int(limit):
            _notify(db, owner_id, "limit_reached", "You've reached your video limit",
                    "Your current plan allowance is used. You can request a plan upgrade; no automatic payment or charge will occur.")
            limit_error = {"code": "VIDEO_LIMIT_REACHED",
                "message": "Your video allowance is used for this period. Visit Plans & Usage to start the optional 7-day Trial or request a paid tier.",
                "plan": account["plan"], "videos_used": used, "video_limit": limit,
                "upgrade_options": ["trial", "jupiter", "saturn", "neptune"]}
        else:
            db.execute("""INSERT INTO entitlement_reservations
                (job_id,owner_id,plan,period_started_at,idempotency_key,created_at)
                VALUES(?,?,?,?,?,?)""",
                (job_id, owner_id, account["plan"], account["period_started_at"], idempotency_key, _iso(_now())))
            result = {"reserved": True, "job_id": job_id, "idempotent": False,
                "videos_used": used + 1, "video_limit": limit}
    if limit_error is not None:
        raise HTTPException(status_code=402, detail=limit_error)
    return result


def release_video_reservation(owner_id: str, job_id: str) -> None:
    """Release a reservation only when the provider definitively rejected submission."""
    with connect() as db:
        db.execute("DELETE FROM entitlement_reservations WHERE owner_id=? AND job_id=?", (owner_id, job_id))


def accept_trial(owner_id: str) -> dict:
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        account = _ensure_account(db, owner_id)
        _lock_account(db, owner_id)
        account = _ensure_account(db, owner_id)
        if account["plan"] != "free" or account["paid_active"]:
            raise HTTPException(status_code=409, detail="The optional trial is available only while your account is on the Free plan.")
        if account["trial_used"]:
            raise HTTPException(status_code=409, detail="The optional trial has already been used on this account.")
        config = _plan_config(db, "trial")
        days = int(config["trial_days"])
        if days < 1:
            raise HTTPException(status_code=503, detail="The trial is not currently configured.")
        now = _now()
        end = now + timedelta(days=days)
        db.execute("""UPDATE entitlement_accounts SET plan='trial',trial_used=1,
            trial_started_at=?,trial_ends_at=?,period_started_at=?,period_ends_at=?,
            paid_active=0,updated_at=? WHERE owner_id=?""",
            (_iso(now), _iso(end), _iso(now), _iso(end), _iso(now), owner_id))
        _notify(db, owner_id, "trial_started", "Your 7-day PRO trial has started",
                "Your optional trial is active. It will end automatically and return to Free; it will not convert to a paid plan.")
    return status(owner_id)


def request_upgrade(owner_id: str, plan: str) -> dict:
    if plan not in PAID_PLANS:
        raise HTTPException(status_code=422, detail="Choose Jupiter, Saturn, or Neptune for a paid upgrade request.")
    import uuid
    with connect() as db:
        _ensure_account(db, owner_id)
        _notify(db, owner_id, "upgrade_requested", f"{plan.title()} upgrade requested",
                "Your request is recorded. Paid access stays inactive until an authorized payment provider verifies payment.")
    return {"requested_plan": plan, "payment_enabled": False, "message": "Upgrade request recorded; no charge was made."}


def activate_paid_plan(owner_id: str, plan: str, payment_reference: str) -> dict:
    if plan not in PAID_PLANS or not payment_reference.strip():
        raise HTTPException(status_code=422, detail="A paid plan and verified payment reference are required.")
    with connect() as db:
        config = _plan_config(db, plan)
        if config["video_limit"] is None:
            raise HTTPException(status_code=409, detail="Configure this plan's video limit before activation.")
        now = _now()
        end = now + timedelta(days=int(config["period_days"]))
        db.execute("""INSERT INTO entitlement_accounts
            (owner_id,plan,period_started_at,period_ends_at,paid_active,payment_reference,updated_at)
            VALUES(?,?,?,?,1,?,?) ON CONFLICT(owner_id) DO UPDATE SET
            plan=excluded.plan,period_started_at=excluded.period_started_at,
            period_ends_at=excluded.period_ends_at,paid_active=1,
            payment_reference=excluded.payment_reference,updated_at=excluded.updated_at""",
            (owner_id, plan, _iso(now), _iso(end), payment_reference.strip(), _iso(now)))
        _notify(db, owner_id, "plan_activated", f"{plan.title()} is active",
                "Your paid plan is active following administrator-confirmed payment verification.")
    return status(owner_id)


def configure_plan(plan: str, video_limit: int | None, period_days: int, trial_days: int = 0,
                   enabled: bool = True) -> dict:
    if plan not in PLANS or (video_limit is not None and video_limit < 0) or not 1 <= period_days <= 366 or not 0 <= trial_days <= 30:
        raise HTTPException(status_code=422, detail="Invalid plan configuration.")
    with connect() as db:
        db.execute("""INSERT INTO entitlement_plan_limits
            (plan,video_limit,period_days,trial_days,enabled,updated_at) VALUES(?,?,?,?,?,?)
            ON CONFLICT(plan) DO UPDATE SET video_limit=excluded.video_limit,
            period_days=excluded.period_days,trial_days=excluded.trial_days,
            enabled=excluded.enabled,updated_at=excluded.updated_at""",
            (plan, video_limit, period_days, trial_days, int(enabled), _iso(_now())))
    return {"plan": plan, "video_limit": video_limit, "period_days": period_days,
            "trial_days": trial_days, "enabled": enabled}


def notifications(owner_id: str, limit: int = 30) -> list[dict]:
    with connect() as db:
        rows = db.execute("""SELECT * FROM entitlement_notifications WHERE owner_id=?
            ORDER BY created_at DESC LIMIT ?""", (owner_id, max(1, min(100, limit)))).fetchall()
    return [dict(row) for row in rows]


def mark_notification_read(owner_id: str, notification_id: str) -> bool:
    with connect() as db:
        changed = db.execute("""UPDATE entitlement_notifications SET read_at=?
            WHERE id=? AND owner_id=?""", (_iso(_now()), notification_id, owner_id)).rowcount
    return bool(changed)
