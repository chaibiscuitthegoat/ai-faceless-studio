"""Opt-in, advisory visual review of generated scene samples.

No provider call occurs unless AUTO_STUDIO_VISUAL_REVIEW_ENABLED=true and a
separate AI_VISION_MODEL is configured. Findings never trigger regeneration.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import httpx


class VisualReviewError(Exception):
    pass


def visual_review_status() -> dict:
    enabled = os.getenv("AUTO_STUDIO_VISUAL_REVIEW_ENABLED", "").strip().lower() == "true"
    configured = all(os.getenv(k, "").strip() for k in ("AI_BASE_URL", "AI_API_KEY", "AI_VISION_MODEL"))
    return {
        "enabled": enabled,
        "configured": configured,
        "available": enabled and configured,
        "mode": "sampled_advisory_review" if enabled and configured else "disabled_or_not_configured",
    }


def extract_scene_frames(video_bytes: bytes) -> list[bytes]:
    """Extract three JPEG samples at 15%, 50%, and 85% of actual clip duration."""
    if not isinstance(video_bytes, bytes) or len(video_bytes) < 1024:
        raise VisualReviewError("A scene sample is missing or too small.")
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VisualReviewError("FFmpeg is unavailable for visual review.") from exc
    with tempfile.TemporaryDirectory(prefix="faceless-visual-review-") as directory:
        source = Path(directory) / "scene.mp4"
        source.write_bytes(video_bytes)
        probe = subprocess.run([ffmpeg, "-i", str(source)], capture_output=True, timeout=60)
        metadata = (probe.stderr or b"").decode("utf-8", errors="replace")
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", metadata)
        if not match:
            raise VisualReviewError("Could not determine the generated scene duration.")
        duration = int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))
        if duration <= 0:
            raise VisualReviewError("The generated scene has an invalid duration.")
        frames = []
        for fraction in (0.15, 0.50, 0.85):
            timestamp = min(duration - 0.05, duration * fraction)
            command = [ffmpeg, "-v", "error", "-ss", str(max(0.0, timestamp)),
                       "-i", str(source), "-frames:v", "1", "-vf", "scale=512:-2",
                       "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"]
            try:
                result = subprocess.run(command, check=True, capture_output=True, timeout=60)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                raise VisualReviewError("Could not extract a visual sample from a generated scene.") from exc
            frame = result.stdout
            if not frame.startswith(b"\\xff\\xd8") or len(frame) < 256:
                raise VisualReviewError("The generated scene did not produce a valid JPEG sample.")
            frames.append(frame)
    return frames


def extract_scene_frame(video_bytes: bytes, timestamp_seconds: float = 1.0) -> bytes:
    """Extract one scaled JPEG sample for focused tests."""
    if not isinstance(video_bytes, bytes) or len(video_bytes) < 1024:
        raise VisualReviewError("A scene sample is missing or too small.")
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VisualReviewError("FFmpeg is unavailable for visual review.") from exc
    with tempfile.TemporaryDirectory(prefix="faceless-visual-review-") as directory:
        source = Path(directory) / "scene.mp4"
        source.write_bytes(video_bytes)
        command = [ffmpeg, "-v", "error", "-ss", str(max(0.0, timestamp_seconds)),
                   "-i", str(source), "-frames:v", "1", "-vf", "scale=512:-2",
                   "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"]
        try:
            result = subprocess.run(command, check=True, capture_output=True, timeout=60)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise VisualReviewError("Could not extract a visual sample from a generated scene.") from exc
    if not result.stdout.startswith(b"\\xff\\xd8") or len(result.stdout) < 256:
        raise VisualReviewError("The generated scene did not produce a valid JPEG sample.")
    return result.stdout


def _parse_review(content: str, scene_count: int) -> dict:
    raw = content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        if raw.endswith("```"):
            raw = raw[:-3].strip()
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise VisualReviewError("The visual review provider returned invalid JSON.") from exc
    rows = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) != scene_count:
        raise VisualReviewError("The visual review did not return one result per scene.")
    normalized = []
    for expected, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.get("scene_number") != expected:
            raise VisualReviewError("The visual review returned mismatched scene numbers.")
        status = row.get("status")
        if status not in {"looks_aligned", "needs_attention", "uncertain"}:
            raise VisualReviewError("The visual review returned an unsupported scene status.")
        findings = row.get("findings", [])
        if not isinstance(findings, list):
            findings = []
        normalized.append({
            "scene_number": expected,
            "status": status,
            "findings": [str(x)[:240] for x in findings[:4]],
            "suggested_fix": str(row.get("suggested_fix") or "")[:400],
        })
    overall_status = data.get("overall_status", "uncertain")
    if overall_status not in {"pass", "needs_attention", "uncertain"}:
        overall_status = "uncertain"
    recommendation = data.get("export_recommendation")
    if recommendation not in {"pass", "block", "human_review"}:
        recommendation = "block" if any(row["status"] == "needs_attention" for row in normalized) else "human_review"
    coverage = data.get("brief_coverage", [])
    if not isinstance(coverage, list):
        coverage = []
    clean_coverage = []
    for item in coverage[:20]:
        if not isinstance(item, dict):
            continue
        coverage_status = item.get("status")
        if coverage_status not in {"satisfied", "missing", "uncertain"}:
            coverage_status = "uncertain"
        clean_coverage.append({"requirement": str(item.get("requirement") or "")[:240],
                               "status": coverage_status})
    continuity = data.get("continuity_findings", [])
    if not isinstance(continuity, list):
        continuity = []
    return {
        "status": "completed",
        "overall_status": overall_status,
        "export_recommendation": recommendation,
        "brief_coverage": clean_coverage,
        "continuity_findings": [str(x)[:240] for x in continuity[:12]],
        "method": "three representative frames per scene at approximately 15%, 50%, and 85% of clip duration",
        "review_scope": "advisory; timestamp samples may still miss events between sampled moments",
        "scenes": normalized,
        "targeted_retry_plan": [
            {"scene_number": row["scene_number"], "reason": row["findings"],
             "proposed_prompt_adjustment": row["suggested_fix"]}
            for row in normalized if row["status"] == "needs_attention"
        ],
        "regeneration_triggered": False,
        "approval_required_for_regeneration": True,
    }


async def review_scenes(prompt: str, scenes: list[dict], clips: list[bytes]) -> dict:
    status = visual_review_status()
    if not status["available"]:
        return {
            "status": "not_run",
            "reason": "Visual review is disabled or its separate vision model is not configured.",
            "regeneration_triggered": False,
        }
    if len(scenes) != len(clips) or not scenes:
        raise VisualReviewError("Visual review requires one generated clip for every planned scene.")
    # Three time samples provide better coverage without pretending to inspect every frame.
    sampled = await __import__("asyncio").gather(*[
        __import__("asyncio").to_thread(extract_scene_frames, clip)
        for clip in clips
    ])
    content = [{
        "type": "text",
        "text": (
            "Review the following ordered groups of three sampled frames per scene against the creator brief. "
            "Frames are labelled by scene and approximate clip fraction. Consider progression across samples, "
            "but do not claim to have observed motion between them. Return ONLY JSON matching this schema: " +
            json.dumps({"scenes":[{"scene_number":1,"status":"looks_aligned","findings":["short observation"],"suggested_fix":"brief correction"}]}) + ". "
            "Use uncertain when the samples cannot establish the requested action. Do not infer unseen events. "
            "Assess subject, setting, style, continuity clues, visible text, required details, and obvious exclusions. "
            "Also return overall_status (pass, needs_attention, or uncertain), export_recommendation (pass, block, or human_review), "
            "brief_coverage as an array of objects with requirement and status (satisfied, missing, or uncertain), "
            "and continuity_findings as an array of short observations about transitions/consistency between adjacent scenes. "
            "Be conservative: pass only when the sampled evidence supports the brief; use block for a clear contradiction or missing critical requirement; "
            "use human_review when samples cannot verify an important requirement. Do not treat a technically valid video as proof of semantic correctness. "
            "Return JSON with top-level keys scenes, overall_status, export_recommendation, brief_coverage, continuity_findings. "
            "Brief: " + prompt[:4000] + "\\nScene directions: " +
            json.dumps([{"scene_number": i, "title": str(s.get("step", ""))[:120],
                         "direction": str(s.get("action", ""))[:700]}
                        for i, s in enumerate(scenes, 1)], ensure_ascii=False)
        ),
    }]
    for scene_index, frames in enumerate(sampled, 1):
        for fraction, frame in zip((15, 50, 85), frames):
            content.append({"type": "text", "text": f"Scene {scene_index}, approximate time {fraction}%."})
            encoded = base64.b64encode(frame).decode("ascii")
            content.append({
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64," + encoded, "detail": "low"},
            })
    payload = {
        "model": os.getenv("AI_VISION_MODEL", "").strip(),
        "temperature": 0,
        "messages": [{"role": "user", "content": content}],
    }
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(
            os.getenv("AI_BASE_URL", "").strip().rstrip("/") + "/chat/completions",
            headers={"Authorization": "Bearer " + os.getenv("AI_API_KEY", "").strip(),
                     "Content-Type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    data = response.json()
    answer = data.get("choices", [{}])[0].get("message", {}).get("content")
    if isinstance(answer, list):
        answer = "".join(part.get("text", "") for part in answer if isinstance(part, dict))
    if not isinstance(answer, str) or not answer.strip():
        raise VisualReviewError("The vision provider returned an empty review.")
    return _parse_review(answer, len(scenes))
