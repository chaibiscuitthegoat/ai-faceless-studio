from pathlib import Path
import subprocess

import pytest

from app.clipping_studio import ClipProcessingError, probe_video, render_clip


def test_probe_video_returns_duration_and_format(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "app.clipping_studio._run",
        lambda command, timeout: subprocess.CompletedProcess(command, 0, '{"format":{"duration":"42.5","format_name":"mov,mp4,m4a"}}', ""),
    )
    result = probe_video(tmp_path / "source.mp4")
    assert result["duration_seconds"] == 42.5
    assert "mp4" in result["format"]


@pytest.mark.parametrize("payload", [
    '{"format":{"duration":"0","format_name":"mp4"}}',
    '{"format":{"duration":"999999","format_name":"mp4"}}',
    '{"format":{"duration":"12","format_name":"matroska"}}',
    "not json",
])
def test_probe_video_rejects_invalid_or_unsupported_sources(monkeypatch, tmp_path, payload):
    monkeypatch.setattr(
        "app.clipping_studio._run",
        lambda command, timeout: subprocess.CompletedProcess(command, 0, payload, ""),
    )
    with pytest.raises(ClipProcessingError):
        probe_video(tmp_path / "source.mp4")


@pytest.mark.parametrize("start,duration", [
    (-1, 5), (0, 0), (0, 181), (True, 5), (0, True),
])
def test_render_clip_rejects_invalid_ranges_before_running_ffmpeg(monkeypatch, tmp_path, start, duration):
    monkeypatch.setattr(
        "app.clipping_studio._run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("ffmpeg must not run")),
    )
    with pytest.raises(ClipProcessingError):
        render_clip(tmp_path / "source.mp4", tmp_path / "clip.mp4", start, duration)


def test_render_clip_uses_bounded_h264_mp4_command(monkeypatch, tmp_path):
    output = tmp_path / "clip.mp4"
    calls = []

    def fake_run(command, timeout):
        calls.append((command, timeout))
        output.write_bytes(b"mp4")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("app.clipping_studio._run", fake_run)
    render_clip(tmp_path / "source.mp4", output, 12.25, 30)
    command, timeout = calls[0]
    assert command[0] == "ffmpeg"
    assert "-ss" in command and "12.250" in command
    assert "-t" in command and "30.000" in command
    assert "libx264" in command and "aac" in command
    assert timeout == 180
    assert output.read_bytes() == b"mp4"


def test_render_clip_reports_missing_output(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "app.clipping_studio._run",
        lambda command, timeout: subprocess.CompletedProcess(command, 0, "", ""),
    )
    with pytest.raises(ClipProcessingError, match="did not produce"):
        render_clip(tmp_path / "source.mp4", tmp_path / "clip.mp4", 0, 5)
