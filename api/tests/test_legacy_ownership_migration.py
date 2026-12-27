from app import storage
from scripts.migrate_legacy_ownership import migrate_legacy_records


def test_legacy_migration_is_dry_run_by_default_and_creates_backup(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy.db"
    monkeypatch.setattr(storage, "DB_PATH", db_path)
    storage.initialize()
    storage.create_project("legacy-project", "Legacy", "Old project", "2025-01-01")
    storage.create_asset({
        "id": "legacy-asset", "project_id": "legacy-project", "name": "Old asset",
        "asset_type": "image", "source_url": "https://cdn.example.test/old.png",
        "created_at": "2025-01-01",
    })

    preview = migrate_legacy_records("auth-user-123", ["legacy-project"], ["legacy-asset"])
    assert preview["applied"] is False
    assert storage.list_projects("auth-user-123") == []
    assert storage.list_projects()[0]["id"] == "legacy-project"

    applied = migrate_legacy_records(
        "auth-user-123", ["legacy-project"], ["legacy-asset"], apply=True
    )
    assert applied["applied"] is True
    backup_path = applied["backup_path"]
    assert backup_path and __import__("pathlib").Path(backup_path).exists()
    assert [p["id"] for p in storage.list_projects("auth-user-123")] == ["legacy-project"]
    assert [a["id"] for a in storage.list_assets(owner_id="auth-user-123")] == ["legacy-asset"]
    assert storage.list_projects() == []


def test_legacy_migration_rejects_unselected_foreign_project_link(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "legacy-link.db")
    storage.initialize()
    storage.create_project("legacy-project", "Legacy", "Old project", "2025-01-01")
    storage.create_asset({
        "id": "legacy-asset", "project_id": "legacy-project", "name": "Old asset",
        "asset_type": "image", "source_url": "https://cdn.example.test/old.png",
        "created_at": "2025-01-01",
    })
    try:
        migrate_legacy_records("auth-user-123", [], ["legacy-asset"])
        assert False, "An asset linked to an unclaimed project must not be migrated alone"
    except ValueError as error:
        assert "not included" in str(error)


def test_legacy_migration_rejects_already_owned_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "legacy-owned.db")
    storage.initialize()
    storage.create_project("owned-project", "Owned", "Already owned", "2025-01-01", owner_id="alice")
    try:
        migrate_legacy_records("bob", ["owned-project"], [])
        assert False, "Migration must not reassign records already owned"
    except ValueError as error:
        assert "already assigned" in str(error)
