"""Optional free neural TTS provider using `edge-tts` (zero API key, $0.00 cost).

Produces natural documentary-grade voices in English, Hindi, Hinglish, Spanish, French,
German, and many other languages, then converts to 22050 Hz mono PCM WAV via FFmpeg.
"""

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from backend.config import get_settings
from backend.providers.interfaces import ProviderHealth, TTSProvider, TTSResult
from backend.providers.tts import normalize_wav_peak, read_wav_duration

_DEFAULT_VOICES: dict[str, str] = {
    "english": "en-US-AndrewNeural",
    "hindi": "hi-IN-MadhurNeural",
    "hinglish": "en-IN-PrabhatNeural",
    "marathi": "mr-IN-ManoharNeural",
    "gujarati": "gu-IN-NiranjanNeural",
    "punjabi": "pa-IN-OjasNeural",
    "urdu": "ur-PK-AsadNeural",
    "kannada": "kn-IN-GaganNeural",
    "malayalam": "ml-IN-MidhunNeural",
    "spanish": "es-ES-AlvaroNeural",
    "french": "fr-FR-HenriNeural",
    "german": "de-DE-ConradNeural",
    "italian": "it-IT-DiegoNeural",
    "russian": "ru-RU-DmitryNeural",
    "bengali": "bn-IN-BashkarNeural",
    "tamil": "ta-IN-ValluvarNeural",
    "telugu": "te-IN-MohanNeural",
    "portuguese": "pt-BR-AntonioNeural",
    "arabic": "ar-SA-HamedNeural",
    "japanese": "ja-JP-KeitaNeural",
    "korean": "ko-KR-InJoonNeural",
    "chinese": "zh-CN-YunxiNeural",
    "mandarin": "zh-CN-YunxiNeural",
}


class EdgeTTSProvider(TTSProvider):
    """Free Microsoft Edge neural TTS adapter (optional; requires `pip install edge-tts` + FFmpeg)."""

    provider_name = "edge_tts"
    execution_mode = "free_remote"
    requires_api_key = False

    def __init__(self, sample_rate: int = 22050) -> None:
        self.sample_rate = sample_rate
        self.ffmpeg = get_settings().ffmpeg_binary

    def _is_installed(self) -> bool:
        return importlib.util.find_spec("edge_tts") is not None

    def _has_ffmpeg(self) -> bool:
        return bool(shutil.which(self.ffmpeg))

    def list_voices(self, language: str | None = None) -> list[dict[str, Any]]:
        items = [
            {
                "provider": self.provider_name,
                "voice_id": vid,
                "display_name": f"{lang.title()} ({vid})",
                "language": lang,
                "accent": vid.split("-")[1] if "-" in vid else "",
                "gender": "male",
            }
            for lang, vid in _DEFAULT_VOICES.items()
        ]
        if language:
            low = language.strip().lower()
            filtered = [v for v in items if v["language"] == low or low.startswith(v["language"][:2])]
            return filtered or items
        return items

    def health_check(self) -> ProviderHealth:
        pkg_ok = self._is_installed()
        ff_ok = self._has_ffmpeg()
        ok = pkg_ok and ff_ok
        if ok:
            msg = "Edge TTS (free neural voices) ready."
        elif not pkg_ok:
            msg = "edge-tts not installed (optional). Install with `.venv\\Scripts\\pip.exe install edge-tts`."
        else:
            msg = "FFmpeg not found (required to convert Edge TTS MP3 output to WAV)."
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=ok,
            model_available=ok,
            message=msg,
            details={"edge_tts_installed": pkg_ok, "ffmpeg_found": ff_ok},
        )

    def _pick_voice(self, language: str, requested_voice: str) -> str:
        low = (language or "english").strip().lower()
        default_for_lang = _DEFAULT_VOICES.get(low, _DEFAULT_VOICES["english"])
        # Only honor explicit Neural voice if it matches the selected language prefix
        # (prevents an English voice saved on a project from speaking Hindi/Spanish/etc.)
        if requested_voice and "Neural" in requested_voice:
            target_prefix = default_for_lang.split("-")[0].lower()
            if requested_voice.lower().startswith(target_prefix + "-"):
                return requested_voice
        return default_for_lang

    def synthesize(
        self,
        text: str,
        output_path: Path,
        language: str = "English",
        voice_id: str = "",
        accent: str = "",
        expected_duration_sec: float | None = None,
    ) -> TTSResult:
        if not self._is_installed():
            raise RuntimeError(
                "edge-tts is not installed. Run `.venv\\Scripts\\pip.exe install edge-tts` "
                "or switch TTS provider to `local` (OS voices)."
            )
        if not self._has_ffmpeg():
            raise RuntimeError(
                "FFmpeg is required to convert Edge TTS audio to WAV. Install with `winget install Gyan.FFmpeg`."
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        chosen_voice = self._pick_voice(language, voice_id)
        tmp_mp3 = output_path.with_suffix(".edge.tmp.mp3")
        tmp_txt = output_path.with_suffix(".edge.tmp.txt")
        tmp_txt.write_text((text or " ").strip(), encoding="utf-8")

        try:
            # Invoke via CLI module so quotes/Unicode/async loops behave identically on Windows & macOS
            res = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "edge_tts",
                    "--voice",
                    chosen_voice,
                    "--file",
                    str(tmp_txt),
                    "--write-media",
                    str(tmp_mp3),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=180,
                env={**os.environ, "PYTHONUTF8": "1"},
            )
            if res.returncode != 0 or not tmp_mp3.exists() or tmp_mp3.stat().st_size == 0:
                detail = (res.stderr or res.stdout or "").strip()[:240]
                raise RuntimeError(f"edge-tts synthesis failed: {detail or res.returncode}")

            conv = subprocess.run(
                [
                    self.ffmpeg, "-y", "-i", str(tmp_mp3),
                    "-ar", str(self.sample_rate), "-ac", "1", "-c:a", "pcm_s16le",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            if conv.returncode != 0 or not output_path.exists():
                raise RuntimeError(f"FFmpeg MP3->WAV conversion failed: {(conv.stderr or '')[:240]}")
        finally:
            tmp_mp3.unlink(missing_ok=True)
            tmp_txt.unlink(missing_ok=True)

        normalize_wav_peak(output_path)
        duration = read_wav_duration(output_path)
        if duration < 0.1:
            raise RuntimeError("Edge TTS produced an empty WAV file.")

        return TTSResult(
            file_path=output_path,
            duration_sec=duration,
            sample_rate=self.sample_rate,
            provider_name=self.provider_name,
            voice_id=chosen_voice,
            language=language,
            is_mock=False,
        )
