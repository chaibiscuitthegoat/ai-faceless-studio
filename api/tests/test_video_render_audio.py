import subprocess
from pathlib import Path

import imageio_ffmpeg
import pytest

from app import video_render


def test_extract_audio_track_writes_mp3_and_returns_bytes(monkeypatch):
    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", lambda: "/usr/bin/ffmpeg")

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"preserved-audio")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.extract_audio_track(b"\x00\x00\x00\x18ftyp" + b"x" * 1100)
    assert result == b"preserved-audio"


def test_extract_audio_track_returns_none_when_source_has_no_audio(monkeypatch):
    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", lambda: "/usr/bin/ffmpeg")

    def fake_run(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr=b"Stream map '0:a:0' matches no streams.")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.extract_audio_track(b"\x00\x00\x00\x18ftyp" + b"x" * 1100)
    assert result is None


def test_extract_audio_track_rejects_invalid_mp4():
    with pytest.raises(video_render.VideoRenderError):
        video_render.extract_audio_track(b"not an mp4")
