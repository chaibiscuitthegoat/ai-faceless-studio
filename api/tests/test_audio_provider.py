import asyncio

from fastapi.testclient import TestClient

from app import audio_provider, storage
from app.main import app
import app.main as main_module


def test_srt_subtitle_generation_creates_monotonic_editable_cues():
    srt = audio_provider.create_srt([
        {"scene_number": 1, "narration": "The journey begins beside the ocean."},
        {"scene_number": 2, "narration": "A distant light appears."},
    ])
    assert "1\n00:00:00,000 -->" in srt
    assert "The journey begins beside the ocean." in srt
    assert "2\n" in srt
    assert "A distant light appears." in srt
    assert srt.endswith("\n")


def test_srt_skips_empty_narration():
    assert audio_provider.create_srt([{"narration": " "}, {"narration": "Hello."}]).startswith("1\n")


def test_audio_provider_status_does_not_expose_credentials(monkeypatch):
    monkeypatch.setenv("AUDIO_API_BASE_URL", "https://audio.example.test/v1")
    monkeypatch.setenv("AUDIO_API_KEY", "private-audio-key")
    monkeypatch.setenv("AUDIO_TTS_MODEL", "tts-model")
    status = audio_provider.audio_provider_status()
    assert status == {
        "configured": True,
        "provider": "OpenAI-compatible",
        "model": "tts-model",
        "mode": "text-to-speech",
        "alignment_available": False,
    }
    assert "private-audio-key" not in str(status)


def test_synthesis_posts_openai_compatible_payload(monkeypatch):
    captured = {}

    class FakeResponse:
        content = b"fake-mp3-audio"
        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return None
        async def post(self, url, headers, json):
            captured.update({"url": url, "headers": headers, "payload": json})
            return FakeResponse()

    monkeypatch.setenv("AUDIO_API_BASE_URL", "https://audio.example.test/v1/")
    monkeypatch.setenv("AUDIO_API_KEY", "test-secret")
    monkeypatch.setenv("AUDIO_TTS_MODEL", "tts-model")
    monkeypatch.setattr(audio_provider.httpx, "AsyncClient", FakeClient)
    body, audio_format = asyncio.run(audio_provider.synthesize_speech("Hello world", "nova", "mp3"))
    assert body == b"fake-mp3-audio"
    assert audio_format == "mp3"
    assert captured["url"] == "https://audio.example.test/v1/audio/speech"
    assert captured["payload"] == {"model": "tts-model", "input": "Hello world", "voice": "nova", "response_format": "mp3"}
    assert captured["headers"]["Authorization"] == "Bearer test-secret"


def test_audio_provider_rejects_empty_or_oversized_audio(monkeypatch):
    class FakeResponse:
        content = b""
        def raise_for_status(self):
            return None
    class FakeClient:
        def __init__(self, timeout): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def post(self, *args, **kwargs): return FakeResponse()
    monkeypatch.setenv("AUDIO_API_BASE_URL", "https://audio.example.test/v1")
    monkeypatch.setenv("AUDIO_API_KEY", "test-secret")
    monkeypatch.setenv("AUDIO_TTS_MODEL", "tts-model")
    monkeypatch.setattr(audio_provider.httpx, "AsyncClient", FakeClient)
    try:
        asyncio.run(audio_provider.synthesize_speech("Hello"))
        assert False, "Expected empty audio to be rejected"
    except ValueError as error:
        assert "empty or oversized" in str(error)


def test_audio_status_and_subtitles_api(monkeypatch):
    monkeypatch.delenv("AUDIO_API_BASE_URL", raising=False)
    monkeypatch.delenv("AUDIO_API_KEY", raising=False)
    monkeypatch.delenv("AUDIO_TTS_MODEL", raising=False)
    with TestClient(app) as client:
        status = client.get("/api/audio/status")
        subtitles = client.post("/api/audio/subtitles", json={"scenes": [{"narration": "A story begins."}]})
    assert status.status_code == 200
    assert status.json()["configured"] is False
    assert subtitles.status_code == 200
    assert subtitles.json()["timing_mode"] == "estimated-from-text"
    assert "A story begins." in subtitles.json()["srt"]


def test_audio_synthesis_streams_audio_and_requires_auth_provider(monkeypatch):
    async def fake_synthesize(text, voice, response_format):
        assert text == "A gentle narration."
        assert voice == "nova"
        return b"fake-audio", "mp3"
    monkeypatch.setattr(main_module, "synthesize_speech", fake_synthesize)
    monkeypatch.setattr(main_module, "storage_status", lambda: {"configured": False})
    with TestClient(app) as client:
        response = client.post("/api/audio/synthesize", json={"text": "A gentle narration.", "voice": "nova"})
    assert response.status_code == 200
    assert response.content == b"fake-audio"
    assert response.headers["content-type"].startswith("audio/mpeg")
    assert response.headers["x-audio-stored"] == "false"


def test_audio_synthesis_persists_to_private_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "audio-assets.db")
    async def fake_synthesize(text, voice, response_format):
        return b"durable-audio", "mp3"
    monkeypatch.setattr(main_module, "synthesize_speech", fake_synthesize)
    monkeypatch.setattr(main_module, "storage_status", lambda: {"configured": True})
    monkeypatch.setattr(main_module, "upload_bytes", lambda key, body, content_type: key)
    monkeypatch.setenv("S3_BUCKET", "private-bucket")
    with TestClient(app) as client:
        response = client.post("/api/audio/synthesize", json={"text": "A gentle narration."})
        assets = client.get("/api/assets").json()["assets"]
    assert response.status_code == 200
    assert response.headers["x-audio-stored"] == "true"
    assert len(assets) == 1
    assert assets[0]["asset_type"] == "audio"
    assert assets[0]["metadata"]["durable"] is True


def test_audio_synthesis_rejects_invalid_project_before_provider_call(monkeypatch):
    called = {"value": False}
    async def fake_synthesize(*args):
        called["value"] = True
        return b"audio", "mp3"
    monkeypatch.setattr(main_module, "synthesize_speech", fake_synthesize)
    with TestClient(app) as client:
        response = client.post("/api/audio/synthesize", json={"text": "A gentle narration.", "project_id": "not-owned"})
    assert response.status_code == 404
    assert called["value"] is False


def test_scene_aligned_srt_uses_measured_scene_offsets_and_keeps_cues_in_bounds():
    srt = audio_provider.create_scene_aligned_srt(
        [
            {"scene_number": 1, "narration": "The story begins in a quiet forest."},
            {"scene_number": 2, "narration": "A bright sunrise fills the valley."},
        ],
        {"scenes": [
            {"scene_number": 1, "start_seconds": 0.0, "duration_seconds": 5.0},
            {"scene_number": 2, "start_seconds": 4.5, "duration_seconds": 6.0},
        ]},
    )
    assert "00:00:00,000" in srt
    assert "00:00:04,500" in srt
    assert "The story begins in a quiet forest." in srt
    assert "A bright sunrise fills the valley." in srt
    assert srt.endswith("\n")


def test_scene_aligned_srt_skips_missing_scene_timing():
    srt = audio_provider.create_scene_aligned_srt(
        [{"scene_number": 3, "narration": "This scene has no timing."}],
        {"scenes": []},
    )
    assert srt == ""



def test_word_aligned_srt_uses_provider_word_timestamps():
    srt = audio_provider.create_word_aligned_srt([
        {"word": "Hello", "start": 0.12, "end": 0.42},
        {"word": "there.", "start": 0.45, "end": 0.88},
        {"word": "Welcome", "start": 1.1, "end": 1.55},
        {"word": "back.", "start": 1.56, "end": 1.9},
    ], max_words=2)
    assert "00:00:00,120 --> 00:00:00,880" in srt
    assert "Hello there." in srt
    assert "00:00:01,100 --> 00:00:01,900" in srt
    assert "Welcome back." in srt
    assert srt.endswith(chr(10))


def test_word_aligned_srt_skips_invalid_and_non_monotonic_words():
    srt = audio_provider.create_word_aligned_srt([
        {"word": "First", "start": 0.0, "end": 0.4},
        {"word": "Bad", "start": 0.2, "end": 0.5},
        {"word": "Second", "start": 0.5, "end": 0.9},
    ])
    assert "First Second" in srt
    assert "Bad" not in srt


def test_alignment_provider_posts_audio_for_word_timestamps(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None
        def json(self):
            return {"words": [{"word": " Hello", "start": 0.1, "end": 0.4}]}

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return None
        async def post(self, url, headers, data, files):
            captured.update({"url": url, "headers": headers, "data": data, "files": files})
            return FakeResponse()

    monkeypatch.setenv("AUDIO_API_BASE_URL", "https://audio.example.test/v1")
    monkeypatch.setenv("AUDIO_API_KEY", "alignment-secret")
    monkeypatch.setenv("AUDIO_TTS_MODEL", "tts-model")
    monkeypatch.setenv("AUDIO_ALIGNMENT_MODEL", "whisper-align")
    monkeypatch.setattr(audio_provider.httpx, "AsyncClient", FakeClient)
    words = asyncio.run(audio_provider.align_speech(b"audio-bytes"))
    assert words == [{"word": "Hello", "start": 0.1, "end": 0.4}]
    assert captured["url"] == "https://audio.example.test/v1/audio/transcriptions"
    assert captured["data"]["response_format"] == "verbose_json"
    assert captured["data"]["timestamp_granularities[]"] == "word"
    assert captured["files"]["file"][1] == b"audio-bytes"
