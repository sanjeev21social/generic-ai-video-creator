# Future Paid Provider Integration Guide

All core agents depend exclusively on abstract interfaces in `backend/providers/interfaces.py` and resolve implementations through `ProviderRegistry` (`backend/providers/registry.py`).

## Registered Future Adapter Slots (Disabled by Default)

| Capability | Adapter Stub | Env Key (Unused in MVP) |
|---|---|---|
| LLM | `OpenAIProvider`, `GeminiProvider`, `ClaudeProvider` | `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY` |
| Image | `ComfyUIProvider` (local optional), `OpenAIImageProvider` | `OPENAI_API_KEY` |
| Video | `VeoVideoProvider`, `RunwayVideoProvider`, `KlingVideoProvider` | `VEO_API_KEY`, `RUNWAY_API_KEY`, `KLING_API_KEY` |
| Voice | `ElevenLabsTTSProvider` | `ELEVENLABS_API_KEY` |

## Safety Guarantees Enforced by `ZeroCostGuard`

1. Paid adapters **cannot** execute when `ZERO_COST_MODE=true` or `PAID_PROVIDERS_ENABLED=false` or `ALLOW_PAID_PROVIDERS=false`.
2. Every paid call requires a pre-flight `CostEstimate`, recorded `user_approved=true`, and `spent_usd + estimate <= budget_usd`.
3. If a local provider fails, execution halts with a clear error — **never** silently switching to a paid provider.
4. API keys must live only in backend environment variables or an OS secret store — never in SQLite `config_json`, logs, or frontend code.

## Adding a Real Adapter Later

1. Subclass the matching interface in `backend/providers/`.
2. Set `execution_mode = "paid"` and `requires_api_key = True`.
3. Implement `health_check()`, `estimate_cost()`, and capability methods reading API keys strictly via `os.getenv(...)`.
4. Register in `ProviderRegistry.register(capability, name, factory)`.
5. Zero changes are needed inside any agent or orchestration node.
