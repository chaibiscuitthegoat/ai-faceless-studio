import json
import os
from typing import Any

import httpx


STORY_SYSTEM_PROMPT = """You are Story Studio, an original-story development assistant.
Create a coherent, original story package from the creator's brief and constraints.
Preserve the requested genre, tone, audience, format and length target. Do not copy or
closely imitate existing books, films, games, scripts, lyrics, or protected characters.
Keep content appropriate to the stated audience. Avoid explicit sexual content, graphic violence, and detailed self-harm content or instructions. Do not claim that a storyboard, image,
audio track, animation or video has been generated; this endpoint creates story text only.
Return ONLY valid JSON with exactly these keys:
title (string), logline (string), synopsis (string), genre (string), tone (string),
characters (array of objects with name, role, description strings),
acts (array of objects with name, summary strings, beats array of strings),
script (string).
Create 3 acts. Include 2-5 useful characters and 3-6 concrete beats per act.
The script should be a readable narrative draft with a clear beginning, development,
climax and ending. Avoid filler and keep details consistent across all sections."""


def _fallback_story(
    concept: str, genre: str, tone: str, audience: str, format: str, target_length: str
) -> dict[str, Any]:
    title = concept.strip().splitlines()[0][:80] or "Untitled story"
    premise = concept.strip()
    return {
        "title": title,
        "logline": f"A {tone.lower()} {genre.lower()} story about {premise}",
        "synopsis": (
            "Starter outline only. Expand the central challenge, give the protagonist a "
            "clear reason to act, introduce meaningful consequences, and resolve the main "
            "conflict in a way that fits the requested audience."
        ),
        "genre": genre,
        "tone": tone,
        "characters": [
            {
                "name": "Protagonist",
                "role": "Lead",
                "description": "Define the lead character's goal, strengths, limitations and personal stakes.",
            },
            {
                "name": "Supporting character",
                "role": "Ally or foil",
                "description": "Define how this character challenges or supports the protagonist.",
            },
        ],
        "acts": [
            {
                "name": "Act I — Setup",
                "summary": "Establish the protagonist, setting and central story question.",
                "beats": ["Introduce the protagonist and their ordinary world.", "Reveal the event that changes the situation.", "Set a clear goal and a reason it matters."],
            },
            {
                "name": "Act II — Development",
                "summary": "Escalate obstacles and force meaningful choices.",
                "beats": ["Introduce a complication.", "Raise the stakes through a difficult choice.", "Reveal information that changes the protagonist's approach."],
            },
            {
                "name": "Act III — Resolution",
                "summary": "Bring the central conflict to a satisfying conclusion.",
                "beats": ["Bring the protagonist to the decisive challenge.", "Resolve the central conflict.", "Show what has changed."],
            },
        ],
        "script": (
            f"STORY DRAFT SCAFFOLD\n\nConcept: {premise}\n\n"
            "This is a planning scaffold, not a finished AI-written script. "
            "Add scene-by-scene prose and dialogue after an AI provider is configured."
        ),
        "provider": "starter-story",
        "mode": "setup",
        "constraints": {
            "audience": audience,
            "format": format,
            "target_length": target_length,
        },
    }


def _validate_story(data: Any) -> dict[str, Any]:
    required = {"title", "logline", "synopsis", "genre", "tone", "characters", "acts", "script"}
    if not isinstance(data, dict) or not required.issubset(data):
        raise ValueError("The AI provider returned an incomplete story.")
    for key in ("title", "logline", "synopsis", "genre", "tone", "script"):
        if not isinstance(data[key], str) or not data[key].strip():
            raise ValueError("The AI provider returned an empty story field.")
    characters = data["characters"]
    if not isinstance(characters, list) or not 1 <= len(characters) <= 8:
        raise ValueError("The AI provider returned invalid story characters.")
    for character in characters:
        if not isinstance(character, dict) or not all(
            isinstance(character.get(key), str) and character[key].strip()
            for key in ("name", "role", "description")
        ):
            raise ValueError("The AI provider returned an invalid character.")
    acts = data["acts"]
    if not isinstance(acts, list) or not 2 <= len(acts) <= 5:
        raise ValueError("The AI provider returned invalid story acts.")
    for act in acts:
        if not isinstance(act, dict) or not all(
            isinstance(act.get(key), str) and act[key].strip()
            for key in ("name", "summary")
        ) or not isinstance(act.get("beats"), list) or not act["beats"] or not all(
            isinstance(beat, str) and beat.strip() for beat in act["beats"]
        ):
            raise ValueError("The AI provider returned an invalid story act.")
    data["characters"] = characters[:8]
    data["acts"] = acts[:5]
    data["script"] = data["script"][:24000]
    return data


async def generate_story(
    concept: str,
    genre: str = "Adventure",
    tone: str = "Hopeful",
    audience: str = "General",
    format: str = "Short film",
    target_length: str = "5–10 minutes",
) -> tuple[dict[str, Any], str]:
    base_url = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("AI_API_KEY", "").strip()
    model = os.getenv("AI_MODEL", "").strip()
    if not (base_url and api_key and model):
        result = _fallback_story(concept, genre, tone, audience, format, target_length)
        return result, "starter-story"

    user_prompt = (
        "Create a complete story package using these creator constraints.\n"
        f"CONCEPT: {concept.strip()}\nGENRE: {genre}\nTONE: {tone}\n"
        f"AUDIENCE: {audience}\nFORMAT: {format}\nTARGET LENGTH: {target_length}\n"
        "Return a substantial but appropriately scoped original story draft. "
        "Keep character names, motivations and events consistent between the synopsis, acts and script."
    )
    payload = {
        "model": model,
        "temperature": 0.75,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": STORY_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    story = _validate_story(json.loads(content))
    story["provider"] = model
    story["mode"] = "provider"
    story["constraints"] = {
        "audience": audience,
        "format": format,
        "target_length": target_length,
    }
    return story, model
