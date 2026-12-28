"""Provider routing for the pluggable video-generation backends."""
import os

from . import runway_video, video_gateway
from .runway_video import VideoProviderNotConfigured


def selected_video_provider() -> str:
    provider = os.getenv("VIDEO_PROVIDER", "runway").strip().lower() or "runway"
    if provider not in {"runway", "gateway"}:
        raise ValueError("VIDEO_PROVIDER must be runway or gateway.")
    return provider


async def create_video_task(prompt: str, ratio: str = "1280:720", provider: str | None = None):
    selected = (provider or selected_video_provider()).strip().lower()
    if selected == "runway":
        result = await runway_video.create_video_task(prompt, ratio)
    elif selected == "gateway":
        result = await video_gateway.create_video_task(prompt, ratio)
    else:
        raise ValueError("Unsupported video provider.")
    result["provider"] = selected
    return result


async def get_video_task(task_id: str, provider: str | None = None):
    selected = (provider or selected_video_provider()).strip().lower()
    if selected == "runway":
        result = await runway_video.get_video_task(task_id)
    elif selected == "gateway":
        result = await video_gateway.get_video_task(task_id)
    else:
        raise ValueError("Unsupported video provider.")
    result["provider"] = selected
    return result


def video_provider_status():
    active = selected_video_provider()
    runway = runway_video.video_provider_status()["runway"]
    gateway = video_gateway.video_gateway_status()
    return {
        "active_provider": active,
        "providers": {"runway": runway, "gateway": gateway},
        "note": "The normalized gateway is a configurable adapter contract. A gateway service must implement POST /videos/generations and GET /videos/tasks/{task_id}; configure its exact output host in VIDEO_GATEWAY_OUTPUT_HOSTS."
    }
