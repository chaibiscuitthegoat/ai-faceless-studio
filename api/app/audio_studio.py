from typing import Any

def create_audio_plan(brief: str, scenes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Create an editable audio-production plan; does not synthesize audio."""
    cleaned = " ".join(brief.split())
    source_scenes = scenes or [{"scene_number": 1, "title": "Opening", "narration": cleaned}]
    segments = []
    for index, scene in enumerate(source_scenes[:24]):
        number = scene.get("scene_number", index + 1)
        title = str(scene.get("title") or f"Scene {number}")[:100]
        narration = str(scene.get("narration") or scene.get("visual") or cleaned)[:1200]
        segments.append({
            "scene_number": number, "title": title, "narration": narration,
            "delivery": ["Warm and inviting", "Curious and measured", "Confident and clear", "Reflective and calm"][index % 4],
            "music": ["Gentle atmospheric introduction", "Light rhythmic underscore", "Build gradually with the story", "Resolve into a calm closing theme"][index % 4],
            "sound_effects": ["Subtle environmental ambience", "One restrained transition accent"],
            "mix_notes": "Keep narration intelligible; place music and effects beneath the voice and leave brief pauses between key ideas."
        })
    return {
        "title": cleaned.split(".")[0][:80] or "Audio production plan",
        "summary": "Scene-by-scene narration and sound-design blueprint. No audio has been synthesized.",
        "provider": "audio-planner", "segments": segments,
        "production_notes": [
            "Record or synthesize narration only after reviewing the script and pronunciation.",
            "Use music and effects that are licensed for your intended distribution.",
            "Check dialogue clarity and comfortable listening levels on speakers and headphones."
        ]
    }
