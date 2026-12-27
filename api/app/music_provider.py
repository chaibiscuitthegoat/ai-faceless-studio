import os
from typing import Any

import httpx


class MusicProviderNotConfigured(Exception):
    pass


def music_provider_status() -> dict[str, Any]:
    configured = bool(os.getenv("ELEVENLABS_API_KEY", "").strip())
    return {
        "configured": configured,
        "provider": "ElevenLabs" if configured else None,
        "model": os.getenv("ELEVENLABS_MUSIC_MODEL", "music_v2_5").strip(),
        "mode": "instrumental-music-generation" if configured else "setup",
        "enabled_for_auto_studio": os.getenv("AUTO_STUDIO_MUSIC_ENABLED", "").strip().lower() == "true",
    }


async def generate_instrumental_music(
    prompt: str,
    duration_seconds: float,
) -> tuple[bytes, dict[str, Any]]:
    status = music_provider_status()
    if not status["configured"]:
        raise MusicProviderNotConfigured
    text = prompt.strip()[:4100]
    if not text:
        raise ValueError("A music-generation prompt is required.")
    duration = max(3.0, min(600.0, float(duration_seconds)))
    duration_ms = round(duration * 1000)
    model = status["model"]
    if model not in {"music_v1", "music_v2", "music_v2_5"}:
        model = "music_v2_5"
    async with httpx.AsyncClient(timeout=300) as client:
        response = await client.post(
            "https://api.elevenlabs.io/v1/music",
            params={"output_format": "mp3_48000_192"},
            headers={
                "xi-api-key": os.getenv("ELEVENLABS_API_KEY", "").strip(),
                "Content-Type": "application/json",
            },
            json={
                "prompt": text,
                "music_length_ms": duration_ms,
                "model_id": model,
                "force_instrumental": True,
            },
        )
        response.raise_for_status()
    audio = response.content
    if not audio or len(audio) > 100 * 1024 * 1024:
        raise ValueError("Music provider returned empty or oversized audio.")
    return audio, {
        "provider": "elevenlabs",
        "model": model,
        "format": "mp3",
        "duration_seconds": duration,
        "size_bytes": len(audio),
    }
