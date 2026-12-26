"""Discover available local offline TTS voices (macOS `say` and Windows SAPI5)."""

import json
import platform
import re
import subprocess
from typing import Any

# Common macOS built-in voice hints (best-effort; users can still choose any voice)
KNOWN_MALE_VOICES = {
    "daniel", "rishi", "fred", "ralph", "junior", "albert", "aaron",
    "arthur", "gordon", "oliver", "thomas", "jorge", "diego", "luca",
    "alex", "nathan", "tom", "lee", "martin", "viktor",
    # Common Windows SAPI5 defaults
    "microsoft david desktop", "microsoft david", "microsoft mark",
    "microsoft george", "microsoft ravi", "microsoft hemant",
}
KNOWN_FEMALE_VOICES = {
    "samantha", "kathy", "lekha", "mónica", "monica", "paulina", "alice",
    "anna", "amélie", "amelie", "soumya", "geeta", "damayanti", "ioana",
    "joana", "carmit", "amira", "alva", "ellen", "daria", "karen",
    "moira", "tessa", "veena", "victoria", "allison", "ava", "susan",
    # Common Windows SAPI5 defaults
    "microsoft zira desktop", "microsoft zira", "microsoft hazel",
    "microsoft heera", "microsoft kalpana", "microsoft aria",
}
NOVELTY_VOICES = {
    "bad news", "bahh", "bells", "boing", "bubbles", "cellos", "good news",
    "jester", "organ", "superstar", "trinoids", "whisper", "wobble", "zarvox",
}

LOCALE_LINE_RE = re.compile(r"^(.+?)\s{2,}([a-z]{2}_[A-Z0-9]{2,3})\s+#\s*(.*)$")


def parse_windows_voices_json(raw_json: str) -> list[dict[str, Any]]:
    """Parse PowerShell JSON list of installed Windows SAPI5 voices."""
    cleaned = (raw_json or "").strip()
    if not cleaned:
        return []
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []

    voices: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("Name", "")).strip()
        if not name:
            continue
        culture = str(item.get("Culture", "en-US")).strip().replace("-", "_")
        raw_gender = str(item.get("Gender", "")).strip().lower()
        if raw_gender in {"male", "female"}:
            gender = raw_gender
        elif name.lower() in KNOWN_MALE_VOICES:
            gender = "male"
        elif name.lower() in KNOWN_FEMALE_VOICES:
            gender = "female"
        else:
            gender = "unknown"
        lang_code = culture.split("_")[0].lower() or "en"
        voices.append(
            {
                "provider": "windows_sapi5",
                "voice_id": name,
                "display_name": name,
                "language": lang_code,
                "accent": culture,
                "gender": gender,
                "sample_text": f"Hello, I am {name}.",
                "execution_mode": "local",
            }
        )
    return voices


def _discover_macos_voices() -> list[dict[str, Any]]:
    try:
        result = subprocess.run(
            ["say", "-v", "?"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    voices: list[dict[str, Any]] = []
    for raw_line in result.stdout.splitlines():
        match = LOCALE_LINE_RE.match(raw_line.strip())
        if not match:
            continue
        name, locale, sample = match.groups()
        name_clean = name.strip()
        lower = name_clean.lower()
        if lower in NOVELTY_VOICES:
            continue
        if lower in KNOWN_MALE_VOICES:
            gender = "male"
        elif lower in KNOWN_FEMALE_VOICES:
            gender = "female"
        else:
            gender = "unknown"
        lang_code = locale.split("_")[0]
        voices.append(
            {
                "provider": "macos_say",
                "voice_id": name_clean,
                "display_name": name_clean,
                "language": lang_code,
                "accent": locale,
                "gender": gender,
                "sample_text": sample.strip(),
                "execution_mode": "local",
            }
        )
    return voices


def _discover_windows_voices() -> list[dict[str, Any]]:
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$list = $s.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { "
        "$i = $_.VoiceInfo; "
        "[PSCustomObject]@{ Name = $i.Name; Culture = $i.Culture.Name; Gender = $i.Gender.ToString() } "
        "}; "
        "$s.Dispose(); "
        "if ($list) { $list | ConvertTo-Json -Compress } else { '[]' }"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    return parse_windows_voices_json(result.stdout)


def discover_local_voices() -> list[dict[str, Any]]:
    """Return available local offline voices without downloading anything."""
    system = platform.system()
    if system == "Darwin":
        return _discover_macos_voices()
    if system == "Windows":
        return _discover_windows_voices()
    return []
