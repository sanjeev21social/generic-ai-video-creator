"""Cross-platform local offline TTS provider, mock provider, and disabled paid stub."""

import array
from pathlib import Path
import platform
import shutil
import subprocess
from typing import Any
import wave

from backend.providers.cost_guard import PaidProviderDisabledError
from backend.providers.interfaces import CostEstimate, ProviderHealth, TTSProvider, TTSResult
from backend.utils.voices import discover_local_voices


def read_wav_duration(path: Path) -> float:
    """Measure WAV duration in seconds using pure stdlib."""
    with wave.open(str(path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return round(frames / float(rate), 3) if rate > 0 else 0.0


def normalize_wav_peak(path: Path, target_peak: float = 0.88) -> None:
    """Peak-normalize a 16-bit PCM WAV file in place using pure Python stdlib."""
    try:
        with wave.open(str(path), "rb") as wf:
            params = wf.getparams()
            if params.sampwidth != 2:
                return
            raw = wf.readframes(params.nframes)
        samples = array.array("h")
        samples.frombytes(raw)
        if not samples:
            return
        max_amp = max(abs(s) for s in samples)
        if max_amp < 50:
            return
        scale = (32767.0 * target_peak) / float(max_amp)
        if 0.92 <= scale <= 1.08:
            return
        for i, val in enumerate(samples):
            scaled = int(val * scale)
            samples[i] = max(-32768, min(32767, scaled))
        with wave.open(str(path), "wb") as wf:
            wf.setparams(params)
            wf.writeframes(samples.tobytes())
    except (wave.Error, OSError):
        return


def concatenate_wavs(wav_paths: list[Path], output_path: Path, pause_sec: float = 0.25) -> float:
    """Concatenate compatible PCM WAV files sequentially with low RAM usage."""
    valid = [p for p in wav_paths if p.exists()]
    if not valid:
        raise ValueError("No valid WAV segments provided for concatenation.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(valid[0]), "rb") as first:
        params = first.getparams()
    silence_frames = b"\x00" * int(params.framerate * pause_sec) * params.nchannels * params.sampwidth
    total_frames = 0
    with wave.open(str(output_path), "wb") as out:
        out.setparams(params)
        for idx, p in enumerate(valid):
            with wave.open(str(p), "rb") as wf:
                if wf.getnchannels() != params.nchannels or wf.getsampwidth() != params.sampwidth or wf.getframerate() != params.framerate:
                    continue
                while True:
                    chunk = wf.readframes(16384)
                    if not chunk:
                        break
                    out.writeframes(chunk)
                    total_frames += len(chunk) // (params.nchannels * params.sampwidth)
            if idx < len(valid) - 1 and pause_sec > 0:
                out.writeframes(silence_frames)
                total_frames += int(params.framerate * pause_sec)
    return round(total_frames / float(params.framerate), 3) if params.framerate > 0 else 0.0


def _pick_macos_voice(requested_voice: str, language: str) -> str:
    voices = discover_local_voices()
    if requested_voice:
        for v in voices:
            if v["voice_id"].lower() == requested_voice.lower():
                return v["voice_id"]
    lang_low = language.strip().lower()
    preferred = {
        "english": ["Daniel", "Rishi", "Samantha", "Fred"],
        "hindi": ["Lekha"],
        "hinglish": ["Rishi", "Lekha"],
        "spanish": ["Mónica", "Paulina"],
        "french": ["Thomas", "Amélie"],
        "german": ["Anna"],
        "bengali": ["Piya"],
    }
    available_names = {v["voice_id"] for v in voices}
    for cand in preferred.get(lang_low, []):
        if cand in available_names:
            return cand
    prefix = lang_low[:2]
    for v in voices:
        if v["language"].lower().startswith(prefix):
            return v["voice_id"]
    return "Daniel" if "Daniel" in available_names else (voices[0]["voice_id"] if voices else "")


class LocalTTSProvider(TTSProvider):
    """Cross-platform offline TTS (macOS `say`, Windows SAPI5, Linux `espeak-ng`).

    Note: Never uses Whisper (STT) as a TTS engine.
    """

    provider_name = "local_tts"
    execution_mode = "local"
    requires_api_key = False

    def __init__(self, sample_rate: int = 22050) -> None:
        self.sample_rate = sample_rate
        self.system = platform.system()

    def list_voices(self, language: str | None = None) -> list[dict[str, Any]]:
        if self.system in {"Darwin", "Windows"}:
            voices = discover_local_voices()
            if language:
                prefix = language.strip().lower()[:2]
                filtered = [v for v in voices if v["language"].lower().startswith(prefix)]
                return filtered or voices
            return voices
        return []

    def health_check(self) -> ProviderHealth:
        if self.system == "Darwin" and shutil.which("say"):
            voices = discover_local_voices()
            return ProviderHealth(
                provider_name=self.provider_name,
                capability=self.capability,
                execution_mode=self.execution_mode,
                available=True,
                model_available=True,
                message=f"macOS built-in `say` TTS ready ({len(voices)} offline voices).",
                details={"engine": "macos_say", "voice_count": len(voices)},
            )
        if self.system == "Windows" and shutil.which("powershell"):
            return ProviderHealth(
                provider_name=self.provider_name,
                capability=self.capability,
                execution_mode=self.execution_mode,
                available=True,
                model_available=True,
                message="Windows SAPI5 SpeechSynthesizer available offline (Piper/Kokoro optional).",
                details={"engine": "windows_sapi5"},
            )
        if shutil.which("espeak-ng"):
            return ProviderHealth(
                provider_name=self.provider_name,
                capability=self.capability,
                execution_mode=self.execution_mode,
                available=True,
                model_available=True,
                message="espeak-ng offline TTS available.",
                details={"engine": "espeak-ng"},
            )
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=False,
            model_available=False,
            message="No system TTS binary found. Install Piper/Kokoro or use TTS_PROVIDER=mock.",
        )

    def synthesize(
        self,
        text: str,
        output_path: Path,
        language: str = "English",
        voice_id: str = "",
        accent: str = "",
        expected_duration_sec: float | None = None,
    ) -> TTSResult:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        clean_text = text.strip() or " "

        if self.system == "Darwin" and shutil.which("say"):
            chosen_voice = _pick_macos_voice(voice_id, language)
            tmp_aiff = output_path.with_suffix(".tmp.aiff")
            cmd = ["say", "-o", str(tmp_aiff)]
            if chosen_voice:
                cmd.extend(["-v", chosen_voice])
            cmd.append(clean_text)
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=180)
            try:
                if shutil.which("afconvert"):
                    subprocess.run(
                        [
                            "afconvert",
                            "-f",
                            "WAVE",
                            "-d",
                            f"LEI16@{self.sample_rate}",
                            "-c",
                            "1",
                            str(tmp_aiff),
                            str(output_path),
                        ],
                        check=True,
                        capture_output=True,
                        timeout=60,
                    )
                elif shutil.which("ffmpeg"):
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", str(tmp_aiff),
                            "-ar", str(self.sample_rate), "-ac", "1",
                            str(output_path),
                        ],
                        check=True,
                        capture_output=True,
                        timeout=60,
                    )
                else:
                    raise RuntimeError("Neither `afconvert` nor `ffmpeg` available to convert AIFF to WAV.")
            finally:
                tmp_aiff.unlink(missing_ok=True)
            normalize_wav_peak(output_path)
            duration = read_wav_duration(output_path)
            if duration < 0.1:
                raise RuntimeError(
                    "macOS `say` produced an empty audio file (speech service may be restricted or voice unavailable). "
                    "Use TTS_PROVIDER=mock for offline CI testing or run outside restricted environments."
                )
            return TTSResult(
                file_path=output_path,
                duration_sec=duration,
                sample_rate=self.sample_rate,
                provider_name="macos_say",
                voice_id=chosen_voice or "system-default",
                language=language,
                is_mock=False,
            )

        if self.system == "Windows" and shutil.which("powershell"):
            # Write text to a UTF-8 temp file so quotes, newlines, and non-ASCII text never break PowerShell
            text_file = output_path.with_suffix(".tmp.txt")
            text_file.write_text(clean_text, encoding="utf-8")
            safe_txt = str(text_file.resolve()).replace("'", "''")
            safe_out = str(output_path.resolve()).replace("'", "''")
            safe_voice = voice_id.replace("'", "''")
            ps = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                + (
                    f"try {{ $s.SelectVoice('{safe_voice}') }} catch {{ Write-Warning 'Voice not found, using default' }}; "
                    if safe_voice
                    else ""
                )
                + f"$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo("
                f"{self.sample_rate}, "
                "[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, "
                "[System.Speech.AudioFormat.AudioChannel]::Mono); "
                f"$s.SetOutputToWaveFile('{safe_out}', $fmt); "
                f"$t = [System.IO.File]::ReadAllText('{safe_txt}', [System.Text.Encoding]::UTF8); "
                "$s.Speak($t); "
                "$s.SetOutputToNull(); "
                "$s.Dispose();"
            )
            try:
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
            finally:
                text_file.unlink(missing_ok=True)
            normalize_wav_peak(output_path)
            duration = read_wav_duration(output_path)
            if duration < 0.1:
                raise RuntimeError(
                    "Windows SAPI5 produced an empty audio file. Check installed Windows Speech voices "
                    "in Settings -> Time & Language -> Speech, or use TTS_PROVIDER=mock."
                )
            return TTSResult(
                file_path=output_path,
                duration_sec=duration,
                sample_rate=self.sample_rate,
                provider_name="windows_sapi5",
                voice_id=voice_id or "windows-default",
                language=language,
                is_mock=False,
            )

        if shutil.which("espeak-ng"):
            subprocess.run(
                ["espeak-ng", "-w", str(output_path), clean_text],
                check=True,
                timeout=120,
            )
            normalize_wav_peak(output_path)
            return TTSResult(
                file_path=output_path,
                duration_sec=read_wav_duration(output_path),
                sample_rate=self.sample_rate,
                provider_name="espeak-ng",
                voice_id=voice_id or "default",
                language=language,
                is_mock=False,
            )

        raise RuntimeError(
            "No local TTS engine available on this system. Install Piper/Kokoro/espeak-ng or use MockTTSProvider."
        )


class MockTTSProvider(TTSProvider):
    """Generates valid silent PCM WAV files matching estimated narration duration for tests."""

    provider_name = "mock"
    execution_mode = "mock"
    requires_api_key = False

    def __init__(self, sample_rate: int = 22050) -> None:
        self.sample_rate = sample_rate

    def list_voices(self, language: str | None = None) -> list[dict[str, Any]]:
        return [
            {
                "provider": "mock",
                "voice_id": "mock-male",
                "display_name": "Mock Male Voice",
                "language": language or "en",
                "accent": "neutral",
                "gender": "male",
            }
        ]

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            model_available=True,
            message="MockTTSProvider ready (writes silent PCM WAV for CI testing).",
            details={"is_mock": True},
        )

    def synthesize(
        self,
        text: str,
        output_path: Path,
        language: str = "English",
        voice_id: str = "",
        accent: str = "",
        expected_duration_sec: float | None = None,
    ) -> TTSResult:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        words = max(1, len(text.split()))
        dur = expected_duration_sec if expected_duration_sec and expected_duration_sec > 0 else max(1.0, words / 2.3)
        # Cap synthetic CI silence to 5s only when caller does not specify expected duration
        n_frames = int(self.sample_rate * min(dur, 600.0))
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            chunk = b"\x00\x00" * 4096
            remaining = n_frames
            while remaining > 0:
                take = min(4096, remaining)
                wf.writeframes(chunk[: take * 2])
                remaining -= take
        return TTSResult(
            file_path=output_path,
            duration_sec=read_wav_duration(output_path),
            sample_rate=self.sample_rate,
            provider_name=self.provider_name,
            voice_id=voice_id or "mock-male",
            language=language,
            is_mock=True,
        )


class ElevenLabsTTSProvider(TTSProvider):
    """Disabled future paid TTS adapter stub."""

    provider_name = "elevenlabs"
    execution_mode = "paid"
    requires_api_key = True

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=False,
            model_available=False,
            message="ElevenLabs TTS is disabled by default in Zero-Cost Mode.",
        )

    def estimate_cost(self, units: float = 1.0, model_name: str = "") -> CostEstimate:
        return CostEstimate(
            provider_name=self.provider_name,
            model_name=model_name or "eleven_multilingual_v2",
            execution_mode="paid",
            estimated_usd=round(units * 0.0003, 4),
            units=units,
            unit_label="chars",
        )

    def list_voices(self, language: str | None = None) -> list[dict[str, Any]]:
        return []

    def synthesize(self, *args: Any, **kwargs: Any) -> TTSResult:
        raise PaidProviderDisabledError("ElevenLabs TTS is disabled in zero-cost MVP mode.")
