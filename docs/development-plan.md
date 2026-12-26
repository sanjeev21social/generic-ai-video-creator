# Phased Development Plan

Strict incremental implementation plan. **No phase starts until the previous phase passes verification and critical issues are resolved.**

---

## Phase Overview

| Phase | Scope | Status | Gate Before Next Phase |
|---|---|---|---|
| **1** | Environment inspection, directory skeleton, architecture, hardware/model docs | **Complete (awaiting approval)** | User approves architecture, model plan & Phase 2 start |
| **2** | Backend (FastAPI), Frontend (React+TS), SQLite + SQLAlchemy + Alembic, output folder picker & validation, project/job APIs | Pending | API + DB + folder validation tests pass; UI loads & creates projects |
| **3** | Provider interfaces, `ZeroCostGuard`, Ollama `LLMProvider`, free `ResearchProvider`, Topic Planner & Script Writer | Pending | User approves Ollama install + model; local connectivity & JSON output tested |
| **4** | Series & chapter management: roadmap generation, edit/approve/reject/regenerate, continuity & batch/single execution | Pending | Series continuity & chapter CRUD tests pass |
| **5** | Storyboard Agent, Quality Review Agent, local `ImageGenerationProvider` (SVG/Cairo/Pillow/Matplotlib), license tracking | Pending | Storyboard & asset generation tests pass; visual samples verified |
| **6** | Local `TTSProvider` (macOS `say` + approved Kokoro/Piper), `SubtitleProvider` (SRT/VTT, cross-language), audio normalization | Pending | User approves neural TTS install (or keeps `say`); audio/subtitle sync tests pass |
| **7** | `LocalFFmpegVideoProvider`, Video Editing Agent (16:9, 9:16, 1:1, motion graphics, Ken Burns, transitions, ducked music) | Pending | User approves `brew install ffmpeg`; playable MP4 tests pass for all 3 aspect ratios |
| **8** | Full LangGraph E2E pipeline, 6 approval checkpoints, pause/resume/crash recovery, Final Quality Agent, Cost Report, Demo Video (`Understanding Black Holes`, 5 min, `$0.00`) | Pending | E2E test + 12 required demo deliverables verified & playable |
| **9** | Provider Registry extensibility, settings UI for future paid providers (disabled by default), mock adapter swap tests | Pending | Provider switching tests pass with zero core logic changes & zero-cost lock verified |
| **10** | Documentation polish, hardware/limitation updates, full automated test suite, final validation | Pending | All unit/integration/E2E tests green; clean README & setup guide |

---

## Detailed Phase Scope & Verification

### Phase 1: Environment Inspection and Architecture (Completed)
- Inspected macOS 27.2.1, Apple M2, 16 GB RAM, 265 GB free disk, Python 3.12.7, Node v26.7.0, npm 12.0.2, Homebrew 7.0.16, Git 2.54.0, macOS `say` (68 voices), and missing tools (`ffmpeg`, `ollama`, neural TTS).
- Created clean project directory skeleton matching the modular architecture.
- Added `.gitignore`, `.env.example`, `README.md`, `docs/architecture.md`, `docs/hardware-and-models.md`, and `docs/development-plan.md`.
- No models, large assets, or paid APIs used or downloaded.

### Phase 2: Backend, Frontend and Database
- Initialize Git repository (with user approval) and project-local Python `.venv` (`python3.12 -m venv .venv`).
- FastAPI app with CORS, config loader (`.env`), structured logging with secret redaction, health endpoint.
- SQLAlchemy 2.x models for all 17 entities, repository layer, automatic SQLite DB init, Alembic initial migration.
- Local folder selection & validation API (`StorageProvider` interface + `LocalFilesystemStorageProvider`, native macOS picker + fallback browser, traversal protection, 11-subdirectory creation).
- Project & GenerationJob CRUD APIs enforcing mandatory confirmed output directory and `$0.00` budget default.
- React + TypeScript + Vite dashboard scaffold with Dashboard, Create Video (all 16 inputs), Project Details, Settings skeleton, and API client.
- Tests: DB CRUD, migrations, folder validation, path traversal rejection, mandatory output folder gate, FastAPI endpoints.

### Phase 3: Local LLM Integration
- Install Ollama (`brew install ollama`) and pull approved local model (recommended: `qwen2.5:7b-instruct`) **only after explicit user approval**.
- Implement `LLMProvider`, `ResearchProvider`, `ZeroCostGuard`, and `OllamaLLMProvider`.
- Implement Research Agent, Topic Planner Agent, and Script Writer Agent with dynamic `language` propagation and Pydantic structured outputs.
- Tests: mocked + live Ollama connectivity, structured output parsing, zero-cost rejection of paid providers, language propagation checks.

### Phase 4: Series and Chapter Management
- Implement series creation, chapter roadmap generation, approval/edit/reject/regenerate/reorder endpoints and UI (`Chapter Management`).
- Persist shared voice, visual identity, glossary, and previous-chapter summaries to prevent repetition.
- Support single-chapter and sequential batch generation for approved chapters.
- Tests: series continuity injection, chapter state transitions, independent chapter resume.

### Phase 5: Storyboard and Media Management
- Implement Storyboard Agent and Quality Review Agent (factual grounding, repetition, completeness, duration sanity check).
- Implement `ImageGenerationProvider` with `LocalGraphicsProvider` (SVG templates, Matplotlib charts, Pillow/Cairo rasterization, Unicode fonts, animated overlays, thumbnail generator) and license manifest tracking.
- Build Media Library UI & approval checkpoint views.
- Tests: storyboard-to-script timing coverage, asset generation for 16:9 / 9:16 / 1:1, license metadata persistence.

### Phase 6: Voice and Subtitle Generation
- Implement `TTSProvider` with `MacOSSayTTSProvider` (zero-install baseline) and optional approved `KokoroTTSProvider` / `PiperTTSProvider`.
- Implement scene-by-scene narration generation, loudness normalization, missing-segment detection, and voice/language compatibility checks.
- Implement `SubtitleProvider` producing synchronized `.srt` and `.vtt` files (including local LLM translation when `subtitle_language != language`).
- Tests: TTS generation, audio duration probing, SRT/VTT format & sync validation, cross-language subtitle generation.

### Phase 7: Video Rendering
- Install FFmpeg (`brew install ffmpeg`) **after explicit user approval**.
- Implement `VideoGenerationProvider` (`LocalFFmpegVideoProvider`), `MusicProvider` (`LocalMusicLibraryProvider` with license validation and optional disable).
- Implement Video Editing Agent: per-scene motion clips (Ken Burns zoom/pan, animated overlays, diagrams), transitions (`xfade`), subtitle burn-in/soft-sub option, audio mixing/ducking, H.264/AAC MP4 output for 16:9, 9:16, 1:1.
- Tests: short local MP4 render, resolution/codec/duration verification via `ffprobe`, multi-aspect-ratio test.

### Phase 8: End-to-End Generation & Demonstration Video
- Wire all 10 agents into the LangGraph orchestrator with SQLite checkpointing, 6 human approval gates, pause/resume/cancel, retry logic, and crash recovery.
- Build live Generation Monitor UI (SSE/WebSocket logs, stage progress, approval actions).
- Implement Final Quality Agent (duration, A/V sync, subtitle sync, missing scenes, codec/resolution, loudness, cost report).
- Generate the **Phase 8 Demo Video**: *Understanding Black Holes* (Space and Science, 5 min, English, General audience, local male voice, animated educational documentary, 16:9, English subtitles, optional CC-safe music, `$0.00`) producing all 12 deliverables.
- Tests: E2E automated test generating a short local MP4 + interrupted-job resume test.

### Phase 9: Provider Extensibility
- Complete dynamic `ProviderRegistry` with configuration UI for future paid providers (Gemini, Claude, OpenAI, ComfyUI, ElevenLabs, Runway, Kling, Veo, cloud storage).
- Verify all paid providers remain disabled by default, display estimated costs, require explicit opt-in & budget approval, and never silently substitute on local failure.
- Tests: adapter swap tests using stub providers confirming zero core agent changes.

### Phase 10: Documentation & Final Validation
- Update `README.md`, setup guide, architecture docs, limitations, and future paid-provider integration guide.
- Run full unit, integration, and E2E test suites; resolve all warnings/errors; verify clean Git history.

---

## Decisions Needed From User Before Starting Phase 2

1. **Approve Phase 1 architecture & proceed to Phase 2?**
2. **Initialize Git repository** (`git init` + initial Phase 1 commit)?
3. **Frontend styling preference** (e.g., Tailwind CSS + clean modern dark/light dashboard — recommended)?
4. **Future tool approvals (not installed yet, just planning ahead):**
   - Confirm whether `qwen2.5:7b-instruct` (~4.7 GB) looks good for Phase 3 (Ollama) or prefer a lighter 3B model.
   - Confirm whether to plan **Kokoro-82M** (~330 MB + `espeak-ng`) as the primary neural TTS in Phase 6 (keeping macOS `say` as instant zero-install fallback).
   - Confirm `brew install ffmpeg` will be allowed when we reach Phase 7 (or earlier if you'd like audio/video probing available sooner).
