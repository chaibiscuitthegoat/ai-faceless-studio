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
        "alignment_available": bool(configured and os.getenv("AUDIO_ALIGNMENT_MODEL", "").strip()),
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



async def align_speech(audio_bytes: bytes, filename: str = "narration.mp3") -> list[dict[str, Any]]:
    """Request word timestamps from an explicitly configured OpenAI-compatible transcription model."""
    status = audio_provider_status()
    model = os.getenv("AUDIO_ALIGNMENT_MODEL", "").strip()
    if not status["configured"] or not model:
        raise AudioProviderNotConfigured("Word alignment is not configured.")
    if not isinstance(audio_bytes, bytes) or not audio_bytes or len(audio_bytes) > 25 * 1024 * 1024:
        raise ValueError("Narration audio is empty or exceeds the 25 MB alignment limit.")
    base_url = os.getenv("AUDIO_API_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("AUDIO_API_KEY", "").strip()
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{base_url}/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            data={"model": model, "response_format": "verbose_json",
                  "timestamp_granularities[]": "word"},
            files={"file": (filename[:120], audio_bytes, "audio/mpeg")},
        )
        response.raise_for_status()
    payload = response.json()
    words = payload.get("words") if isinstance(payload, dict) else None
    if not isinstance(words, list) or not words:
        raise ValueError("The alignment provider did not return word-level timestamps.")
    result = []
    for item in words[:2000]:
        if not isinstance(item, dict):
            continue
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            continue
        word = " ".join(str(item.get("word") or "").split())[:80]
        if word and 0 <= start < end <= 3600:
            result.append({"word": word, "start": start, "end": end})
    if not result:
        raise ValueError("The alignment provider returned no valid word timestamps.")
    return result


def create_word_aligned_srt(words: list[dict[str, Any]], max_words: int = 7,
                            max_characters: int = 42) -> str:
    """Group real word timestamps into readable subtitle cues."""
    def stamp(seconds: float) -> str:
        total_ms = max(0, round(seconds * 1000))
        hours, remainder = divmod(total_ms, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        whole_seconds, milliseconds = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"

    entries = []
    group = []
    last_end = 0.0
    for item in words[:2000]:
        try:
            start, end = float(item["start"]), float(item["end"])
            word = " ".join(str(item.get("word") or "").split())
        except (KeyError, TypeError, ValueError):
            continue
        if not word or start < 0 or end <= start or start < last_end:
            continue
        candidate = " ".join([row["word"] for row in group] + [word])
        if group and (len(group) >= max_words or len(candidate) > max_characters):
            entries.append(group)
            group = []
        group.append({"word": word, "start": start, "end": end})
        last_end = end
    if group:
        entries.append(group)
    newline = chr(10)
    return (newline + newline).join(
        f"{index}{newline}{stamp(group[0]['start'])} --> {stamp(group[-1]['end'])}{newline}"
        + " ".join(row["word"] for row in group)
        for index, group in enumerate(entries, 1)
    ) + (newline if entries else "")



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
        narration = re.sub(r"\s+", " ", str(segment.get("narration") or "").strip())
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
                entries.append(f"{len(entries) + 1}\n{stamp(cursor)} --> {stamp(end)}\n{chunk}")
            cursor = end
    return "\n\n".join(entries) + ("\n" if entries else "")
