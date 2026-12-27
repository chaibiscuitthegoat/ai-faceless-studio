from app.animation_studio import create_animation_plan


def test_animation_plan_maps_storyboard_scenes():
    plan = create_animation_plan("A moonlit journey", [
        {"scene_number": 1, "title": "Departure", "visual": "A traveler leaves a quiet village", "shot": "Wide shot"},
        {"scene_number": 2, "title": "Crossing", "visual": "A bridge sways above the river"},
    ])
    assert len(plan["shots"]) == 2
    assert plan["shots"][0]["title"] == "Departure"
    assert "Preserve character identity" in plan["shots"][0]["animation_prompt"]
    assert plan["estimated_duration_seconds"] == sum(x["duration_seconds"] for x in plan["shots"])
    assert "no video has been generated" in plan["summary"]


def test_animation_plan_has_fallback_shot():
    plan = create_animation_plan("A quiet forest at sunrise")
    assert len(plan["shots"]) == 1
    assert "quiet forest" in plan["shots"][0]["animation_prompt"]
