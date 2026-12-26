"""Unit tests for Phase 3–9 providers, ZeroCostGuard, registry, graphics, TTS, music, subtitles."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from backend.providers.cost_guard import PaidProviderDisabledError, ZeroCostGuard
from backend.providers.image import LocalGraphicsProvider
from backend.providers.llm import MockLLMProvider, OllamaProvider, _extract_json_object
from backend.providers.music import LocalMusicLibraryProvider
from backend.providers.registry import ProviderRegistry
from backend.providers.subtitle import LocalSubtitleProvider, format_timestamp_srt
from backend.providers.tts import MockTTSProvider, concatenate_wavs, normalize_wav_peak, read_wav_duration
from backend.providers.video import LocalFFmpegVideoProvider, MockVideoProvider


def test_ollama_json_extraction_and_health_checks() -> None:
    parsed = _extract_json_object('```json\n{"sections": [{"title": "Intro"}]}\n```')
    assert parsed["sections"][0]["title"] == "Intro"

    ollama = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen2.5:1.5b")

    # Case 1: unreachable
    with patch("httpx.Client.get", side_effect=OSError("connection refused")):
        h = ollama.health_check()
        assert h.available is False
        assert "AI_PROVIDER=mock" in h.message

    # Case 2: reachable but model missing
    fake_resp = MagicMock()
    fake_resp.json.return_value = {"models": [{"name": "llama3.2:1b"}]}
    fake_resp.raise_for_status.return_value = None
    with patch("httpx.Client.get", return_value=fake_resp):
        h = ollama.health_check()
        assert h.available is True
        assert h.model_available is False
        assert "ollama pull qwen2.5:1.5b" in h.message

    # Case 3: model ready
    fake_resp.json.return_value = {"models": [{"name": "qwen2.5:1.5b"}]}
    with patch("httpx.Client.get", return_value=fake_resp):
        h = ollama.health_check()
        assert h.available is True
        assert h.model_available is True


def test_zero_cost_guard_and_registry_block_all_paid_providers() -> None:
    reg = ProviderRegistry()
    for cap, name in [
        ("llm", "openai"),
        ("llm", "gemini"),
        ("llm", "anthropic"),
        ("image", "openai_image"),
        ("video", "veo"),
        ("video", "runway"),
        ("video", "kling"),
        ("tts", "elevenlabs"),
    ]:
        with pytest.raises(PaidProviderDisabledError):
            reg._resolve(cap, name)

    # Mock LLM works cleanly without Ollama
    mock_llm = reg.get_llm("mock")
    assert mock_llm.health_check().available is True
    assert mock_llm.generate("Hello").is_mock is True

    # Custom adapter registration
    reg.register("llm", "custom_test", lambda: MockLLMProvider("custom-v1"))
    assert reg.get_llm("custom_test").model == "custom-v1"  # type: ignore[attr-defined]


def test_local_graphics_generates_multi_aspect_png_svg_and_thumbnail(tmp_path: Path) -> None:
    gfx = LocalGraphicsProvider()
    for ratio, (w, h) in [("16:9", (1280, 720)), ("9:16", (720, 1280)), ("1:1", (720, 720))]:
        res = gfx.generate_scene_visual(
            output_dir=tmp_path / ratio.replace(":", "x"),
            scene_number=1,
            title="Event Horizon",
            visual_prompt="Glowing accretion disk",
            asset_type="svg_diagram",
            overlay_text="Beyond light's escape",
            aspect_ratio=ratio,
            category="Space and Science",
            visual_style="animated_educational_documentary",
            width=w,
            height=h,
        )
        assert res.file_path.exists()
        assert res.svg_path and res.svg_path.exists()
        with Image.open(res.file_path) as im:
            assert im.size == (w, h)

    thumb = gfx.generate_thumbnail(
        output_path=tmp_path / "thumb.png",
        title="Understanding Black Holes",
        subtitle="5 Min Documentary",
        category="Space and Science",
    )
    assert thumb.file_path.exists()
    with Image.open(thumb.file_path) as im:
        assert im.size == (1280, 720)


def test_tts_music_and_subtitles_roundtrip(tmp_path: Path) -> None:
    tts = MockTTSProvider()
    s1 = tts.synthesize("First sentence about gravity.", tmp_path / "s1.wav", expected_duration_sec=2.0)
    s2 = tts.synthesize("Second sentence about event horizons.", tmp_path / "s2.wav", expected_duration_sec=2.5)
    normalize_wav_peak(s1.file_path)
    assert 1.9 <= read_wav_duration(s1.file_path) <= 2.1

    master = tmp_path / "master.wav"
    total = concatenate_wavs([s1.file_path, s2.file_path], master, pause_sec=0.25)
    assert total >= 4.5

    music = LocalMusicLibraryProvider(str(tmp_path / "empty_music"))
    m_info = music.ensure_background_track(tmp_path / "bg.wav", duration_sec=3.0)
    assert Path(m_info["file_path"]).exists()
    assert m_info["synthesized"] is True

    sub = LocalSubtitleProvider()
    assert format_timestamp_srt(61.234) == "00:01:01,234"
    res = sub.generate_subtitles(
        scenes=[
            {"scene_number": 1, "narration_text": "Hello universe.", "audio_duration_sec": 2.0},
            {"scene_number": 2, "narration_text": "Black holes bend time.", "audio_duration_sec": 2.5},
        ],
        output_dir=tmp_path / "subs",
        subtitle_language="Spanish",
        source_language="English",
        llm_provider=MockLLMProvider(),
    )
    assert res.srt_path.exists() and res.vtt_path.exists()
    assert "WEBVTT" in res.vtt_path.read_text(encoding="utf-8")
    assert any("requires a live LLM" in w for w in res.warnings)


def test_video_provider_honesty_without_ffmpeg(tmp_path: Path) -> None:
    real_vid = LocalFFmpegVideoProvider(ffmpeg_bin="nonexistent_ffmpeg_binary_xyz")
    assert real_vid.health_check().available is False
    out = real_vid.render_video([], None, None, None, tmp_path / "out.mp4", tmp_path / "tmp", "16:9")
    assert out.is_playable_mp4 is False
    assert out.output_path is None
    assert "FFmpeg is not installed" in out.warnings[0]

    mock_vid = MockVideoProvider()
    mout = mock_vid.render_video(
        [{"scene_number": 1, "duration_sec": 5.0}],
        None,
        None,
        None,
        tmp_path / "mock.mp4",
        tmp_path / "tmp",
        "16:9",
    )
    assert mout.is_mock is True
    assert mout.is_playable_mp4 is False
    assert mout.output_path and mout.output_path.exists()
