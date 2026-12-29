# Development Status — Real Programmatic Motion Graphics Upgrade

Last Updated: 2026-12-28

## Technical Assessment Summary
- **Existing Stack Preserved:** FastAPI + SQLite/Alembic + LangGraph 10-agent orchestrator + Ollama (`qwen2.5:1.5b`) + React/Vite/Tailwind frontend + offline TTS + SRT/VTT/ASS subtitles + FFmpeg renderer + `$0.00` ZeroCostGuard.
- **Windows Config Preserved:** `.env.example`, `backend/config.py`, existing `scripts/*.ps1`, `backend/utils/paths.py`, `backend/utils/voices.py`, `backend/providers/tts.py`, `migrations/`, `alembic.ini`, `pytest.ini` left untouched.
- **Root Causes Identified:**
  1. Static Pillow PNG + FFmpeg `zoompan` cannot generate real animated vector/orbital/scientific motion graphics.
  2. Single-shot JSON prompt caused small Ollama models (`qwen2.5:1.5b`) to truncate 5-minute scripts down to ~100 words (~45 seconds).
  3. `VoiceGenerationAgent` silently swallowed TTS exceptions, producing silent videos with no diagnostic log.
  4. `reserve_caption_zone=True` hid baked lower-third text even when FFmpeg's overlay pass fell back.

## Stage Progress
| Stage | Description | Status | Notes |
|---|---|---|---|
| 1 | Inspect codebase & technical assessment | Done | Mapped frontend, backend, agents, providers, TTS, subtitles, FFmpeg |
| 2 | Validated scene plan schema + improved Ollama planning | Done | `backend/schemas/scene_plan.py`, section-by-section `ScriptWriterAgent`, Pydantic-validated `StoryboardAgent` |
| 3 | Remotion motion graphics engine + 10 reusable templates | Done | `remotion/` React 18 + TS + SVG/CSS; 720p@24fps default, 1080p@30fps optional |
| 4 | Remotion & optional Manim providers + registry | Done | Scene-by-scene `SingleScene` low-RAM rendering + resume cache + optional Manim splicing + free `edge_tts` neural TTS |
| 5 | Fix TTS logging & integrate full pipeline + UI | Done | Logged real TTS errors in `VoiceGenerationAgent` & `FinalQualityAgent`, engine & Edge TTS dropdowns in UI |
| 6 | 30–60s "What Happens Inside a Black Hole?" demo MP4 | Code Ready (Pending Windows Run) | Install skipped per user instruction; run `.\scripts\render_black_hole_demo.ps1` on Windows after `npm --prefix remotion install` |
| 7 | Tests, README & installation docs | Done | Added `tests/unit/test_motion_graphics.py` (incl. Edge TTS tests) + `tests/unit/test_cinematic.py` |
| 8 | Cinematic Hybrid Engine (Real HD B-Roll + SFX + Grading) | Done | `broll.py` (NASA no-key + optional Pexels/Pixabay free keys), `sfx.py` (procedural whoosh/impact/riser/pop), `cinematic.py` (4–6s shots, color grade, letterbox, Remotion intercuts, `xfade`, SFX + `.ass` captions) |

## Pending Windows Verification
Per user request, package installations were skipped on macOS. Run on Windows:
1. `npm --prefix remotion install`
2. Optional free neural TTS: `.\.venv\Scripts\pip.exe install edge-tts`
3. Optional Manim Community: `.\.venv\Scripts\pip.exe install manim`
4. `npm --prefix remotion run typecheck`
5. `npm --prefix frontend run build`
6. `.\.venv\Scripts\python.exe -m pytest -v`
7. `.\scripts\render_black_hole_demo.ps1`
8. Verify `demo\black-hole-motion-demo.mp4` plays with rotating black hole, accretion disk, gravitational lensing, labels, narration, subtitles, and cosmic music.
