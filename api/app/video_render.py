from __future__ import annotations

import os
import re
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence


MAX_RENDER_INPUT_BYTES = 1024 * 1024 * 1024
MAX_RENDER_CLIPS = 20
MAX_AUDIO_BYTES = 200 * 1024 * 1024


class VideoRenderError(Exception):
    pass



def _probe_file_duration(ffmpeg: str, path: Path) -> float:
    """Read duration from FFmpeg's input metadata without decoding the full clip."""
    try:
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", str(path), "-frames:v", "1", "-f", "null", "-"],
            check=False, capture_output=True, timeout=90,
        )
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderError("A source clip duration could not be inspected in time.") from exc
    output = (result.stderr or b"").decode("utf-8", errors="replace")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", output)
    if not match:
        raise VideoRenderError("A source clip has no readable duration; crossfade timing cannot be calculated safely.")
    hours, minutes, seconds = match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if not math.isfinite(duration) or duration < 0.1:
        raise VideoRenderError("A source clip duration is invalid for crossfade rendering.")
    return duration


def probe_video_durations(clips: Sequence[bytes]) -> list[float]:
    """Probe source clip durations for accurate scene timing and sound placement."""
    if not clips or len(clips) > MAX_RENDER_CLIPS:
        raise ValueError("Duration probing requires between 1 and 20 clips.")
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VideoRenderError("FFmpeg is unavailable for scene timing.") from exc
    durations = []
    with tempfile.TemporaryDirectory(prefix="faceless-probe-") as directory:
        root = Path(directory)
        for index, data in enumerate(clips):
            source = root / f"source-{index:02d}.mp4"
            source.write_bytes(data)
            durations.append(_probe_file_duration(ffmpeg, source))
    return durations



def probe_audio_duration(audio: bytes, suffix: str = "mp3") -> float:
    """Measure generated narration duration from media metadata using bundled FFmpeg."""
    if not isinstance(audio, bytes) or not audio or len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Audio duration probing requires a non-empty track within the audio size limit.")
    extension = suffix if suffix in {"mp3", "wav", "opus", "aac", "flac", "m4a"} else "mp3"
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VideoRenderError("FFmpeg is unavailable for narration duration measurement.") from exc
    with tempfile.TemporaryDirectory(prefix="faceless-audio-probe-") as directory:
        source = Path(directory) / f"narration.{extension}"
        source.write_bytes(audio)
        try:
            result = subprocess.run(
                [ffmpeg, "-hide_banner", "-i", str(source), "-f", "null", "-"],
                check=False, capture_output=True, timeout=90,
            )
        except subprocess.TimeoutExpired as exc:
            raise VideoRenderError("Narration duration measurement timed out.") from exc
        output = (result.stderr or b"").decode("utf-8", errors="replace")
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", output)
        if not match:
            raise VideoRenderError("The narration audio duration could not be read.")
        hours, minutes, seconds = match.groups()
        duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        if not math.isfinite(duration) or duration <= 0 or duration > 3600:
            raise VideoRenderError("The measured narration duration is outside supported limits.")
        return duration



def probe_rendered_video_duration(data: bytes) -> float:
    """Measure the final MP4 duration using the bundled FFmpeg metadata probe."""
    if not isinstance(data, bytes) or len(data) < 1024 or b"ftyp" not in data[:32]:
        raise VideoRenderError("The rendered MP4 cannot be duration-probed.")
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VideoRenderError("FFmpeg is unavailable for final duration verification.") from exc
    with tempfile.TemporaryDirectory(prefix="faceless-duration-") as directory:
        source = Path(directory) / "rendered.mp4"
        source.write_bytes(data)
        return _probe_file_duration(ffmpeg, source)


def build_scene_timing(durations: Sequence[float], transition: str = "crossfade", transition_seconds: float = 0.45) -> dict:
    """Return actual timeline starts after accounting for crossfade overlap."""
    if not durations or any(not math.isfinite(float(value)) or float(value) < 0.1 for value in durations):
        raise ValueError("Scene timing requires positive clip durations.")
    if transition not in {"cut", "fade", "crossfade"}:
        raise ValueError("Unsupported scene transition.")
    overlap = 0.0
    if transition == "crossfade" and len(durations) > 1:
        overlap = min(max(0.1, float(transition_seconds)), min(map(float, durations)) * 0.25)
    rows = []
    cursor = 0.0
    for index, duration in enumerate(durations):
        value = float(duration)
        rows.append({"scene_number": index + 1, "duration_seconds": round(value, 3), "start_seconds": round(cursor, 3)})
        cursor += value
        if index < len(durations) - 1:
            cursor -= overlap
    return {"scenes": rows, "transition_seconds": round(overlap, 3), "total_duration_seconds": round(cursor, 3)}


def render_video(
    clips: Sequence[bytes],
    ratio: str = "1280:720",
    audio: bytes | None = None,
    subtitles_srt: str | None = None,
    music: bytes | None = None,
    sound_effects: Sequence[dict] | None = None,
    transition: str = "cut",
    clip_durations: Sequence[float] | None = None,
    video_extension_seconds: float = 0.0,
    scene_extension_seconds: Sequence[float] | None = None,
    quality_profile: str = "balanced",
) -> bytes:
    """Normalize owned source clips and assemble a downloadable MP4.

    quality_profile controls encoder speed/size trade-offs; it does not invent
    source detail or replace semantic review.
    """
    if not clips or len(clips) > MAX_RENDER_CLIPS:
        raise ValueError("A render requires between 1 and 20 video clips.")
    if ratio not in {"1280:720", "720:1280"}:
        raise ValueError("Unsupported render aspect ratio.")
    if transition not in {"cut", "fade", "crossfade"}:
        raise ValueError("Unsupported scene transition. Choose cut, fade, or crossfade.")
    profiles = {"draft": ("veryfast", "26"), "balanced": ("fast", "21"), "high": ("slow", "18")}
    if quality_profile not in profiles:
        raise ValueError("Unsupported quality profile. Choose draft, balanced, or high.")
    encode_preset, encode_crf = profiles[quality_profile]
    if clip_durations is not None and (len(clip_durations) != len(clips) or any(not 0.1 <= float(value) <= 600 for value in clip_durations)):
        raise ValueError("Clip durations must contain one valid duration per source clip.")
    if not math.isfinite(float(video_extension_seconds)) or not 0 <= float(video_extension_seconds) <= 600:
        raise ValueError("Video extension must be between 0 and 600 seconds.")
    if scene_extension_seconds is not None and (
        len(scene_extension_seconds) != len(clips)
        or any(not math.isfinite(float(value)) or not 0 <= float(value) <= 10 for value in scene_extension_seconds)
    ):
        raise ValueError("Scene extensions must contain one value between 0 and 10 seconds per clip.")
    if sum(map(len, clips)) > MAX_RENDER_INPUT_BYTES:
        raise ValueError("Combined video inputs exceed the 1 GB render limit.")
    if audio is not None and len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Narration audio exceeds the 200 MB render limit.")
    if music is not None and len(music) > MAX_AUDIO_BYTES:
        raise ValueError("Background music exceeds the 200 MB render limit.")
    effects = list(sound_effects or [])
    if len(effects) > 12:
        raise ValueError("A render supports at most 12 timed sound effects.")
    if sum(len(item.get("audio") or b"") for item in effects) > MAX_AUDIO_BYTES:
        raise ValueError("Combined sound effects exceed the 200 MB audio limit.")
    for item in effects:
        if not isinstance(item.get("audio"), bytes) or not 0 <= float(item.get("start_seconds", 0)) <= 600:
            raise ValueError("Each sound effect requires audio bytes and a valid start time.")

    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VideoRenderError("The FFmpeg renderer is unavailable on this server.") from exc

    width, height = (map(int, ratio.split(":")))
    with tempfile.TemporaryDirectory(prefix="faceless-render-") as directory:
        root = Path(directory)
        normalized: list[Path] = []
        for index, data in enumerate(clips):
            source = root / f"source-{index:02d}.mp4"
            output = root / f"normalized-{index:02d}.mp4"
            source.write_bytes(data)
            video_filters = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p"
            if transition == "fade":
                # Fade each scene up from black; this avoids guessing source clip durations.
                video_filters += ",fade=t=in:st=0:d=0.35"
            scene_extension = float(scene_extension_seconds[index]) if scene_extension_seconds is not None else 0.0
            if scene_extension > 0.05:
                video_filters += f",tpad=stop_mode=clone:stop_duration={scene_extension:.3f}"
            command = [
                ffmpeg, "-y", "-v", "error", "-i", str(source),
                "-vf", video_filters,
                "-an", "-c:v", "libx264", "-preset", encode_preset, "-crf", encode_crf,
                "-movflags", "+faststart", str(output),
            ]
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=900)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                raise VideoRenderError("A source clip could not be normalized for export.") from exc
            normalized.append(output)

        joined = root / "joined.mp4"
        if transition == "crossfade" and len(normalized) > 1:
            durations = list(map(float, clip_durations)) if clip_durations is not None else [
                _probe_file_duration(ffmpeg, path) for path in normalized
            ]
            if scene_extension_seconds is not None:
                durations = [duration + float(extension) for duration, extension in zip(durations, scene_extension_seconds)]
            timeline = build_scene_timing(durations, "crossfade")
            overlap = timeline["transition_seconds"]
            command_join = [ffmpeg, "-y", "-v", "error"]
            for path in normalized:
                command_join.extend(["-i", str(path)])
            graph = []
            previous = "[0:v]"
            elapsed = 0.0
            for index in range(1, len(normalized)):
                elapsed += durations[index - 1]
                offset = max(0.0, elapsed - overlap * index)
                output_label = f"[xf{index}]"
                graph.append(f"{previous}[{index}:v]xfade=transition=fade:duration={overlap:.3f}:offset={offset:.3f}{output_label}")
                previous = output_label
            command_join.extend([
                "-filter_complex", ";".join(graph), "-map", previous,
                "-an", "-c:v", "libx264", "-preset", encode_preset, "-crf", encode_crf,
                "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart", str(joined)
            ])
        else:
            concat_file = root / "concat.txt"
            concat_file.write_text("".join(f"file '{path.as_posix()}'\\n" for path in normalized), encoding="utf-8")
            command_join = [ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", "-movflags", "+faststart", str(joined)]
        try:
            subprocess.run(command_join, check=True, capture_output=True, timeout=900)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise VideoRenderError("The selected clips could not be assembled.") from exc

        final = root / "final.mp4"
        command = [ffmpeg, "-y", "-v", "error", "-i", str(joined)]
        input_index = 1
        if audio:
            audio_path = root / "narration.audio"
            audio_path.write_bytes(audio)
            command.extend(["-i", str(audio_path)])
            input_index += 1
        music_index = None
        if music:
            music_path = root / "background-music.audio"
            music_path.write_bytes(music)
            command.extend(["-stream_loop", "-1", "-i", str(music_path)])
            music_index = input_index
            input_index += 1
        effect_indices = []
        for effect_number, effect in enumerate(effects):
            effect_path = root / f"sound-effect-{effect_number:02d}.audio"
            effect_path.write_bytes(effect["audio"])
            command.extend(["-i", str(effect_path)])
            effect_indices.append((input_index, float(effect.get("start_seconds", 0)), max(0.0, min(1.0, float(effect.get("gain", 0.35))))))
            input_index += 1
        if subtitles_srt:
            subtitle_path = root / "subtitles.srt"
            subtitle_path.write_text(subtitles_srt, encoding="utf-8")
            command.extend(["-i", str(subtitle_path)])
            subtitle_index = input_index
        command.extend(["-map", "0:v:0"])
        if video_extension_seconds > 0.05:
            command.extend(["-vf", f"tpad=stop_mode=clone:stop_duration={float(video_extension_seconds):.3f}",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"])
        else:
            command.extend(["-c:v", "copy"])
        if effects:
            filters = []
            mix_labels = []
            if audio:
                filters.append("[1:a]volume=1.0,apad[narr]")
                mix_labels.append("[narr]")
            if music and audio:
                filters.append(f"[{music_index}:a]volume=0.24[bg]")
                filters.append("[bg][1:a]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[ducked]")
                mix_labels.append("[ducked]")
            elif music:
                filters.append(f"[{music_index}:a]volume=0.18[music]")
                mix_labels.append("[music]")
            for effect_number, (effect_index, start_seconds, gain) in enumerate(effect_indices):
                delay_ms = round(start_seconds * 1000)
                filters.append(f"[{effect_index}:a]adelay={delay_ms}|{delay_ms},volume={gain:.3f}[fx{effect_number}]")
                mix_labels.append(f"[fx{effect_number}]")
            duration_mode = "first" if audio or music else "longest"
            filters.append("".join(mix_labels) + f"amix=inputs={len(mix_labels)}:duration={duration_mode}:dropout_transition=2[aout]")
            command.extend(["-filter_complex", ";".join(filters), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
            if audio or music:
                command.append("-shortest")
        elif audio and music:
            command.extend(["-filter_complex", f"[1:a]volume=1.0,apad[narr];[{music_index}:a]volume=0.24[bg];[bg][1:a]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[ducked];[narr][ducked]amix=inputs=2:duration=first:dropout_transition=2[aout]", "-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
        elif audio:
            command.extend(["-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-af", "apad"])
        elif music:
            command.extend(["-filter_complex", f"[{music_index}:a]volume=0.18,apad[aout]", "-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
        if subtitles_srt:
            command.extend(["-map", f"{subtitle_index}:0", "-c:s", "mov_text"])
        if audio or music or effects:
            command.append("-shortest")
        command.extend(["-movflags", "+faststart", str(final)])
        try:
            subprocess.run(command, check=True, capture_output=True, timeout=900)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise VideoRenderError("The final MP4 export failed.") from exc
        result = final.read_bytes()
        if not result:
            raise VideoRenderError("The renderer produced an empty file.")
        return result




def extract_audio_track(data: bytes) -> bytes | None:
    """Extract the existing final mix so a scene replacement can preserve its soundtrack."""
    if not isinstance(data, bytes) or len(data) < 1024 or b"ftyp" not in data[:32]:
        raise VideoRenderError("Cannot preserve audio from an invalid source MP4.")
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VideoRenderError("FFmpeg is unavailable for audio preservation.") from exc
    with tempfile.TemporaryDirectory(prefix="faceless-audio-") as directory:
        root = Path(directory)
        source = root / "source.mp4"
        output = root / "mix.mp3"
        source.write_bytes(data)
        try:
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-i", str(source), "-map", "0:a:0",
                 "-vn", "-codec:a", "libmp3lame", "-q:a", "4", str(output)],
                check=True, capture_output=True, timeout=300,
            )
        except subprocess.CalledProcessError as exc:
            # A video with no audio stream is valid; it simply has no mix to preserve.
            if b"matches no streams" in (exc.stderr or b"").lower() or b"does not contain any stream" in (exc.stderr or b"").lower():
                return None
            raise VideoRenderError("Could not preserve the existing final audio mix.") from exc
        except subprocess.TimeoutExpired as exc:
            raise VideoRenderError("Audio preservation timed out.") from exc
        if not output.exists() or output.stat().st_size == 0:
            return None
        return output.read_bytes()


def validate_rendered_mp4(data: bytes, expected_scenes: int) -> dict:
    """Run decode-level and advisory picture/audio checks on the exported MP4."""
    if not isinstance(data, bytes) or len(data) < 1024:
        raise VideoRenderError("Quality check failed: the final video is empty or unexpectedly small.")
    if b"ftyp" not in data[:32]:
        raise VideoRenderError("Quality check failed: the final export is not a valid MP4 container.")
    if not isinstance(expected_scenes, int) or expected_scenes < 1:
        raise ValueError("Quality check requires at least one expected scene.")
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise VideoRenderError("Quality check could not start because FFmpeg is unavailable.") from exc
    warnings = []
    metrics = {"black_segments": [], "freeze_segments": [], "audio_mean_volume_db": None, "audio_peak_volume_db": None}
    with tempfile.TemporaryDirectory(prefix="faceless-qc-") as directory:
        source = Path(directory) / "final.mp4"
        source.write_bytes(data)
        try:
            subprocess.run([ffmpeg, "-v", "error", "-i", str(source), "-map", "0:v:0", "-f", "null", "-"],
                           check=True, capture_output=True, timeout=900)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise VideoRenderError("Quality check failed: the final MP4 could not be fully decoded.") from exc
        try:
            picture = subprocess.run([ffmpeg, "-hide_banner", "-i", str(source), "-vf",
                "blackdetect=d=1.0:pix_th=0.10,freezedetect=n=-50dB:d=2.0", "-an", "-f", "null", "-"],
                check=True, capture_output=True, timeout=900)
            picture_log = (picture.stderr or b"").decode("utf-8", errors="replace")
            black_rows = re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+) black_duration:([0-9.]+)", picture_log)
            freeze_rows = re.findall(r"freeze_start:([0-9.]+) freeze_duration:([0-9.]+)", picture_log)
            metrics["black_segments"] = [{"start_seconds": float(a), "end_seconds": float(b), "duration_seconds": float(c)} for a, b, c in black_rows[:20]]
            metrics["freeze_segments"] = [{"start_seconds": float(a), "duration_seconds": float(b)} for a, b in freeze_rows[:20]]
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            warnings.append("Picture-level black/freeze analysis was unavailable; full video decode still passed.")
        try:
            audio = subprocess.run([ffmpeg, "-hide_banner", "-i", str(source), "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"],
                check=True, capture_output=True, timeout=300)
            audio_log = (audio.stderr or b"").decode("utf-8", errors="replace")
            mean_match = re.search(r"mean_volume:\s*(-?[0-9.]+) dB", audio_log)
            peak_match = re.search(r"max_volume:\s*(-?[0-9.]+) dB", audio_log)
            if mean_match: metrics["audio_mean_volume_db"] = float(mean_match.group(1))
            if peak_match: metrics["audio_peak_volume_db"] = float(peak_match.group(1))
            if metrics["audio_peak_volume_db"] is not None and metrics["audio_peak_volume_db"] > -0.5:
                warnings.append("Audio peaks are close to digital clipping; review the final mix.")
            if metrics["audio_mean_volume_db"] is not None and metrics["audio_mean_volume_db"] < -35:
                warnings.append("The overall audio level is very quiet; confirm this is intentional.")
        except subprocess.CalledProcessError as exc:
            error_log = (exc.stderr or b"").decode("utf-8", errors="replace").lower()
            if "matches no streams" in error_log or "does not contain any stream" in error_log:
                warnings.append("No audio track was detected in the final MP4.")
            else:
                warnings.append("Audio level analysis was unavailable; review the soundtrack manually.")
        except subprocess.TimeoutExpired:
            warnings.append("Audio level analysis timed out; review the soundtrack manually.")
    if metrics["black_segments"]:
        warnings.append("Potential black gaps were detected; some may be intentional fades.")
    if metrics["freeze_segments"]:
        warnings.append("Potential frozen sections were detected; static shots may be intentional.")
    return {
        "status": "passed_with_warnings" if warnings else "passed",
        "checks": ["mp4_container", "non_empty_export", "full_video_decode", "black_gap_scan", "freeze_scan", "audio_level_scan"],
        "expected_scene_count": expected_scenes,
        "file_size_bytes": len(data),
        "metrics": metrics,
        "warnings": warnings,
        "semantic_brief_review": "not_performed",
    }
