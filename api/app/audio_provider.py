import os
from typing import Any

import httpx


class AudioProviderNotConfigured(Exception):
    pass


def audio_provider_status() -> dict[str, Any]:
    configured = all(os.getenv(name, "").strip() for name in ("AUDIO_API_BASE_URL", "AUDIO_API_KEY", "AUDIO_TTS_MODEL"))
    return {
        "configured": configured,
        "provider": "OpenAI-compatible" if configured else None,
        "model": os.getenv("AUDIO_TTS_MODEL", "").strip() if configured else None,
        "mode": "text-to-speech" if configured else "setup",
    }


async def synthesize_speech(text: str, voice: str = "alloy", response_format: str = "mp3") -> tuple[bytes, str]:
    status = audio_provider_status()
    if not status["configured"]:
        raise AudioProviderNotConfigured
    base_url = os.getenv("AUDIO_API_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("AUDIO_API_KEY", "").strip()
    model = os.getenv("AUDIO_TTS_MODEL", "").strip()
    allowed_voices = {"alloy", "ash", "coral", "echo", "fable", "onyx", "nova", "sage", "shimmer"}
    selected_voice = voice if voice in allowed_voices else "alloy"
    allowed_formats = {"mp3", "wav", "opus", "aac", "flac"}
    selected_format = response_format if response_format in allowed_formats else "mp3"
    payload = {"model": model, "input": text.strip()[:5000], "voice": selected_voice, "response_format": selected_format}
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            f"{base_url}/audio/speech",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    body = response.content
    if not body or len(body) > 25 * 1024 * 1024:
        raise ValueError("Audio provider returned empty or oversized audio.")
    return body, selected_format


def create_srt(segments: list[dict[str, Any]], characters_per_second: float = 14.0) -> str:
    """Create simple editable SRT timing from narration text, not forced alignment."""
    import re

    def stamp(seconds: float) -> str:
        total_ms = max(0, round(seconds * 1000))
        hours, remainder = divmod(total_ms, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        whole_seconds, milliseconds = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"

    entries = []
    cursor = 0.0
    for segment in segments[:100]:
        narration = re.sub(r"\s+", " ", str(segment.get("narration") or "").strip())
        if not narration:
            continue
        duration = max(1.5, min(12.0, len(narration) / characters_per_second))
        words = narration.split()
        chunks, current = [], []
        for word in words:
            candidate = " ".join(current + [word])
            if len(candidate) > 46 and current:
                chunks.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            chunks.append(" ".join(current))
        per_chunk = duration / max(1, len(chunks))
        for chunk in chunks:
            start = cursor
            end = cursor + per_chunk
            entries.append(f"{len(entries) + 1}\n{stamp(start)} --> {stamp(end)}\n{chunk}")
            cursor = end
        cursor += 0.25
    return "\n\n".join(entries) + ("\n" if entries else "")



def create_scene_aligned_srt(segments: list[dict[str, Any]], scene_timing: dict[str, Any],
                             max_characters: int = 42) -> str:
    """Estimate caption windows inside measured scene boundaries; this is not word-level forced alignment."""
    import re

    def stamp(seconds: float) -> str:
        total_ms = max(0, round(seconds * 1000))
        hours, remainder = divmod(total_ms, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        whole_seconds, milliseconds = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"

    timing_rows = scene_timing.get("scenes") or []
    timing_by_number = {row.get("scene_number"): row for row in timing_rows if isinstance(row, dict)}
    entries = []
    for index, segment in enumerate(segments[:100]):
        narration = re.sub(r"\\s+", " ", str(segment.get("narration") or "").strip())
        if not narration:
            continue
        number = segment.get("scene_number", index + 1)
        timing = timing_by_number.get(number)
        if not timing:
            continue
        start = max(0.0, float(timing.get("start_seconds", 0)))
        duration = max(0.1, float(timing.get("duration_seconds", 0)))
        words = narration.split()
        chunks, current = [], []
        for word in words:
            candidate = " ".join(current + [word])
            if len(candidate) > max_characters and current:
                chunks.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            chunks.append(" ".join(current))
        weights = [max(1, len(chunk)) for chunk in chunks]
        total_weight = sum(weights) or 1
        cursor = start
        for chunk, weight in zip(chunks, weights):
            chunk_duration = duration * weight / total_weight
            end = min(start + duration, cursor + chunk_duration)
            if end > cursor:
                entries.append(f"{len(entries) + 1}\\n{stamp(cursor)} --> {stamp(end)}\\n{chunk}")
            cursor = end
    return "\\n\\n".join(entries) + ("\\n" if entries else "")
