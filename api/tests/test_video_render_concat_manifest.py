from types import SimpleNamespace

from app import video_render


def test_renderer_writes_one_concat_manifest_entry_per_scene(monkeypatch):
    captured_manifests = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(__import__("sys").modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        if "-f" in command and "concat" in command:
            manifest = command[command.index("-i") + 1]
            captured_manifests.append(open(manifest, encoding="utf-8").read())
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)

    result = video_render.render_video([b"scene-one", b"scene-two"], transition="cut")

    assert result == b"rendered"
    assert len(captured_manifests) == 1
    lines = captured_manifests[0].splitlines()
    assert len(lines) == 2
    assert all(line.startswith("file '") and line.endswith(".mp4'") for line in lines)
