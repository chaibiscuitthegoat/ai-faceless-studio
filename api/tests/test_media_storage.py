import pytest

from app import media_storage


class FakeS3:
    def __init__(self):
        self.calls = []

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        self.calls.append((operation, Params, ExpiresIn))
        return "https://signed.example.test/private-object"


def test_signed_download_url_uses_short_default_expiry(monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr(media_storage, "_settings", lambda: {
        "bucket": "private-media", "region": "auto", "endpoint": "",
        "access_key": "test-access", "secret_key": "test-secret",
    })
    monkeypatch.setattr(media_storage, "_client", lambda: fake)

    url = media_storage.create_download_url("projects/p1/renders/final.mp4")

    assert url == "https://signed.example.test/private-object"
    assert fake.calls == [(
        "get_object",
        {"Bucket": "private-media", "Key": "projects/p1/renders/final.mp4"},
        media_storage.MAX_SIGNED_DOWNLOAD_TTL_SECONDS,
    )]


@pytest.mark.parametrize("ttl", [0, -1, 301, 3600, True, 1.5, "300"])
def test_signed_download_url_rejects_invalid_or_excessive_expiry(ttl, monkeypatch):
    monkeypatch.setattr(media_storage, "_settings", lambda: {
        "bucket": "private-media", "region": "auto", "endpoint": "",
        "access_key": "test-access", "secret_key": "test-secret",
    })
    with pytest.raises(ValueError, match="must expire within"):
        media_storage.create_download_url("projects/p1/renders/final.mp4", ttl)


@pytest.mark.parametrize("key", ["", "/absolute/key", "projects/../private.mp4"])
def test_signed_download_url_rejects_unsafe_object_keys(key, monkeypatch):
    monkeypatch.setattr(media_storage, "_settings", lambda: {
        "bucket": "private-media", "region": "auto", "endpoint": "",
        "access_key": "test-access", "secret_key": "test-secret",
    })
    with pytest.raises(ValueError, match="Invalid storage object key"):
        media_storage.create_download_url(key)
