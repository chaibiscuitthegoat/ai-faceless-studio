import asyncio
from types import SimpleNamespace

import pytest

from app import main, video_render


def _setup_project_render(monkeypatch, validator):
    project_id = "project-owner"
    asset_id = "scene-owner"
    key = f"projects/{project_id}/videos/{asset_id}.mp4"
    monkeypatch.setenv("S3_BUCKET", "private-test-bucket")
    monkeypatch.setattr(main, "get_project", lambda project, owner: {"id": project_id} if project == project_id and owner == "owner" else None)
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "get_asset", lambda asset, owner: {
        "id": asset_id, "project_id": project_id, "asset_type": "video",
        "source_url": f"s3://private-test-bucket/{key}",
        "metadata": {"storage_key": key},
    } if asset == asset_id and owner == "owner" else None)
    monkeypatch.setattr(main, "download_bytes", lambda storage_key, *args: b"source-clip")
    monkeypatch.setattr(video_render, "render_video", lambda *args, **kwargs: b"rendered-mp4-bytes")
    monkeypatch.setattr(video_render, "validate_rendered_mp4", validator)
    uploads = []
    monkeypatch.setattr(main, "upload_bytes", lambda storage_key, data, content_type: uploads.append((storage_key, data, content_type)))
    monkeypatch.setattr(main, "create_asset", lambda asset: asset)
    monkeypatch.setattr(main, "create_download_url", lambda storage_key: "https://signed.example/short-lived")
    return project_id, asset_id, uploads


def test_project_render_validates_mp4_and_persists_quality_report(monkeypatch):
    report = {"status": "passed_with_warnings", "warnings": ["No audio track detected."]}
    project_id, asset_id, uploads = _setup_project_render(
        monkeypatch, lambda data, expected_scenes: report
    )

    result = asyncio.run(main.render_project_video(
        project_id,
        main.VideoRenderRequest(asset_ids=[asset_id]),
        user={"sub": "owner"},
    ))

    assert result["status"] == "completed"
    assert result["quality_report"] == report
    assert result["asset"]["metadata"]["quality_report"] == report
    assert len(uploads) == 1


def test_project_render_does_not_upload_or_complete_invalid_mp4(monkeypatch):
    uploads = []

    def reject_invalid(data, expected_scenes):
        raise video_render.VideoRenderError("The rendered MP4 failed integrity validation.")

    project_id, asset_id, uploads = _setup_project_render(monkeypatch, reject_invalid)

    with pytest.raises(main.HTTPException) as error:
        asyncio.run(main.render_project_video(
            project_id,
            main.VideoRenderRequest(asset_ids=[asset_id]),
            user={"sub": "owner"},
        ))

    assert error.value.status_code == 502
    assert uploads == []
