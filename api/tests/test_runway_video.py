import pytest
import httpx

from app import runway_video


def test_video_provider_status_reports_missing_key(monkeypatch):
    monkeypatch.delenv("RUNWAYML_API_SECRET", raising=False)
    assert runway_video.video_provider_status()["runway"]["configured"] is False


@pytest.mark.asyncio
async def test_create_video_task_uses_runway_api(monkeypatch):
    monkeypatch.setenv("RUNWAYML_API_SECRET", "test-secret")
    captured = {}

    async def handler(request):
        captured["url"] = str(request.url)
        captured["headers"] = request.headers
        captured["json"] = await request.aread()
        return httpx.Response(200, json={"id": "task-123", "status": "PENDING", "estimatedCost": {"credits": 20}})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    result = await runway_video.create_video_task("A cinematic ocean at dawn")
    assert result["task_id"] == "task-123"
    assert result["provider"] == "runway"
    assert "api.dev.runwayml.com/v1/text_to_video" in captured["url"]
    assert captured["headers"]["X-Runway-Version"] == "2024-11-06"


@pytest.mark.asyncio
async def test_get_video_task_returns_completed_output(monkeypatch):
    monkeypatch.setenv("RUNWAYML_API_SECRET", "test-secret")

    async def handler(request):
        return httpx.Response(200, json={"id": "task-123", "status": "SUCCEEDED", "output": ["https://example.test/clip.mp4"]})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    result = await runway_video.get_video_task("task-123")
    assert result["status"] == "SUCCEEDED"
    assert result["output_url"] == "https://example.test/clip.mp4"
