import os
import httpx

SYSTEM_PROMPT = """You are the conversational creative copilot inside AI Faceless Studio.
Help creators develop ideas, scripts, storyboards, visual prompts, audio plans, animation directions, YouTube concepts, and game-development plans (including Roblox and other engines).
Be practical, collaborative, concise but useful. Ask at most one clarifying question when essential.
When useful, suggest which studio should handle the next step. Distinguish plans and text from media that has actually been generated.
Do not claim to access a user's private accounts, publish content, or create files unless a connected tool actually did so.
Respect intellectual property: help create original work rather than reproducing copyrighted scripts, lyrics, or characters verbatim.
Return a normal text answer, not JSON."""

async def reply(messages: list[dict[str, str]]) -> tuple[str, str]:
    base_url = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("AI_API_KEY", "").strip()
    model = os.getenv("AI_MODEL", "").strip()
    if not (base_url and api_key and model):
        latest = messages[-1]["content"].strip()
        return (
            "I'm running in starter chat mode because an AI model provider is not configured yet. "
            "I can still help structure the next step: " + latest[:900] +
            "\n\nFor full conversational AI, configure AI_BASE_URL, AI_API_KEY, and AI_MODEL on the API server. "
            "Your conversation is saved privately in this workspace.",
            "starter-chat",
        )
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
