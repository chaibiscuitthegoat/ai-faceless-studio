import pytest

from app import video_archive


@pytest.mark.asyncio
async def test_download_rejects_untrusted_hosts(monkeypatch):
    monkeypatch.setenv("RUNWAY_OUTPUT_HOSTS", "cdn.example.com")
    with pytest.raises(ValueError, match="not trusted"):
        await video_archive.download_runway_output("https://127.0.0.1/private")


@pytest.mark.asyncio
async def test_download_rejects_non_https_and_subdomains(monkeypatch):
    monkeypatch.setenv("RUNWAY_OUTPUT_HOSTS", "cdn.example.com")
    with pytest.raises(ValueError, match="not trusted"):
        await video_archive.download_runway_output("http://cdn.example.com/video.mp4")
    with pytest.raises(ValueError, match="not trusted"):
        await video_archive.download_runway_output("https://sub.cdn.example.com/video.mp4")
