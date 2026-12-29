import asyncio

import pytest

from app import storage, youtube_monitoring, youtube_integration as youtube


def use_temp_db(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "monitoring.sqlite3")
    # Create the same application schema used by production, including the
    # youtube_connections table referenced by the atomic opt-in query.
    storage.initialize()
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://example.test/oauth/callback")
    monkeypatch.setenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
    monkeypatch.setenv("YOUTUBE_OAUTH_STATE_SECRET", "test-oauth-state-secret-at-least-32-chars")


def test_monitoring_requires_connected_channel_for_opt_in(monkeypatch, tmp_path):
    use_temp_db(monkeypatch, tmp_path)
    monkeypatch.setattr(youtube_monitoring.youtube, "status", lambda owner: {"connected": False})
    with pytest.raises(LookupError, match="Connect a YouTube channel"):
        youtube_monitoring.set_enabled("owner-a", True)
    assert youtube_monitoring.settings("owner-a")["enabled"] is False


def test_monitoring_enable_rechecks_connection_after_stale_status(monkeypatch, tmp_path):
    use_temp_db(monkeypatch, tmp_path)
    # Simulate a stale pre-check saying connected after the connection row vanished.
    monkeypatch.setattr(youtube_monitoring.youtube, "status", lambda owner: {"connected": True})
    with pytest.raises(LookupError, match="Connect a YouTube channel"):
        youtube_monitoring.set_enabled("owner-a", True)
    assert youtube_monitoring.settings("owner-a")["enabled"] is False


def test_monitoring_is_opt_in_and_owner_scoped(monkeypatch, tmp_path):
    use_temp_db(monkeypatch, tmp_path)
    youtube._save("owner-a", {"access_token": "test-token"}, {"id": "channel-a", "title": "Channel A"})
    assert youtube_monitoring.set_enabled("owner-a", True)["enabled"] is True
    assert youtube_monitoring.settings("owner-b")["enabled"] is False


def test_daily_runner_only_processes_opted_in_channel_and_is_daily(monkeypatch, tmp_path):
    use_temp_db(monkeypatch, tmp_path)
    monkeypatch.setenv("YOUTUBE_MONITOR_CRON_SECRET", "scheduler-secret")
    youtube._save("owner-a", {"access_token": "test-token"}, {"id": "channel-a", "title": "Channel A"})
    youtube_monitoring.set_enabled("owner-a", True)
    youtube_monitoring.set_enabled("owner-b", False)
    calls = []

    async def fake_overview(owner):
        calls.append(owner)
        return {"videos": []}

    monkeypatch.setattr(youtube_monitoring.youtube, "overview", fake_overview)
    first = asyncio.run(youtube_monitoring.run_daily("scheduler-secret"))
    second = asyncio.run(youtube_monitoring.run_daily("scheduler-secret"))
    assert first == {"checked": 1, "succeeded": 1, "failed": 0, "skipped": 0}
    assert second == {"checked": 0, "succeeded": 0, "failed": 0, "skipped": 0}
    assert calls == ["owner-a"]
    assert youtube_monitoring.settings("owner-a")["last_success_at"]


def test_daily_runner_rejects_missing_or_wrong_secret(monkeypatch, tmp_path):
    use_temp_db(monkeypatch, tmp_path)
    monkeypatch.setenv("YOUTUBE_MONITOR_CRON_SECRET", "expected-secret")
    with pytest.raises(PermissionError):
        asyncio.run(youtube_monitoring.run_daily(None))
    with pytest.raises(PermissionError):
        asyncio.run(youtube_monitoring.run_daily("wrong-secret"))
