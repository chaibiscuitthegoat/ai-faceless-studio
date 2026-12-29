import time

import pytest
from cryptography.fernet import Fernet

from app import storage, youtube_integration as youtube


@pytest.fixture(autouse=True)
def oauth_test_db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "youtube-oauth-tests.db")
    storage.initialize()


def configure(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://studio.example/api/youtube/oauth/callback")
    monkeypatch.setenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
    monkeypatch.setenv("YOUTUBE_OAUTH_STATE_SECRET", "test-state-secret-with-enough-entropy")


def test_oauth_state_is_bound_to_owner_and_single_use(monkeypatch):
    configure(monkeypatch)
    state = youtube._state("owner-123")
    assert youtube._verify_state(state) == "owner-123"
    with pytest.raises(ValueError, match="already used"):
        youtube._verify_state(state)


def test_oauth_state_tampering_is_rejected(monkeypatch):
    configure(monkeypatch)
    state = youtube._state("owner-123")
    raw, signature = state.split(".", 1)
    altered = raw + "." + ("0" if signature[0] != "0" else "1") + signature[1:]
    with pytest.raises(ValueError, match="invalid, expired, or already used"):
        youtube._verify_state(altered)


def test_status_never_exposes_tokens(monkeypatch):
    configure(monkeypatch)
    result = youtube.status("owner-123")
    assert result == {
        "configured": True,
        "connected": False,
        "channel": None,
        "access": "read-only",
    }

def test_youtube_connections_and_snapshots_are_isolated_by_owner(tmp_path, monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "youtube-owner-isolation.db")
    storage.initialize()

    youtube._save("yt-alice", {"access_token": "alice-private-token"}, {
        "id": "channel-alice", "title": "Alice Channel",
    })
    youtube._save("yt-bob", {"access_token": "bob-private-token"}, {
        "id": "channel-bob", "title": "Bob Channel",
    })

    with storage.connect() as db:
        db.execute(
            """INSERT INTO youtube_video_snapshots
            (owner_id, video_id, title, published_at, views, likes, comments, observed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            ("yt-alice", "alice-video", "Alice private upload", "2026-12-01T00:00:00Z",
             100, 10, 2, "2026-12-28T12:00:00Z"),
        )

    assert youtube.status("yt-alice")["channel"]["id"] == "channel-alice"
    assert youtube.status("yt-bob")["channel"]["id"] == "channel-bob"
    assert [item["video_id"] for item in youtube.tracking("yt-alice")] == ["alice-video"]
    assert youtube.tracking("yt-bob") == []

    from app import youtube_monitoring
    monkeypatch.setenv("YOUTUBE_MONITOR_CRON_SECRET", "scheduler-secret")
    monkeypatch.setattr(youtube_monitoring.youtube, "status", lambda owner: {"connected": True})
    youtube_monitoring.set_enabled("yt-bob", True)

    youtube.disconnect("yt-bob")
    assert youtube.status("yt-bob")["connected"] is False
    assert youtube.status("yt-alice")["connected"] is True
    assert youtube.tracking("yt-bob") == []
    assert youtube.tracking("yt-alice")[0]["video_id"] == "alice-video"
    assert youtube_monitoring.settings("yt-bob")["enabled"] is False



def test_tokens_are_encrypted_at_rest_and_disconnect_deletes_connection(monkeypatch):
    configure(monkeypatch)
    youtube._save("yt-owner", {
        "access_token": "access-secret-value",
        "refresh_token": "refresh-secret-value",
    }, {"id": "channel-1", "title": "Test Channel"})

    row = youtube._connection("yt-owner")
    assert "access-secret-value" not in row["encrypted_token"]
    assert "refresh-secret-value" not in row["encrypted_token"]
    decrypted = Fernet("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=").decrypt(
        row["encrypted_token"].encode()
    ).decode()
    assert "access-secret-value" in decrypted
    assert "refresh-secret-value" in decrypted

    youtube.disconnect("yt-owner")
    assert youtube._connection("yt-owner") is None


@pytest.mark.asyncio
async def test_refresh_preserves_refresh_token_when_google_omits_rotation(monkeypatch):
    configure(monkeypatch)
    youtube._save("yt-owner", {
        "access_token": "old-access",
        "refresh_token": "long-lived-refresh",
        "expires_at": time.time() - 10,
    }, {"id": "channel-1", "title": "Test Channel"})

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"access_token": "new-access", "expires_in": 3600}

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(youtube.httpx, "AsyncClient", Client)
    access, connection = await youtube._refresh("yt-owner")
    assert access == "new-access"
    assert connection["channel_id"] == "channel-1"

    refreshed = youtube._connection("yt-owner")
    token = __import__("json").loads(
        Fernet("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=").decrypt(
            refreshed["encrypted_token"].encode()
        )
    )
    assert token["access_token"] == "new-access"
    assert token["refresh_token"] == "long-lived-refresh"


def test_oauth_state_rejects_owner_mismatch(monkeypatch):
    configure(monkeypatch)
    state = youtube._state("owner-123")
    raw, signature = state.split(".", 1)
    payload = __import__("json").loads(
        __import__("base64").urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    )
    state_hash = __import__("hashlib").sha256(state.encode()).hexdigest()
    with storage.connect() as db:
        db.execute(
            "UPDATE youtube_oauth_states SET owner_id=? WHERE state_hash=?",
            ("different-owner", state_hash),
        )
    with pytest.raises(ValueError, match="invalid, expired, or already used"):
        youtube._verify_state(state)


def test_short_oauth_state_secret_is_rejected(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setenv("YOUTUBE_OAUTH_STATE_SECRET", "too-short")
    with pytest.raises(youtube.YouTubeNotConfigured, match="at least 32 characters"):
        youtube.authorization_url("owner-123")


def test_disconnect_prevents_later_snapshot_writes(monkeypatch):
    configure(monkeypatch)
    from app import youtube_monitoring

    youtube._save("yt-owner", {"access_token": "token"}, {
        "id": "channel-1", "title": "Test Channel",
    })
    monkeypatch.setattr(youtube_monitoring.youtube, "status", lambda owner: {"connected": True})
    youtube_monitoring.set_enabled("yt-owner", True)
    youtube.disconnect("yt-owner")

    # The same conditional insert used by overview must refuse writes after disconnect.
    with storage.connect() as db:
        cursor = db.execute(
            """INSERT INTO youtube_video_snapshots
            (owner_id, video_id, title, published_at, views, likes, comments, observed_at)
            SELECT ?,?,?,?,?,?,?,?
            WHERE EXISTS (SELECT 1 FROM youtube_connections WHERE owner_id=?)
              AND EXISTS (SELECT 1 FROM youtube_monitoring WHERE owner_id=? AND enabled=1)""",
            ("yt-owner", "video-1", "Title", "2026-12-01T00:00:00Z",
             10, 1, 0, "2026-12-29T00:00:00Z", "yt-owner", "yt-owner"),
        )
        assert cursor.rowcount == 0
    assert youtube.tracking("yt-owner") == []
