"""Safe, bounded FFmpeg helpers for owner-requested video clips."""
import json
import subprocess
from pathlib import Path


class ClipProcessingError(ValueError):
    """Raised when source media cannot be inspected or rendered safely."""


def _run(command: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise ClipProcessingError("FFmpeg tools are not installed on the API server.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ClipProcessingError("Video processing exceeded its time limit.") from exc
    except subprocess.CalledProcessError as exc:
        raise ClipProcessingError("The source video could not be processed. Check that it is a valid MP4.") from exc


def probe_video(source: Path) -> dict:
    result = _run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration,format_name",
        "-of", "json", str(source),
    ], timeout=30)
    try:
        info = json.loads(result.stdout)
        duration = float(info["format"]["duration"])
        format_name = str(info["format"].get("format_name", ""))
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ClipProcessingError("Could not read the source video's duration.") from exc
    if not 0 < duration <= 24 * 60 * 60 or "mp4" not in format_name and "mov" not in format_name:
        raise ClipProcessingError("Only valid MP4-compatible video files up to 24 hours are supported.")
    return {"duration_seconds": duration, "format": format_name}


def render_clip(source: Path, destination: Path, start_seconds: float, duration_seconds: float) -> None:
    if isinstance(start_seconds, bool) or not isinstance(start_seconds, (int, float)) or start_seconds < 0:
        raise ClipProcessingError("Clip start must be a non-negative number.")
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)) or not 1 <= duration_seconds <= 180:
        raise ClipProcessingError("Clip duration must be between 1 and 180 seconds.")
    _run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-ss", f"{start_seconds:.3f}", "-i", str(source), "-t", f"{duration_seconds:.3f}",
        "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
        str(destination),
    ], timeout=180)
    if not destination.is_file() or destination.stat().st_size <= 0:
        raise ClipProcessingError("FFmpeg did not produce a valid clip.")
