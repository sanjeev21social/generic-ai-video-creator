"""Unit tests verifying Windows compatibility fixes (paths, voices, FFmpeg escaping, Ollama JSON retry)."""

from pathlib import Path
from unittest.mock import patch

from backend.providers.llm import OllamaProvider
from backend.providers.video import escape_concat_path, escape_ffmpeg_filter_path
from backend.utils.paths import is_forbidden_windows_path, sanitize_folder_name
from backend.utils.voices import parse_windows_voices_json


def test_windows_forbidden_paths_and_reserved_names() -> None:
    assert is_forbidden_windows_path(r"C:\\") is True
    assert is_forbidden_windows_path("D:/") is True
    assert is_forbidden_windows_path(r"C:\Windows") is True
    assert is_forbidden_windows_path(r"C:\Windows\System32") is True
    assert is_forbidden_windows_path(r"C:\Program Files") is True
    assert is_forbidden_windows_path(r"C:\Program Files (x86)") is True

    # Normal user output directories must remain allowed
    assert is_forbidden_windows_path(r"C:\Users\Alice\Videos\AI-Videos") is False
    assert is_forbidden_windows_path(r"D:\VideoProjects") is False

    # Windows reserved device names sanitized safely
    assert sanitize_folder_name("CON") == "CON-project"
    assert sanitize_folder_name("nul") == "nul-project"
    assert sanitize_folder_name("Understanding Black Holes: 1/2?") == "Understanding-Black-Holes-1-2"


def test_parse_windows_voices_json_single_and_list() -> None:
    raw_list = (
        '[{"Name":"Microsoft David Desktop","Culture":"en-US","Gender":"Male"},'
        '{"Name":"Microsoft Zira Desktop","Culture":"en-US","Gender":"Female"}]'
    )
    voices = parse_windows_voices_json(raw_list)
    assert len(voices) == 2
    assert voices[0]["provider"] == "windows_sapi5"
    assert voices[0]["accent"] == "en_US"
    assert voices[0]["gender"] == "male"
    assert voices[1]["gender"] == "female"

    # Single-object PowerShell ConvertTo-Json edge case
    single = '{"Name":"Microsoft Heera","Culture":"en-IN","Gender":"Female"}'
    parsed_single = parse_windows_voices_json(single)
    assert len(parsed_single) == 1
    assert parsed_single[0]["accent"] == "en_IN"

    assert parse_windows_voices_json("") == []
    assert parse_windows_voices_json("not json") == []


def test_ffmpeg_filter_and_concat_path_escaping() -> None:
    sample = Path("/tmp/it's:a_test/subtitles.srt")
    escaped = escape_ffmpeg_filter_path(sample)
    assert "\\:" in escaped
    assert "\\'" in escaped
    assert "\\" not in escaped.replace("\\:", "").replace("\\'", "")

    concat_esc = escape_concat_path(sample)
    assert "'\\''" in concat_esc


def test_ollama_generate_json_uses_format_json_and_retries_once() -> None:
    ollama = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen2.5:1.5b")
    calls: list[dict] = []

    def fake_post(payload: dict) -> dict:
        calls.append(payload)
        if len(calls) == 1:
            return {"message": {"content": "NOT VALID JSON"}}
        return {"message": {"content": '{"sections": [{"title": "Hook"}]}'}}

    with patch.object(ollama, "_post_chat", side_effect=fake_post):
        data = ollama.generate_json("Create outline")
    assert len(calls) == 2
    assert calls[0]["format"] == "json"
    assert calls[1]["options"]["temperature"] == 0.0
    assert data["sections"][0]["title"] == "Hook"
