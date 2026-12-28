"""Unit tests for validated scene planning schema, template selection, and optional Manim provider."""

from pathlib import Path

from backend.providers.manim_provider import OptionalManimProvider
from backend.schemas.scene_plan import (
    ALLOWED_TEMPLATES,
    ScenePlanDocument,
    StructuredSceneSpec,
    build_fallback_scene_spec,
    select_template_for_content,
)


def test_template_selection_works_for_arbitrary_topics() -> None:
    cases = [
        ("What Happens Inside a Black Hole?", "Space", "black_hole"),
        ("Orbits of Jupiter and Mars", "Astronomy", "planetary_system"),
        ("Rise and Fall of the Roman Empire", "History", "historical_timeline"),
        ("How Human DNA Replicates", "Biology", "human_biology"),
        ("Plate Tectonics and Oceans", "Geography", "geography"),
        ("How Neural Networks Learn", "Technology", "technology"),
        ("Einstein Relativity Equation E=mc2", "Physics", "equation_graph"),
        ("Personal Budgeting Basics", "Finance", "general_educational"),
    ]
    for topic, cat, expected in cases:
        tmpl, _ = select_template_for_content(topic, cat, topic, topic, 0)
        assert tmpl == expected, f"Expected {expected} for '{topic}', got {tmpl}"


def test_structured_scene_spec_coerces_invalid_llm_values_safely() -> None:
    spec = StructuredSceneSpec(
        scene_id="s1",
        scene_number=1,
        duration_sec=10.0,
        animation_type="arbitrary_unsafe_code();rm -rf /",  # type: ignore[arg-type]
        camera_movement="fly_to_mars",  # type: ignore[arg-type]
        transition="explode",  # type: ignore[arg-type]
        background_style="unknown_bg",  # type: ignore[arg-type]
    )
    assert spec.animation_type in ALLOWED_TEMPLATES
    assert spec.animation_type == "general_educational"
    assert spec.camera_movement == "push_in"
    assert spec.transition == "fade"
    assert spec.background_style == "deep_space"


def test_fallback_scene_spec_and_plan_document_roundtrip() -> None:
    spec = build_fallback_scene_spec(
        scene_number=1,
        duration_sec=12.0,
        title="Event Horizon",
        narration="The event horizon surrounds a rotating black hole.",
        topic="What Happens Inside a Black Hole?",
        category="Space & Science",
        keywords=["Gravity", "Light", "Horizon"],
    )
    doc = ScenePlanDocument(topic="What Happens Inside a Black Hole?", scenes=[spec])
    dumped = doc.model_dump()
    assert dumped["width"] == 1280
    assert dumped["height"] == 720
    assert dumped["fps"] == 24
    assert dumped["scenes"][0]["animation_type"] == "black_hole"


def test_optional_manim_provider_fails_gracefully_without_binary(tmp_path: Path) -> None:
    mp = OptionalManimProvider()
    health = mp.health_check()
    assert health.execution_mode == "local"
    assert health.requires_api_key is False
    if not mp.is_available():
        assert mp.render_template("spacetime_curvature", "Test", tmp_path / "out.mp4", tmp_path) is None


def test_edge_tts_provider_reports_zero_cost_and_voices() -> None:
    from backend.providers.edge_tts_provider import EdgeTTSProvider

    tts = EdgeTTSProvider()
    assert tts.execution_mode == "free_remote"
    assert tts.requires_api_key is False
    voices_hi = tts.list_voices("Hindi")
    assert any("hi-IN" in v["voice_id"] for v in voices_hi)
    voices_en = tts.list_voices("English")
    assert any("en-US" in v["voice_id"] for v in voices_en)
    health = tts.health_check()
    assert health.capability == "tts"
