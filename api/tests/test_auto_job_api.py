import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import storage


def test_auto_job_generation_is_disabled_without_account_owner_gate(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "auto-gate.db")
    storage.initialize()
    monkeypatch.delenv("AUTO_STUDIO_GENERATION_ENABLED", raising=False)
    with TestClient(app) as client:
        response = client.post("/api/auto/jobs", json={
            "prompt": "A short original story about a floating library.",
            "style": "cinematic",
            "output_format": "youtube-short",
        })
    assert response.status_code == 503
    assert "account owner" in response.json()["detail"].lower()
    assert storage.list_auto_jobs("test-user") == []
