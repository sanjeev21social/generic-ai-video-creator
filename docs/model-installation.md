# Local Model Installation Guide (Manual Opt-In Only)

The application **never** downloads AI models automatically. Pull only the model you choose:

## Recommended Models for 8 GB RAM CPU-Only Windows

| Model | Pull Command | Approx. Disk | Approx. RAM | Notes |
|---|---|---|---|---|
| **Qwen 2.5 1.5B (Initial Default)** | `ollama pull qwen2.5:1.5b` | ~1.0 GB | ~1.8 - 2.3 GB | Fastest on CPU, fits comfortably in 8 GB RAM |
| **Qwen 2.5 3B (Optional Upgrade)** | `ollama pull qwen2.5:3b` | ~1.9 GB | ~2.8 - 3.5 GB | Better reasoning & multilingual scripts; slightly slower on CPU |

## Optional Models for 16 GB+ RAM Machines (e.g., Apple M2 / Desktop)

| Model | Pull Command | Approx. Disk | Approx. RAM |
|---|---|---|---|
| Qwen 2.5 7B Instruct | `ollama pull qwen2.5:7b-instruct` | ~4.7 GB | ~5.5 GB |

## Activate a Model

Update `.env`:

```env
AI_PROVIDER=ollama
AI_MODEL=qwen2.5:1.5b
```

Verify via `ollama list` or `.\scripts\check_ai_runtime.ps1`.
