import asyncio

import pytest

from app import music_provider


def test_music_provider_requires_key(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    assert music_provider.music_provider_status()["configured"] is False
    with pytest.raises(music_provider.MusicProviderNotConfigured):
        asyncio.run(music_provider.generate_instrumental_music("A calm instrumental score", 24))


def test_music_generation_requests_instrumental_v25(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.setenv("ELEVENLABS_MUSIC_MODEL", "music_v2_5")
    captured = {}

    class FakeResponse:
        content = b"fake-music-mp3"

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            captured["url"] = url
            captured.update(kwargs)
            return FakeResponse()

    monkeypatch.setattr(music_provider.httpx, "AsyncClient", FakeClient)
    audio, info = asyncio.run(
        music_provider.generate_instrumental_music("Original cinematic instrumental score", 32)
    )
    assert audio == b"fake-music-mp3"
    assert captured["url"].endswith("/v1/music")
    assert captured["headers"]["xi-api-key"] == "test-key"
    assert captured["json"]["model_id"] == "music_v2_5"
    assert captured["json"]["force_instrumental"] is True
    assert captured["json"]["music_length_ms"] == 32000
    assert info["duration_seconds"] == 32


def test_music_duration_is_bounded(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    captured = {}

    class FakeResponse:
        content = b"audio"

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            captured.update(kwargs)
            return FakeResponse()

    monkeypatch.setattr(music_provider.httpx, "AsyncClient", FakeClient)
    asyncio.run(music_provider.generate_instrumental_music("Music", 999))
    assert captured["json"]["music_length_ms"] == 600000
