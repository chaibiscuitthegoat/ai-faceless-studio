from app.media_integrity import audit_private_assets


def _asset(asset_id="asset-1", key="projects/project-1/videos/asset-1.mp4", **overrides):
    value = {
        "id": asset_id,
        "asset_type": "video",
        "source_url": f"s3://private-bucket/{key}",
        "metadata": {"storage_key": key, "durable": True},
    }
    value.update(overrides)
    return value


def test_audit_reports_existing_and_missing_private_objects_without_mutation():
    calls = []
    report = audit_private_assets(
        [_asset(), _asset("asset-2", "projects/project-1/videos/asset-2.mp4")],
        "private-bucket",
        lambda key: calls.append(key) or key.endswith("asset-1.mp4"),
    )
    assert report["mode"] == "read-only"
    assert report["private_objects_checked"] == 2
    assert report["findings"] == [{"asset_id": "asset-2", "issue": "missing_object"}]
    assert report["mutations_performed"] == 0
    assert calls == [
        "projects/project-1/videos/asset-1.mp4",
        "projects/project-1/videos/asset-2.mp4",
    ]


def test_audit_flags_unsafe_keys_without_calling_object_store():
    calls = []
    report = audit_private_assets(
        [_asset(key="projects/../videos/asset-1.mp4")],
        "private-bucket",
        lambda key: calls.append(key) or True,
    )
    assert report["findings"] == [{"asset_id": "asset-1", "issue": "invalid_storage_key"}]
    assert calls == []


def test_audit_flags_missing_key_for_durable_s3_record():
    report = audit_private_assets(
        [_asset(metadata={"durable": True}, source_url="s3://private-bucket/legacy")],
        "private-bucket",
        lambda _key: True,
    )
    assert report["findings"] == [{"asset_id": "asset-1", "issue": "missing_storage_key"}]


def test_audit_flags_source_bucket_mismatch_without_head_request():
    calls = []
    report = audit_private_assets(
        [_asset(source_url="s3://other-bucket/projects/project-1/videos/asset-1.mp4")],
        "private-bucket",
        lambda key: calls.append(key) or True,
    )
    assert report["findings"] == [{"asset_id": "asset-1", "issue": "source_url_mismatch"}]
    assert calls == []


def test_external_assets_are_ignored():
    report = audit_private_assets(
        [{"id": "external-1", "asset_type": "image", "source_url": "https://cdn.example/image.png", "metadata": {}}],
        "private-bucket",
        lambda _key: (_ for _ in ()).throw(AssertionError("must not inspect external assets")),
    )
    assert report["findings"] == []
    assert report["private_objects_checked"] == 0


def test_storage_permission_or_outage_errors_propagate_instead_of_becoming_missing_objects():
    def unavailable(_key):
        raise RuntimeError("storage unavailable")

    import pytest
    with pytest.raises(RuntimeError, match="storage unavailable"):
        audit_private_assets([_asset()], "private-bucket", unavailable)


def test_audit_rejects_backslash_storage_keys_without_storage_calls():
    calls = []
    report = audit_private_assets(
        [_asset(key="projects/project-1\\\\videos/asset-1.mp4")],
        "private-bucket",
        lambda key: calls.append(key) or True,
    )
    assert report["findings"] == [{"asset_id": "asset-1", "issue": "invalid_storage_key"}]
    assert calls == []
