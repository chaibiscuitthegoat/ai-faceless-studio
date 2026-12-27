from app import storage


def test_owner_scoped_projects_and_assets_are_isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "ownership.db")
    storage.initialize()
    alice = "auth-user-alice"
    bob = "auth-user-bob"

    storage.create_project("alice-project", "Alice", "Alice's private project", "2026-01-01", owner_id=alice)
    storage.create_project("bob-project", "Bob", "Bob's private project", "2026-01-02", owner_id=bob)
    storage.create_project("legacy-project", "Legacy", "Unassigned legacy project", "2025-12-01")

    assert [p["id"] for p in storage.list_projects(alice)] == ["alice-project"]
    assert [p["id"] for p in storage.list_projects(bob)] == ["bob-project"]
    assert [p["id"] for p in storage.list_projects()] == ["legacy-project"]
    assert storage.get_project("bob-project", alice) is None
    assert storage.get_project("legacy-project", alice) is None

    alice_asset = {
        "id": "alice-asset", "project_id": "alice-project", "name": "Alice asset",
        "asset_type": "image", "source_url": "https://cdn.example.test/alice.png",
        "created_at": "2026-01-01", "owner_id": alice,
    }
    bob_asset = {
        "id": "bob-asset", "project_id": "bob-project", "name": "Bob asset",
        "asset_type": "image", "source_url": "https://cdn.example.test/bob.png",
        "created_at": "2026-01-02", "owner_id": bob,
    }
    storage.create_asset(alice_asset)
    storage.create_asset(bob_asset)

    assert [a["id"] for a in storage.list_assets(owner_id=alice)] == ["alice-asset"]
    assert [a["id"] for a in storage.list_assets(owner_id=bob)] == ["bob-asset"]
    assert storage.get_asset("bob-asset", alice) is None
    assert storage.update_asset("bob-asset", {"name": "Hijacked"}, owner_id=alice) is None
    assert storage.get_asset("bob-asset", bob)["name"] == "Bob asset"


def test_assets_cannot_link_to_another_users_project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "ownership-link.db")
    storage.initialize()
    storage.create_project("bob-project", "Bob", "Private", "2026-01-01", owner_id="bob")
    try:
        storage.create_asset({
            "id": "alice-asset", "project_id": "bob-project", "name": "Cross-account",
            "asset_type": "image", "source_url": "https://cdn.example.test/file.png",
            "created_at": "2026-01-01", "owner_id": "alice",
        })
        assert False, "Cross-account project assignment should be rejected"
    except ValueError as error:
        assert str(error) == "Project not found"
