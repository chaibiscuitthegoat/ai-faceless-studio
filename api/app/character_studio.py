from typing import Any


def create_character_profile(brief: str, style: str = "Cinematic") -> dict[str, Any]:
    """Create a structured, editable character reference from a creator brief."""
    cleaned = " ".join(brief.split())
    title = cleaned.split(".")[0][:64] or "New character"
    return {
        "name": title,
        "brief": cleaned,
        "style": style,
        "role": "To be defined",
        "personality": ["Distinctive", "Consistent", "Story-driven"],
        "visual_traits": [
            "Define a recognizable silhouette",
            "Choose a limited, repeatable color palette",
            "Keep signature clothing and accessories consistent",
        ],
        "voice_notes": "Define tone, pace, vocabulary, and any recurring phrases.",
        "continuity_rules": [
            "Keep proportions, colors, clothing, and key accessories consistent.",
            "Record approved changes instead of redesigning between scenes.",
            "Use the same reference description in every connected studio.",
        ],
    }


def create_world_profile(brief: str, style: str = "Cinematic") -> dict[str, Any]:
    """Create a structured environment reference from a creator brief."""
    cleaned = " ".join(brief.split())
    title = cleaned.split(".")[0][:64] or "New world"
    return {
        "name": title,
        "brief": cleaned,
        "style": style,
        "setting": "To be defined from the project brief",
        "mood": ["Atmosphere", "Lighting", "Color palette"],
        "environment_layers": [
            "Foreground: objects and details close to the camera",
            "Midground: main action area and important landmarks",
            "Background: distant scenery, skyline, and atmosphere",
        ],
        "continuity_rules": [
            "Keep geography and landmark placement consistent between scenes.",
            "Reuse the approved lighting, palette, and weather direction.",
            "Track changes to the environment as explicit story events.",
        ],
    }
