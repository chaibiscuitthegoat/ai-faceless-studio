import json
import os
from typing import Any

import httpx

SYSTEM_PROMPT = """You are the senior creative director and production planner inside AI Faceless Studio.
Treat the creator brief as a specification, not loose inspiration. Follow every explicit requirement exactly where feasible: requested subject, format, platform, audience, language, tone, style, length, aspect ratio, visual references, must-include details, exclusions, and deliverables. Never silently replace or omit a requirement. If requirements conflict or are impossible, clearly flag the conflict in the summary and propose the closest feasible alternative.
Return ONLY valid JSON with keys: project_title (string), summary (string), audience (string), creative_directions (array of 3 strings), workflow (array of objects with keys step (string), studio (string), action (string)), deliverables (array of strings).
For video briefs, workflow must be a chronological sequence of 4-8 actual scenes, not generic studio/task names. Each scene action must specify subject, visible action, setting, composition/camera, lighting or mood, and continuity details where relevant. Make scenes distinct and collectively satisfy the brief. Preserve exact named entities and user-supplied details; do not invent factual claims. Include requested spoken language and on-screen text requirements explicitly. Do not add text overlays when the brief prohibits them.
For non-video briefs, make workflow steps concrete deliverable-producing steps. Use professional, specific language; avoid filler, vague adjectives, and generic advice. Keep output internally consistent, achievable, original, and safe. Do not claim media has been generated; this is a plan only."""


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


async def create_plan(brief: str, channel_context: str = "") -> tuple[dict[str, Any], str]:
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
    if not isinstance(plan, dict) or not required.issubset(plan):
        raise ValueError("The AI provider returned an incomplete production plan.")
    if not all(isinstance(plan[key], str) and plan[key].strip() for key in ("project_title", "summary", "audience")):
        raise ValueError("The AI provider returned empty production-plan fields.")
    if not isinstance(plan["creative_directions"], list) or not plan["creative_directions"] or not all(isinstance(x, str) and x.strip() for x in plan["creative_directions"]):
        raise ValueError("The AI provider returned invalid creative directions.")
    if not isinstance(plan["deliverables"], list) or not plan["deliverables"] or not all(isinstance(x, str) and x.strip() for x in plan["deliverables"]):
        raise ValueError("The AI provider returned invalid deliverables.")
    if not isinstance(plan["workflow"], list) or not plan["workflow"]:
        raise ValueError("The AI provider returned an empty production workflow.")
    for item in plan["workflow"]:
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key].strip() for key in ("step", "studio", "action")):
            raise ValueError("The AI provider returned an invalid workflow step.")
    plan["creative_directions"] = plan["creative_directions"][:6]
    plan["workflow"] = plan["workflow"][:12]
    plan["deliverables"] = plan["deliverables"][:16]
    return plan, model
