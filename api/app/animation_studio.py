from typing import Any


def create_animation_plan(brief: str, scenes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Create an editable scene-to-animation plan and provider-ready prompts."""
    cleaned = " ".join(brief.split())
    source_scenes = scenes or [{"scene_number": 1, "title": "Opening", "visual": cleaned, "shot": "Wide establishing shot"}]
    shots = []
    camera_moves = ["Slow cinematic push-in", "Gentle lateral tracking shot", "Subtle orbit around the subject", "Locked-off composition with atmospheric movement"]
    motion = ["Natural idle movement and environmental motion", "A clear subject action with believable follow-through", "Subtle secondary motion in clothing, hair, and surroundings", "A calm settling motion that leads into the next scene"]
    transitions = ["Soft dissolve", "Match cut on movement", "Gentle camera-led transition", "Fade through atmosphere"]
    for index, scene in enumerate(source_scenes[:24]):
        number = scene.get("scene_number", index + 1)
        title = str(scene.get("title") or f"Scene {number}")[:100]
        visual = str(scene.get("visual") or scene.get("narration") or cleaned)[:1600]
        shot = str(scene.get("shot") or "Cinematic medium shot")[:160]
        prompt = (
            f"{visual}. {camera_moves[index % len(camera_moves)]}. "
            f"{motion[index % len(motion)]}. {shot}. "
            "Preserve character identity, wardrobe, environment design, lighting direction, and visual style. "
            "Use coherent motion, stable anatomy, and no unintended scene or character changes."
        )
        shots.append({
            "scene_number": number, "title": title, "visual": visual, "shot": shot,
            "duration_seconds": 5 if index % 3 else 6,
            "camera_movement": camera_moves[index % len(camera_moves)],
            "character_motion": motion[index % len(motion)],
            "transition": transitions[index % len(transitions)],
            "animation_prompt": prompt,
            "continuity_checklist": ["Character appearance remains consistent", "World layout and lighting remain consistent", "Motion is readable and physically coherent"]
        })
    return {
        "title": cleaned.split(".")[0][:80] or "Animation production plan",
        "summary": "Scene-by-scene motion and camera blueprint. Prompts are ready for review and provider handoff; no video has been generated.",
        "provider": "animation-planner", "shots": shots,
        "estimated_duration_seconds": sum(item["duration_seconds"] for item in shots),
        "production_notes": [
            "Review each prompt and reference image before sending it to a video provider.",
            "Generate short shots separately, then assemble and review continuity in an editor.",
            "Provider-specific generation, credits, and export depend on a configured integration."
        ]
    }
