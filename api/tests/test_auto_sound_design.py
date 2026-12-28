import asyncio

from app import auto_runner


def test_sound_design_cue_fallback_is_explicit_when_ai_provider_unavailable(monkeypatch):
    monkeypatch.setattr(auto_runner, "chat_provider_status", lambda: {"configured": False})
    result = asyncio.run(auto_runner._build_sound_design_cues(
        "A calm nature short",
        [{"step": "Forest opening", "action": "A quiet forest at sunrise"}],
    ))
    assert result["status"] == "needs_ai_provider"
    assert result["scenes"][0]["scene_number"] == 1
    assert result["scenes"][0]["cues"][0]["kind"] == "ambience"


def test_sound_design_cues_are_normalized_per_scene(monkeypatch):
    monkeypatch.setattr(auto_runner, "chat_provider_status", lambda: {"configured": True})

    async def fake_reply(messages):
        return ('{"scenes":[{"scene_number":1,"cues":[{"kind":"foley","description":"Footsteps on gravel","timing":"opening","mix_note":"Keep subtle"}]}]}', "test")

    monkeypatch.setattr(auto_runner, "chat_reply", fake_reply)
    result = asyncio.run(auto_runner._build_sound_design_cues(
        "A short walk",
        [
            {"step": "Walk", "action": "A person walks along a path"},
            {"step": "Finish", "action": "The person reaches a gate"},
        ],
    ))
    assert result["status"] == "cue_sheet_ready"
    assert len(result["scenes"]) == 2
    assert result["scenes"][0]["cues"][0]["description"] == "Footsteps on gravel"
    assert result["scenes"][1]["cues"][0]["kind"] == "ambience"



def test_narration_pacing_flags_dense_scene_and_preserves_breathing_room():
    result = auto_runner.build_narration_pacing(
        [
            {"narration": " ".join(["word"] * 40)},
            {"narration": "A brief line."},
            {"narration": ""},
        ],
        {"scenes": [
            {"duration_seconds": 4.0},
            {"duration_seconds": 8.0},
            {"duration_seconds": 5.0},
        ]},
    )
    assert result["status"] == "review_recommended"
    assert result["scenes"][0]["status"] == "dense"
    assert result["scenes"][1]["status"] == "visual_breathing_room"
    assert result["scenes"][2]["status"] == "no_narration"
    assert result["scenes"][0]["word_count"] == 40


def test_narration_pacing_rejects_unsafe_parameters():
    try:
        auto_runner.build_narration_pacing([], {"scenes": []}, words_per_second=0)
    except ValueError as exc:
        assert "pacing parameters" in str(exc)
    else:
        raise AssertionError("Expected invalid pacing parameters to be rejected.")
