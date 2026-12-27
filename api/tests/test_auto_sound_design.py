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
