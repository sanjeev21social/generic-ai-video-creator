# Troubleshooting Guide

| Symptom | Cause | Fix |
|---|---|---|
| `Ollama unreachable at http://localhost:11434` | Ollama service not started or not installed | Start Ollama locally, or set `AI_PROVIDER=mock` in `.env` for offline testing |
| `model 'qwen2.5:1.5b' is not installed` | Model not pulled manually yet | Run `ollama pull qwen2.5:1.5b` (~1 GB) |
| `FFmpeg is not installed` | `ffmpeg`/`ffprobe` missing from PATH | Windows: `winget install Gyan.FFmpeg`; macOS: `brew install ffmpeg`; restart terminal |
| `Output directory must be explicitly confirmed` | Checkbox unchecked or path not validated | Click Validate/Choose Folder, check confirmation box, then submit |
| `Paid provider ... is blocked` | Zero-cost safety lock working as designed | Keep `ZERO_COST_MODE=true` for free usage, or explicitly unlock paid mode in Settings |
| Slow CPU rendering or high RAM | Heavy preset on 8 GB laptop | Switch `VIDEO_QUALITY_PRESET=lightweight_480p` and close extra apps |
| `Cannot resume: stored output directory is invalid` | Folder moved or permissions revoked | Restore folder or update output location via `/api/projects/{id}/confirm-output-dir` |
| Cross-language subtitles stayed in original language | Running in `mock` LLM mode | Switch to live `ollama` (`qwen2.5:1.5b` or `3b`) for real subtitle translation |
