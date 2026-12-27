import pytest
import httpx

from app import runway_video

_REAL_ASYNC_CLIENT = httpx.AsyncClient


class FakeAsyncClient:
    def __init__(self, response):
        self.response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, *args, **kwargs):
        return self.response

    async def get(self, *args, **kwargs):
        return self.response


def test_video_provider_status_reports_missing_key(monkeypatch):
    monkeypatch.delenv("RUNWAYML_API_SECRET", raising=False)
    assert runway_video.video_provider_status()["runway"]["configured"] is False


@pytest.mark.asyncio
async def test_create_video_task_uses_runway_api(monkeypatch):
    monkeypatch.setenv("RUNWAYML_API_SECRET", "test-secret")
    response = httpx.Response(200, request=httpx.Request("POST", "https://api.dev.runwayml.com/v1/text_to_video"), json={"id": "task-123", "status": "PENDING", "estimatedCost": {"credits": 20}})
    monkeypatch.setattr(runway_video.httpx, "AsyncClient", lambda **kwargs: FakeAsyncClient(response))
    result = await runway_video.create_video_task("A cinematic ocean at dawn")
    assert result["task_id"] == "task-123"
    assert result["provider"] == "runway"
    assert result["estimated_cost"]["credits"] == 20


@pytest.mark.asyncio
async def test_get_video_task_returns_completed_output(monkeypatch):
    monkeypatch.setenv("RUNWAYML_API_SECRET", "test-secret")
    response = httpx.Response(200, request=httpx.Request("GET", "https://api.dev.runwayml.com/v1/tasks/task-123"), json={"id": "task-123", "status": "SUCCEEDED", "output": ["https://example.test/clip.mp4"]})
    monkeypatch.setattr(runway_video.httpx, "AsyncClient", lambda **kwargs: FakeAsyncClient(response))
    result = await runway_video.get_video_task("task-123")
    assert result["status"] == "SUCCEEDED"
    assert result["output_url"] == "https://example.test/clip.mp4"
