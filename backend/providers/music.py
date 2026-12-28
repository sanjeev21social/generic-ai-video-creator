"""Copyright-safe local music library plus evolving mood-aware procedural CC0 ambient pad generator."""

import array
import math
from pathlib import Path
from typing import Any
import wave

from backend.config import get_settings
from backend.providers.interfaces import MusicProvider, ProviderHealth

_MOOD_PROGRESSIONS: dict[str, list[tuple[float, ...]]] = {
    # Cosmic / Space (D minor -> Bb major -> F major -> C major)
    "cosmic": [
        (146.83, 220.00, 261.63, 329.63),
        (116.54, 174.61, 220.00, 293.66),
        (174.61, 220.00, 261.63, 329.63),
        (130.81, 196.00, 246.94, 293.66),
    ],
    # Cinematic / History (A minor -> F major -> C major -> G major)
    "cinematic": [
        (110.00, 164.81, 220.00, 261.63),
        (174.61, 220.00, 261.63, 349.23),
        (130.81, 196.00, 261.63, 329.63),
        (196.00, 246.94, 293.66, 392.00),
    ],
    # Tech / Business (E minor -> C major -> D major -> B minor)
    "tech": [
        (164.81, 246.94, 329.63, 392.00),
        (130.81, 196.00, 261.63, 329.63),
        (146.83, 220.00, 293.66, 369.99),
        (123.47, 185.00, 246.94, 293.66),
    ],
    # Calm / Nature / Health (C major 9 -> A minor 7 -> F major 7 -> G6)
    "calm": [
        (130.81, 196.00, 246.94, 293.66),
        (110.00, 164.81, 196.00, 261.63),
        (174.61, 220.00, 261.63, 329.63),
        (196.00, 246.94, 293.66, 329.63),
    ],
    "ambient": [
        (110.00, 164.81, 220.00, 261.63),
        (146.83, 220.00, 261.63, 329.63),
        (130.81, 196.00, 261.63, 329.63),
        (174.61, 220.00, 261.63, 329.63),
    ],
}


class LocalMusicLibraryProvider(MusicProvider):
    """Provides verified local tracks or synthesizes an evolving CC0 ambient bed locally."""

    provider_name = "local_library"
    execution_mode = "local"
    requires_api_key = False

    def __init__(self, music_dir: str | None = None) -> None:
        self.music_dir = Path(music_dir or get_settings().local_music_dir)

    def list_tracks(self) -> list[dict[str, Any]]:
        if not self.music_dir.exists():
            return []
        tracks = []
        for path in sorted(self.music_dir.iterdir()):
            if path.suffix.lower() in {".wav", ".mp3", ".m4a", ".ogg"} and path.is_file():
                tracks.append(
                    {
                        "track_id": path.name,
                        "file_path": str(path),
                        "license": "Local user-provided copyright-safe asset",
                    }
                )
        return tracks

    def health_check(self) -> ProviderHealth:
        tracks = self.list_tracks()
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            model_available=True,
            message=(
                f"Local music library ready ({len(tracks)} track(s); evolving CC0 ambient fallback enabled)."
            ),
            details={"track_count": len(tracks), "music_dir": str(self.music_dir)},
        )

    def ensure_background_track(
        self,
        output_path: Path,
        duration_sec: float,
        track_id: str | None = None,
        mood: str = "ambient",
    ) -> dict[str, Any]:
        # Use user-selected local track if present
        if track_id:
            candidate = self.music_dir / Path(track_id).name
            if candidate.exists() and candidate.is_file():
                return {
                    "file_path": str(candidate),
                    "source": f"Local music file ({candidate.name})",
                    "license": "User-supplied copyright-safe local track",
                    "synthesized": False,
                }

        # Synthesize a seamless evolving 4-chord documentary pad (max 24s; FFmpeg loops smoothly)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sample_rate = 22050
        dur = max(2.0, min(duration_sec, 24.0))
        chords = _MOOD_PROGRESSIONS.get(mood.lower(), _MOOD_PROGRESSIONS["ambient"])
        chord_dur = dur / len(chords)
        crossfade = min(1.2, chord_dur * 0.25)
        chunk_size = 4096
        total_frames = int(sample_rate * dur)

        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            idx = 0
            while idx < total_frames:
                take = min(chunk_size, total_frames - idx)
                buf = array.array("h")
                for j in range(take):
                    t = (idx + j) / sample_rate
                    c_pos = t / chord_dur
                    c_idx = int(c_pos) % len(chords)
                    local_t = t - int(c_pos) * chord_dur
                    chord = chords[c_idx]
                    next_chord = chords[(c_idx + 1) % len(chords)]

                    # Warm fundamental + subtle soft fifth shimmer
                    pad = (
                        sum(math.sin(2.0 * math.pi * f * t) for f in chord) / len(chord)
                        + 0.16 * math.sin(2.0 * math.pi * (chord[0] * 0.5) * t)
                    )
                    if local_t > chord_dur - crossfade:
                        blend = (local_t - (chord_dur - crossfade)) / crossfade
                        pad_next = (
                            sum(math.sin(2.0 * math.pi * f * t) for f in next_chord) / len(next_chord)
                            + 0.16 * math.sin(2.0 * math.pi * (next_chord[0] * 0.5) * t)
                        )
                        pad = pad * (1.0 - blend) + pad_next * blend

                    # Gentle rhythmic breathing pulse so the soundtrack feels alive
                    pulse = 0.78 + 0.22 * math.sin(2.0 * math.pi * 0.18 * t)
                    env = 1.0
                    if t < 0.8:
                        env = t / 0.8
                    elif t > dur - 0.8:
                        env = max(0.0, (dur - t) / 0.8)
                    # Subtle warm pulse harmonic for modern documentary momentum
                    if mood.lower() in {"tech", "cinematic", "cosmic"}:
                        beat_env = math.pow(max(0.0, math.sin(2.0 * math.pi * 0.5 * t)), 6)
                        sub = 0.12 * beat_env * math.sin(2.0 * math.pi * (chord[0] * 0.5) * t)
                    else:
                        sub = 0.0
                    val = int((pad * pulse + sub) * env * 0.16 * 32767)
                    buf.append(max(-32768, min(32767, val)))
                wf.writeframes(buf.tobytes())
                idx += take

        return {
            "file_path": str(output_path),
            "source": f"Procedural Evolving CC0 Bed ({mood})",
            "license": "Original / CC0 (Synthesized Locally)",
            "synthesized": True,
        }
