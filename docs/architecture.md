# System Architecture — Generic AI Video Creation Agent

> **Status:** Design baseline (Phase 1). Implementation starts in Phase 2 after user approval.

## 1. High-Level Architecture

The platform is a local-first web application backed by a Python/FastAPI server and a LangGraph multi-agent orchestrator. All media processing runs locally via free, open-source tools by default, with strict provider abstraction so paid AI services can be plugged in later without modifying core agents or business services.

```mermaid
flowchart TD
    UI["React + TypeScript Dashboard (Vite)"]
    API["FastAPI REST + SSE/WebSocket API"]
    Guard["ZeroCostGuard & Budget Policy"]
    Orch["LangGraph Workflow Orchestrator"]
    CKPT["SQLite Checkpoint & Job Recovery"]
    Agents["10 Logical Agents"]
    Reg["Provider Registry"]
    Free["Local / Free Adapters"]
    Paid["Future Paid Adapters (Disabled by Default)"]
    DB["SQLAlchemy Repository Layer (SQLite -> PostgreSQL)"]
    Store["StorageProvider (Local Folder Picker / Future Cloud)"]
    FS["User-Selected Output Directory"]

    UI --> API
    API --> Guard
    API --> Orch
    API --> DB
    API --> Store
    Orch --> CKPT
    Orch --> Agents
    Agents --> Guard
    Guard --> Reg
    Reg --> Free
    Reg -. "Explicit Opt-In Only" .-> Paid
    Agents --> DB
    Agents --> Store
    Store --> FS
```

### Key Architectural Principles

1. **Zero-Cost Enforcement by Default:** `ZeroCostGuard` wraps every provider invocation. In zero-cost mode (`ZERO_COST_MODE=true`), paid providers cannot be instantiated or called. No silent fallback from a failing local provider to a paid provider is permitted.
2. **Provider Independence:** Agents depend only on Python `Protocol` / abstract base interfaces in `backend/providers/`. Provider selection happens via configuration (`ProviderConfiguration` in SQLite + `.env` defaults).
3. **Generic Content & Dynamic Language:** No hardcoded categories, topics, or language assumptions. `language` and `subtitle_language` are first-class fields passed through every agent prompt, TTS call, subtitle export, and metadata payload.
4. **Human-in-the-Loop & Crash Recovery:** Six explicit approval gates pause LangGraph execution, persist state in SQLite, and allow approve/edit/reject/regenerate/skip/pause/resume/cancel without losing completed stages.
5. **Filesystem Media, Database Metadata:** Large binary files live in the user-confirmed project output folder; SQLite stores only normalized metadata, paths, hashes, licenses, and progress state.

---

## 2. Folder Selection & Local Storage Architecture

A standard browser sandbox cannot freely read/write arbitrary local directories. Because the backend runs locally on the user's machine alongside the browser UI, folder selection uses a **backend-mediated native folder picker** behind the `StorageProvider` interface:

- **macOS (MVP):** Backend invokes a safe native directory dialog (`osascript` `choose folder` with fallback to a server-validated directory browser modal inside the React UI so headless/cross-platform environments work too).
- **Linux / Windows (Future):** Same API contract, swapping the native dialog command (e.g., `zenity` / `tkinter` / PowerShell) or wrapping the frontend in **Tauri / Electron** without changing backend business logic.
- **Future Cloud Storage:** Add `S3StorageProvider` / `GCSStorageProvider` implementing `StorageProvider`.

### Mandatory Validation & Workflow Rules

1. Pre-populate the previously used directory from `UserSettings.default_output_dir`.
2. Allow selecting an existing directory or creating a new subdirectory.
3. Validate existence (or create with user confirmation), write permissions (probe file write/delete), free disk space warning, and path normalization (canonical `Path.resolve()`, rejecting traversal or unsafe system directories).
4. **Block `GenerationJob` start** in both UI and backend API until `output_dir_confirmed=true`.
5. Persist the canonical path on `Project.output_dir` and `GenerationJob.output_dir` for resume/recovery.

### Standard Project Directory Structure

```text
Selected-Output-Directory/
└── <sanitized-project-name>/
    ├── research/       # Structured research JSON/MD & source list
    ├── scripts/        # Narration scripts (draft, reviewed, approved)
    ├── storyboards/    # Scene plans, visual specs & continuity notes
    ├── images/         # Generated SVGs, PNG diagrams, charts, licensed assets
    ├── audio/          # Scene narration clips, normalized master, music track
    ├── subtitles/      # Synced SRT & VTT files (independent language)
    ├── scenes/         # Rendered per-scene animated MP4 clips
    ├── thumbnails/     # Generated video thumbnail(s)
    ├── final-video/    # Final assembled playable MP4
    ├── metadata/       # Title, description, chapters, tags, license manifest
    └── reports/        # Quality review report, final QA report & cost report
```

For chapter-wise series, chapter assets are namespaced cleanly inside each subdirectory (e.g., `scripts/ch01-<slug>.json`, `final-video/ch01-<slug>.mp4`) while series-level assets (roadmap, continuity glossary, shared visual theme) live in `metadata/` and `research/`.

---

## 3. Dynamic Language Propagation

Neither English nor any other language is hardcoded as a universal default. Every generation captures:

- `language` (content language, e.g., English, Hindi, Hinglish, Spanish, or any user-specified language)
- `subtitle_language` (independently configurable; defaults to `language` when not overridden, supports cross-language subtitles)
- `accent` & `narration_voice` (filtered by voices supporting the selected language)

| Pipeline Stage | Controlled By | Behavior |
|---|---|---|
| Research & sources | `language` | Prioritizes reliable sources in `language`, supplements with English/multilingual references when needed, keeps original URLs |
| Topic plan & chapters | `language` | Titles, summaries, learning objectives, and glossary in `language` |
| Narration script | `language` + `audience` | Natural idiom and tone for target audience (children, beginners, general, professionals); Hinglish handled in Roman or Devanagari per user instruction |
| On-screen text & diagrams | `language` | Titles, labels, charts, callouts, and thumbnails rendered with Unicode-aware fonts (HarfBuzz/Pillow/SVG + Devanagari/CJK font checks) |
| Narration audio (TTS) | `language` + `accent` + `voice` | Matched to available local TTS voices; warns clearly if chosen voice does not natively support `language` |
| Subtitles (SRT / VTT) | `subtitle_language` | Generated in narration language directly, or translated via the configured local `LLMProvider` when `subtitle_language != language` |
| Video & YouTube metadata | `language` | Title, description, chapter timestamps, tags, and keywords generated in `language` |

---

## 4. Multi-Agent Workflow & LangGraph Orchestration

### Orchestration Flow & Human Approval Checkpoints

```mermaid
flowchart TD
    Start["Inputs + Confirmed Output Folder"] --> R["1. Research Agent"]
    R --> G1{"Checkpoint 1: Research Report"}
    G1 -- "Edit / Regenerate" --> R
    G1 -- "Approve" --> P["2. Topic Planner Agent"]
    P --> G2{"Checkpoint 2: Chapter Roadmap / Outline"}
    G2 -- "Edit / Reject / Regenerate" --> P
    G2 -- "Approve" --> S["3. Script Writer Agent"]
    S --> Q["5. Quality Review Agent (Script)"]
    Q --> G3{"Checkpoint 3: Script & QA Review"}
    G3 -- "Request Changes" --> S
    G3 -- "Approve" --> SB["4. Storyboard Agent"]
    SB --> Q2["5. Quality Review Agent (Storyboard)"]
    Q2 --> G4{"Checkpoint 4: Storyboard"}
    G4 -- "Edit / Regenerate" --> SB
    G4 -- "Approve" --> M["6. Media Generation Agent"]
    M --> G5{"Checkpoint 5: Media Assets"}
    G5 -- "Regenerate Scene Asset" --> M
    G5 -- "Approve" --> V["7. Voice Generation Agent"]
    V --> Sub["8. Subtitle Agent"]
    Sub --> Edit["9. Video Editing Agent (FFmpeg)"]
    Edit --> FQ["10. Final Quality Agent"]
    FQ --> G6{"Checkpoint 6: Final Video"}
    G6 -- "Re-render / Edit" --> Edit
    G6 -- "Approve" --> Done["Complete: Final MP4 + Reports + Cost Report"]
```

### Agent Responsibilities

| # | Agent | Inputs | Outputs | Zero-Cost Local Tools |
|---|---|---|---|---|
| 1 | **Research Agent** | Topic, category, language, audience, instructions | Structured facts, disputed/uncertain claims, verified source URLs | Free web search / Wikipedia & Wikimedia / arXiv / OpenAlex / user notes (no paid search API) |
| 2 | **Topic Planner Agent** | Research doc, video type (single/series), target duration, prior chapter summaries | Video outline or multi-chapter roadmap with non-overlapping scope & duration budgets | Local `LLMProvider` (Ollama) with Pydantic structured output |
| 3 | **Script Writer Agent** | Approved outline/chapter plan, research facts, duration target, language, audience, glossary | Complete narration script sized by target speaking rate (~130-150 WPM depending on language) — never padded or artificially stretched | Local `LLMProvider` with multi-section drafting & source tagging |
| 4 | **Storyboard Agent** | Approved script, visual style, aspect ratio, series visual identity | Scene-by-scene storyboard: timing, narration mapping, visual specs, diagram/chart/animation directives, text overlays | Local `LLMProvider` + deterministic timing validator |
| 5 | **Quality Review Agent** | Script (and/or storyboard), research doc, duration target, continuity context | Factual grounding check, repetition scan, unsupported-claim flags, duration/completeness score, language check | Local `LLMProvider` + deterministic checks (word count vs. duration, source coverage, overlap) |
| 6 | **Media Generation Agent** | Approved storyboard, visual theme, aspect ratio, language | SVGs, PNG diagrams, charts/infographics, motion-graphic overlays, thumbnail, legally reusable assets + license manifest | Python SVG/Cairo/Pillow/Matplotlib, optional Wikimedia/NASA public-domain media, optional future ComfyUI |
| 7 | **Voice Generation Agent** | Approved script segments, voice/accent/language config | Scene-by-scene WAV narration clips, loudness-normalized audio, missing/failed segment detection | Local `TTSProvider` (macOS `say`, Piper, or Kokoro — see hardware doc) + FFmpeg `loudnorm` |
| 8 | **Subtitle Agent** | Scene audio durations, narration text, `subtitle_language` | Synchronized `.srt` and `.vtt` files (translated via local LLM if `subtitle_language != language`) | Deterministic audio-segment timing + optional local alignment |
| 9 | **Video Editing Agent** | Scene assets, narration audio, subtitles, optional copyright-safe music, aspect ratio | Animated per-scene clips + final playable H.264/AAC MP4 (16:9, 9:16, or 1:1) with Ken Burns zoom/pan, crossfades, text animation, ducked music | FFmpeg (`filter_complex`, `zoompan`, `xfade`, `drawtext`/overlay, `loudnorm`) + selective MoviePy only if clearly beneficial |
| 10 | **Final Quality Agent** | Final MP4, subtitles, storyboard, cost records | QA report (duration match, A/V sync, subtitle sync, resolution/codec/FPS, loudness, missing scenes) + Cost Report | `ffprobe`, Python validators, SQLite `CostRecord` aggregator |

### Checkpointing, Pause, Resume & Failure Recovery

- Each LangGraph node writes its artifacts atomically (write temp file -> verify -> move) before updating SQLite state and checkpointing.
- Every checkpoint status supports: `pending`, `running`, `awaiting_approval`, `approved`, `rejected`, `paused`, `failed`, `cancelled`, `skipped` (optional stages only, e.g., background music or secondary review).
- On restart or crash recovery, `JobWorker` queries incomplete `GenerationJob` rows and resumes from the last committed LangGraph node using the stored `output_dir` and SQLite checkpoint.
- Recoverable failures (transient HTTP timeout, Ollama slow start, single failed scene render) retry with bounded exponential backoff (`tenacity`). Exhausted failures preserve all prior artifacts and surface actionable free alternatives — never silently switching to paid APIs.

---

## 5. Chapter-Wise Series Continuity Model

When `video_type = "series"`:

1. **Research & Roadmap:** Research Agent gathers broad subject context; Topic Planner generates a numbered chapter roadmap (titles, summaries, key concepts, prerequisite order, estimated durations).
2. **Roadmap Approval Gate:** User edits, reorders, adds/removes, approves, rejects, or regenerates chapters before any chapter generation starts.
3. **Shared Series Identity:** `Series` stores:
   - Consistent `voice_config_id`
   - Shared `visual_identity_json` (palette, typography, intro/outro template, aspect ratio)
   - `glossary_json` (consistent terminology across chapters & languages)
   - `previous_summaries_json` (compressed recap of prior chapters)
4. **Anti-Repetition & Continuity:** Each chapter's Script Writer and Quality Review agents receive prior chapter summaries and covered concepts, preventing redundant explanations and adding concise "Previously / Coming next" bridges.
5. **Independent Execution:** Users can generate one chapter at a time or queue multiple approved chapters. Each `Chapter` owns its own `GenerationJob` history, status, resume point, and regenerate action.

---

## 6. Provider-Independent Adapter Layer

All provider contracts live under `backend/providers/interfaces.py`:

| Interface | Core Methods (Planned) | MVP Local / Free Adapter(s) | Future Paid Adapter Slots (Disabled) |
|---|---|---|---|
| `LLMProvider` | `generate()`, `generate_structured()`, `health_check()`, `estimate_cost()` | `OllamaLLMProvider` | Gemini, Claude, OpenAI |
| `ResearchProvider` | `search()`, `fetch_source()`, `health_check()` | `FreeWebResearchProvider` (Wikipedia/Wikimedia/public sources) | Paid search APIs |
| `ImageGenerationProvider` | `generate_visual()`, `create_diagram()`, `health_check()`, `estimate_cost()` | `LocalGraphicsProvider` (SVG/Cairo/Pillow/Matplotlib), optional `FreeStockProvider` | ComfyUI (local optional), OpenAI Images, etc. |
| `VideoGenerationProvider` | `render_scene()`, `assemble_video()`, `probe_media()`, `estimate_cost()` | `LocalFFmpegVideoProvider` | Veo, Kling, Runway |
| `TTSProvider` | `list_voices()`, `synthesize()`, `health_check()`, `estimate_cost()` | `MacOSSayTTSProvider` (zero-install), `PiperTTSProvider` / `KokoroTTSProvider` (Phase 6) | ElevenLabs, cloud TTS |
| `SubtitleProvider` | `generate_subtitles()`, `translate_subtitles()`, `validate_sync()` | `LocalSubtitleProvider` (segment timing + local LLM translation) | Paid translation/STT APIs |
| `MusicProvider` | `list_tracks()`, `get_track_metadata()`, `validate_license()` | `LocalMusicLibraryProvider` (user-provided / verified CC0/royalty-free) | Paid music libraries |
| `StorageProvider` | `select_directory()`, `validate_directory()`, `ensure_project_tree()`, `write_atomic()`, `read()`, `exists()` | `LocalFilesystemStorageProvider` | S3, GCS, Azure Blob |

### Cost Enforcement Contract (`ZeroCostGuard`)

Every adapter declares:
- `provider_name: str`
- `execution_mode: Literal["local", "free_remote", "paid"]`
- `requires_api_key: bool`
- `estimate_cost(request) -> CostEstimate`

Before every call, `ZeroCostGuard.authorize(provider, project_policy, estimate)`:
1. Rejects any `paid` provider when `ZERO_COST_MODE=true` or `ALLOW_PAID_PROVIDERS=false` or `project.budget_usd <= 0`.
2. Checks `spent_usd + estimate.usd <= project.budget_usd` when paid mode is explicitly enabled.
3. Requires recorded explicit user approval (`CostRecord.user_approved=true`) before executing any paid call.
4. Logs every execution (local or paid) into `CostRecord` with provider, model, execution mode, token/unit usage, estimated USD, actual USD (`0.00` for local/free).

---

## 7. Database Architecture (SQLite MVP -> PostgreSQL Ready)

Managed with **SQLAlchemy 2.x ORM** + **Alembic migrations** + a **Repository abstraction** (`backend/repositories/`). Database initializes automatically on app startup if missing. No separate DB server required for MVP.

```mermaid
erDiagram
    Project ||--o{ Series : "contains"
    Project ||--o{ GenerationJob : "runs"
    Project ||--o{ ResearchDocument : "has"
    Project ||--o{ Script : "has"
    Project ||--o{ Storyboard : "has"
    Project ||--o{ MediaAsset : "owns"
    Project ||--o{ VideoOutput : "produces"
    Project ||--o{ CostRecord : "tracks"
    Series ||--o{ Chapter : "organizes"
    Chapter ||--o{ GenerationJob : "executes"
    ResearchDocument ||--o{ ResearchSource : "cites"
    Storyboard ||--o{ Scene : "defines"
    Scene ||--o{ MediaAsset : "uses"
    Script ||--o{ Subtitle : "generates"
    VoiceConfiguration ||--o{ Project : "voices"
    VoiceConfiguration ||--o{ Series : "voices"
    GenerationJob ||--o{ GenerationLog : "emits"
    GenerationJob ||--o{ CostRecord : "incurs"
    ProviderConfiguration ||--o{ GenerationJob : "configures"
    UserSettings {
        string id PK
        string default_output_dir
        string default_language
        bool zero_cost_mode
    }
```

### Core Entities (17 Tables)

1. `Project` — name, topic, category (freeform), video_type, duration_target_sec, language, subtitle_language, audience, accent, visual_style, aspect_ratio, music_enabled, music_track_id, instructions, output_dir, output_dir_confirmed, budget_usd, zero_cost_mode, status, timestamps.
2. `Series` — project_id, title, description, visual_identity_json, glossary_json, voice_config_id, status.
3. `Chapter` — series_id, chapter_number, title, summary, key_concepts_json, estimated_duration_sec, approval_status, generation_status, continuity_summary.
4. `GenerationJob` — project_id, chapter_id (nullable), current_stage, current_agent, status, progress_pct, checkpoint_ref, output_dir, error_message, retry_count, started_at, completed_at.
5. `ResearchDocument` — project_id, chapter_id, language, summary, key_facts_json, disputed_claims_json, file_path, approval_status.
6. `ResearchSource` — research_doc_id, title, url, source_language, credibility_note, accessed_at.
7. `Script` — project_id, chapter_id, version, language, estimated_duration_sec, word_count, content_path, qa_report_json, approval_status.
8. `Storyboard` — project_id, chapter_id, script_id, version, visual_style, aspect_ratio, content_path, approval_status.
9. `Scene` — storyboard_id, scene_number, start_sec, end_sec, duration_sec, narration_text, visual_prompt, animation_spec_json, overlay_text, status.
10. `MediaAsset` — project_id, scene_id (nullable), asset_type (`image`, `svg`, `chart`, `audio`, `music`, `scene_clip`, `thumbnail`), file_path, sha256, mime_type, source, license, attribution, width, height, duration_sec, approval_status.
11. `VoiceConfiguration` — provider, voice_id, display_name, language, accent, gender, sample_rate, settings_json.
12. `Subtitle` — project_id, script_id, language, format (`srt`, `vtt`), file_path, sync_status, offset_ms.
13. `VideoOutput` — project_id, chapter_id (nullable), file_path, thumbnail_path, metadata_path, qa_report_path, cost_report_path, duration_sec, resolution, fps, codec, size_bytes, qa_passed, approval_status.
14. `ProviderConfiguration` — capability (`llm`, `research`, `image`, `video`, `tts`, `subtitle`, `music`, `storage`), provider_name, execution_mode (`local`/`free_remote`/`paid`), is_enabled, is_default, model_name, config_json (no secrets!).
15. `GenerationLog` — job_id, stage, agent, level, message, details_json, created_at.
16. `CostRecord` — project_id, job_id, provider_name, model_name, execution_mode, operation, units, estimated_usd, actual_usd, user_approved, created_at.
17. `UserSettings` — singleton/user preferences: default_output_dir, default_language, default_aspect_ratio, zero_cost_mode, allow_paid_providers, default_budget_usd, theme, hardware_profile_json.

---

## 8. API & UI Screens Overview

### Frontend Screens (React + TypeScript)

1. **Dashboard** — KPIs (total projects, videos generated, active jobs, completed, failed), recent projects, zero-cost badge.
2. **Create Video** — All 16 required inputs, dynamic language & subtitle language selectors, visual style, mandatory output folder picker/confirmation, cost mode & provider summary.
3. **Project Details** — Metadata, research viewer, script editor, chapters, storyboard inspector, assets, progress.
4. **Chapter Management** — Roadmap viewer, edit/reorder/add/delete/approve/reject/regenerate, single or batch chapter execution, continuity summary view.
5. **Generation Monitor** — Live SSE/WebSocket stream of active agent, stage, progress bar, logs, errors, approval gate prompts, pause/resume/cancel buttons.
6. **Media Library** — Filterable gallery of images/diagrams, narration audio, subtitles, scene clips, thumbnails, final videos with license info.
7. **Settings** — Default output directory, provider configuration per capability (with clear `LOCAL/FREE` vs `PAID` badges), Ollama/TTS model settings, language/voice defaults, cost policy & storage settings.

---

## 9. Security & Reliability Design

- **Secret Isolation:** API keys exist only in backend environment variables or OS keychain (future). Never persisted in SQLite `config_json`, never returned to the frontend, never written to logs (log redaction filter).
- **Path Traversal Defense:** All user-supplied project names and paths are sanitized and resolved against the confirmed `output_dir`; any path escaping `output_dir` is rejected.
- **Input Validation:** Strict Pydantic v2 schemas on every endpoint.
- **Atomic File Writes & Safe Subprocesses:** FFmpeg and local CLI tools are invoked via argument arrays (`shell=False`), never interpolated shell strings. Temp files are cleaned up on failure without corrupting approved artifacts.
- **License Provenance:** Every external image, footage clip, or music track requires `source` and `license` fields in `MediaAsset` and is exported into `metadata/licenses.json`.
- **Cross-Platform Design:** Use `pathlib.Path`, avoid hardcoding macOS-only paths inside core services, isolate macOS-specific adapters (e.g., `MacOSSayTTSProvider`, native folder dialog) behind platform checks.
