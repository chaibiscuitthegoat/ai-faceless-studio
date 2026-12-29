import pytest
from fastapi.testclient import TestClient

from app import storage
from app.auth import require_user
from app.main import app


def test_video_archive_rejects_another_accounts_task_before_provider_lookup(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "video-archive-owner.db")
    storage.initialize()
    storage.register_video_provider_task("runway", "private-task-alice", "alice")

    async def unexpected_provider_lookup(task_id, provider=None):
        raise AssertionError("provider must not be queried for another account's task")

    monkeypatch.setattr("app.main.get_video_task", unexpected_provider_lookup)
    app.dependency_overrides[require_user] = lambda: {"sub": "bob"}
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/video/tasks/private-task-alice/archive?provider=runway",
                json={"project_id": None},
            )
        assert response.status_code == 404
        assert response.json()["detail"] == "Video task not found."
    finally:
        app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}
