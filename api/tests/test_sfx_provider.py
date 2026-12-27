import asyncio
from types import SimpleNamespace

import pytest

from app import sfx_provider


def test_sound_effect_provider_requires_key(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    assert sfx_provider.sound_effects_provider_status()["configured"] is False
    with pytest.raises(sfx_provider.SoundEffectsProviderNotConfigured):
        asyncio.run(sfx_provider.generate_sound_effect("Gentle rain"))


def test_sound_effect_generation_uses_binary_response(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.setenv("ELEVENLABS_SFX_MODEL", "eleven_text_to_sound_v3")
    captured = {}

    class FakeResponse:
        content = b"fake-mp3"
        headers = {"character-cost": "42"}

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

    monkeypatch.setattr(sfx_provider.httpx, "AsyncClient", FakeClient)
    audio, info = asyncio.run(sfx_provider.generate_sound_effect("Soft footsteps on a wooden floor", 2.5))
    assert audio == b"fake-mp3"
    assert captured["url"].endswith("/v1/sound-generation")
    assert captured["headers"]["xi-api-key"] == "test-key"
    assert captured["json"]["model_id"] == "eleven_text_to_sound_v3"
    assert info["billing_character_cost"] == "42"
