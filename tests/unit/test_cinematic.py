"""Unit tests for the Cinematic Hybrid engine: B-roll query hygiene, procedural SFX pack, and color grading."""

from pathlib import Path
import wave

from backend.providers.broll import broll_sources_status, clean_search_query, is_space_or_science_topic
from backend.providers.cinematic import _build_sfx_filtergraph, _cinema_grade_filter
from backend.providers.sfx import ensure_sfx_pack


def test_broll_query_and_topic_classification() -> None:
    assert is_space_or_science_topic("What Happens Inside a Black Hole?") is True
    assert is_space_or_science_topic("Rise of the Roman Empire") is False

    q = clean_search_query("What Happens Inside a Black Hole?", ["accretion", "disk"], max_words=3)
    assert "what" not in q.lower()
    assert "happens" not in q.lower()
    assert len(q.split()) <= 3

    status = broll_sources_status()
    assert status["nasa_video_api"] is True


def test_procedural_sfx_pack_creates_valid_wavs(tmp_path: Path) -> None:
    files = ensure_sfx_pack(tmp_path / "sfx")
    assert set(files.keys()) == {"whoosh", "impact", "riser", "pop"}
    for name, path in files.items():
        assert path.exists() and path.stat().st_size > 1000, f"SFX {name} missing or tiny"
        with wave.open(str(path), "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 22050
            assert wf.getnframes() > 2000


def test_cinema_grading_and_sfx_filtergraph() -> None:
    assert "colorbalance" in _cinema_grade_filter("Space and Science")
    assert "colorbalance" in _cinema_grade_filter("History")
    lines, out_label = _build_sfx_filtergraph([(3, 0.0, 0.5), (4, 5.2, 0.28)], "[abase]")
    assert out_label == "[afinal]"
    assert any("adelay=5200|5200" in ln for ln in lines)
    assert any("amix=inputs=3" in ln for ln in lines)
