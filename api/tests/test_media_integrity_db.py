import json
import pytest

from app import media_integrity_db


class FakeDB:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params):
        self.calls.append((query, params))
        rows = self.pages.pop(0) if self.pages else []
        return type("Result", (), {"fetchall": lambda _self: rows})()


def test_asset_audit_batches_use_bounded_keyset_pagination(monkeypatch):
    db = FakeDB([
        [{"id": "a", "asset_type": "video", "source_url": "s3://b/a", "metadata": json.dumps({"storage_key": "k"}), "project_id": "project-a"}],
        [{"id": "b", "asset_type": "image", "source_url": "https://example.test/x", "metadata": "{}", "project_id": None}],
        [],
    ])
    monkeypatch.setattr(media_integrity_db, "connect", lambda: db)
    batches = list(media_integrity_db.iter_asset_batches(1))
    assert [[item["id"] for item in batch] for batch in batches] == [["a"], ["b"]]
    assert [call[1] for call in db.calls] == [("", 1), ("a", 1), ("b", 1)]
    assert all("project_id FROM assets" in call[0] for call in db.calls)
    assert batches[0][0]["project_id"] == "project-a"
    assert batches[1][0]["project_id"] is None
    assert all("ORDER BY id LIMIT ?" in call[0] for call in db.calls)


def test_batch_size_is_bounded():
    for value in (0, -1, 1001, True, 1.5):
        with pytest.raises(ValueError):
            list(media_integrity_db.iter_asset_batches(value))


def test_malformed_database_metadata_fails_closed(monkeypatch):
    db = FakeDB([[{"id": "a", "asset_type": "video", "source_url": "s3://b/a", "metadata": "not-json"}]])
    monkeypatch.setattr(media_integrity_db, "connect", lambda: db)
    with pytest.raises(json.JSONDecodeError):
        next(media_integrity_db.iter_asset_batches(10))
