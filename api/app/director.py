import json
import os
from typing import Any

import httpx

SYSTEM_PROMPT = """You are AI Director inside AI Faceless Studio. Turn a creator's brief into a practical, concise production plan.
Return ONLY valid JSON with keys: project_title (string), summary (string), audience (string), creative_directions (array of 3 strings), workflow (array of objects with keys step (string), studio (string), action (string)), deliverables (array of strings).
Keep suggestions safe, original, achievable, and platform-neutral. Do not claim to create media; only plan the workflow."""


def fallback_plan(brief: str) -> dict[str, Any]:
    text = brief.lower()
    video = any(word in text for word in ("video", "youtube", "short", "reel", "documentary", "story"))
    game = any(word in text for word in ("game", "roblox", "minecraft", "unity", "unreal"))
    title = brief.strip().splitlines()[0][:80]
    directions = [
        "Educational and clear: prioritize useful information and a strong narrative.",
        "Cinematic and atmospheric: use visual contrast, pacing, and sound to build interest.",
        "Fast-paced and social-first: use a strong opening, concise sections, and a memorable ending.",
    ]
    workflow = [
        {"step": "Shape the concept", "studio": "AI Director", "action": "Define the goal, audience, format, and success criteria."},
        {"step": "Develop the structure", "studio": "Storyboard Studio", "action": "Create an outline, scenes, or a sequence of milestones."},
    ]
    if game:
        workflow.extend([
            {"step": "Design the experience", "studio": "World & Character Studio", "action": "Describe the world, player roles, core loop, and visual direction."},
            {"step": "Build a playable prototype", "studio": "Game Development Studio", "action": "Break the core mechanic into small, testable implementation tasks."},
        ])
    elif video:
        workflow.extend([
            {"step": "Create visual assets", "studio": "Image Studio", "action": "Prepare thumbnails, scene references, and supporting visuals."},
            {"step": "Prepare narration and sound", "studio": "Audio Studio", "action": "Draft narration and identify sound design needs."},
            {"step": "Assemble and refine", "studio": "Animation & Clipping Studio", "action": "Plan edits, pacing, captions, and final quality checks."},
        ])
    else:
        workflow.extend([
            {"step": "Explore visual directions", "studio": "Image & Design Studio", "action": "Create reference concepts and choose a consistent visual system."},
            {"step": "Produce and review", "studio": "Creative Studios", "action": "Build the required assets and review them against the original brief."},
        ])
    workflow.append({"step": "Final review", "studio": "AI Director", "action": "Check completeness, originality, accessibility, and export requirements."})
    return {
        "project_title": title or "Untitled creative project",
        "summary": f"Production plan for: {brief.strip()}",
        "audience": "To be refined with the creator",
        "creative_directions": directions,
        "workflow": workflow,
        "deliverables": ["Approved creative brief", "Production outline", "Asset checklist", "Final review checklist"],
    }


async def create_plan(brief: str, channel_context: str = \"\") -> tuple[dict[str, Any], str]:
    base_url = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("AI_API_KEY", "").strip()
    model = os.getenv("AI_MODEL", "").strip()
    if not (base_url and api_key and model):
        return fallback_plan(brief), "starter-planner"
    payload = {
        "model": model,
        "temperature": 0.7,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": brief + channel_context},
        ],
    }
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    plan = json.loads(content)
    required = {"project_title", "summary", "audience", "creative_directions", "workflow", "deliverables"}
    if not required.issubset(plan) or not isinstance(plan["workflow"], list):
        raise ValueError("The AI provider returned an incomplete production plan.")
    return plan, model
