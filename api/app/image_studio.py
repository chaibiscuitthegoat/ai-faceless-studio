import os

import httpx


class ImageProviderNotConfigured(Exception):
    pass


async def generate_image(prompt: str, size: str = "1024x1024") -> tuple[str, str]:
    base_url = os.getenv("IMAGE_API_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("IMAGE_API_KEY", "").strip()
    model = os.getenv("IMAGE_MODEL", "").strip()
    if not base_url or not api_key or not model:
        raise ImageProviderNotConfigured

    payload = {"model": model, "prompt": prompt, "size": size, "n": 1}
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(
            f"{base_url}/images/generations",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        response.raise_for_status()

    result = response.json()
    items = result.get("data") or []
    if not items:
        raise ValueError("The image provider returned no image.")
    item = items[0]
    if item.get("b64_json"):
        return f"data:image/png;base64,{item['b64_json']}", model
    if item.get("url"):
        return item["url"], model
    raise ValueError("The image provider response did not contain an image URL or base64 image.")
