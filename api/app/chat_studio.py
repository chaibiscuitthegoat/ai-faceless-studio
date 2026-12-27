import os

import httpx


SYSTEM_PROMPT = """You are the conversational creative copilot inside AI Faceless Studio.
Help creators develop original ideas, scripts, storyboards, visual prompts, audio plans,
animation directions, YouTube concepts, and game-development plans.
Be practical, collaborative, concise but useful. Ask at most one clarifying question when essential.
When useful, suggest the relevant studio and provide a clear next action.
Distinguish plans and text from media that has actually been generated.
Do not claim to access private accounts, publish content, or create files unless a connected tool did so.
Respect intellectual property: create original work rather than reproducing copyrighted scripts,
lyrics, or protected characters verbatim. Never request passwords, API keys, or other secrets.
Return a normal text answer, not JSON."""


def provider_status() -> dict[str, object]:
    """Expose safe readiness metadata without returning provider credentials or URLs."""
    configured = all(
        os.getenv(name, "").strip()
        for name in ("AI_BASE_URL", "AI_API_KEY", "AI_MODEL")
    )
    return {
        "configured": configured,
        "provider": "OpenAI-compatible" if configured else None,
        "model": os.getenv("AI_MODEL", "").strip() if configured else None,
        "mode": "provider" if configured else "setup",
    }


async def reply(messages: list[dict[str, str]]) -> tuple[str, str]:
    status = provider_status()
    if not status["configured"]:
        return (
            "Chat is in setup mode: your message has been saved, but an AI model is not "
            "configured yet, so I haven't generated an AI answer. An administrator can "
            "enable full chat by setting AI_BASE_URL, AI_API_KEY, and AI_MODEL on the "
            "API server. No provider credentials are needed in the browser.",
            "starter-chat",
        )

    base_url = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("AI_API_KEY", "").strip()
    model = os.getenv("AI_MODEL", "").strip()
    payload = {
        "model": model,
        "temperature": 0.7,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages[-20:]],
    }
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    data = response.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("The AI provider returned an empty response.")
    return content.strip()[:16000], model
