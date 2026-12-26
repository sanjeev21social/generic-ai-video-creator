# Environment Configuration Guide

Copy `.env.example` to `.env`. Never commit `.env` or real API keys to Git.

## Core Zero-Cost Settings

| Variable | Default | Description |
|---|---|---|
| `ZERO_COST_MODE` | `true` | Blocks all paid provider calls globally |
| `ALLOW_PAID_PROVIDERS` | `false` | Secondary paid-provider lock |
| `PAID_PROVIDERS_ENABLED` | `false` | Master flag required alongside explicit UI approval |
| `DEFAULT_BUDGET_USD` | `0.00` | Default per-project budget |
| `MAX_BUDGET_USD` | `0.00` | Global ceiling if paid mode is ever unlocked |
| `REQUIRE_PAID_APPROVAL` | `true` | Requires recorded user approval per paid call |

## Local AI Runtime (8 GB RAM Defaults)

| Variable | Default | Description |
|---|---|---|
| `AI_PROVIDER` | `ollama` | `ollama` (real local AI) or `mock` (offline dev/testing) |
| `AI_MODEL` | `qwen2.5:1.5b` | Default lightweight CPU model (`qwen2.5:3b` optional) |
| `AI_BASE_URL` | `http://localhost:11434` | Local Ollama endpoint |
| `AI_CONTEXT_LENGTH` | `4096` | Bounded context to keep RAM under 8 GB |
| `AI_REQUEST_TIMEOUT_SECONDS` | `180` | Generous CPU timeout per generation call |
| `AI_MAX_RETRIES` | `2` | Bounded retry attempts for transient connection issues |

## Capability Providers

| Variable | Default | Options |
|---|---|---|
| `RESEARCH_PROVIDER` | `free_web` | `free_web`, `mock` |
| `IMAGE_PROVIDER` | `local_graphics` | `local_graphics`, `mock` (future: `comfyui`, `openai_image`) |
| `TTS_PROVIDER` | `local` | `local` (macOS `say` / Windows SAPI5 / `espeak-ng`), `mock` |
| `SUBTITLE_PROVIDER` | `local_align` | `local_align` |
| `MUSIC_PROVIDER` | `local_library` | `local_library` (local files or procedural CC0 ambient) |
| `VIDEO_PROVIDER` | `local_ffmpeg` | `local_ffmpeg`, `mock` |
| `VIDEO_QUALITY_PRESET` | `draft_720p_cpu` | `lightweight_480p`, `draft_720p_cpu`, `standard_1080p` |
