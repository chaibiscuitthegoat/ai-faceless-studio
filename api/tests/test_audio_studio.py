from app.audio_studio import create_audio_plan

def test_audio_plan_maps_storyboard_scenes():
    plan = create_audio_plan("A short ocean adventure", [
        {"scene_number": 1, "title": "The shore", "narration": "The journey begins."},
        {"scene_number": 2, "title": "The discovery", "narration": "A light appears below."},
    ])
    assert len(plan["segments"]) == 2
    assert plan["segments"][0]["narration"] == "The journey begins."
    assert plan["segments"][1]["title"] == "The discovery"
    assert plan["provider"] == "audio-planner"
    assert "No audio has been synthesized" in plan["summary"]

def test_audio_plan_has_fallback_segment_without_storyboard():
    plan = create_audio_plan("A calm nature documentary")
    assert len(plan["segments"]) == 1
    assert plan["segments"][0]["narration"] == "A calm nature documentary"
