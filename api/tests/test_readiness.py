from fastapi.testclient import TestClient

from app import main


class _Db:
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return None
    def execute(self, query):
        assert query == "SELECT 1"
        return self
    def fetchone(self):
        return (1,)


def test_liveness_is_independent_of_optional_providers():
    response = TestClient(main.app).get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_reports_safe_configuration_without_secrets(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://project.example")
    monkeypatch.setattr(main, "connect", lambda: _Db())
    monkeypatch.setattr(main, "chat_provider_status", lambda: {"configured": True, "model": "test"})
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    response = TestClient(main.app).get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["checks"]["database"] is True
    assert data["checks"]["authentication"] is True
    assert "secret" not in str(data).lower()


def test_readiness_returns_503_when_database_unavailable(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://project.example")

    class BrokenDb:
        def __enter__(self):
            raise RuntimeError("database unavailable")
        def __exit__(self, *args):
            return None

    monkeypatch.setattr(main, "connect", lambda: BrokenDb())
    monkeypatch.setattr(main, "chat_provider_status", lambda: {"configured": True})
    monkeypatch.setattr(main, "storage_status", lambda: {"configured": True})
    response = TestClient(main.app).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] is False
