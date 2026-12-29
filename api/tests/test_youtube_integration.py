import pytest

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

    youtube.disconnect("yt-bob")
    assert youtube.status("yt-bob")["connected"] is False
    assert youtube.status("yt-alice")["connected"] is True

