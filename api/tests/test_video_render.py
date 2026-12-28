import sys
from types import SimpleNamespace

from app import video_render


def test_renderer_embeds_optional_audio_and_soft_subtitle_track(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video(
        [b"clip-bytes"],
        "1280:720",
        b"audio-bytes",
        "1\n00:00:00,000 --> 00:00:02,000\nHello there\n",
    )

    assert result == b"rendered"
    final_command = calls[-1]
    assert "-c:a" in final_command
    assert "-c:s" in final_command
    assert "mov_text" in final_command
    assert "2:0" in final_command


def test_renderer_accepts_video_without_optional_tracks(monkeypatch):
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    assert video_render.render_video([b"clip-bytes"]) == b"rendered"


def test_renderer_mixes_background_music_under_narration(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video(
        [b"clip-bytes"], "1280:720", b"voice", None, b"music"
    )
    assert result == b"rendered"
    command = calls[-1]
    assert "-stream_loop" in command
    assert "volume=0.24[bg]" in " ".join(command)
    assert "sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350" in " ".join(command)
    assert "amix=inputs=2" in " ".join(command)
    assert "[aout]" in " ".join(command)


def test_renderer_supports_music_without_narration(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    video_render.render_video([b"clip-bytes"], music=b"music")
    assert "0.18" in " ".join(calls[-1])
    assert "-stream_loop" in calls[-1]


def test_renderer_delays_and_mixes_timed_scene_effects(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video(
        [b"clip-bytes"], "1280:720", b"voice", None, None,
        sound_effects=[{"audio": b"effect", "start_seconds": 8, "gain": 0.3}],
    )
    assert result == b"rendered"
    command = " ".join(calls[-1])
    assert "adelay=8000|8000" in command
    assert "volume=0.300" in command
    assert "amix=inputs=2" in command
    assert "apad[narr]" in command


def test_renderer_rejects_too_many_sound_effects(monkeypatch):
    effects = [{"audio": b"x", "start_seconds": 0} for _ in range(13)]
    try:
        video_render.render_video([b"clip-bytes"], sound_effects=effects)
    except ValueError as exc:
        assert "at most 12" in str(exc)
    else:
        raise AssertionError("Expected sound-effect count limit.")


def test_renderer_mixes_generated_music_with_timed_effects_and_bounds_duration(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video(
        [b"clip-bytes"], "1280:720", b"voice", None, b"original-score",
        sound_effects=[{"audio": b"effect", "start_seconds": 8, "gain": 0.28}],
    )
    assert result == b"rendered"
    command = " ".join(calls[-1])
    assert "-stream_loop" in command
    assert "volume=0.24[bg]" in command
    assert "sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350" in command
    assert "adelay=8000|8000" in command
    assert "amix=inputs=3" in command
    assert "-shortest" in calls[-1]


def test_renderer_applies_fade_transition_to_each_scene_without_duration_guessing(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video([b"scene-one", b"scene-two"], transition="fade")
    assert result == b"rendered"
    normalization_commands = [command for command in calls if "normalized-" in command[-1]]
    assert len(normalization_commands) == 2
    assert all("fade=t=in:st=0:d=0.35" in " ".join(command) for command in normalization_commands)


def test_renderer_rejects_unknown_scene_transition():
    try:
        video_render.render_video([b"clip"], transition="dissolve")
    except ValueError as exc:
        assert "Unsupported scene transition" in str(exc)
    else:
        raise AssertionError("Expected unsupported transition to be rejected.")


def test_scene_timing_accounts_for_crossfade_overlap():
    timing = video_render.build_scene_timing([5.0, 6.0, 4.0], "crossfade", 0.5)
    assert timing["transition_seconds"] == 0.5
    assert timing["scenes"] == [
        {"scene_number": 1, "duration_seconds": 5.0, "start_seconds": 0.0},
        {"scene_number": 2, "duration_seconds": 6.0, "start_seconds": 4.5},
        {"scene_number": 3, "duration_seconds": 4.0, "start_seconds": 10.0},
    ]
    assert timing["total_duration_seconds"] == 14.0


def test_renderer_builds_real_crossfade_filter_graph(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(video_render, "_probe_file_duration", lambda ffmpeg, path: 5.0)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video([b"scene-one", b"scene-two"], transition="crossfade", clip_durations=[5.0, 5.0])
    assert result == b"rendered"
    crossfade = next(command for command in calls if "-filter_complex" in command)
    graph = crossfade[crossfade.index("-filter_complex") + 1]
    assert "xfade=transition=fade:duration=0.450:offset=4.550" in graph


def test_renderer_rejects_clip_duration_count_mismatch():
    try:
        video_render.render_video([b"one", b"two"], transition="crossfade", clip_durations=[5.0])
    except ValueError as exc:
        assert "one valid duration per source clip" in str(exc)
    else:
        raise AssertionError("Expected duration mismatch to be rejected.")



def test_final_quality_check_reports_picture_and_audio_warnings(monkeypatch):
    import subprocess

    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        joined = " ".join(command)
        if "blackdetect" in joined:
            return SimpleNamespace(stderr=(
                b"black_start:0.000 black_end:1.200 black_duration:1.200 "
                b"freeze_start:4.000 freeze_duration:2.500"
            ))
        if "volumedetect" in joined:
            return SimpleNamespace(stderr=b"mean_volume: -38.0 dB\nmax_volume: -0.2 dB")
        return SimpleNamespace(stderr=b"")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    report = video_render.validate_rendered_mp4(b"\x00" * 8 + b"ftyp" + b"x" * 1100, 2)

    assert report["status"] == "passed_with_warnings"
    assert report["metrics"]["black_segments"][0]["duration_seconds"] == 1.2
    assert report["metrics"]["freeze_segments"][0]["duration_seconds"] == 2.5
    assert report["metrics"]["audio_peak_volume_db"] == -0.2
    assert any("black gaps" in warning for warning in report["warnings"])
    assert any("frozen sections" in warning for warning in report["warnings"])
    assert any("clipping" in warning for warning in report["warnings"])
    assert any("very quiet" in warning for warning in report["warnings"])


def test_final_quality_check_does_not_fail_on_advisory_warnings(monkeypatch):
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        if "-map" in command and "0:a:0" in command:
            raise video_render.subprocess.CalledProcessError(
                1, command, stderr=b"Stream map '0:a:0' matches no streams"
            )
        if "blackdetect" in " ".join(command):
            return SimpleNamespace(stderr=b"black_start:0.000 black_end:1.100 black_duration:1.100")
        return SimpleNamespace(stderr=b"")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    report = video_render.validate_rendered_mp4(b"\x00" * 8 + b"ftyp" + b"x" * 1100, 1)
    assert report["status"] == "passed_with_warnings"
    assert any("No audio track" in warning for warning in report["warnings"])


def test_renderer_ducks_background_music_under_narration(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video(
        [b"clip-bytes"], "1280:720", b"voice", None, b"music"
    )
    assert result == b"rendered"
    command = " ".join(calls[-1])
    assert "sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350" in command
    assert "[bg][1:a]sidechaincompress" in command
    assert "[narr][ducked]amix=inputs=2" in command



def test_probe_audio_duration_reads_ffmpeg_metadata(monkeypatch):
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        return SimpleNamespace(stderr=b"Duration: 00:00:12.340, start: 0.000000, bitrate: 128 kb/s")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    assert video_render.probe_audio_duration(b"audio-bytes", "mp3") == 12.34


def test_renderer_extends_visual_tail_to_preserve_longer_narration(monkeypatch):
    calls = []
    fake_ffmpeg = SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_ffmpeg)

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    result = video_render.render_video(
        [b"clip-bytes"], audio=b"long-narration", video_extension_seconds=3.25
    )
    assert result == b"rendered"
    command = " ".join(calls[-1])
    assert "tpad=stop_mode=clone:stop_duration=3.250" in command
    assert "-c:v libx264" in command


def test_renderer_rejects_invalid_visual_extension():
    try:
        video_render.render_video([b"clip"], video_extension_seconds=601)
    except ValueError as exc:
        assert "between 0 and 600" in str(exc)
    else:
        raise AssertionError("Expected invalid visual extension to be rejected.")


def test_renderer_applies_per_scene_holds_before_crossfade(monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test"))

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    video_render.render_video(
        [b"scene-one", b"scene-two"], transition="crossfade",
        clip_durations=[5.0, 5.0], scene_extension_seconds=[1.0, 0.0],
    )
    normalize_commands = [command for command in calls if "-vf" in command]
    assert len(normalize_commands) == 2
    assert "tpad=stop_mode=clone:stop_duration=1.000" in normalize_commands[0][normalize_commands[0].index("-vf") + 1]
    assert "tpad=stop_mode=clone" not in normalize_commands[1][normalize_commands[1].index("-vf") + 1]
    join = next(command for command in calls if "-filter_complex" in command and "xfade=" in command[command.index("-filter_complex") + 1])
    assert "offset=5.550" in join[join.index("-filter_complex") + 1]


def test_renderer_rejects_invalid_per_scene_holds():
    try:
        video_render.render_video(
            [b"one", b"two"], transition="crossfade",
            scene_extension_seconds=[1.0],
        )
    except ValueError as exc:
        assert "one value between 0 and 10" in str(exc)
    else:
        raise AssertionError("Expected invalid scene extension list to be rejected.")



def test_renderer_quality_profiles_select_encoder_tradeoffs(monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg-test"))

    def fake_run(command, check, capture_output, timeout):
        calls.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"rendered")

    monkeypatch.setattr(video_render.subprocess, "run", fake_run)
    video_render.render_video([b"clip"], quality_profile="high")
    normalize = next(command for command in calls if "normalized-" in command[-1])
    assert "slow" in normalize
    assert "18" in normalize


def test_renderer_rejects_unknown_quality_profile():
    try:
        video_render.render_video([b"clip"], quality_profile="ultra")
    except ValueError as exc:
        assert "Unsupported quality profile" in str(exc)
    else:
        raise AssertionError("Expected unknown render profile to be rejected.")
