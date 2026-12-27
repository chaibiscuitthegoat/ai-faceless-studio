import os
from typing import Any

import httpx


class SoundEffectsProviderNotConfigured(Exception):
    pass


def sound_effects_provider_status() -> dict[str, Any]:
    configured = bool(os.getenv("ELEVENLABS_API_KEY", "").strip())
    return {
        "configured": configured,
        "provider": "ElevenLabs" if configured else None,
        "model": os.getenv("ELEVENLABS_SFX_MODEL", "eleven_text_to_sound_v3").strip(),
        "mode": "text-to-sound-effects" if configured else "setup",
        "enabled_for_auto_studio": os.getenv("AUTO_STUDIO_SFX_ENABLED", "").strip().lower() == "true",
    }


async def generate_sound_effect(
    description: str,
    duration_seconds: float = 2.0,
) -> tuple[bytes, dict[str, Any]]:
    status = sound_effects_provider_status()
    if not status["configured"]:
        raise SoundEffectsProviderNotConfigured
    text = description.strip()[:500]
    if not text:
        raise ValueError("A sound-effect description is required.")
    duration = max(0.5, min(5.0, float(duration_seconds)))
    model = status["model"]
    if model not in {"eleven_text_to_sound_v2", "eleven_text_to_sound_v3"}:
        model = "eleven_text_to_sound_v3"
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            "https://api.elevenlabs.io/v1/sound-generation",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": os.getenv("ELEVENLABS_API_KEY", "").strip()},
            json={
                "text": text,
                "model_id": model,
                "duration_seconds": duration,
                "prompt_influence": 0.45,
                "loop": False,
            },
        )
        response.raise_for_status()
    audio = response.content
    if not audio or len(audio) > 25 * 1024 * 1024:
        raise ValueError("Sound-effects provider returned empty or oversized audio.")
    return audio, {
        "provider": "elevenlabs",
        "model": model,
        "format": "mp3",
        "duration_seconds": duration,
        "size_bytes": len(audio),
        "billing_character_cost": response.headers.get("character-cost"),
    }
