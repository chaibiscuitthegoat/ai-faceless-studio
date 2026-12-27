import os
from typing import Any

import httpx

RUNWAY_BASE_URL = "https://api.dev.runwayml.com/v1"
RUNWAY_VERSION = "2024-11-06"


class VideoProviderNotConfigured(Exception):
    pass


def _headers() -> dict[str, str]:
    api_key = os.getenv("RUNWAYML_API_SECRET", "").strip()
    if not api_key:
        raise VideoProviderNotConfigured
    return {
        "Authorization": f"Bearer {api_key}",
        "X-Runway-Version": RUNWAY_VERSION,
        "Content-Type": "application/json",
    }


async def create_video_task(prompt: str, ratio: str = "1280:720") -> dict[str, Any]:
    headers = _headers()
    payload = {
        "model": os.getenv("RUNWAY_VIDEO_MODEL", "gen4.5").strip() or "gen4.5",
        "promptText": prompt.strip()[:1000],
        "ratio": ratio,
    }
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(f"{RUNWAY_BASE_URL}/text_to_video", headers=headers, json=payload)
        response.raise_for_status()
    result = response.json()
    if not result.get("id"):
        raise ValueError("Runway did not return a task ID.")
    return {
        "task_id": result["id"],
        "status": result.get("status", "PENDING"),
        "provider": "runway",
        "model": payload["model"],
        "estimated_cost": result.get("estimatedCost"),
    }


async def get_video_task(task_id: str) -> dict[str, Any]:
    headers = _headers()
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(f"{RUNWAY_BASE_URL}/tasks/{task_id}", headers=headers)
        response.raise_for_status()
    result = response.json()
    status = result.get("status", "UNKNOWN")
    outputs = result.get("output") or []
    return {
        "task_id": result.get("id", task_id),
        "status": status,
        "provider": "runway",
        "output_url": outputs[0] if status == "SUCCEEDED" and outputs else None,
        "failure": result.get("failure"),
    }


def video_provider_status() -> dict[str, Any]:
    return {
        "runway": {
            "configured": bool(os.getenv("RUNWAYML_API_SECRET", "").strip()),
            "model": os.getenv("RUNWAY_VIDEO_MODEL", "gen4.5"),
            "mode": "text-to-video",
        },
        "note": "Runway API credentials are separate from a ChatGPT-connected Runway workspace. Generated output URLs are temporary; copy completed assets into durable project storage before production use.",
    }
