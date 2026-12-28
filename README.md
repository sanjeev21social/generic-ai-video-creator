# Generic AI Video Creation Agent (Zero-Cost First)

A modular, local-first, multi-agent AI video creation platform that generates narrated, animated MP4 videos from any user topic, category, language, duration, audience, and visual style — with **zero mandatory API, subscription, or generation costs**.

> **Current Status:** Phases 1–10 implemented (FastAPI + React + SQLite/Alembic + LangGraph 10-agent pipeline + Ollama/Mock LLM + Series/Chapter continuity + SVG/Pillow media & thumbnails + cross-platform local TTS + SRT/VTT subtitles + incremental FFmpeg renderer + Windows PowerShell scripts + complete docs).
> **Note:** On machines without Ollama/FFmpeg installed, mock adapters enable full dev/testing while transparently marking mock outputs (`is_mock=true`). Paid providers remain disabled by default.

## Core Principles

- **Zero-Cost First:** All paid APIs are disabled by default. Budget defaults to `$0.00`. Paid providers require explicit user opt-in, pre-flight cost estimates, and enforced budget limits. No silent fallback from local to paid providers.
- **Generic by Design:** No hardcoded category, topic, or language. Dynamic language propagation drives research, scripts, narration, subtitles, on-screen text, and metadata.
- **Provider-Independent:** Core agents and services depend only on abstract provider interfaces (`LLMProvider`, `ResearchProvider`, `ImageGenerationProvider`, `VideoGenerationProvider`, `TTSProvider`, `SubtitleProvider`, `MusicProvider`, `StorageProvider`).
- **Human-in-the-Loop:** Mandatory output folder confirmation plus 6 approval checkpoints (research, chapter roadmap, script, storyboard, media assets, final video) with full pause/resume/crash-recovery persistence.
- **Real Playable Output:** Produces animated MP4 videos via FFmpeg using programmatic diagrams, SVG illustrations, charts, motion graphics, Ken Burns effects, transitions, synced narration, SRT/VTT subtitles, thumbnails, and metadata.

## Documentation

- [Architecture & System Design](docs/architecture.md) — Orchestration, 10 agents, provider interfaces, zero-cost guard, folder selection, database ER diagram, and security design.
- [Hardware Inspection & Model Recommendations](docs/hardware-and-models.md) — Verified Apple M2 specs, installed vs. missing tools, local LLM/TTS recommendations, memory budget, and honest limitations.
- [Phased Development Plan](docs/development-plan.md) — 10-phase roadmap, exit criteria, and completion status.
- [Windows 10/11 Installation Guide](docs/windows-installation.md) — 8 GB RAM CPU-first setup using PowerShell scripts.
- [Remotion & Optional Manim Setup](docs/remotion-and-manim-setup.md) — Real programmatic motion-graphics engine, 10 reusable templates, and Black Hole demo command.
- [Development Status](DEVELOPMENT_STATUS.md) — Live stage-by-stage progress tracker.
- [Environment Configuration Guide](docs/environment-configuration.md) — `.env` variables, `AI_PROVIDER`, `AI_MODEL=qwen2.5:1.5b`, and zero-cost locks.
- [Ollama Setup](docs/ollama-setup.md) · [Model Installation](docs/model-installation.md) · [Local TTS Setup](docs/local-tts-setup.md)
- [Video Generation Guide](docs/video-generation-guide.md) · [Troubleshooting](docs/troubleshooting.md) · [Future Paid Providers](docs/future-paid-providers.md)

## Running Phase 2 Locally

Backend (auto-initializes SQLite via Alembic and seeds defaults):

```bash
.venv/bin/uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend (proxies `/api` to `http://127.0.0.1:8000`):

```bash
npm --prefix frontend run dev
```

Tests & Frontend Build:

```bash
.venv/bin/pytest -v
npm --prefix frontend run build
```

## Project Structure

```text
generic-ai-video-creator/
├── frontend/               # React + TypeScript UI (Phase 2+)
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── services/
│       ├── types/
│       └── hooks/
├── backend/                # Python + FastAPI + LangGraph backend (Phase 2+)
│   ├── api/                # REST & WebSocket/SSE endpoints
│   ├── agents/             # 10 logical workflow agents
│   ├── orchestration/      # LangGraph state graph & checkpoints
│   ├── providers/          # Provider interfaces, registry & adapters
│   ├── services/           # Business services & ZeroCostGuard
│   ├── models/             # SQLAlchemy ORM entities
│   ├── repositories/       # Data access layer (SQLite -> PostgreSQL ready)
│   ├── database/           # Engine, session & initialization
│   ├── schemas/            # Pydantic request/response schemas
│   ├── workers/            # Background job runner & recovery
│   └── utils/              # Path validation, logging, media helpers
├── config/                 # Non-secret app & provider defaults
├── migrations/             # Alembic migrations
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── docs/                   # Architecture, hardware & phased plan
├── scripts/                # Setup, inspection & utility scripts
├── .env.example            # Zero-cost configuration template
└── .gitignore
```

## Target Demonstration Video (Phase 8)

- **Project / Category:** Space and Science
- **Topic:** Understanding Black Holes
- **Type:** Individual video · **Duration:** 5 minutes · **Aspect Ratio:** 16:9
- **Language / Subtitles:** English · **Audience:** General audience
- **Voice:** Available local male voice · **Style:** Animated educational documentary
- **Cost:** `$0.00` (100% local/free pipeline)
- **Output:** Stored inside the user-selected output folder with all 11 subdirectories and 12 required deliverables.

## Quick Requirements Summary (Detected Machine)

| Component | Detected | Status |
|---|---|---|
| Machine | Apple M2, 8-core CPU, 16 GB RAM, 265 GB free disk | Ready |
| OS | macOS 27.2.1 (`arm64`) | Ready |
| Python | 3.12.7 | Ready (use `.venv` in Phase 2) |
| Node.js / npm | v26.7.0 / 12.0.2 | Ready |
| Git | 2.54.0 | Ready (`git init` pending approval) |
| FFmpeg / ffprobe | Not installed | Required before Phase 7 |
| Ollama | Not installed | Required before Phase 3 |
| Local TTS | macOS `say` (68 voices) available; Kokoro/Piper not installed | Fallback ready; neural TTS pending Phase 6 approval |

See [docs/hardware-and-models.md](docs/hardware-and-models.md) for details.
