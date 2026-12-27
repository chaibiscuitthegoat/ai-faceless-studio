import pytest

from app import youtube_integration as youtube


def configure(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://studio.example/api/youtube/oauth/callback")
    monkeypatch.setenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")
    monkeypatch.setenv("YOUTUBE_OAUTH_STATE_SECRET", "test-state-secret-with-enough-entropy")


def test_oauth_state_is_bound_to_owner_and_verifiable(monkeypatch):
    configure(monkeypatch)
    state = youtube._state("owner-123")
    assert youtube._verify_state(state) == "owner-123"


def test_oauth_state_tampering_is_rejected(monkeypatch):
    configure(monkeypatch)
    state = youtube._state("owner-123")
    raw, signature = state.split(".", 1)
    altered = raw + "." + ("0" if signature[0] != "0" else "1") + signature[1:]
    with pytest.raises(ValueError, match="invalid or expired"):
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
