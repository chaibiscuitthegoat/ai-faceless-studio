"""Per-video YouTube Analytics reports, scoped to the connected channel owner."""
import time
from datetime import datetime, timedelta, timezone

import httpx

from . import youtube_integration as youtube
from .storage import connect

ANALYTICS_API = "https://youtubeanalytics.googleapis.com/v2/reports"


async def _fetch_report(token: str, params: dict):
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.get(
            ANALYTICS_API,
            params=params,
            headers={"Authorization": "Bearer " + token},
        )
        response.raise_for_status()
        return response.json()


async def content_performance(owner_id: str, days: int = 28, limit: int = 20):
    """Return available per-video metrics without exposing OAuth credentials."""
    days = max(7, min(int(days), 90))
    limit = max(1, min(int(limit), 50))
    token, connection = await youtube._refresh(owner_id)
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days)
    params = {
        "ids": "channel==MINE",
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "metrics": "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,likes,comments,shares",
        "dimensions": "video",
        "sort": "-views",
        "maxResults": limit,
    }
    report = await _fetch_report(token, params)
    headers = [item.get("name", "") for item in report.get("columnHeaders", [])]
    rows = []
    for values in report.get("rows", []):
        raw = dict(zip(headers, values))
        video_id = str(raw.get("video", ""))
        rows.append({
            "video_id": video_id,
            "views": int(raw.get("views") or 0),
            "watch_minutes": round(float(raw.get("estimatedMinutesWatched") or 0), 1),
            "average_view_duration_seconds": round(float(raw.get("averageViewDuration") or 0), 1),
            "average_view_percentage": round(float(raw.get("averageViewPercentage") or 0), 1),
            "subscribers_gained": int(raw.get("subscribersGained") or 0),
            "likes": int(raw.get("likes") or 0),
            "comments": int(raw.get("comments") or 0),
            "shares": int(raw.get("shares") or 0),
        })
    ids = [item["video_id"] for item in rows if item["video_id"]]
    titles = {}
    if ids:
        placeholders = ",".join("?" for _ in ids)
        with connect() as db:
            saved = db.execute(
                f"""SELECT video_id,title FROM youtube_video_snapshots
                    WHERE owner_id=? AND video_id IN ({placeholders})
                    ORDER BY observed_at DESC""",
                (owner_id, *ids),
            ).fetchall()
        for item in saved:
            titles.setdefault(item["video_id"], item["title"])
    for item in rows:
        item["title"] = titles.get(item["video_id"], "Video " + item["video_id"])
        item["engagement_per_view_percent"] = round(
            ((item["likes"] + item["comments"] + item["shares"]) / item["views"]) * 100, 2
        ) if item["views"] else None
    return {
        "available": True,
        "channel_id": connection["channel_id"],
        "window_days": days,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "sample_size": len(rows),
        "videos": rows,
        "note": "Metrics are YouTube Analytics observations for this date window. Engagement per view is a descriptive ratio, not a ranking guarantee.",
    }
