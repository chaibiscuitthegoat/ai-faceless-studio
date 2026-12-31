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


def test_clip_endpoint_creates_owned_asset_from_private_source(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main

    source = {
        "id": "source-1", "asset_type": "video", "project_id": "project-1",
        "name": "Source video", "metadata": {"storage_key": "projects/project-1/videos/source-1.mp4"},
    }
    uploaded = {}
    monkeypatch.setattr(main, "get_asset", lambda asset_id, owner_id: source if asset_id == "source-1" else None)
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "validated_private_storage_key", lambda asset: asset["metadata"]["storage_key"])
    monkeypatch.setattr(main, "download_bytes", lambda key, limit: b"source-video")
    monkeypatch.setattr(main, "probe_video", lambda path: {"duration_seconds": 90.0, "format": "mov,mp4"})
    def fake_render(source_path, output_path, start, duration):
        output_path.write_bytes(b"rendered-mp4")
    monkeypatch.setattr(main, "render_clip", fake_render)
    monkeypatch.setattr(main, "upload_bytes", lambda key, body, content_type: uploaded.update({"key": key, "body": body, "type": content_type}))
    monkeypatch.setenv("S3_BUCKET", "private-bucket")
    monkeypatch.setattr(main, "create_asset", lambda asset: asset)

    with TestClient(main.app) as client:
        response = client.post("/api/clips", json={
            "source_asset_id": "source-1", "start_seconds": 10, "duration_seconds": 15,
        })

    assert response.status_code == 201
    assert uploaded["body"] == b"rendered-mp4"
    assert uploaded["type"] == "video/mp4"
    assert response.json()["asset"]["metadata"]["source_asset_id"] == "source-1"
    assert response.json()["clip"]["duration_seconds"] == 15


def test_clip_endpoint_does_not_find_another_owners_source(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main

    monkeypatch.setattr(main, "get_asset", lambda asset_id, owner_id: None)
    with TestClient(main.app) as client:
        response = client.post("/api/clips", json={
            "source_asset_id": "not-owned", "start_seconds": 0, "duration_seconds": 10,
        })
    assert response.status_code == 404


def test_clip_endpoint_rejects_non_video_source(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main

    monkeypatch.setattr(main, "get_asset", lambda asset_id, owner_id: {
        "id": asset_id, "asset_type": "image", "metadata": {},
    })
    with TestClient(main.app) as client:
        response = client.post("/api/clips", json={
            "source_asset_id": "image-1", "start_seconds": 0, "duration_seconds": 10,
        })
    assert response.status_code == 422
