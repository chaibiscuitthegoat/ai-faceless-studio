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


def test_adaptive_edit_plan_proposes_bounded_hold_for_dense_scene():
    timing = auto_runner.build_scene_timing([4.0, 8.0], "crossfade")
    pacing = {"scenes": [
        {"status": "dense", "estimated_speech_seconds": 4.0},
        {"status": "visual_breathing_room", "estimated_speech_seconds": 1.0},
    ]}
    result = auto_runner.build_adaptive_edit_plan([{}, {}], timing, pacing)
    assert result["mode"] == "advisory_proposal_only"
    assert result["actual_timeline_changed"] is False
    assert result["scenes"][0]["action"] == "consider_short_hold"
    assert result["scenes"][0]["adjustment_seconds"] <= 1.25
    assert result["scenes"][1]["action"] == "keep"
    assert result["proposed_timeline"]["total_duration_seconds"] >= timing["total_duration_seconds"]


def test_adaptive_edit_plan_prioritizes_human_review_for_visual_flags():
    timing = auto_runner.build_scene_timing([5.0], "cut")
    result = auto_runner.build_adaptive_edit_plan(
        [{}], timing, {"scenes": [{"status": "balanced", "estimated_speech_seconds": 2.0}]},
        {"scenes": [{"scene_number": 1, "status": "needs_attention",
                     "findings": ["Requested subject is unclear"]}]},
    )
    assert result["scenes"][0]["action"] == "human_review"
    assert result["scenes"][0]["flags"] == ["visual_review"]
    assert result["scenes"][0]["requires_approval"] is True


def test_adaptive_edit_plan_falls_back_when_total_duration_limit_would_be_exceeded():
    timing = auto_runner.build_scene_timing([599.0], "cut")
    result = auto_runner.build_adaptive_edit_plan(
        [{}], timing, {"scenes": [{"status": "dense", "estimated_speech_seconds": 600.0}]},
        max_total_duration=600.0,
    )
    assert result["scenes"][0]["adjustment_seconds"] == 0
    assert result["scenes"][0]["action"] == "shorten_narration"
    assert result["proposed_timeline"]["total_duration_seconds"] == timing["total_duration_seconds"]


def test_adaptive_edit_plan_rejects_mismatched_scenes_and_invalid_limits():
    timing = auto_runner.build_scene_timing([5.0], "cut")
    try:
        auto_runner.build_adaptive_edit_plan([{}, {}], timing, {"scenes": []})
    except ValueError as exc:
        assert "one measured timing row" in str(exc)
    else:
        raise AssertionError("Expected mismatched timing to be rejected.")
    try:
        auto_runner.build_adaptive_edit_plan([{}], timing, {"scenes": []}, max_total_duration=900)
    except ValueError as exc:
        assert "adaptive edit limits" in str(exc)
    else:
        raise AssertionError("Expected invalid duration limit to be rejected.")


def test_final_sync_report_compares_render_narration_and_subtitles():
    timing = {"total_duration_seconds": 12.0, "scenes": [
        {"scene_number": 1, "start_seconds": 0.0, "duration_seconds": 6.0},
        {"scene_number": 2, "start_seconds": 5.55, "duration_seconds": 6.45},
    ]}
    srt = "1\\n00:00:00,500 --> 00:00:05,000\\nOpening\\n\\n2\\n00:00:06,000 --> 00:00:11,500\\nEnding\\n"
    report = auto_runner.build_final_sync_report(
        timing, {"narration_duration_seconds": 11.7, "video_extension_seconds": 0.0},
        srt, 12.1,
    )
    assert report["status"] == "passed"
    assert report["rendered_duration_seconds"] == 12.1
    assert report["subtitle_last_cue_end_seconds"] == 11.5
    assert len(report["scene_boundaries"]) == 2


def test_final_sync_report_warns_when_render_and_caption_tail_diverge():
    timing = {"total_duration_seconds": 10.0, "scenes": [
        {"scene_number": 1, "start_seconds": 0.0, "duration_seconds": 10.0}
    ]}
    srt = "1\\n00:00:00,000 --> 00:00:03,000\\nA short caption\\n"
    report = auto_runner.build_final_sync_report(
        timing, {"narration_duration_seconds": 9.8, "video_extension_seconds": 0.0},
        srt, 10.0,
    )
    assert report["status"] == "passed_with_warnings"
    assert any("ends well before" in warning for warning in report["warnings"])


def test_final_sync_report_rejects_invalid_render_duration():
    try:
        auto_runner.build_final_sync_report({"total_duration_seconds": 5}, {}, "", float("nan"))
    except ValueError as exc:
        assert "valid positive duration" in str(exc)
    else:
        raise AssertionError("Expected invalid render duration to be rejected.")


def test_safe_export_repair_extends_final_frame_for_small_subtitle_overhang():
    result = auto_runner.plan_safe_export_repair({
        "rendered_duration_seconds": 10.0,
        "subtitle_last_cue_end_seconds": 11.0,
        "narration_duration_seconds": 11.1,
    }, has_primary_audio=True, has_subtitles=True)
    assert result["status"] == "repair_ready"
    assert result["action"] == "extend_final_frame"
    assert result["extension_seconds"] == 1.3
    assert result["provider_regeneration"] is False


def test_safe_export_repair_rejects_caption_timing_beyond_narration():
    result = auto_runner.plan_safe_export_repair({
        "rendered_duration_seconds": 10.0,
        "subtitle_last_cue_end_seconds": 12.0,
        "narration_duration_seconds": 10.5,
    }, has_primary_audio=True, has_subtitles=True)
    assert result["status"] == "manual_review"
    assert result["automatic"] is False


def test_safe_export_repair_refuses_large_or_unsupported_overhang():
    result = auto_runner.plan_safe_export_repair({
        "rendered_duration_seconds": 10.0,
        "subtitle_last_cue_end_seconds": 20.0,
        "narration_duration_seconds": 20.0,
    }, has_primary_audio=True, has_subtitles=True)
    assert result["status"] == "manual_review"
    assert result["automatic"] is False
    no_audio = auto_runner.plan_safe_export_repair({
        "rendered_duration_seconds": 10.0,
        "subtitle_last_cue_end_seconds": 11.0,
        "narration_duration_seconds": 11.0,
    }, has_primary_audio=False, has_subtitles=True)
    assert no_audio["status"] == "no_safe_repair"


def test_safe_export_repair_rejects_invalid_repair_limit():
    try:
        auto_runner.plan_safe_export_repair({}, True, True, max_tail_extension_seconds=50)
    except ValueError as exc:
        assert "between 0 and 10" in str(exc)
    else:
        raise AssertionError("Expected unsafe repair limit to be rejected.")
