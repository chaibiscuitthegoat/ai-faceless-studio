"""Asynchronous Auto Studio video production runner.

Generation is explicitly gated by AUTO_STUDIO_GENERATION_ENABLED=true so an
account owner must enable provider usage on the server before any paid job can run.
"""
import asyncio
import hashlib
import json
import math
import os
import re
from datetime import datetime, timezone
from uuid import uuid4, uuid5, NAMESPACE_URL

import httpx

from .director import create_plan
from . import youtube_brain
from .media_storage import upload_bytes, create_download_url, download_bytes
from .video_provider_router import create_video_task, get_video_task, video_provider_status
from .video_archive import download_runway_output
from .video_render import render_video, validate_rendered_mp4, extract_audio_track, probe_video_durations, probe_audio_duration, probe_rendered_video_duration, build_scene_timing
from .visual_review import review_scenes, visual_review_status
from .audio_provider import audio_provider_status, synthesize_speech, create_srt, create_scene_aligned_srt, align_speech, create_word_aligned_srt
from .sfx_provider import sound_effects_provider_status, generate_sound_effect
from .music_provider import music_provider_status, generate_instrumental_music
from .chat_studio import provider_status as chat_provider_status, reply as chat_reply
from .storage import create_asset, get_asset, get_production_board, get_auto_job, update_auto_job, heartbeat_auto_job, create_project, save_production_board, register_video_provider_task, acquire_final_rebuild_lock, release_final_rebuild_lock


def _now():
    return datetime.now(timezone.utc).isoformat()



def build_narration_pacing(scenes: list[dict], scene_timing: dict,
                           words_per_second: float = 2.4,
                           pause_seconds: float = 0.35) -> dict:
    """Assess narration density scene by scene against measured visual durations."""
    if not 0.5 <= words_per_second <= 5 or not 0 <= pause_seconds <= 2:
        raise ValueError("Unsupported narration pacing parameters.")
    timings = scene_timing.get("scenes", [])
    rows = []
    for index, scene in enumerate(scenes):
        timing = timings[index] if index < len(timings) else {}
        duration = max(0.1, float(timing.get("duration_seconds", 0.1)))
        text = str(scene.get("narration") or scene.get("action") or scene.get("step") or "").strip()
        word_count = len(text.split())
        estimated_speech = word_count / words_per_second
        required = estimated_speech + (pause_seconds if word_count else 0)
        rate = word_count / duration
        if not word_count:
            status, recommendation = "no_narration", "Leave room for visual storytelling and ambience."
        elif required > duration * 1.12:
            status, recommendation = "dense", "Shorten this scene's narration or allow more visual time."
        elif required < duration * 0.48:
            status, recommendation = "visual_breathing_room", "Keep the remaining time for a deliberate visual pause."
        else:
            status, recommendation = "balanced", "Narration density fits the measured scene duration."
        rows.append({
            "scene_number": index + 1, "duration_seconds": round(duration, 3),
            "word_count": word_count, "estimated_speech_seconds": round(estimated_speech, 3),
            "estimated_words_per_second": round(rate, 3), "status": status,
            "recommendation": recommendation,
        })
    return {
        "status": "review_recommended" if any(row["status"] == "dense" for row in rows) else "balanced",
        "assumptions": {"words_per_second": words_per_second, "pause_seconds": pause_seconds,
                        "note": "Planning estimate only; measured narration duration and optional word alignment take precedence."},
        "scenes": rows,
    }


def build_adaptive_edit_plan(scenes: list[dict], scene_timing: dict,
                             narration_pacing: dict, visual_review: dict | None = None,
                             max_scene_extension: float = 1.25,
                             max_total_duration: float = 600.0) -> dict:
    """Propose bounded scene timing changes; never mutates the actual render timeline."""
    if (not math.isfinite(float(max_scene_extension)) or not 0 <= max_scene_extension <= 10
            or not math.isfinite(float(max_total_duration)) or not 1 <= max_total_duration <= 600):
        raise ValueError("Unsupported adaptive edit limits.")
    timings = scene_timing.get("scenes", [])
    pacing_rows = narration_pacing.get("scenes", [])
    review_rows = (visual_review or {}).get("scenes", [])
    if len(timings) != len(scenes):
        raise ValueError("Adaptive editing requires one measured timing row per scene.")
    if pacing_rows and len(pacing_rows) != len(scenes):
        raise ValueError("Narration pacing must contain one row per scene.")
    review_by_number = {row.get("scene_number"): row for row in review_rows if isinstance(row, dict)}
    proposals, proposed_durations = [], []
    for index, _scene in enumerate(scenes):
        measured = float(timings[index].get("duration_seconds", 0))
        if not math.isfinite(measured) or not 0.1 <= measured <= 600:
            raise ValueError("Measured scene durations must be between 0.1 and 600 seconds.")
        pacing = pacing_rows[index] if pacing_rows else {}
        review = review_by_number.get(index + 1, {})
        flags = []
        if pacing.get("status") == "dense":
            flags.append("narration_density")
        if review.get("status") == "needs_attention":
            flags.append("visual_review")
        proposed, action = measured, "keep"
        rationale = ["Measured duration is retained; no timing change is justified."]
        if "narration_density" in flags:
            estimated = float(pacing.get("estimated_speech_seconds", 0))
            if not math.isfinite(estimated) or estimated < 0:
                estimated = 0
            extension = min(max_scene_extension, max(0.0, estimated + 0.35 - measured))
            if extension > 0:
                proposed, action = measured + extension, "consider_short_hold"
                rationale = ["Narration estimate is dense for this measured clip.",
                              "A bounded final-frame hold may create room; shortening narration is the alternative."]
            else:
                action = "shorten_narration"
                rationale = ["Narration estimate exceeds available scene time and the extension cap."]
        if "visual_review" in flags:
            action = "human_review"
            rationale.append("Visual review flagged this scene; inspect findings before accepting timing changes.")
        proposed_durations.append(proposed)
        proposals.append({
            "scene_number": index + 1, "measured_duration_seconds": round(measured, 3),
            "proposed_duration_seconds": round(proposed, 3),
            "adjustment_seconds": round(proposed - measured, 3), "action": action,
            "flags": flags, "rationale": rationale,
            "visual_findings": list(review.get("findings") or [])[:4],
            "requires_approval": proposed != measured or bool(flags),
        })
    proposed_timing = build_scene_timing(
        proposed_durations, "crossfade" if scene_timing.get("transition_seconds", 0) else "cut",
        float(scene_timing.get("transition_seconds", 0.45) or 0.45))
    if proposed_timing["total_duration_seconds"] > max_total_duration:
        for row in proposals:
            row["proposed_duration_seconds"] = row["measured_duration_seconds"]
            row["adjustment_seconds"] = 0.0
            if row["action"] == "consider_short_hold":
                row["action"] = "shorten_narration"
                row["rationale"].append("Total duration cap would be exceeded; no hold is proposed.")
        proposed_timing = scene_timing
    return {
        "status": "review_recommended" if any(row["flags"] or row["adjustment_seconds"] for row in proposals) else "no_changes",
        "mode": "advisory_proposal_only", "actual_timeline_changed": False,
        "limits": {"max_scene_extension_seconds": max_scene_extension,
                   "max_total_duration_seconds": max_total_duration},
        "measured_timeline": scene_timing, "proposed_timeline": proposed_timing,
        "scenes": proposals,
        "approval_required": any(row["requires_approval"] for row in proposals),
    }



def _last_subtitle_end_seconds(subtitles_srt: str) -> float | None:
    values = []
    for line in str(subtitles_srt or "").splitlines():
        match = re.match(r"^\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})", line)
        if match:
            h, m, s, ms = map(int, match.groups()[4:])
            values.append(h * 3600 + m * 60 + s + ms / 1000)
    return max(values) if values else None


def build_final_sync_report(scene_timing: dict, narration_sync: dict,
                            subtitles_srt: str, rendered_duration_seconds: float) -> dict:
    """Compare measured render, narration, subtitle tail and planned scene boundaries."""
    rendered = float(rendered_duration_seconds)
    if not math.isfinite(rendered) or not 0.1 <= rendered <= 3600:
        raise ValueError("Rendered duration must be a valid positive duration.")
    timeline = float(scene_timing.get("total_duration_seconds", 0))
    if not math.isfinite(timeline) or timeline < 0:
        raise ValueError("Scene timeline duration is invalid.")
    expected = timeline + max(0.0, float(narration_sync.get("video_extension_seconds", 0) or 0))
    warnings = []
    if abs(rendered - expected) > 0.9:
        warnings.append("Measured MP4 duration differs from the calculated scene timeline.")
    narration = narration_sync.get("narration_duration_seconds")
    narration_delta = None
    if narration is not None:
        narration = float(narration)
        if not math.isfinite(narration) or narration < 0:
            warnings.append("Narration duration metadata is invalid.")
        else:
            narration_delta = round(rendered - narration, 3)
            if abs(narration_delta) > 1.0:
                warnings.append("Narration and rendered video durations differ by more than one second.")
    subtitle_end = _last_subtitle_end_seconds(subtitles_srt)
    subtitle_delta = None
    if subtitle_end is not None:
        reference = narration if narration is not None and math.isfinite(float(narration)) else rendered
        subtitle_delta = round(reference - subtitle_end, 3)
        if subtitle_end > rendered + 0.25:
            warnings.append("Subtitle cues extend beyond the rendered video.")
        if subtitle_end < max(0.0, reference - 4.0):
            warnings.append("Subtitle track ends well before the narration or video; check caption coverage.")
    boundaries = []
    for row in scene_timing.get("scenes", []):
        start = float(row.get("start_seconds", 0))
        duration = float(row.get("duration_seconds", 0))
        boundaries.append({"scene_number": row.get("scene_number"),
                           "start_seconds": round(start, 3),
                           "end_seconds": round(start + duration, 3)})
    return {
        "status": "passed_with_warnings" if warnings else "passed",
        "rendered_duration_seconds": round(rendered, 3),
        "calculated_timeline_seconds": round(timeline, 3),
        "expected_render_duration_seconds": round(expected, 3),
        "narration_duration_seconds": round(float(narration), 3) if narration is not None and math.isfinite(float(narration)) else None,
        "subtitle_last_cue_end_seconds": round(subtitle_end, 3) if subtitle_end is not None else None,
        "render_minus_narration_seconds": narration_delta,
        "narration_minus_subtitle_tail_seconds": subtitle_delta,
        "scene_boundaries": boundaries,
        "warnings": warnings,
    }


def plan_safe_export_repair(final_sync_report: dict, has_primary_audio: bool,
                            has_subtitles: bool, max_tail_extension_seconds: float = 5.0) -> dict:
    """Plan only a bounded video-tail extension when captions exceed the picture."""
    limit = float(max_tail_extension_seconds)
    if not math.isfinite(limit) or not 0 <= limit <= 10:
        raise ValueError("Automatic repair limit must be between 0 and 10 seconds.")
    rendered = final_sync_report.get("rendered_duration_seconds")
    subtitle_end = final_sync_report.get("subtitle_last_cue_end_seconds")
    narration = final_sync_report.get("narration_duration_seconds")
    if not has_subtitles or not has_primary_audio or rendered is None or subtitle_end is None:
        return {"status": "no_safe_repair", "action": "none",
                "reason": "A measured subtitle overhang and an existing audio track are required.",
                "automatic": False}
    rendered, subtitle_end = float(rendered), float(subtitle_end)
    if narration is not None and subtitle_end > float(narration) + 0.25:
        return {"status": "manual_review", "action": "none",
                "reason": "Subtitle timing extends beyond measured narration; extending the picture alone would not repair caption timing.",
                "automatic": False}
    overhang = subtitle_end - rendered
    if overhang <= 0.25:
        return {"status": "no_repair_needed", "action": "none",
                "reason": "Subtitle timing is within the allowed end tolerance.",
                "automatic": False}
    extension = overhang + 0.30
    if extension > limit:
        return {"status": "manual_review", "action": "none",
                "reason": "The required picture extension exceeds the safe automatic repair limit.",
                "required_extension_seconds": round(extension, 3),
                "automatic": False}
    return {"status": "repair_ready", "action": "extend_final_frame",
            "extension_seconds": round(extension, 3),
            "reason": "The final subtitle cue slightly exceeds the rendered picture; extend the final frame without changing source scenes or audio.",
            "automatic": True, "provider_regeneration": False}


async def _build_sound_design_cues(prompt: str, scenes: list[dict]) -> dict:
    """Create per-scene sound-design direction without claiming to generate audio."""
    rows = [{"scene_number": i, "title": str(s.get("step") or f"Scene {i}")[:120],
             "visual": str(s.get("action") or s.get("step") or "")[:700]}
            for i, s in enumerate(scenes, 1)]
    def fallback(row):
        return {"kind": "ambience", "description": "Choose subtle environmental ambience matching this scene.", "timing": "throughout scene", "mix_note": "Keep below narration."}
    if not chat_provider_status().get("configured"):
        return {"status": "needs_ai_provider", "scenes": [{**row, "cues": [fallback(row)]} for row in rows]}
    request = (
        "Create an original sound-design cue sheet. Return only valid JSON. "
        "Use a top-level scenes array; each scene has scene_number and 1-3 cues. "
        "Each cue has kind (foley, ambience, transition, or impact), description, timing, and mix_note. "
        "Describe sound ideas, do not provide audio files. Avoid copyrighted songs and sound-alike requests. "
        "Creator brief: " + prompt + "\nScenes: " + json.dumps(rows, ensure_ascii=False)
    )
    answer, _ = await chat_reply([{"role": "user", "content": request}])
    raw = answer.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        if raw.endswith("```"):
            raw = raw[:-3].strip()
    try:
        parsed = json.loads(raw)
        proposed = parsed.get("scenes", []) if isinstance(parsed, dict) else []
    except (json.JSONDecodeError, TypeError):
        proposed = []
    by_number = {row["scene_number"]: row for row in rows}
    result = []
    for item in proposed:
        if not isinstance(item, dict) or item.get("scene_number") not in by_number:
            continue
        cues = []
        for cue in (item.get("cues") or [])[:3]:
            if isinstance(cue, dict):
                cues.append({"kind": str(cue.get("kind") or "foley")[:24],
                    "description": str(cue.get("description") or "")[:240],
                    "timing": str(cue.get("timing") or "during scene")[:120],
                    "mix_note": str(cue.get("mix_note") or "Keep balanced beneath narration.")[:160]})
        result.append({**by_number[item["scene_number"]], "cues": cues or [fallback(by_number[item["scene_number"]])]})
    present = {row["scene_number"] for row in result}
    result.extend({**row, "cues": [fallback(row)]} for row in rows if row["scene_number"] not in present)
    result.sort(key=lambda row: row["scene_number"])
    return {"status": "cue_sheet_ready", "scenes": result}


class AutoJobCancelled(Exception):
    pass


def _progress(job_id, owner_id, status, stage, percent, message, extra=None):
    current = get_auto_job(job_id, owner_id)
    if current and current.get("worker_id"):
        heartbeat_auto_job(job_id, owner_id, current["worker_id"], lease_seconds=7200)
    if current and (current.get("details") or {}).get("cancel_requested"):
        update_auto_job(job_id, owner_id, {"status": "cancelled", "stage": "cancelled", "message": "Production cancelled at a safe checkpoint.", "updated_at": _now()})
        raise AutoJobCancelled("Auto Studio job cancelled by its owner.")
    current = get_auto_job(job_id, owner_id)
    details = (current or {}).get("details") or {}
    if extra:
        details.update(extra)
    update_auto_job(job_id, owner_id, {
        "status": status, "stage": stage, "progress": percent,
        "message": message, "details": details, "updated_at": _now()
    })


async def rebuild_final_after_scene_retry(job_id: str, owner_id: str, scene_number: int) -> dict:
    """Serialize final-export reconciliation across processes using a durable DB lease."""
    lock_token = str(uuid4())
    if not acquire_final_rebuild_lock(job_id, owner_id, lock_token, lease_seconds=1800):
        return {"status": "in_progress", "message": "Another worker is already rebuilding this final export."}
    try:
        return await _rebuild_final_after_scene_retry_unlocked(job_id, owner_id, scene_number)
    finally:
        release_final_rebuild_lock(job_id, owner_id, lock_token)


async def _rebuild_final_after_scene_retry_unlocked(job_id: str, owner_id: str, scene_number: int) -> dict:
    """Rebuild the final MP4 from archived board scenes, retaining the previous soundtrack/subtitles."""
    job = get_auto_job(job_id, owner_id)
    if job is None:
        raise ValueError("Auto Studio job not found.")
    details = job.get("details") or {}
    project_id = details.get("project_id")
    retries = details.get("scene_retries") or {}
    retry = retries.get(str(scene_number)) or {}
    if not project_id or retry.get("status") != "completed" or not retry.get("final_video_rebuild_required"):
        raise ValueError("There is no completed scene retry awaiting final export reconstruction.")
    board = get_production_board(project_id, owner_id)
    if board is None:
        raise ValueError("Production board is unavailable; final export was not rebuilt.")
    ordered_items = sorted(board.get("items") or [], key=lambda row: row.get("scene_number", 0))
    replacement_clips = []
    source_asset_ids = []
    for row in ordered_items:
        linked = row.get("asset_ids") or []
        if not linked:
            raise ValueError("A production scene is missing its archived video asset.")
        scene_asset = get_asset(linked[0], owner_id)
        scene_key = ((scene_asset or {}).get("metadata") or {}).get("storage_key")
        if not _is_archived_project_video_asset(scene_asset, project_id):
            raise ValueError("A production scene asset failed project and private-storage validation.")
        replacement_clips.append(await asyncio.to_thread(download_bytes, scene_key))
        source_asset_ids.append(linked[0])
    if visual_review_status().get("available"):
        review_input = [{"step": str(row.get("title") or ""),
                         "action": str(row.get("description") or "")} for row in ordered_items]
        try:
            semantic_review = await review_scenes(str(job.get("prompt") or ""), review_input, replacement_clips)
        except Exception as exc:
            semantic_review = {"status": "failed", "overall_status": "uncertain",
                               "export_recommendation": "human_review", "reason": str(exc)[:240]}
        details["semantic_review"] = semantic_review
        if semantic_review.get("status") != "completed" or semantic_review.get("export_recommendation") != "pass":
            retry["semantic_gate"] = "blocked_pending_review"
            retries[str(scene_number)] = retry
            details["scene_retries"] = retries
            update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
                "message": "Recovered scene is saved, but semantic review requires human review before final export.",
                "stage": "semantic_review_blocked"})
            return {"status": "blocked_pending_review"}
    old_final = details.get("final_asset") or {}
    old_meta = old_final.get("metadata") or {}
    old_key = old_meta.get("storage_key")
    bucket = os.getenv("S3_BUCKET", "").strip()
    if (not isinstance(old_key, str) or not old_key.startswith(f"projects/{project_id}/renders/")
            or old_final.get("source_url") != f"s3://{bucket}/{old_key}"):
        raise ValueError("The previous final export could not be validated for soundtrack preservation.")
    old_bytes = await asyncio.to_thread(download_bytes, old_key)
    preserved_audio = await asyncio.to_thread(extract_audio_track, old_bytes)
    subtitles_text = None
    subtitle_asset = details.get("subtitle_asset") or {}
    subtitle_key = (subtitle_asset.get("metadata") or {}).get("storage_key")
    if (isinstance(subtitle_key, str) and subtitle_key.startswith(f"projects/{project_id}/renders/")
            and subtitle_asset.get("source_url") == f"s3://{bucket}/{subtitle_key}"):
        subtitles_text = (await asyncio.to_thread(download_bytes, subtitle_key)).decode("utf-8")
    ratio = "720:1280" if job.get("output_format") in ("youtube-short", "social-reel", "story-video") else "1280:720"
    source_fingerprint = hashlib.sha256("|".join(source_asset_ids).encode("utf-8")).hexdigest()
    checkpoint = retry.get("final_rebuild_checkpoint") or {}
    checkpoint_valid = (
        isinstance(checkpoint, dict)
        and checkpoint.get("source_fingerprint") == source_fingerprint
        and checkpoint.get("project_id") == project_id
        and isinstance(checkpoint.get("asset_id"), str)
        and checkpoint.get("storage_key") == f"projects/{project_id}/renders/{checkpoint.get('asset_id')}.mp4"
    )
    final_id = checkpoint["asset_id"] if checkpoint_valid else str(uuid4())
    final_key = f"projects/{project_id}/renders/{final_id}.mp4"
    expected_source_url = f"s3://{bucket}/{final_key}"
    final_asset = get_asset(final_id, owner_id) if checkpoint_valid else None
    rebuilt = None
    uploaded_bytes_recovered = False
    quality = None
    expected_hash = str(checkpoint.get("sha256") or "") if checkpoint_valid else ""
    if final_asset is not None:
        metadata = final_asset.get("metadata") or {}
        if (final_asset.get("project_id") != project_id
                or final_asset.get("source_url") != expected_source_url
                or metadata.get("storage_key") != final_key
                or metadata.get("content_type") != "video/mp4"
                or metadata.get("source_asset_ids") != source_asset_ids
                or (expected_hash and metadata.get("sha256") != expected_hash)):
            raise ValueError("Existing rebuilt final asset does not match its recovery checkpoint.")
        quality = metadata.get("quality_report") or {"status": "passed", "recovered_existing_asset": True}
    elif expected_hash:
        # The upload may have completed before the process stopped. Reuse only
        # bytes matching the persisted checksum; never create another render key.
        rebuilt = await asyncio.to_thread(download_bytes, final_key)
        if hashlib.sha256(rebuilt).hexdigest() != expected_hash:
            raise ValueError("Stored rebuilt final MP4 does not match its recovery checkpoint.")
        quality = await asyncio.to_thread(validate_rendered_mp4, rebuilt, len(replacement_clips))
        uploaded_bytes_recovered = True
    else:
        rebuilt = await asyncio.to_thread(render_video, replacement_clips, ratio, preserved_audio,
            subtitles_text, transition="fade",
            quality_profile=os.getenv("AUTO_STUDIO_RENDER_QUALITY", "balanced").strip().lower() or "balanced")
        quality = await asyncio.to_thread(validate_rendered_mp4, rebuilt, len(replacement_clips))
        expected_hash = hashlib.sha256(rebuilt).hexdigest()
        checkpoint = {"asset_id": final_id, "storage_key": final_key, "project_id": project_id,
                      "source_fingerprint": source_fingerprint, "sha256": expected_hash,
                      "size_bytes": len(rebuilt), "quality_report": quality,
                      "created_at": _now()}
        retry["final_rebuild_checkpoint"] = checkpoint
        retries[str(scene_number)] = retry
        details["scene_retries"] = retries
        update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
            "message": "Final MP4 rebuild checkpoint saved; completing private export.",
            "stage": "scene_retry_export_checkpointed"})
    if final_asset is None:
        if rebuilt is None:
            # Recover uploaded bytes from the deterministic checkpoint above.
            rebuilt = await asyncio.to_thread(download_bytes, final_key)
        elif not uploaded_bytes_recovered:
            await asyncio.to_thread(upload_bytes, final_key, rebuilt, "video/mp4")
        final_asset = create_asset({
            "id": final_id, "project_id": project_id,
            "name": str(old_final.get("name") or "Auto Studio — Final MP4") + " — updated",
            "asset_type": "video", "source_url": expected_source_url,
            "provider": "auto-studio-render", "prompt": str(job.get("prompt") or ""),
            "created_at": _now(),
            "metadata": {"storage_key": final_key, "content_type": "video/mp4",
                         "size_bytes": len(rebuilt), "durable": True, "rendered": True,
                         "source_asset_ids": source_asset_ids,
                         "sha256": expected_hash, "quality_report": quality,
                         "auto_job_id": job_id, "recovered_scene_retry_export": True},
            "owner_id": owner_id,
        })
    download_url = await asyncio.to_thread(create_download_url, final_key)
    retry.update({"final_video_rebuild_required": False, "final_asset_id": final_id,
                  "final_video_rebuilt_at": _now()})
    retries[str(scene_number)] = retry
    details.update({"scene_retries": retries, "final_asset": final_asset,
                    "final_asset_id": final_id, "download_url": download_url,
                    "size_bytes": len(rebuilt) if rebuilt is not None else int(checkpoint.get("size_bytes") or (final_asset.get("metadata") or {}).get("size_bytes") or 0), "quality_report": quality})
    update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
        "message": f"Recovered scene {scene_number} is now included in the rebuilt final MP4.",
        "stage": "scene_retry_complete"})
    return {"status": "completed", "final_asset_id": final_id, "quality_report": quality}


async def reconcile_archived_provider_tasks(job_id: str, owner_id: str) -> dict:
    """Archive already-submitted successful provider tasks without creating new tasks."""
    job = get_auto_job(job_id, owner_id)
    if job is None:
        raise ValueError("Auto Studio job not found.")
    details = job.get("details") or {}
    project_id = details.get("project_id")
    recovered_final = False
    pending_final = details.get("final_export_pending")
    if isinstance(pending_final, dict):
        final_id = str(pending_final.get("asset_id") or "")
        final_key = str(pending_final.get("storage_key") or "")
        expected_final_key = f"projects/{project_id}/renders/{final_id}.mp4"
        if (not project_id or not final_id or final_key != expected_final_key
                or pending_final.get("project_id") != project_id):
            raise ValueError("Pending final export metadata failed validation.")
        final_asset = get_asset(final_id, owner_id)
        if final_asset is not None:
            asset_metadata = final_asset.get("metadata") or {}
            expected_source_url = f"s3://{os.getenv('S3_BUCKET', '').strip()}/{final_key}"
            if (final_asset.get("project_id") != project_id
                    or asset_metadata.get("storage_key") != final_key
                    or final_asset.get("source_url") != expected_source_url
                    or asset_metadata.get("content_type") != "video/mp4"):
                raise ValueError("Existing final export asset does not match its recovery checkpoint.")
        # Verify the private object on every recovery, even when its DB asset
        # record already exists. A record alone does not prove that the object
        # still exists or matches the bytes produced by the renderer.
        final_bytes = await asyncio.to_thread(download_bytes, final_key)
        expected_hash = str(pending_final.get("sha256") or "")
        if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            raise ValueError("Pending final export checkpoint has no valid SHA-256 checksum.")
        actual_hash = hashlib.sha256(final_bytes).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError("Stored final export checksum does not match its render checkpoint.")
        expected_scenes = len(pending_final.get("source_asset_ids") or [])
        quality_report = await asyncio.to_thread(validate_rendered_mp4, final_bytes, expected_scenes)
        if final_asset is None:
            final_asset = create_asset({
                "id": final_id, "project_id": project_id,
                "name": str(pending_final.get("title") or "Recovered Auto Studio Final MP4")[:180],
                "asset_type": "video",
                "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{final_key}",
                "provider": "auto-studio-render",
                "prompt": str(pending_final.get("prompt") or "")[:5000],
                "created_at": _now(),
                "metadata": {"storage_key": final_key, "content_type": "video/mp4",
                             "size_bytes": len(final_bytes), "sha256": hashlib.sha256(final_bytes).hexdigest(),
                         "durable": True, "rendered": True,
                             "source_asset_ids": pending_final.get("source_asset_ids") or [],
                             "auto_job_id": job_id, "recovered_final_export": True,
                             "quality_report": quality_report},
                "owner_id": owner_id,
            })
        download_url = await asyncio.to_thread(create_download_url, final_key)
        details.pop("final_export_pending", None)
        details.update({"final_asset": final_asset, "final_asset_id": final_asset.get("id"),
                        "download_url": download_url,
                        "size_bytes": final_asset.get("metadata", {}).get("size_bytes"),
                        "quality_report": final_asset.get("metadata", {}).get("quality_report")
                            or pending_final.get("quality_report"),
                        "final_sync_report": pending_final.get("final_sync_report"),
                        "recovered_final_export": True})
        update_auto_job(job_id, owner_id, {"status": "completed", "stage": "complete",
                                           "progress": 100,
                                           "message": "Recovered the already-rendered final MP4 from private storage.",
                                           "details": details, "updated_at": _now()})
        return {"recovered": 0, "pending": 0, "status": "recovered_final_export"}
    # Recover explicitly approved scene retries from their persisted provider task.
    # This path only polls an existing task; it never submits another generation.
    scene_retries = details.get("scene_retries") or {}
    pending_scene_records = [
        (scene_number, state) for scene_number, state in scene_retries.items()
        if isinstance(state, dict) and state.get("status") == "provider_task_pending"
        and state.get("provider_task_id")
    ]
    completed_scene_records = [
        (scene_number, state) for scene_number, state in scene_retries.items()
        if isinstance(state, dict) and state.get("status") == "completed"
        and state.get("final_video_rebuild_required")
    ]
    uncertain_scene_records = [
        (scene_number, state) for scene_number, state in scene_retries.items()
        if isinstance(state, dict) and state.get("status") == "provider_submission_started"
        and not state.get("provider_task_id")
    ]
    scene_recovered = 0
    scene_pending = len(uncertain_scene_records)
    if uncertain_scene_records and not pending_scene_records and not completed_scene_records:
        return {"recovered": 0, "pending": 0, "scene_retries_recovered": 0,
                "scene_retries_pending": len(uncertain_scene_records),
                "status": "manual_review_required",
                "message": "Provider submission may have occurred, but no task ID was checkpointed. Do not resubmit automatically."}
    if pending_scene_records or completed_scene_records:
        if pending_scene_records and not project_id:
            raise ValueError("Scene retry recovery is missing its project checkpoint.")
        board = get_production_board(project_id, owner_id) if pending_scene_records else None
        if pending_scene_records and board is None:
            raise ValueError("Production board is unavailable; scene retry was not changed.")
        for scene_key, state in pending_scene_records:
            task_id = str(state["provider_task_id"])
            provider = str(state.get("provider") or "runway")
            try:
                result = await get_video_task(task_id, provider)
            except Exception as exc:
                state["recovery_error"] = str(exc)[:240]
                state["status"] = "provider_task_pending"
                scene_pending += 1
                continue
            if result.get("status") in ("FAILED", "CANCELLED"):
                state.update({"status": "failed", "safe_to_retry": False,
                              "provider_status": result.get("status"), "failed_at": _now()})
                scene_recovered += 1
                continue
            if result.get("status") != "SUCCEEDED" or not result.get("output_url"):
                scene_pending += 1
                continue
            scene_number = int(scene_key)
            board_item = next((row for row in board.get("items", [])
                               if row.get("scene_number") == scene_number), None)
            if board_item is None:
                raise ValueError("Recovered scene retry does not match a production-board scene.")
            asset_id = str(uuid5(NAMESPACE_URL, f"auto-studio-scene-retry:{job_id}:{scene_number}:{task_id}"))
            existing = get_asset(asset_id, owner_id)
            if existing is None:
                video_bytes = await download_runway_output(result["output_url"])
                storage_key = f"projects/{project_id}/videos/{asset_id}.mp4"
                await asyncio.to_thread(upload_bytes, storage_key, video_bytes, "video/mp4")
                existing = create_asset({
                    "id": asset_id, "project_id": project_id,
                    "name": f"Auto Studio scene {scene_number} — recovered approved retry",
                    "asset_type": "video",
                    "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{storage_key}",
                    "provider": provider, "prompt": str(state.get("prompt") or "")[:5000],
                    "created_at": _now(),
                    "metadata": {"storage_key": storage_key, "content_type": "video/mp4",
                                 "size_bytes": len(video_bytes), "sha256": hashlib.sha256(video_bytes).hexdigest(),
                                 "durable": True, "task_id": task_id, "auto_job_id": job_id,
                                 "scene_number": scene_number, "recovered_scene_retry": True},
                    "owner_id": owner_id,
                })
            if not _is_archived_project_video_asset(existing, project_id):
                raise ValueError("Existing recovered scene asset failed project storage validation.")
            board_item["asset_ids"] = [asset_id]
            board_item["status"] = "review"
            state.update({"status": "completed", "asset_id": asset_id,
                          "completed_at": _now(), "final_video_rebuild_required": True,
                          "recovered_from_provider_task": True})
            scene_recovered += 1
        if pending_scene_records:
            save_production_board(project_id, owner_id, board["title"], board.get("status", "active"),
                                  board.get("items") or [], board.get("notes") or "", _now())
        details["scene_retries"] = scene_retries
        update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
            "message": "Recovered an already-submitted scene retry. Final MP4 rebuild remains pending; no new generation was started.",
            "stage": "scene_retry_recovered" if pending_scene_records else "scene_retry_export_pending"})
        rebuilt_exports = []
        rebuild_records = {str(key): value for key, value in completed_scene_records}
        rebuild_records.update({str(key): value for key, value in pending_scene_records
                                if value.get("status") == "completed" and value.get("final_video_rebuild_required")})
        for scene_key in rebuild_records:
            state = rebuild_records[scene_key]
            if state.get("final_video_rebuild_required"):
                rebuilt_exports.append(await rebuild_final_after_scene_retry(job_id, owner_id, int(scene_key)))
        if scene_recovered or scene_pending or rebuilt_exports:
            return {"recovered": 0, "pending": 0, "scene_retries_recovered": scene_recovered,
                    "scene_retries_pending": scene_pending, "final_exports": rebuilt_exports,
                    "status": "manual_review_required" if uncertain_scene_records else "scene_retry_reconciled"}

    tasks = list(details.get("provider_tasks") or [])
    uncertain_submissions = [
        record for record in tasks
        if isinstance(record, dict)
        and record.get("status") == "provider_submission_started"
        and not record.get("task_id")
    ]
    if uncertain_submissions:
        # The provider may have accepted the request before the response was lost.
        # Never automatically resubmit an ambiguous submission.
        for record in uncertain_submissions:
            record["recovery_status"] = "manual_review_required"
        details["provider_tasks"] = tasks
        update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
            "stage": "provider_submission_uncertain",
            "message": "A provider submission may have started but its task ID was not saved. Manual provider review is required; no duplicate was submitted."})
        return {"recovered": 0, "pending": len(uncertain_submissions),
                "status": "manual_review_required"}
    if not project_id or not tasks:
        return {"recovered": 0, "pending": 0,
                "status": "recovered_final_export" if recovered_final else "no_recoverable_tasks"}
    board = get_production_board(project_id, owner_id)
    if board is None:
        raise ValueError("Production board is unavailable; provider tasks were not changed.")
    items = list(board.get("items") or [])
    recovered = pending = 0
    for record in tasks:
        if record.get("status") == "archived" and record.get("asset_id"):
            continue
        provider, task_id = record.get("provider"), record.get("task_id")
        if not provider or not task_id:
            pending += 1
            continue
        result = await get_video_task(task_id, provider)
        if result.get("status") != "SUCCEEDED" or not result.get("output_url"):
            pending += 1
            continue
        scene_number = int(record.get("scene_number") or 0)
        if not 1 <= scene_number <= len(items):
            pending += 1
            continue
        asset_id = str(uuid5(NAMESPACE_URL, f"auto-studio:{job_id}:{provider}:{task_id}"))
        existing = get_asset(asset_id, owner_id)
        if existing is None:
            video_bytes = await download_runway_output(result["output_url"])
            expected_hash = str(record.get("sha256") or "")
            actual_hash = hashlib.sha256(video_bytes).hexdigest()
            if expected_hash and actual_hash != expected_hash:
                raise ValueError("Recovered scene checksum does not match its provider-task checkpoint.")
            key = f"projects/{project_id}/videos/{asset_id}.mp4"
            await asyncio.to_thread(upload_bytes, key, video_bytes, "video/mp4")
            existing = create_asset({
                "id": asset_id, "project_id": project_id,
                "name": f"Auto Studio scene {scene_number}", "asset_type": "video",
                "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{key}",
                "provider": provider, "prompt": str(record.get("prompt") or "")[:5000],
                "created_at": _now(),
                "metadata": {"storage_key": key, "content_type": "video/mp4",
                             "size_bytes": len(video_bytes), "sha256": actual_hash, "durable": True,
                             "task_id": task_id, "auto_job_id": job_id,
                             "recovered_from_provider_task": True},
                "owner_id": owner_id,
            })
        items[scene_number - 1]["asset_ids"] = [asset_id]
        items[scene_number - 1]["status"] = "complete"
        record.update({"status": "archived", "asset_id": asset_id,
                       "storage_key": existing.get("metadata", {}).get("storage_key")})
        recovered += 1
    save_production_board(project_id, owner_id, board["title"], board["status"],
                          items, board.get("notes") or "", _now())
    details["provider_tasks"] = tasks
    details["asset_ids"] = list(dict.fromkeys(
        [*(details.get("asset_ids") or []),
         *(record["asset_id"] for record in tasks if record.get("asset_id"))]
    ))
    details["completed_scenes"] = sum(1 for record in tasks if record.get("status") == "archived")
    update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now()})
    return {"recovered": recovered, "pending": pending,
            "status": "recovered" if recovered else "nothing_to_archive"}


async def run_auto_job(job_id: str, owner_id: str, prompt: str, style: str, output_format: str):
    project_id = None
    try:
        if os.getenv("AUTO_STUDIO_GENERATION_ENABLED", "").strip().lower() != "true":
            raise RuntimeError("Automatic generation is disabled. The account owner must enable AUTO_STUDIO_GENERATION_ENABLED after reviewing provider costs.")
        provider_status = video_provider_status()
        active_provider = provider_status["active_provider"]
        provider_config = provider_status["providers"][active_provider]
        output_host_setting = "RUNWAY_OUTPUT_HOSTS" if active_provider == "runway" else "VIDEO_GATEWAY_OUTPUT_HOSTS"
        required = ("S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY", output_host_setting)
        missing = [key for key in required if not os.getenv(key, "").strip()]
        if not provider_config.get("configured") or missing:
            raise RuntimeError("Auto Studio setup is incomplete. Configure the selected video provider, private storage, and its exact output-host allowlist on the API server.")
        if output_format == "image-set":
            raise RuntimeError("Image-set auto production is not supported by this video workflow yet.")
        _progress(job_id, owner_id, "running", "planning", 5, "Checking the brief and creating a production plan.")
        if not chat_provider_status().get("configured"):
            raise RuntimeError("A configured AI provider is required for professional prompt-following production. Configure AI_BASE_URL, AI_API_KEY, and AI_MODEL on the API server; no video generation has been started.")
        brief = (
            f"Produce a {output_format} in {style} style. Treat the creator brief below as binding requirements. "
            "Do not omit, reinterpret, or contradict requested subjects, actions, facts, language, tone, duration, "
            "visual details, on-screen text, or exclusions. Resolve any conflict explicitly before production. "
            "Return 4-8 chronological, distinct video scenes. Each scene must be directly usable as a video-generation "
            "prompt and describe the visible subject/action, setting, camera/composition, lighting/mood, and continuity. "
            "The complete sequence must satisfy the creator brief; do not substitute generic planning steps.\n\n"
            "CREATOR BRIEF (preserve all explicit requirements):\n" + prompt
        )
        brain = youtube_brain.build_context(owner_id)
        plan, planner = await create_plan(brief, youtube_brain.prompt_context(brain))
        if planner == "starter-planner":
            raise RuntimeError("Professional production requires the configured AI planner. No video generation has been started.")
        scenes = [item for item in plan.get("workflow", []) if isinstance(item, dict)]
        if not 4 <= len(scenes) <= 8:
            raise RuntimeError("The production plan did not contain 4-8 usable scenes. Refine the brief and retry before any media is generated.")
        for index, scene in enumerate(scenes, 1):
            action = str(scene.get("action") or "").strip()
            if len(action) < 80:
                raise RuntimeError(f"Scene {index} is too vague for professional generation. Add concrete visual details and retry before media generation.")
        project_id = str(uuid4())
        title = str(plan.get("project_title") or "Auto Studio production")[:120]
        create_project(project_id, title, brief, _now(), owner_id)
        scenes = scenes[:8]
        board_items = []
        for index, scene in enumerate(scenes, 1):
            board_items.append({
                "id": str(uuid4()), "scene_number": index,
                "title": str(scene.get("step") or f"Scene {index}")[:120],
                "description": str(scene.get("action") or "")[:2000],
                "duration_seconds": 8, "transition": "crossfade", "status": "planned",
                "asset_ids": [], "narration": ""
            })
        save_production_board(project_id, owner_id, f"{title} — Auto Production", "in-production", board_items,
            f"Style: {style}\nOutput: {output_format}\n\n{plan.get('summary','')}", _now())
        _progress(job_id, owner_id, "running", "generating_video", 10, f"Generating {len(scenes)} video scenes.", {
            "project_id": project_id, "project_title": title, "planner": planner,
            "scene_count": len(scenes), "completed_scenes": 0, "asset_ids": []
        })
        archived = []
        ratio = "720:1280" if output_format in ("youtube-short", "social-reel", "story-video") else "1280:720"
        for index, scene in enumerate(scenes, 1):
            visual_prompt = str(scene.get("action") or scene.get("step") or prompt).strip()
            full_prompt = (
                f"Visual style: {style}. Scene {index} of {len(scenes)}. "
                f"Scene direction: {visual_prompt}. "
                f"Creator's binding requirements: {prompt}. "
                "Follow the requested subject, action, setting, language, visible text and exclusions exactly. "
                "Maintain continuity with the same characters, wardrobe, environment, props, color language and screen direction "
                "across the sequence. Do not add unrequested text, logos, watermarks, extra characters or unrelated objects."
            )
            current_job = get_auto_job(job_id, owner_id) or {}
            details = current_job.get("details") or {}
            provider_tasks = list(details.get("provider_tasks") or [])
            submission_record = {
                "scene_number": index, "provider": active_provider, "task_id": None,
                "prompt": full_prompt, "status": "provider_submission_started",
                "submission_started_at": _now(), "asset_id": None,
            }
            provider_tasks.append(submission_record)
            _progress(job_id, owner_id, "running", "provider_submission_started",
                10 + int((index - 1) / len(scenes) * 55),
                f"Saving the submission checkpoint for scene {index} before contacting the video provider.",
                {"provider_tasks": provider_tasks})
            # No provider idempotency contract is assumed here. If the response is
            # lost after acceptance, recovery leaves this intent for manual review.
            task = await create_video_task(full_prompt[:1000], ratio, provider=active_provider)
            task_id = task["task_id"]
            provider_name = task.get("provider", active_provider)
            register_video_provider_task(provider_name, task_id, owner_id)
            current_job = get_auto_job(job_id, owner_id) or {}
            details = current_job.get("details") or {}
            provider_tasks = list(details.get("provider_tasks") or [])
            for record in reversed(provider_tasks):
                if (record.get("scene_number") == index
                        and record.get("status") == "provider_submission_started"
                        and not record.get("task_id")):
                    record.update({"provider": provider_name, "task_id": task_id,
                                   "status": "submitted", "submitted_at": _now()})
                    break
            _progress(job_id, owner_id, "running", "generating_video", 10 + int((index - 1) / len(scenes) * 55),
                f"Scene {index} of {len(scenes)} submitted to video provider.",
                {"current_task_id": task_id, "provider_tasks": provider_tasks})
            completed = None
            for attempt in range(36):
                await asyncio.sleep(10)
                completed = await get_video_task(task_id, provider_name)
                if completed.get("status") in ("SUCCEEDED", "FAILED", "CANCELLED"):
                    break
                _progress(job_id, owner_id, "running", "generating_video",
                    10 + int((index - 1) / len(scenes) * 55),
                    f"Waiting for scene {index} of {len(scenes)}.")
            if not completed or completed.get("status") != "SUCCEEDED" or not completed.get("output_url"):
                raise RuntimeError(f"Video provider did not complete scene {index}. Check the provider task and retry the production.")
            video_bytes = await download_runway_output(completed["output_url"])
            asset_id = str(uuid5(NAMESPACE_URL, f"auto-studio:{job_id}:{provider_name}:{task_id}"))
            key = f"projects/{project_id}/videos/{asset_id}.mp4"
            current_job = get_auto_job(job_id, owner_id) or {}
            details = current_job.get("details") or {}
            provider_tasks = list(details.get("provider_tasks") or [])
            scene_hash = hashlib.sha256(video_bytes).hexdigest()
            for record in provider_tasks:
                if record.get("provider") == provider_name and record.get("task_id") == task_id:
                    record.update({"status": "archiving", "storage_key": key, "sha256": scene_hash})
                    break
            _progress(job_id, owner_id, "running", "archiving_scene",
                      10 + int(index / len(scenes) * 60),
                      f"Scene {index} downloaded; saving durable archive checkpoint.",
                      {"provider_tasks": provider_tasks})
            await asyncio.to_thread(upload_bytes, key, video_bytes, "video/mp4")
            asset = create_asset({
                "id": asset_id, "project_id": project_id, "name": f"Auto Studio scene {index}",
                "asset_type": "video", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{key}",
                "provider": provider_name, "prompt": full_prompt, "created_at": _now(),
                "metadata": {"storage_key": key, "content_type": "video/mp4", "size_bytes": len(video_bytes),
                             "sha256": scene_hash, "durable": True, "task_id": task_id, "auto_job_id": job_id},
                "owner_id": owner_id
            })
            archived.append((asset, key))
            current_job = get_auto_job(job_id, owner_id) or {}
            details = current_job.get("details") or {}
            provider_tasks = list(details.get("provider_tasks") or [])
            for record in provider_tasks:
                if record.get("provider") == provider_name and record.get("task_id") == task_id:
                    record.update({"status": "archived", "asset_id": asset_id, "storage_key": key})
                    break
            _progress(job_id, owner_id, "running", "generating_video",
                10 + int(index / len(scenes) * 60),
                f"Scene {index} generated and archived.",
                {"provider_tasks": provider_tasks})
            board_items[index - 1]["asset_ids"] = [asset_id]
            board_items[index - 1]["status"] = "complete"
            save_production_board(project_id, owner_id, f"{title} — Auto Production", "in-production",
                board_items, f"Style: {style}\nOutput: {output_format}\n\n{plan.get('summary','')}", _now())
            _progress(job_id, owner_id, "running", "generating_video",
                10 + int(index / len(scenes) * 60),
                f"Scene {index} of {len(scenes)} generated and archived.",
                {"completed_scenes": index, "asset_ids": [a["id"] for a, _ in archived]})
        clips = [await asyncio.to_thread(download_bytes, key) for _, key in archived]
        clip_durations = await asyncio.to_thread(probe_video_durations, clips)
        scene_timing = build_scene_timing(clip_durations, "crossfade")
        for board_item, timing in zip(board_items, scene_timing["scenes"]):
            board_item["duration_seconds"] = timing["duration_seconds"]
            board_item["timeline_start_seconds"] = timing["start_seconds"]
            board_item["transition"] = "crossfade"
        save_production_board(project_id, owner_id, f"{title} — Auto Production", "in-production",
            board_items, f"Style: {style}\\nOutput: {output_format}\\n\\n{plan.get('summary','')}", _now())
        _progress(job_id, owner_id, "running", "pacing", 72,
            "Measured scene durations and aligned the edit timeline.",
            {"scene_timing": scene_timing})
        _progress(job_id, owner_id, "running", "sound_design", 74, "Planning scene-by-scene sound effects.")
        sound_design = await _build_sound_design_cues(prompt, scenes)
        sound_design_id = str(uuid4())
        sound_design_key = f"projects/{project_id}/renders/{sound_design_id}.sound-design.json"
        sound_design_bytes = json.dumps(sound_design, ensure_ascii=False, indent=2).encode("utf-8")
        await asyncio.to_thread(upload_bytes, sound_design_key, sound_design_bytes, "application/json")
        sound_design_asset = create_asset({
            "id": sound_design_id, "project_id": project_id, "name": f"{title} — Sound Design Cues",
            "asset_type": "document", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{sound_design_key}",
            "provider": "auto-studio-sound-design", "prompt": prompt, "created_at": _now(),
            "metadata": {"storage_key": sound_design_key, "content_type": "application/json",
                         "size_bytes": len(sound_design_bytes), "durable": True, "auto_job_id": job_id,
                         "cue_count": sum(len(row.get("cues", [])) for row in sound_design.get("scenes", []))},
            "owner_id": owner_id
        })
        sound_effect_tracks = []
        sound_effect_assets = []
        sfx_status = sound_effects_provider_status()
        if os.getenv("AUTO_STUDIO_SFX_ENABLED", "").strip().lower() == "true" and sfx_status["configured"]:
            _progress(job_id, owner_id, "running", "generating_sound_effects", 76, "Generating selected scene sound effects.")
            for scene_index, scene_cues in enumerate(sound_design.get("scenes", [])):
                cues = scene_cues.get("cues") or []
                if not cues:
                    continue
                cue = cues[0]
                description = str(cue.get("description") or "").strip()
                if not description or description.lower().startswith("choose a subtle"):
                    continue
                effect_bytes, effect_info = await generate_sound_effect(description, duration_seconds=2.5)
                effect_id = str(uuid4())
                effect_key = f"projects/{project_id}/audio/{effect_id}.mp3"
                await asyncio.to_thread(upload_bytes, effect_key, effect_bytes, "audio/mpeg")
                effect_asset = create_asset({
                    "id": effect_id, "project_id": project_id,
                    "name": f"{title} — Scene {scene_index + 1} Sound Effect",
                    "asset_type": "audio", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{effect_key}",
                    "provider": "elevenlabs-sfx", "prompt": description, "created_at": _now(),
                    "metadata": {"storage_key": effect_key, "content_type": "audio/mpeg",
                                 "size_bytes": len(effect_bytes), "durable": True, "auto_job_id": job_id,
                                 "scene_number": scene_index + 1, "timing": cue.get("timing"),
                                 "mix_gain": 0.28, "provider_info": effect_info},
                    "owner_id": owner_id
                })
                sound_effect_assets.append(effect_asset)
                sound_effect_tracks.append({
                    "audio": effect_bytes, "start_seconds": scene_timing["scenes"][scene_index]["start_seconds"],
                    "scene_number": scene_index + 1, "gain": 0.28,
                })
        review_status = visual_review_status()
        visual_review = {"status": "not_run", "reason": "Visual review is disabled or its separate vision model is not configured.", "regeneration_triggered": False}
        if review_status["available"]:
            _progress(job_id, owner_id, "running", "visual_review", 72, "Reviewing multiple timestamps from each scene against the original brief.")
            try:
                visual_review = await review_scenes(prompt, scenes, clips)
            except Exception as review_error:
                # Visual review is advisory: a provider outage must not discard a completed render.
                visual_review = {
                    "status": "failed",
                    "reason": str(review_error)[:300] or "Visual review could not be completed.",
                    "regeneration_triggered": False,
                    "approval_required_for_regeneration": True,
                }
        _progress(job_id, owner_id, "running", "sound_design", 74, "Planning scene-by-scene sound effects.", {
            "visual_review": visual_review
        })
        scene_notes = [
            {"scene_number": i, "title": str(scene.get("step") or f"Scene {i}"),
             "narration": str(scene.get("action") or scene.get("step") or "").strip()[:1200]}
            for i, scene in enumerate(scenes, 1)
        ]
        pacing_plan = build_narration_pacing(
            [{"narration": item["narration"]} for item in scene_notes], scene_timing
        )
        adaptive_edit_plan = build_adaptive_edit_plan(
            [{"scene_number": item["scene_number"]} for item in scene_notes],
            scene_timing, pacing_plan, visual_review
        )
        adaptive_edits_enabled = os.getenv("AUTO_STUDIO_ADAPTIVE_EDITS_ENABLED", "").strip().lower() == "true"
        scene_extension_seconds = [
            row["adjustment_seconds"] if adaptive_edits_enabled and row["action"] == "consider_short_hold" else 0.0
            for row in adaptive_edit_plan["scenes"]
        ]
        applied_scene_timing = build_scene_timing(
            [duration + extension for duration, extension in zip(clip_durations, scene_extension_seconds)],
            "crossfade"
        )
        adaptive_edit_plan["applied"] = adaptive_edits_enabled
        adaptive_edit_plan["applied_scene_extensions_seconds"] = scene_extension_seconds
        adaptive_edit_plan["applied_timeline"] = applied_scene_timing
        if adaptive_edits_enabled and any(scene_extension_seconds):
            scene_timing = applied_scene_timing
            for board_item, timing in zip(board_items, scene_timing["scenes"]):
                board_item["duration_seconds"] = timing["duration_seconds"]
                board_item["timeline_start_seconds"] = timing["start_seconds"]
                board_item["adaptive_hold_seconds"] = scene_extension_seconds[timing["scene_number"] - 1]
            for effect_track in sound_effect_tracks:
                scene_number = int(effect_track.get("scene_number", 1))
                effect_track["start_seconds"] = scene_timing["scenes"][scene_number - 1]["start_seconds"]
            save_production_board(project_id, owner_id, f"{title} — Auto Production", "in-production",
                board_items, f"Style: {style}\\nOutput: {output_format}\\n\\n{plan.get('summary','')}", _now())
        narration_text = ""
        if chat_provider_status()["configured"]:
            script_request = (
                "Write an original, natural voiceover script for this video. "
                "Return only the spoken narration, with no headings or production notes. Put one short narration paragraph on each line, one line per scene. "
                "Keep it concise and aligned to these scenes. Aim for natural speech around 2.4 words per second, one short line per scene, and preserve pauses where visuals need breathing room. Avoid cramming narration into short scenes. Creator brief: " + prompt +
                "\nScenes: " + "\n".join(
                    f"{item['scene_number']}. {item['title']}: {item['narration']}" for item in scene_notes
                )
            )
            narration_text, _ = await chat_reply([{"role": "user", "content": script_request}])
        else:
            narration_text = "\n".join(item["narration"] for item in scene_notes if item["narration"])
        subtitle_segments = [
            {"scene_number": item["scene_number"], "narration": item["narration"]}
            for item in scene_notes if item.get("narration")
        ]
        subtitles_srt = create_scene_aligned_srt(subtitle_segments, scene_timing) if subtitle_segments else ""
        if not subtitles_srt and narration_text.strip():
            subtitles_srt = create_srt([{"narration": narration_text.strip()}])
        audio_bytes = None
        audio_info = None
        video_extension_seconds = 0.0
        narration_sync = {"status": "no_narration_audio", "visual_duration_seconds": scene_timing["total_duration_seconds"]}
        subtitle_timing_mode = "scene-estimated"
        alignment_info = {"available": False, "mode": subtitle_timing_mode}
        if narration_text.strip() and audio_provider_status()["configured"]:
            audio_bytes, audio_format = await synthesize_speech(narration_text[:5000], voice="alloy", response_format="mp3")
            audio_info = {"format": audio_format, "size_bytes": len(audio_bytes)}
            try:
                narration_duration = await asyncio.to_thread(probe_audio_duration, audio_bytes, audio_format)
                visual_duration = float(scene_timing["total_duration_seconds"])
                video_extension_seconds = max(0.0, narration_duration - visual_duration - 0.15)
                narration_sync = {
                    "status": "visual_tail_extended" if video_extension_seconds > 0.05 else "audio_padded_to_visual" if narration_duration < visual_duration - 0.25 else "within_timeline",
                    "narration_duration_seconds": round(narration_duration, 3),
                    "visual_duration_seconds": round(visual_duration, 3),
                    "video_extension_seconds": round(video_extension_seconds, 3),
                }
            except Exception as duration_error:
                narration_sync = {"status": "duration_measurement_unavailable",
                                  "visual_duration_seconds": scene_timing["total_duration_seconds"],
                                  "warning": str(duration_error)[:200]}
            if audio_provider_status().get("alignment_available"):
                _progress(job_id, owner_id, "running", "aligning_narration", 75, "Aligning subtitle cues to the generated narration audio.")
                try:
                    aligned_words = await align_speech(audio_bytes)
                    aligned_srt = create_word_aligned_srt(aligned_words)
                    if aligned_srt:
                        subtitles_srt = aligned_srt
                        subtitle_timing_mode = "word-aligned"
                        alignment_info = {"available": True, "mode": subtitle_timing_mode, "word_count": len(aligned_words)}
                except Exception as alignment_error:
                    alignment_info = {"available": True, "mode": "scene-estimated-fallback",
                                      "reason": str(alignment_error)[:240]}
        music_bytes = None
        music_asset = None
        music_info = None
        music_status = music_provider_status()
        if os.getenv("AUTO_STUDIO_MUSIC_ENABLED", "").strip().lower() == "true" and music_status["configured"]:
            _progress(job_id, owner_id, "running", "generating_music", 77, "Composing an original instrumental score.")
            scene_duration = max(3, min(600, int(round(scene_timing["total_duration_seconds"]))))
            music_prompt = (
                f"Create one cohesive original instrumental background score for a {style} {output_format}. "
                "No vocals, no lyrics, no recognizable melodies, no imitation of existing artists or songs. "
                "The arrangement should evolve naturally with the scene progression, use gentle transitions between sections, "
                "leave clear space for spoken narration and sound effects, and resolve cleanly at the end. "
                f"Creator brief: {prompt}. Scene progression: " +
                "; ".join(f"{i}. {item['title']}: {item['description'][:300]}" for i, item in enumerate(board_items, 1))
            )
            music_bytes, music_info = await generate_instrumental_music(music_prompt, scene_duration)
            music_id = str(uuid4())
            music_key = f"projects/{project_id}/audio/{music_id}.mp3"
            await asyncio.to_thread(upload_bytes, music_key, music_bytes, "audio/mpeg")
            music_asset = create_asset({
                "id": music_id, "project_id": project_id,
                "name": f"{title} — Original Instrumental Score",
                "asset_type": "audio", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{music_key}",
                "provider": "elevenlabs-music", "prompt": music_prompt, "created_at": _now(),
                "metadata": {"storage_key": music_key, "content_type": "audio/mpeg",
                             "size_bytes": len(music_bytes), "durable": True, "auto_job_id": job_id,
                             "duration_seconds": scene_duration, "mix_gain": 0.18, "provider_info": music_info},
                "owner_id": owner_id
            })
        final_bytes = await asyncio.to_thread(
            render_video, clips, ratio, audio_bytes, subtitles_srt or None,
            music=music_bytes, sound_effects=sound_effect_tracks, transition="crossfade",
            clip_durations=clip_durations, video_extension_seconds=video_extension_seconds,
            scene_extension_seconds=scene_extension_seconds,
            quality_profile=os.getenv("AUTO_STUDIO_RENDER_QUALITY", "balanced").strip().lower() or "balanced"
        )
        _progress(job_id, owner_id, "running", "quality_check", 92, "Running final MP4 integrity and full-decode checks.")
        quality_report = await asyncio.to_thread(validate_rendered_mp4, final_bytes, len(scenes))
        _progress(job_id, owner_id, "running", "final_sync_check", 95, "Comparing rendered duration, narration, subtitles and scene boundaries.")
        rendered_duration = await asyncio.to_thread(probe_rendered_video_duration, final_bytes)
        final_sync_report = build_final_sync_report(scene_timing, narration_sync, subtitles_srt, rendered_duration)
        export_repair = plan_safe_export_repair(
            final_sync_report, bool(audio_bytes or music_bytes), bool(subtitles_srt)
        )
        if export_repair["automatic"]:
            _progress(job_id, owner_id, "running", "automatic_export_repair", 97,
                      "Applying a bounded final-frame extension to cover the existing subtitle tail.")
            repaired_extension = video_extension_seconds + export_repair["extension_seconds"]
            repaired_bytes = await asyncio.to_thread(
                render_video, clips, ratio, audio_bytes, subtitles_srt or None,
                music=music_bytes, sound_effects=sound_effect_tracks, transition="crossfade",
                clip_durations=clip_durations, video_extension_seconds=repaired_extension,
                scene_extension_seconds=scene_extension_seconds,
                quality_profile=os.getenv("AUTO_STUDIO_RENDER_QUALITY", "balanced").strip().lower() or "balanced"
            )
            repaired_quality = await asyncio.to_thread(validate_rendered_mp4, repaired_bytes, len(scenes))
            repaired_duration = await asyncio.to_thread(probe_rendered_video_duration, repaired_bytes)
            repaired_sync = build_final_sync_report(
                scene_timing, {**narration_sync, "video_extension_seconds": repaired_extension},
                subtitles_srt, repaired_duration
            )
            export_repair["result"] = "repaired" if not repaired_sync["warnings"] else "repaired_with_warnings"
            export_repair["rendered_duration_seconds"] = repaired_duration
            export_repair["final_sync_warnings"] = repaired_sync["warnings"]
            final_bytes, quality_report, final_sync_report = repaired_bytes, repaired_quality, repaired_sync
            video_extension_seconds = repaired_extension
            narration_sync["video_extension_seconds"] = round(repaired_extension, 3)
            narration_sync["status"] = "visual_tail_extended_for_subtitles"
        quality_report["final_sync"] = final_sync_report
        quality_report["automatic_repair"] = export_repair
        quality_report["warnings"].extend(final_sync_report["warnings"])
        if final_sync_report["warnings"]:
            quality_report["status"] = "passed_with_warnings"
        subtitle_asset = None
        if subtitles_srt:
            subtitle_id = str(uuid4())
            subtitle_key = f"projects/{project_id}/renders/{subtitle_id}.srt"
            await asyncio.to_thread(upload_bytes, subtitle_key, subtitles_srt.encode("utf-8"), "application/x-subrip")
            subtitle_asset = create_asset({
                "id": subtitle_id, "project_id": project_id, "name": f"{title} — Subtitles",
                "asset_type": "document", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{subtitle_key}",
                "provider": "auto-studio-subtitles", "prompt": prompt, "created_at": _now(),
                "metadata": {"storage_key": subtitle_key, "content_type": "application/x-subrip",
                             "size_bytes": len(subtitles_srt.encode("utf-8")), "durable": True, "auto_job_id": job_id},
                "owner_id": owner_id
            })
        final_id = str(uuid5(NAMESPACE_URL, f"auto-studio-final:{job_id}"))
        final_key = f"projects/{project_id}/renders/{final_id}.mp4"
        current_job = get_auto_job(job_id, owner_id) or {}
        checkpoint = dict(current_job.get("details") or {})
        checkpoint["final_export_pending"] = {
            "asset_id": final_id, "storage_key": final_key, "project_id": project_id,
            "title": f"{title} — Final MP4", "prompt": prompt,
            "size_bytes": len(final_bytes), "source_asset_ids": [a["id"] for a, _ in archived],
            "quality_report": quality_report, "final_sync_report": final_sync_report,
            "sha256": hashlib.sha256(final_bytes).hexdigest(),
        }
        update_auto_job(job_id, owner_id, {"details": checkpoint, "stage": "archiving_final_export",
                                           "message": "Final MP4 rendered; saving durable export.", "updated_at": _now()})
        await asyncio.to_thread(upload_bytes, final_key, final_bytes, "video/mp4")
        final_asset = create_asset({
            "id": final_id, "project_id": project_id, "name": f"{title} — Final MP4",
            "asset_type": "video", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{final_key}",
            "provider": "auto-studio-render", "prompt": prompt, "created_at": _now(),
            "metadata": {"storage_key": final_key, "content_type": "video/mp4", "size_bytes": len(final_bytes),
                         "durable": True, "rendered": True, "source_asset_ids": [a["id"] for a, _ in archived],
                          "sha256": hashlib.sha256(final_bytes).hexdigest()},
            "owner_id": owner_id
        })
        download_url = await asyncio.to_thread(create_download_url, final_key)
        current_job = get_auto_job(job_id, owner_id) or {}
        completed_details = dict(current_job.get("details") or {})
        completed_details.pop("final_export_pending", None)
        completed_details.update({
            "project_id": project_id, "project_title": title,
            "asset_ids": [a["id"] for a, _ in archived], "final_asset": final_asset,
            "final_asset_id": final_asset.get("id"),
            "subtitle_asset": subtitle_asset, "sound_design_asset": sound_design_asset,
            "sound_design_status": sound_design.get("status"), "sound_effect_assets": sound_effect_assets,
            "sound_effects_generated": len(sound_effect_assets), "music_asset": music_asset,
            "music_generated": bool(music_info), "music_info": music_info,
            "audio_generated": bool(audio_info), "audio_info": audio_info,
            "subtitle_timing_mode": subtitle_timing_mode, "alignment_info": alignment_info,
            "narration_sync": narration_sync, "narration_pacing": pacing_plan,
            "adaptive_edit_plan": adaptive_edit_plan, "final_sync_report": final_sync_report,
            "automatic_export_repair": export_repair, "download_url": download_url,
            "size_bytes": len(final_bytes), "quality_report": quality_report,
        })
        _progress(job_id, owner_id, "completed", "complete", 100, "Your final MP4 is rendered and saved in My Assets.", completed_details)
    except AutoJobCancelled:
        update_auto_job(job_id, owner_id, {"status": "cancelled", "stage": "cancelled", "message": "Production cancelled at a safe checkpoint.", "updated_at": _now()})
    except Exception as exc:
        safe_message = str(exc)[:500] or "Auto Studio production failed."
        update_auto_job(job_id, owner_id, {"status": "failed", "stage": "failed", "progress": 0, "message": safe_message, "updated_at": _now()})


def _is_archived_project_video_asset(asset: dict | None, project_id: str) -> bool:
    """Ensure a scene asset belongs to this project and its private video object."""
    if not isinstance(asset, dict) or not project_id:
        return False
    bucket = os.getenv("S3_BUCKET", "").strip()
    metadata = asset.get("metadata") or {}
    key = metadata.get("storage_key")
    expected_prefix = f"projects/{project_id}/videos/"
    return bool(bucket) and (
        asset.get("project_id") == project_id
        and asset.get("asset_type") == "video"
        and asset.get("provider") == "runway"
        and isinstance(key, str)
        and key.startswith(expected_prefix)
        and asset.get("source_url") == f"s3://{bucket}/{key}"
    )


async def run_approved_scene_retry(job_id: str, owner_id: str, scene_number: int):
    """Regenerate one flagged scene only after an authenticated explicit approval."""
    job = get_auto_job(job_id, owner_id)
    if not job:
        return
    details = job.get("details") or {}
    review = details.get("visual_review") or {}
    plan = review.get("targeted_retry_plan") or []
    target = next((row for row in plan if row.get("scene_number") == scene_number), None)
    project_id = details.get("project_id")
    asset_ids = details.get("asset_ids") or []
    if not target or not project_id or scene_number < 1 or scene_number > len(asset_ids):
        return
    board = get_production_board(project_id, owner_id)
    if not board:
        return
    item = next((row for row in board.get("items", []) if row.get("scene_number") == scene_number), None)
    if not item or not item.get("asset_ids"):
        return
    original = get_asset(item["asset_ids"][0], owner_id)
    if not _is_archived_project_video_asset(original, project_id):
        return
    expected_prefix = f"projects/{project_id}/videos/"
    retry_state = details.get("scene_retries") or {}
    retry_state[str(scene_number)] = {"status": "running", "approved_at": _now()}
    details["scene_retries"] = retry_state
    update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
        "message": f"Regenerating approved scene {scene_number} only.", "stage": "scene_retry"})
    task = None
    task_submission_started = False
    try:
        adjustment = str(target.get("proposed_prompt_adjustment") or "").strip()
        retry_prompt = (str(original.get("prompt") or "") + " Targeted creator-approved correction: " + adjustment +
            ". Preserve all original creator requirements and continuity; change only what is necessary to address this scene review finding.")[:1000]
        ratio = "720:1280" if job.get("output_format") in ("youtube-short", "social-reel", "story-video") else "1280:720"
        task_submission_started = True
        retry_state = (get_auto_job(job_id, owner_id) or {}).get("details", {}).get("scene_retries") or {}
        retry_state[str(scene_number)] = {"status": "provider_submission_started", "approved_at": retry_state.get(str(scene_number), {}).get("approved_at"), "submission_started_at": _now(), "safe_to_retry": False}
        latest_details = (get_auto_job(job_id, owner_id) or {}).get("details") or {}
        latest_details["scene_retries"] = retry_state
        update_auto_job(job_id, owner_id, {"details": latest_details, "updated_at": _now(),
            "message": f"Submitting the explicitly approved retry for scene {scene_number} to the video provider.",
            "stage": "scene_retry_submitting"})
        task = await create_video_task(retry_prompt, ratio)
        retry_state[str(scene_number)]["status"] = "provider_task_pending"
        retry_state[str(scene_number)]["provider_task_id"] = task.get("task_id")
        retry_state[str(scene_number)]["provider"] = "runway"
        retry_state[str(scene_number)]["prompt"] = retry_prompt
        retry_state[str(scene_number)]["provider_submitted_at"] = _now()
        latest_details["scene_retries"] = retry_state
        update_auto_job(job_id, owner_id, {"details": latest_details, "updated_at": _now(),
            "message": f"Provider task recorded for approved scene {scene_number}; awaiting completion.",
            "stage": "scene_retry_provider_pending"})
        completed = None
        for _ in range(36):
            await asyncio.sleep(10)
            completed = await get_video_task(task["task_id"])
            if completed.get("status") in ("SUCCEEDED", "FAILED", "CANCELLED"):
                break
        if not completed or completed.get("status") != "SUCCEEDED" or not completed.get("output_url"):
            raise RuntimeError("The approved scene retry did not complete at the video provider.")
        video_bytes = await download_runway_output(completed["output_url"])
        new_id = str(uuid4())
        new_key = f"projects/{project_id}/videos/{new_id}.mp4"
        await asyncio.to_thread(upload_bytes, new_key, video_bytes, "video/mp4")
        new_asset = create_asset({
            "id": new_id, "project_id": project_id, "name": f"Auto Studio scene {scene_number} — approved retry",
            "asset_type": "video", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{new_key}",
            "provider": "runway", "prompt": retry_prompt, "created_at": _now(),
            "metadata": {"storage_key": new_key, "content_type": "video/mp4", "size_bytes": len(video_bytes),
                         "durable": True, "task_id": task["task_id"], "auto_job_id": job_id,
                         "scene_number": scene_number, "retry_of_asset_id": original["id"]},
            "owner_id": owner_id
        })
        for row in board["items"]:
            if row.get("scene_number") == scene_number:
                row["asset_ids"] = [new_id]
                row["status"] = "review"
                break
        save_production_board(project_id, owner_id, board["title"], board["status"], board["items"],
                              board.get("notes", ""), _now())
        details = (get_auto_job(job_id, owner_id) or {}).get("details") or {}
        retry_state = details.get("scene_retries") or {}
        retry_state[str(scene_number)] = {"status": "completed", "asset_id": new_id,
                                           "previous_asset_id": original["id"], "completed_at": _now(),
                                           "final_video_rebuild_required": True}
        details["scene_retries"] = retry_state
        # Rebuild the final export from the updated board while preserving the original
        # mixed soundtrack and editable subtitle file when those assets are available.
        try:
            ordered_items = sorted(board["items"], key=lambda row: row.get("scene_number", 0))
            replacement_clips = []
            for board_item in ordered_items:
                linked = board_item.get("asset_ids") or []
                if not linked:
                    raise RuntimeError("A production scene is missing its archived video asset.")
                scene_asset = get_asset(linked[0], owner_id)
                scene_meta = (scene_asset or {}).get("metadata") or {}
                scene_key = scene_meta.get("storage_key")
                if not _is_archived_project_video_asset(scene_asset, project_id):
                    raise RuntimeError("A production scene asset failed project and private-storage validation.")
                replacement_clips.append(await asyncio.to_thread(download_bytes, scene_key))
            # Re-check the complete updated sequence against the original brief
            # before accepting a replacement final export.
            if visual_review_status().get("available"):
                update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
                    "message": "Checking the regenerated sequence against the original brief and scene continuity.",
                    "stage": "semantic_review"})
                review_scenes_input = [{"step": str(row.get("title") or ""),
                                        "action": str(row.get("description") or "")}
                                       for row in ordered_items]
                try:
                    semantic_review = await review_scenes(
                        str(job.get("prompt") or ""), review_scenes_input, replacement_clips
                    )
                except Exception as semantic_error:
                    semantic_review = {"status": "failed", "overall_status": "uncertain",
                        "export_recommendation": "human_review",
                        "reason": str(semantic_error)[:240]}
                details["semantic_review"] = semantic_review
                if semantic_review.get("status") != "completed" or semantic_review.get("export_recommendation") != "pass":
                    retry_state[str(scene_number)]["final_video_rebuild_required"] = True
                    retry_state[str(scene_number)]["semantic_gate"] = "blocked_pending_review"
                    details["scene_retries"] = retry_state
                    update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
                        "message": "The replacement scene is saved, but semantic review did not approve the updated sequence for final export. Review the findings before accepting the export.",
                        "stage": "semantic_review_blocked"})
                    return
            old_final = details.get("final_asset") or {}
            old_final_meta = old_final.get("metadata") or {}
            old_final_key = old_final_meta.get("storage_key")
            if not isinstance(old_final_key, str) or not old_final_key.startswith(f"projects/{project_id}/renders/") or old_final.get("source_url") != f"s3://{os.getenv('S3_BUCKET', '').strip()}/{old_final_key}":
                raise RuntimeError("The previous final export could not be validated for soundtrack preservation.")
            old_final_bytes = await asyncio.to_thread(download_bytes, old_final_key)
            preserved_audio = await asyncio.to_thread(extract_audio_track, old_final_bytes)
            subtitles_text = None
            subtitle_asset = details.get("subtitle_asset") or {}
            subtitle_key = (subtitle_asset.get("metadata") or {}).get("storage_key")
            if isinstance(subtitle_key, str) and subtitle_key.startswith(f"projects/{project_id}/renders/") and subtitle_asset.get("source_url") == f"s3://{os.getenv('S3_BUCKET', '').strip()}/{subtitle_key}":
                subtitles_text = (await asyncio.to_thread(download_bytes, subtitle_key)).decode("utf-8")
            ratio = "720:1280" if job.get("output_format") in ("youtube-short", "social-reel", "story-video") else "1280:720"
            rebuilt_bytes = await asyncio.to_thread(render_video, replacement_clips, ratio,
                preserved_audio, subtitles_text, transition="fade",
                quality_profile=os.getenv("AUTO_STUDIO_RENDER_QUALITY", "balanced").strip().lower() or "balanced")
            quality_report = await asyncio.to_thread(validate_rendered_mp4, rebuilt_bytes, len(replacement_clips))
            final_id = str(uuid4())
            final_key = f"projects/{project_id}/renders/{final_id}.mp4"
            await asyncio.to_thread(upload_bytes, final_key, rebuilt_bytes, "video/mp4")
            old_name = str(old_final.get("name") or "Auto Studio — Final MP4")
            rebuilt_asset = create_asset({
                "id": final_id, "project_id": project_id, "name": old_name + " — updated",
                "asset_type": "video", "source_url": f"s3://{os.getenv('S3_BUCKET').strip()}/{final_key}",
                "provider": "auto-studio-render", "prompt": str(job.get("prompt") or ""), "created_at": _now(),
                "metadata": {"storage_key": final_key, "content_type": "video/mp4", "size_bytes": len(rebuilt_bytes),
                             "durable": True, "rendered": True,
                             "source_asset_ids": [row["asset_ids"][0] for row in ordered_items],
                             "sha256": hashlib.sha256(rebuilt_bytes).hexdigest()},
                "owner_id": owner_id
            })
            rebuilt_url = await asyncio.to_thread(create_download_url, final_key)
            details["final_asset"] = rebuilt_asset
            details["download_url"] = rebuilt_url
            details["size_bytes"] = len(rebuilt_bytes)
            details["quality_report"] = quality_report
            retry_state[str(scene_number)]["final_video_rebuild_required"] = False
            retry_state[str(scene_number)]["final_asset_id"] = final_id
            retry_state[str(scene_number)]["final_video_rebuilt_at"] = _now()
            details["scene_retries"] = retry_state
            update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
                "message": f"Scene {scene_number} was regenerated and the final MP4 was rebuilt with the existing soundtrack.",
                "stage": "scene_retry_complete"})
        except Exception as render_error:
            retry_state[str(scene_number)]["final_video_rebuild_required"] = True
            retry_state[str(scene_number)]["final_video_error"] = str(render_error)[:240]
            details["scene_retries"] = retry_state
            update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
                "message": f"Scene {scene_number} was regenerated, but the final MP4 could not be rebuilt automatically. The replacement scene is saved in the production board.",
                "stage": "scene_retry_render_failed"})
    except Exception as exc:
        details = (get_auto_job(job_id, owner_id) or {}).get("details") or {}
        retry_state = details.get("scene_retries") or {}
        retry_state[str(scene_number)] = {
            "status": "interrupted_review_required" if task_submission_started else "failed",
            "message": str(exc)[:240], "failed_at": _now(),
            "safe_to_retry": not task_submission_started,
            "provider_task_id": (task or {}).get("task_id") if isinstance(task, dict) else None,
            "provider_submission_uncertain": task_submission_started and not isinstance(task, dict),
        }
        details["scene_retries"] = retry_state
        update_auto_job(job_id, owner_id, {"details": details, "updated_at": _now(),
            "message": f"Approved retry for scene {scene_number} failed; the original scene remains available.",
            "stage": "scene_retry_failed"})
