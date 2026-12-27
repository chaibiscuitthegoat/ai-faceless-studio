from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence


MAX_RENDER_INPUT_BYTES = 1024 * 1024 * 1024
MAX_RENDER_CLIPS = 20
MAX_AUDIO_BYTES = 200 * 1024 * 1024


class VideoRenderError(Exception):
    pass


def render_video(
    clips: Sequence[bytes],
    ratio: str = "1280:720",
    audio: bytes | None = None,
    subtitles_srt: str | None = None,
    music: bytes | None = None,
) -> bytes:
    """Normalize owned source clips and assemble a downloadable MP4."""
    if not clips or len(clips) > MAX_RENDER_CLIPS:
        raise ValueError("A render requires between 1 and 20 video clips.")
    if ratio not in {"1280:720", "720:1280"}:
        raise ValueError("Unsupported render aspect ratio.")
    if sum(map(len, clips)) > MAX_RENDER_INPUT_BYTES:
        raise ValueError("Combined video inputs exceed the 1 GB render limit.")
    if audio is not None and len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Narration audio exceeds the 200 MB render limit.")
    if music is not None and len(music) > MAX_AUDIO_BYTES:
        raise ValueError("Background music exceeds the 200 MB render limit.")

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
            command = [
                ffmpeg, "-y", "-v", "error", "-i", str(source),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-movflags", "+faststart", str(output),
            ]
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=900)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                raise VideoRenderError("A source clip could not be normalized for export.") from exc
            normalized.append(output)

        concat_file = root / "concat.txt"
        concat_file.write_text("".join(f"file '{path.as_posix()}'\n" for path in normalized), encoding="utf-8")
        joined = root / "joined.mp4"
        try:
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", "-movflags", "+faststart", str(joined)],
                check=True, capture_output=True, timeout=900,
            )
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
        if subtitles_srt:
            subtitle_path = root / "subtitles.srt"
            subtitle_path.write_text(subtitles_srt, encoding="utf-8")
            command.extend(["-i", str(subtitle_path)])
            subtitle_index = input_index
        command.extend(["-map", "0:v:0", "-c:v", "copy"])
        if audio and music:
            command.extend(["-filter_complex", f"[1:a]volume=1.0[narr];[{music_index}:a]volume=0.18[music];[narr][music]amix=inputs=2:duration=first:dropout_transition=2,apad[aout]", "-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
        elif audio:
            command.extend(["-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-af", "apad"])
        elif music:
            command.extend(["-filter_complex", f"[{music_index}:a]volume=0.18,apad[aout]", "-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
        if subtitles_srt:
            command.extend(["-map", f"{subtitle_index}:0", "-c:s", "mov_text"])
        if audio or music:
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
