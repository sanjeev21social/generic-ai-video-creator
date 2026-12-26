# Ollama Setup Guide

Ollama runs open-source LLMs locally on CPU (no GPU required, zero API cost).

## Install

- **Windows 10/11:** `winget install Ollama.Ollama` (or download installer from https://ollama.com/download/windows)
- **macOS:** `brew install ollama`
- **Linux:** Follow instructions at https://ollama.com/download/linux

## Verify Service & Connectivity

```powershell
.\scripts\check_ai_runtime.ps1
```

Or test the backend endpoint while running:

```text
GET http://127.0.0.1:8000/api/llm/health?provider=ollama
```

## Memory Tips for 8 GB RAM Windows Laptops

- Keep browser tabs closed during heavy inference or video rendering.
- Keep `AI_CONTEXT_LENGTH=4096` (do not set 16k/32k on 8 GB RAM).
- Let Ollama run sequentially (the LangGraph orchestrator already runs agents one stage at a time).
- If Ollama is not running, the app reports the error cleanly and lets you switch to `AI_PROVIDER=mock` for development — it **never** falls back to paid APIs.
