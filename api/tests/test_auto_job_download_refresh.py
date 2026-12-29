import asyncio

from app import main


def test_auto_job_status_refreshes_signed_download_url_for_owner(monkeypatch):
    seen = {}
    monkeypatch.setattr(main, "get_auto_job", lambda job_id, owner: {
        "id": job_id, "owner_id": owner, "status": "completed",
        "details": {"final_asset_id": "final-asset", "download_url": "https://expired.example/old"},
    })
    monkeypatch.setattr(main, "get_asset", lambda asset_id, owner: (
        seen.update({"asset_owner": owner}) or {
            "id": asset_id, "owner_id": owner, "asset_type": "video",
            "project_id": "project", "source_url": "s3://bucket/key",
            "metadata": {"storage_key": "projects/project/renders/final-asset.mp4"},
        }
    ))
    monkeypatch.setattr(main, "validated_private_storage_key", lambda asset: asset["metadata"]["storage_key"])
    monkeypatch.setattr(main, "create_download_url", lambda key: "https://signed.example/fresh")

    result = asyncio.run(main.get_auto_job_status("job-1", user={"sub": "owner"}))

    assert seen["asset_owner"] == "owner"
    assert result["job"]["details"]["download_url"] == "https://signed.example/fresh"
    assert result["job"]["details"]["download_expires_in"] == 300
    assert result["job"]["details"]["download_endpoint"] == "/api/assets/final-asset/download"


def test_auto_job_status_does_not_return_expired_url_when_asset_is_unavailable(monkeypatch):
    monkeypatch.setattr(main, "get_auto_job", lambda job_id, owner: {
        "id": job_id, "owner_id": owner, "status": "completed",
        "details": {"final_asset_id": "missing-asset", "download_url": "https://expired.example/old"},
    })
    monkeypatch.setattr(main, "get_asset", lambda asset_id, owner: None)

    result = asyncio.run(main.get_auto_job_status("job-1", user={"sub": "owner"}))

    assert "download_url" not in result["job"]["details"]
