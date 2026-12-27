from app.character_studio import create_character_profile, create_world_profile


def test_character_profile_keeps_brief_and_continuity_rules():
    profile = create_character_profile("A curious young space explorer with a brass compass", "Illustrated")
    assert profile["brief"].startswith("A curious young space explorer")
    assert profile["style"] == "Illustrated"
    assert len(profile["continuity_rules"]) >= 2
    assert profile["name"]


def test_world_profile_has_environment_layers():
    profile = create_world_profile("A floating city above a misty ocean", "Painterly")
    assert profile["brief"] == "A floating city above a misty ocean"
    assert profile["style"] == "Painterly"
    assert len(profile["environment_layers"]) == 3
