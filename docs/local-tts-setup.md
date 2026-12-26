# Local TTS Setup Guide

> **Important:** OpenAI **Whisper** is a Speech-to-Text (STT) / transcription model, **not** a TTS engine. It is never used to synthesize narration.

## Built-In Zero-Install Local TTS (Active Today)

| OS | Engine | Status | Notes |
|---|---|---|---|
| **macOS** | `say` + `afconvert` | Ready immediately (54+ offline voices filtered cleanly) | Includes `Daniel` (`en_GB`), `Rishi` (`en_IN`), `Samantha` (`en_US`), `Lekha` (`hi_IN`), `Mónica` (`es_ES`), `Paulina` (`es_MX`) |
| **Windows 10/11** | PowerShell `System.Speech` (SAPI5) | Ready out-of-the-box | Uses installed Windows Speech voices (`Microsoft David`, `Microsoft Zira`, plus any added language packs) |
| **Linux** | `espeak-ng` | Install via `apt install espeak-ng` | Lightweight offline baseline |

## Optional Higher-Quality Neural TTS (Windows 8 GB RAM Friendly)

- **Piper TTS (ONNX):** ~60 MB per voice, very fast on CPU, English/Hindi/Spanish packs available.
- **Kokoro-82M:** ~330 MB model, expressive documentary narration quality (best on 8–16 GB RAM; install `espeak-ng` if required by the phonemizer).

## Mock TTS (CI & Tests)

Setting `TTS_PROVIDER=mock` generates valid silent PCM WAV files matching estimated scene durations so automated tests run fast without invoking OS speech binaries. Mock outputs are always flagged `is_mock=True`.

## Subtitle Synchronization

`LocalSubtitleProvider` reads real measured WAV durations to generate monotonically ordered `.srt` and `.vtt` files. When `subtitle_language != language`, it uses the active live `LLMProvider` for translation (and emits a clear warning if running in mock mode).
