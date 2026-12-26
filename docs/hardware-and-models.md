# Hardware Inspection & Local Model Recommendations

> **Inspected on:** macOS 27.2.1 (Build `26B131`, Darwin 27.2.0, `arm64`)
> **Workspace:** `/Users/B0265917/Downloads/generic-ai-video-creator` (empty at inspection time; not yet a Git repository)
> **Rule Followed:** No models, large assets, or packages were downloaded during Phase 1.

---

## 1. Verified Machine Hardware

| Component | Detected Value | Notes |
|---|---|---|
| Model ID | `Mac14,7` (`J493`) | Apple Silicon laptop (13-inch MacBook Pro M2 class) |
| Processor | **Apple M2** (`arm64`) | 8 CPU cores (4 performance + 4 efficiency) |
| GPU / Accelerator | Apple Silicon Integrated GPU (Metal / MPS) | Exact GPU core count not exposed by sandboxed `system_profiler` (standard M2 `Mac14,7` ships with 10 cores) |
| Total RAM | **16 GB** unified memory (`17,179,869,184` bytes; `16.58 GB` usable) | Shared between CPU, GPU/MPS, OS, and browser/IDE |
| Storage | `460 GiB` total · **265 GiB available** (`38%` used on `/System/Volumes/Data`) | Comfortable headroom for local models and generated videos |

---

## 2. Installed Software Inventory

| Tool | Status | Version / Path | Notes |
|---|---|---|---|
| Python | Installed | `3.12.7` (`/Library/Frameworks/Python.framework/Versions/3.12/bin/python3`) | Homebrew `python@3.12` and `python@3.14` also present; use a project-local `.venv` on 3.12 |
| pip | Installed | `24.2` | Pre-installed global packages include `langgraph 1.2.18`, `langchain 1.4.7`, `langchain-core 1.7.1`, `pydantic 2.14.1`, `httpx 0.28.1`, `requests 2.34.2`, `python-dotenv 1.2.4`, `PyYAML 6.0.3`, `tenacity 9.2.1` |
| Node.js / npm | Installed | `v26.7.0` / `12.0.2` (`/opt/homebrew/bin/node`) | Homebrew `node@24` also installed; no `pnpm`/`yarn`/`bun` |
| Homebrew | Installed | `7.0.16` (`/opt/homebrew/bin/brew`) | Includes native libs: `cairo`, `freetype`, `harfbuzz`, `fontconfig`, `libpng`, `libtiff`, `jpeg-turbo`, `giflib`, `webp`, `pixman`, `sqlite` |
| Git | Installed | `2.54.0` (Apple Git-157) | Ready for `git init` |
| macOS `say` TTS | Installed | **68 voices** offline | Includes `en_US`, `en_GB` (`Daniel`), `en_IN` (`Rishi`), `hi_IN` (`Lekha`), `bn_IN`, `ta_IN`, `te_IN`, `kn_IN`, `es_ES` (`Mónica`), `es_MX` (`Paulina`), `fr_FR`, `de_DE`, `ja_JP`, `ko_KR`, `zh_CN`, `ar_001` |
| **FFmpeg / ffprobe** | **Missing** | Not in PATH, `/opt/homebrew/bin`, or `brew list` | **Required before Phase 7** (video rendering, audio normalization, probing) |
| **Ollama** | **Missing** | Not in PATH, `/Applications`, or `~/.ollama` | **Required before Phase 3** (local zero-cost LLM) |
| **Neural local TTS** (`piper` / `kokoro` / `espeak-ng`) | **Missing** | Not installed | Optional upgrade over macOS `say` in Phase 6 |
| `uv` / `docker` / `cargo` / `tesseract` | Missing | Not installed | Not required for MVP |
| ComfyUI | Missing | Not installed | Optional only; heavy on 16 GB unified memory |

### Dependencies Missing for Phase 2+ (Install Commands — Do NOT Run Without Approval)

| Phase | Tool / Package | Install Command | Approx. Size |
|---|---|---|---|
| Phase 2 | Python backend deps in `.venv` (`fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `langgraph`, `pydantic`, `pillow`, `matplotlib`, `cairosvg`, `pytest`, etc.) | `pip install -r backend/requirements.txt` | ~250-400 MB |
| Phase 2 | React frontend deps (`react`, `vite`, `typescript`, Tailwind/UI) | `npm install` in `frontend/` | ~200 MB |
| Phase 3 | **Ollama** | `brew install ollama` (or official macOS `.dmg`) | ~150-300 MB app |
| Phase 3 | Primary local LLM (see below) | `ollama pull qwen2.5:7b-instruct` | ~4.7 GB |
| Phase 6 | `espeak-ng` (if using Kokoro) + Kokoro or Piper | `brew install espeak-ng` + Python pkg/voice model | ~100-400 MB |
| Phase 7 | **FFmpeg** | `brew install ffmpeg` | ~150-250 MB |

---

## 3. Memory Budget on 16 GB Apple M2

Because Apple Silicon shares 16 GB between macOS, the browser/UI, Python backend, LLM inference, TTS, and FFmpeg encoding, **sequential execution** (not keeping all heavy models resident simultaneously) is essential:

| Workload | Approx. RAM |
|---|---|
| macOS + IDE + browser dashboard | ~4.5 - 6.0 GB |
| Python FastAPI + LangGraph + SQLite | ~0.3 - 0.5 GB |
| `qwen2.5:7b-instruct` (Q4_K_M in Ollama) | ~5.0 - 5.5 GB |
| Kokoro-82M or Piper ONNX (during Phase 6 only) | ~0.3 - 0.8 GB |
| FFmpeg 1080p H.264 encode (during Phase 7 only) | ~0.5 - 1.5 GB |

**Recommendation:** Unload or let Ollama auto-idle (`OLLAMA_KEEP_ALIVE`) before launching heavy FFmpeg/neural TTS tasks if memory pressure rises. Avoid 14B+ LLMs or SDXL/ComfyUI video diffusion as MVP defaults on 16 GB RAM.

---

## 4. Recommended Local LLM (Ollama)

| Option | Model Tag | Disk Size | RAM Use | Multilingual Quality | Recommendation |
|---|---|---|---|---|---|
| **Primary (Recommended)** | `qwen2.5:7b-instruct` | ~4.7 GB | ~5.5 GB | Strong English, Hindi, Spanish, French, CJK, and good Hinglish; reliable structured JSON | **Best balance for 16 GB M2** |
| Lightweight Fallback | `qwen2.5:3b` or `llama3.2:3b` | ~1.9 - 2.0 GB | ~2.5 - 3.0 GB | Decent English; weaker nuanced Hindi/long scripts | Fast draft testing or low-RAM mode |
| Higher Quality (Tight) | `gemma2:9b` or `qwen2.5:14b` | ~5.5 - 9.0 GB | ~7 - 11 GB | Higher prose quality | Optional; `14b` risks swap pressure on 16 GB RAM |

> **Action required later (Phase 3):** Do not pull any model until the user approves the exact model tag and download size.

---

## 5. Local TTS Evaluation (Free & Offline)

> **Important:** OpenAI **Whisper** is a Speech-to-Text (STT) / transcription engine, **not** a TTS engine. It will never be used to generate narration. (Optional `faster-whisper` could only be considered later for verifying audio/subtitle alignment.)

| TTS Option | Download Size | Voice Quality | Language Support | Notes |
|---|---|---|---|---|
| **macOS `say`** (Already installed) | **0 MB** | Basic / somewhat robotic | 68 voices offline incl. `en_US`, `en_GB` (`Daniel`), `en_IN` (`Rishi`), `hi_IN` (`Lekha`), `es_ES` (`Mónica`), `es_MX` (`Paulina`), `bn_IN`, `ta_IN`, `te_IN`, `kn_IN` | Zero-install baseline for dev/CI tests and immediate fallback. For the Phase 8 demo ("male English voice"), `Daniel` (`en_GB`) or `Rishi` (`en_IN`) or `Ralph`/`Fred` (`en_US`) are already present. |
| **Kokoro-82M** (`kokoro` / `kokoro-onnx`) | ~330 MB model (+ `espeak-ng`) | Natural, expressive neural narration | Strong English (`en-US`, `en-GB`, male & female), good Spanish, Hindi, French, Japanese, Chinese, Portuguese, Italian *(verify exact voice pack & `espeak-ng` behavior in Phase 6)* | **Recommended primary neural TTS** for 16 GB M2 — fast on CPU/MPS and significantly better than `say`. |
| **Piper TTS** (ONNX) | ~60 MB per voice | Good, clean, very fast | English (`en_US`, `en_GB`), Hindi (`hi_IN`), Spanish, many others depending on downloaded voice | Strong lightweight fallback; predictable local CPU performance. |

**Hinglish note:** Most open-source TTS models handle either pure English or Devanagari Hindi cleanly, while mixed Roman-script Hinglish can be mispronounced. During Phase 6, we will document whether Romanized Hinglish should be rendered via an `en_IN` voice or transliterated into Devanagari/phonetic guidance for `hi_IN` TTS.

---

## 6. Visuals, Motion Graphics & Music Strategy (Zero-Cost)

Since no paid image/video API is used and 16 GB M2 is tight for local video diffusion:

- **Programmatic Animated Visuals (MVP Core):**
  - SVG vector illustrations & clean educational diagrams (`svgwrite` / Jinja SVG templates -> rasterized via Cairo/Playwright/Pillow; note Homebrew `cairo`, `freetype`, and `harfbuzz` are already installed).
  - Matplotlib / Pillow charts, timelines, physics schematics, comparison tables, and infographics.
  - Multi-layer compositing with parallax backgrounds, glow/starfield/particle generators (NumPy/Pillow), callout badges, and animated lower-thirds.
  - FFmpeg motion effects: smooth Ken Burns zoom/pan (`zoompan`), `xfade` transitions, fade-in/out, subtle grain/vignette, dynamic progress bar, animated title cards, and crisp subtitles.
  - Optional legally reusable public-domain/CC assets (e.g., NASA Image & Video Library for Space/Science, Wikimedia Commons) — always recording URL, author, and license in `MediaAsset` and `metadata/licenses.json`.
- **Background Music:**
  - User-supplied or verified CC0 / royalty-free local tracks inside `./assets/music/` with metadata and license record.
  - Can be disabled per project. Audio ducking via FFmpeg `sidechaincompress` or volume envelope.
- **Optional Future ComfyUI:**
  - Can be wired into `ImageGenerationProvider` later, but disabled by default because SD/Flux models consume 6-20+ GB disk and heavy RAM/time on Apple M2 16 GB.

---

## 7. Minimum vs. Recommended Hardware Requirements

| Tier | CPU | RAM | Free Disk | OS Support | Expected Experience |
|---|---|---|---|---|---|
| **Minimum** | 4-core x86_64 or Apple M1 | 8 GB | 15 GB | macOS 13+, Linux (Ubuntu 22.04+), Windows 10/11 | 3B local LLM + `say`/Piper + FFmpeg; slower generation; shorter videos (2-5 min) |
| **Recommended (This Mac)** | 8-core Apple M2 / modern 8-core x86 | 16 GB | 40+ GB | macOS 14+, Linux, Windows | 7B local LLM (`qwen2.5:7b-instruct`) + Kokoro-82M + 1080p FFmpeg motion graphics |
| **Comfortable / Fast** | M2/M3/M4 Pro/Max or RTX 3060+ (12 GB VRAM) | 32 GB+ | 100+ GB | macOS, Linux, Windows | 14B+ LLMs, faster batch chapters, optional local ComfyUI |

---

## 8. Honest Limitations of the Zero-Cost Local Stack

1. **Not Generative AI Video:** Local SVG/diagrams/charts + Ken Burns + FFmpeg motion graphics produce crisp educational documentaries and explainers — **not** photorealistic AI-generated video like Veo, Runway, or Kling.
2. **Generation Speed:** A 5-minute video with a 7B local LLM, research, multi-stage review, neural TTS, and 1080p FFmpeg rendering takes several minutes (typically ~5-20 minutes end-to-end on M2 depending on scene complexity and review pauses).
3. **LLM Fact Accuracy:** Small local models (3B-7B) can still hallucinate; factual grounding from the Research Agent, Quality Review Agent, and mandatory user approval checkpoints remain essential.
4. **Disk Growth:** Each 5-minute 1080p project (scenes + WAV audio + master MP4 + intermediate PNGs/SVGs) can consume ~200 MB - 1.5 GB depending on bitrate and scene count; 20-minute videos scale linearly.
5. **Multilingual Fonts & TTS Variance:** Non-Latin scripts (Devanagari/Hindi, Arabic, Tamil, Telugu, CJK) require matching system fonts for crisp on-screen text and thumbnails; local TTS quality varies by language.
6. **Hardware Memory Ceiling:** On 16 GB RAM, running Ollama 14B+, local image diffusion, and FFmpeg concurrently will cause swapping. Sequential orchestration solves this.
