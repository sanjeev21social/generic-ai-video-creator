"""Discover available local offline TTS voices (macOS `say`)."""

import platform
import re
import subprocess
from typing import Any

# Common macOS built-in voice hints (best-effort; users can still choose any voice)
KNOWN_MALE_VOICES = {
    "daniel", "rishi", "fred", "ralph", "junior", "albert", "aaron",
    "arthur", "gordon", "oliver", "thomas", "jorge", "diego", "luca",
    "alex", "nathan", "tom", "lee", "martin", "viktor",
}
KNOWN_FEMALE_VOICES = {
    "samantha", "kathy", "lekha", "mónica", "monica", "paulina", "alice",
    "anna", "amélie", "amelie", "soumya", "geeta", "damayanti", "ioana",
    "joana", "carmit", "amira", "alva", "ellen", "daria", "karen",
    "moira", "tessa", "veena", "victoria", "allison", "ava", "susan",
}
NOVELTY_VOICES = {
    "bad news", "bahh", "bells", "boing", "bubbles", "cellos", "good news",
    "jester", "organ", "superstar", "trinoids", "whisper", "wobble", "zarvox",
}

LOCALE_LINE_RE = re.compile(r"^(.+?)\s{2,}([a-z]{2}_[A-Z0-9]{2,3})\s+#\s*(.*)$")


def discover_local_voices() -> list[dict[str, Any]]:
    """Return available local offline voices without downloading anything."""
    if platform.system() != "Darwin":
        return []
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
