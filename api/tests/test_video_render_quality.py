import subprocess

import pytest

from app import video_render


def test_validate_rendered_mp4_rejects_empty_or_tiny_output():
    with pytest.raises(video_render.VideoRenderError, match="empty or unexpectedly small"):
        video_render.validate_rendered_mp4(b"", 4)


def test_validate_rendered_mp4_rejects_non_mp4_container():
    with pytest.raises(video_render.VideoRenderError, match="not a valid MP4"):
        video_render.validate_rendered_mp4(b"x" * 2048, 4)


def test_validate_rendered_mp4_requires_expected_scenes():
    with pytest.raises(ValueError, match="at least one expected scene"):
        video_render.validate_rendered_mp4(b"\x00\x00\x00\x18ftyp" + b"x" * 2048, 0)


def test_validate_rendered_mp4_runs_full_decode(monkeypatch):
    calls = []

    class FakeFFmpeg:
        @staticmethod
        def get_ffmpeg_exe():
            return "/usr/bin/ffmpeg"

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    monkeypatch.setattr("imageio_ffmpeg.get_ffmpeg_exe", FakeFFmpeg.get_ffmpeg_exe)
    data = b"\x00\x00\x00\x18ftyp" + b"x" * 2048

    report = video_render.validate_rendered_mp4(data, 5)

    assert report["status"] == "passed"
    assert report["expected_scene_count"] == 5
    assert "full_video_decode" in report["checks"]
    assert calls and calls[0][0][1:3] == ["-v", "error"]


def test_validate_rendered_mp4_fails_when_decode_fails(monkeypatch):
    def fake_run(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr=b"decode error")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    monkeypatch.setattr("imageio_ffmpeg.get_ffmpeg_exe", lambda: "/usr/bin/ffmpeg")
    data = b"\x00\x00\x00\x18ftyp" + b"x" * 2048

    with pytest.raises(video_render.VideoRenderError, match="could not be fully decoded"):
        video_render.validate_rendered_mp4(data, 3)
