import asyncio
from types import SimpleNamespace

import pytest

from app import video_gateway, video_provider_router


def test_gateway_requires_all_server_side_configuration(monkeypatch):
    monkeypatch.delenv("VIDEO_GATEWAY_BASE_URL", raising=False)
    monkeypatch.delenv("VIDEO_GATEWAY_API_KEY", raising=False)
    monkeypatch.delenv("VIDEO_GATEWAY_MODEL", raising=False)
    with pytest.raises(video_gateway.VideoProviderNotConfigured):
        video_gateway._config()


def test_gateway_rejects_non_https_remote_url(monkeypatch):
    monkeypatch.setenv("VIDEO_GATEWAY_BASE_URL", "http://example.com")
    monkeypatch.setenv("VIDEO_GATEWAY_API_KEY", "test")
    monkeypatch.setenv("VIDEO_GATEWAY_MODEL", "test-model")
    with pytest.raises(ValueError, match="HTTPS"):
        video_gateway._config()


def test_gateway_create_and_poll_normalized_contract(monkeypatch):
    monkeypatch.setenv("VIDEO_GATEWAY_BASE_URL", "https://gateway.example")
    monkeypatch.setenv("VIDEO_GATEWAY_API_KEY", "secret")
    monkeypatch.setenv("VIDEO_GATEWAY_MODEL", "vendor/model")

    class Response:
        def __init__(self, data):
            self._data = data
        def raise_for_status(self):
            return None
        def json(self):
            return self._data

    class Client:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return None
        async def post(self, url, **kwargs):
            assert url == "https://gateway.example/videos/generations"
            assert kwargs["json"]["model"] == "vendor/model"
            return Response({"id": "task-123", "status": "PENDING"})
        async def get(self, url, **kwargs):
            assert url.endswith("/videos/tasks/task-123")
            return Response({"id": "task-123", "status": "SUCCEEDED",
                             "output_url": "https://media.example/final.mp4"})

    monkeypatch.setattr(video_gateway.httpx, "AsyncClient", Client)
    created = asyncio.run(video_gateway.create_video_task("A short scene"))
    completed = asyncio.run(video_gateway.get_video_task(created["task_id"]))
    assert created["provider"] == "gateway"
    assert completed["status"] == "SUCCEEDED"
    assert completed["output_url"].endswith("final.mp4")


def test_provider_router_selects_configured_gateway(monkeypatch):
    monkeypatch.setenv("VIDEO_PROVIDER", "gateway")
    monkeypatch.setattr(video_gateway, "video_gateway_status", lambda: {
        "configured": True, "provider": "normalized-video-gateway", "model": "model", "mode": "async-text-to-video"
    })
    monkeypatch.setenv("RUNWAYML_API_SECRET", "")
    status = video_provider_router.video_provider_status()
    assert status["active_provider"] == "gateway"
    assert status["providers"]["gateway"]["configured"] is True
