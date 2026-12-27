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


def test_reference_context_combines_character_and_world_details():
    from app.character_studio import format_reference_context

    context = format_reference_context(
        {"name": "Mira", "brief": "A curious explorer", "continuity_rules": ["Keep the brass compass"]},
        {"name": "Cloud Harbor", "brief": "A city above the ocean", "style": "Painterly"},
    )
    assert "Character reference" in context
    assert "Mira" in context
    assert "Keep the brass compass" in context
    assert "World reference" in context
    assert "Cloud Harbor" in context


def test_reference_context_ignores_empty_profiles():
    from app.character_studio import format_reference_context

    assert format_reference_context(None, {}) == ""
