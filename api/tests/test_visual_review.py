import json

import pytest

from app import visual_review


def test_visual_review_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AUTO_STUDIO_VISUAL_REVIEW_ENABLED", raising=False)
    monkeypatch.setenv("AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_VISION_MODEL", "vision-model")
    status = visual_review.visual_review_status()
    assert status["enabled"] is False
    assert status["configured"] is True
    assert status["available"] is False


def test_visual_review_requires_separate_vision_model(monkeypatch):
    monkeypatch.setenv("AUTO_STUDIO_VISUAL_REVIEW_ENABLED", "true")
    monkeypatch.setenv("AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.delenv("AI_VISION_MODEL", raising=False)
    assert visual_review.visual_review_status()["available"] is False


@pytest.mark.asyncio
async def test_disabled_review_does_not_extract_frames_or_call_provider(monkeypatch):
    monkeypatch.delenv("AUTO_STUDIO_VISUAL_REVIEW_ENABLED", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("frame extraction must not run when review is disabled")

    monkeypatch.setattr(visual_review, "extract_scene_frame", forbidden)
    result = await visual_review.review_scenes("brief", [{"step": "one"}], [b"x" * 2048])
    assert result["status"] == "not_run"
    assert result["regeneration_triggered"] is False


def test_review_parser_normalizes_valid_scene_results():
    raw = json.dumps({"scenes": [{
        "scene_number": 1,
        "status": "needs_attention",
        "findings": ["Requested subject is not visible"],
        "suggested_fix": "Reinforce the subject in the scene direction",
    }]})
    result = visual_review._parse_review(raw, 1)
    assert result["status"] == "completed"
    assert result["scenes"][0]["status"] == "needs_attention"
    assert result["regeneration_triggered"] is False
    assert "timestamp samples" in result["review_scope"]
    assert result["targeted_retry_plan"][0]["scene_number"] == 1
    assert result["approval_required_for_regeneration"] is True


@pytest.mark.parametrize("raw", [
    "not json",
    '{"scenes":[]}',
    '{"scenes":[{"scene_number":2,"status":"looks_aligned"}]}',
    '{"scenes":[{"scene_number":1,"status":"perfect"}]}',
])
def test_review_parser_rejects_invalid_or_mismatched_results(raw):
    with pytest.raises(visual_review.VisualReviewError):
        visual_review._parse_review(raw, 1)


def test_frame_extraction_rejects_invalid_video():
    with pytest.raises(visual_review.VisualReviewError):
        visual_review.extract_scene_frame(b"not a video")


def test_review_parser_does_not_create_retry_for_aligned_or_uncertain_scenes():
    raw = json.dumps({"scenes": [
        {"scene_number": 1, "status": "looks_aligned", "findings": []},
        {"scene_number": 2, "status": "uncertain", "findings": ["Motion cannot be confirmed"]},
    ]})
    result = visual_review._parse_review(raw, 2)
    assert result["targeted_retry_plan"] == []
    assert result["regeneration_triggered"] is False
    assert result["approval_required_for_regeneration"] is True


def test_multi_timestamp_extraction_rejects_invalid_video():
    with pytest.raises(visual_review.VisualReviewError):
        visual_review.extract_scene_frames(b"not a video")


def test_multi_timestamp_extraction_uses_actual_duration(monkeypatch):
    from types import SimpleNamespace
    import imageio_ffmpeg

    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if len(calls) == 1:
            return SimpleNamespace(stderr=b"Duration: 00:00:10.00", stdout=b"")
        return SimpleNamespace(stdout=b"\\xff\\xd8" + b"x" * 300)

    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", lambda: "ffmpeg")
    monkeypatch.setattr(visual_review.subprocess, "run", fake_run)
    frames = visual_review.extract_scene_frames(b"x" * 2048)
    assert len(frames) == 3
    assert len(calls) == 4
    timestamps = [float(calls[index][calls[index].index("-ss") + 1]) for index in (1, 2, 3)]
    assert timestamps == [1.5, 5.0, 8.5]


def test_review_parser_normalizes_semantic_coverage_and_continuity():
    raw = json.dumps({
        "scenes": [{"scene_number": 1, "status": "looks_aligned", "findings": []}],
        "overall_status": "pass",
        "export_recommendation": "pass",
        "brief_coverage": [
            {"requirement": "Show the floating library", "status": "satisfied"},
            {"requirement": "Include the requested title card", "status": "missing"},
        ],
        "continuity_findings": ["The lighting remains consistent across the sequence."],
    })
    result = visual_review._parse_review(raw, 1)
    assert result["overall_status"] == "pass"
    assert result["export_recommendation"] == "pass"
    assert result["brief_coverage"][1]["status"] == "missing"
    assert result["continuity_findings"][0].startswith("The lighting")


def test_review_parser_defaults_uncertain_semantics_to_human_review():
    raw = json.dumps({"scenes": [
        {"scene_number": 1, "status": "looks_aligned", "findings": []}
    ]})
    result = visual_review._parse_review(raw, 1)
    assert result["overall_status"] == "uncertain"
    assert result["export_recommendation"] == "human_review"
