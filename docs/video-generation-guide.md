# Video Generation & Rendering Guide

## End-to-End Pipeline

```text
User Inputs + Confirmed Output Folder
  → Research Agent
  → Topic Planner Agent (outline or chapter roadmap)
  → Script Writer Agent
  → Quality Review Agent
  → Storyboard Agent
  → Media Generation Agent (SVG + PNG diagrams + 1280×720 thumbnail + CSS preview)
  → Voice Generation Agent (scene-by-scene normalized WAV + master track)
  → Subtitle Agent (synced SRT + VTT)
  → Video Editing Agent (incremental FFmpeg assembly + music + YouTube metadata)
  → Final Quality Agent (QA report + accurate Cost Report)
```

## Quality Presets (8 GB RAM CPU Optimized)

| Preset | 16:9 | 9:16 | 1:1 | FPS | Speed / RAM |
|---|---|---|---|---|---|
| `lightweight_480p` | 854×480 | 480×854 | 480×480 | 24 | Fastest, lowest RAM |
| `draft_720p_cpu` (default) | 1280×720 | 720×1280 | 720×720 | 24 | Balanced for Windows 8 GB laptops |
| `standard_1080p` | 1920×1080 | 1080×1920 | 1080×1080 | 30 | Higher quality, slower CPU encode |

## Installing FFmpeg

- **Windows:** `winget install Gyan.FFmpeg`
- **macOS:** `brew install ffmpeg`
- **Linux:** `sudo apt install ffmpeg`

If FFmpeg is absent, the renderer **never** fakes a playable MP4 — it cleanly completes all visual, audio, subtitle, thumbnail, metadata, and report artifacts and flags `rendering_status: "pending_ffmpeg_install"` in `reports/final_quality_report.json`.

## Background Music

- Place copyright-safe `.wav`/`.mp3`/`.m4a`/`.ogg` tracks in `./assets/music/` and enter the filename, OR leave blank to synthesize a gentle original **CC0 procedural ambient pad** locally via `LocalMusicLibraryProvider`.
- Music can always be disabled per project.
