"""Pure-Python CC0 procedural cinematic SFX generator (zero downloads, zero extra packages).

Synthesizes movie-style sound effects saved as 22050 Hz mono 16-bit PCM WAV:
- whoosh.wav : smooth sweeping transition swoosh synced to scene/shot cuts
- impact.wav : deep cinematic sub-bass boom for cold-open hooks & big reveals
- riser.wav  : subtle tension swell building into major sections
- pop.wav    : crisp soft chime/tick when callouts or stats appear
"""

import array
import math
from pathlib import Path
import random
import wave

SAMPLE_RATE = 22050


def _write_wav(path: Path, samples: list[float], peak: float = 0.72) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    max_amp = max((abs(s) for s in samples), default=1.0) or 1.0
    scale = (32767.0 * peak) / max_amp
    buf = array.array("h", (max(-32768, min(32767, int(s * scale))) for s in samples))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(buf.tobytes())
    return path


def generate_whoosh(path: Path, duration_sec: float = 0.55) -> Path:
    """Filtered-noise cinematic transition whoosh."""
    rng = random.Random(101)
    n = int(SAMPLE_RATE * duration_sec)
    out: list[float] = []
    lp = 0.0
    hp = 0.0
    prev_x = 0.0
    for i in range(n):
        u = i / max(1, n - 1)
        # Smooth bell envelope
        env = math.sin(math.pi * u) ** 1.6
        # Sweep filter cutoff low -> high -> low for authentic air-rush swoosh
        alpha_lp = 0.04 + 0.34 * math.sin(math.pi * u)
        x = rng.uniform(-1.0, 1.0)
        lp = lp + alpha_lp * (x - lp)
        hp = 0.92 * (hp + lp - prev_x)
        prev_x = lp
        # Add subtle low air tone
        tone = 0.14 * math.sin(2.0 * math.pi * (95.0 + 180.0 * u) * (i / SAMPLE_RATE))
        out.append((hp * 1.4 + tone) * env)
    return _write_wav(path, out, peak=0.45)


def generate_impact(path: Path, duration_sec: float = 1.4) -> Path:
    """Deep theatrical sub-bass boom for opening hooks & dramatic reveals."""
    rng = random.Random(202)
    n = int(SAMPLE_RATE * duration_sec)
    out: list[float] = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        # Pitch drops smoothly from 115 Hz -> 34 Hz for authentic cinema braam/thud
        freq = 34.0 + 81.0 * math.exp(-t * 6.5)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = (1.0 - math.exp(-t * 140.0)) * math.exp(-t * 2.4)
        sub = math.sin(phase) + 0.25 * math.sin(phase * 0.5)
        punch = 0.32 * rng.uniform(-1.0, 1.0) * math.exp(-t * 35.0)
        out.append((sub + punch) * env)
    return _write_wav(path, out, peak=0.68)


def generate_riser(path: Path, duration_sec: float = 1.8) -> Path:
    """Subtle upward tension swell before scene transitions or key facts."""
    rng = random.Random(303)
    n = int(SAMPLE_RATE * duration_sec)
    out: list[float] = []
    phase = 0.0
    lp = 0.0
    for i in range(n):
        u = i / max(1, n - 1)
        freq = 120.0 + (460.0 * (u ** 2.1))
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = (u ** 2.2) * (1.0 - max(0.0, (u - 0.94) / 0.06))
        noise = rng.uniform(-1.0, 1.0)
        lp = lp + (0.03 + 0.3 * u) * (noise - lp)
        out.append((0.55 * math.sin(phase) + 0.45 * lp) * env)
    return _write_wav(path, out, peak=0.38)


def generate_pop(path: Path, duration_sec: float = 0.16) -> Path:
    """Crisp soft chime/pop synced to stat callouts and text reveals."""
    n = int(SAMPLE_RATE * duration_sec)
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 520.0 + 360.0 * math.exp(-t * 24.0)
        env = (1.0 - math.exp(-t * 220.0)) * math.exp(-t * 24.0)
        out.append(math.sin(2.0 * math.pi * freq * t) * env)
    return _write_wav(path, out, peak=0.32)


def ensure_sfx_pack(sfx_dir: Path) -> dict[str, Path]:
    """Generate (or reuse cached) CC0 cinematic SFX pack inside `sfx_dir`."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "whoosh": sfx_dir / "whoosh.wav",
        "impact": sfx_dir / "impact.wav",
        "riser": sfx_dir / "riser.wav",
        "pop": sfx_dir / "pop.wav",
    }
    if not files["whoosh"].exists():
        generate_whoosh(files["whoosh"])
    if not files["impact"].exists():
        generate_impact(files["impact"])
    if not files["riser"].exists():
        generate_riser(files["riser"])
    if not files["pop"].exists():
        generate_pop(files["pop"])
    return files
