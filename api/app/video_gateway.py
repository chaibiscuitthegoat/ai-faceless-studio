"""Optional server-side video gateway adapter.

The gateway is an app-owned normalized contract that can front multiple video
vendors without exposing vendor credentials to the browser.
"""
import os
from urllib.parse import quote
from typing import Any

import httpx

from .runway_video import VideoProviderNotConfigured


def _config():
    base = os.getenv("VIDEO_GATEWAY_BASE_URL", "").strip().rstrip("/")
    key = os.getenv("VIDEO_GATEWAY_API_KEY", "").strip()
    model = os.getenv("VIDEO_GATEWAY_MODEL", "").strip()
    if not base or not key or not model:
        raise VideoProviderNotConfigured("Video gateway is not configured.")
    if not base.startswith("https://") and not base.startswith("http://localhost"):
        raise ValueError("Video gateway URL must use HTTPS, except for local development.")
    return base, key, model


async def create_video_task(prompt: str, ratio: str = "1280:720") -> dict[str, Any]:
    base, key, model = _config()
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            base + "/videos/generations",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": model, "prompt": prompt.strip()[:1000], "ratio": ratio},
        )
        response.raise_for_status()
    data = response.json()
    task_id = data.get("task_id") or data.get("id")
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("Video gateway did not return a task ID.")
    return {"task_id": task_id, "status": data.get("status", "PENDING"),
            "provider": "gateway", "model": model, "estimated_cost": data.get("estimated_cost")}


async def get_video_task(task_id: str) -> dict[str, Any]:
    base, key, model = _config()
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.get(
            base + "/videos/tasks/" + quote(task_id, safe=""),
            headers={"Authorization": f"Bearer {key}"},
        )
        response.raise_for_status()
    data = response.json()
    status = str(data.get("status", "UNKNOWN")).upper()
    status = {"COMPLETED": "SUCCEEDED", "SUCCESS": "SUCCEEDED", "ERROR": "FAILED"}.get(status, status)
    output_url = data.get("output_url")
    if output_url is not None and not isinstance(output_url, str):
        raise ValueError("Video gateway returned an invalid output URL.")
    return {"task_id": str(data.get("task_id") or data.get("id") or task_id),
            "status": status, "provider": "gateway",
            "output_url": output_url if status in {"SUCCEEDED", "COMPLETED"} else None,
            "failure": data.get("failure")}


def video_gateway_status() -> dict[str, Any]:
    configured = all(os.getenv(name, "").strip() for name in (
        "VIDEO_GATEWAY_BASE_URL", "VIDEO_GATEWAY_API_KEY", "VIDEO_GATEWAY_MODEL"
    ))
    return {"configured": configured, "provider": "normalized-video-gateway" if configured else None,
            "model": os.getenv("VIDEO_GATEWAY_MODEL", "").strip() or None,
            "mode": "async-text-to-video" if configured else "setup"}
