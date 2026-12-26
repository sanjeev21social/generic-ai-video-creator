# Windows 10/11 Installation Guide (8 GB RAM CPU Baseline)

This guide sets up Generic AI Video Creation Agent on a personal Windows laptop with **zero paid subscriptions** and **no mandatory GPU**.

## 1. Prerequisites

| Tool | Minimum | Recommended | Install Command |
|---|---|---|---|
| Windows | Windows 10 64-bit | Windows 11 64-bit | — |
| RAM | 8 GB | 16 GB | — |
| Free Disk | 15 GB | 40+ GB | — |
| Python | 3.11 | 3.12 | `winget install Python.Python.3.12` |
| Node.js | 20 LTS | 22 LTS | `winget install OpenJS.NodeJS.LTS` |
| FFmpeg | 6.x | Latest | `winget install Gyan.FFmpeg` |
| Ollama | Optional for dev | Latest | `winget install Ollama.Ollama` |

> Restart PowerShell after installing Python, Node.js, FFmpeg, or Ollama so `PATH` refreshes.

## 2. Inspect Environment & Install App Dependencies

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\scripts\check_environment.ps1
.\scripts\install_dependencies.ps1
```

`install_dependencies.ps1` creates `.venv`, installs `backend/requirements-dev.txt`, installs `frontend/node_modules`, and copies `.env.example` to `.env`. It **never** downloads AI models automatically.

## 3. Configure & Run

1. Review `.env` (defaults: `AI_PROVIDER=ollama`, `AI_MODEL=qwen2.5:1.5b`, `PAID_PROVIDERS_ENABLED=false`, `VIDEO_QUALITY_PRESET=draft_720p_cpu`).
   For immediate testing without Ollama, set `AI_PROVIDER=mock` and `RESEARCH_PROVIDER=mock`.
2. Start backend in terminal 1:
   ```powershell
   .\scripts\start_backend.ps1
   ```
3. Start frontend in terminal 2:
   ```powershell
   .\scripts\start_frontend.ps1
   ```
4. Open `http://localhost:5173`.

## 4. Next Guides

- [Ollama Setup](ollama-setup.md)
- [Model Installation](model-installation.md)
- [Local TTS Setup](local-tts-setup.md)
- [Video Generation Guide](video-generation-guide.md)
- [Troubleshooting](troubleshooting.md)
