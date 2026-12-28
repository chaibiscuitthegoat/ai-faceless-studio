"""Safe downloader for completed video-provider outputs.

Only exact HTTPS hosts explicitly configured by the server are trusted. Redirects
are disabled so provider URLs cannot redirect the API server to internal hosts.
"""
import os
from urllib.parse import urlparse

import httpx

MAX_VIDEO_BYTES = 500 * 1024 * 1024


def _allowed_hosts() -> set[str]:
    values = [os.getenv("RUNWAY_OUTPUT_HOSTS", ""), os.getenv("VIDEO_GATEWAY_OUTPUT_HOSTS", "")]
    return {host.strip().lower().rstrip(".") for value in values for host in value.split(",") if host.strip()}


async def download_runway_output(url: str) -> bytes:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host or host not in _allowed_hosts():
        raise ValueError("Video output host is not trusted. Configure the matching exact HTTPS output-host allowlist.")
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Runway output URL contains unsupported authority information.")
    chunks: list[bytes] = []
    total = 0
    async with httpx.AsyncClient(timeout=120, follow_redirects=False) as client:
        async with client.stream("GET", url, headers={"Accept": "video/mp4"}) as response:
            response.raise_for_status()
            content_length = response.headers.get("content-length")
            if content_length and int(content_length) > MAX_VIDEO_BYTES:
                raise ValueError("Runway video exceeds the 500 MB archive limit.")
            content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
            if content_type and content_type not in ("video/mp4", "application/octet-stream"):
                raise ValueError("Runway output did not have a supported video content type.")
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > MAX_VIDEO_BYTES:
                    raise ValueError("Runway video exceeds the 500 MB archive limit.")
                chunks.append(chunk)
    if not chunks:
        raise ValueError("Runway returned an empty video.")
    return b"".join(chunks)
