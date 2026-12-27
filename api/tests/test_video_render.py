import sys
from types import SimpleNamespace

from app import video_render


def test_renderer_embeds_optional_audio_and_soft_subtitle_track(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video(
        [b"clip-bytes"],
        "1280:720",
        b"audio-bytes",
        "1\n00:00:00,000 --> 00:00:02,000\nHello there\n",
    )

    assert result == b"rendered"
    final_command = calls[-1]
    assert "-c:a" in final_command
    assert "-c:s" in final_command
    assert "mov_text" in final_command
    assert "2:0" in final_command


def test_renderer_accepts_video_without_optional_tracks(monkeypatch):
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    assert video_render.render_video([b"clip-bytes"]) == b"rendered"
