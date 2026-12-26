"""Seed default zero-cost settings, provider registry entries, and local voices."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import ProviderConfiguration, UserSettings, VoiceConfiguration
from backend.utils.voices import discover_local_voices

DEFAULT_PROVIDERS: list[dict[str, object]] = [
    # Local / Free defaults (ENABLED)
    {
        "capability": "llm",
        "provider_name": "ollama",
        "display_name": "Ollama (Local LLM)",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "qwen2.5:1.5b",
        "description": "Local zero-cost CPU-friendly LLM via Ollama (optional: qwen2.5:3b).",
        "config_json": {"base_url": "http://localhost:11434", "context_length": 4096},
    },
    {
        "capability": "llm",
        "provider_name": "mock",
        "display_name": "Mock LLM (Dev / Testing Only)",
        "execution_mode": "mock",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": False,
        "model_name": "mock-deterministic-v1",
        "description": "Deterministic offline adapter for testing when Ollama is unavailable.",
        "config_json": {"is_mock": True},
    },
    {
        "capability": "research",
        "provider_name": "free_web",
        "display_name": "Free Open Sources",
        "execution_mode": "free_remote",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "",
        "description": "Public/free research sources (Wikipedia, Wikimedia, arXiv, OpenAlex — Phase 3).",
        "config_json": {},
    },
    {
        "capability": "image",
        "provider_name": "local_graphics",
        "display_name": "Local SVG / Diagrams / Charts",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "",
        "description": "Programmatic SVG, Cairo, Pillow, and Matplotlib visuals (Phase 5).",
        "config_json": {},
    },
    {
        "capability": "video",
        "provider_name": "local_ffmpeg",
        "display_name": "Local FFmpeg Motion Graphics",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "",
        "description": "Ken Burns motion, transitions, overlays, and MP4 assembly via FFmpeg (Phase 7).",
        "config_json": {},
    },
    {
        "capability": "tts",
        "provider_name": "macos_say",
        "display_name": "macOS Built-in Voices (say)",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "",
        "description": "Zero-install offline system voices available immediately on macOS.",
        "config_json": {},
    },
    {
        "capability": "tts",
        "provider_name": "kokoro",
        "display_name": "Kokoro-82M (Local Neural TTS)",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": False,
        "is_default": False,
        "model_name": "kokoro-82m",
        "description": "High-quality local neural TTS (optional setup in Phase 6).",
        "config_json": {},
    },
    {
        "capability": "subtitle",
        "provider_name": "local_align",
        "display_name": "Local Subtitle Builder",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "",
        "description": "Synced SRT/VTT generator with optional local LLM translation (Phase 6).",
        "config_json": {},
    },
    {
        "capability": "music",
        "provider_name": "local_library",
        "display_name": "Local Copyright-Safe Music Library",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "",
        "description": "User-supplied or verified CC0/royalty-free audio tracks (optional).",
        "config_json": {},
    },
    {
        "capability": "storage",
        "provider_name": "local",
        "display_name": "Local Filesystem Storage",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": True,
        "is_default": True,
        "model_name": "",
        "description": "Writes all artifacts into the user-confirmed local output folder.",
        "config_json": {},
    },
    # Future Paid / Heavy Optional Adapters (DISABLED BY DEFAULT)
    {
        "capability": "llm",
        "provider_name": "gemini",
        "display_name": "Google Gemini API",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid LLM adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
    {
        "capability": "llm",
        "provider_name": "anthropic",
        "display_name": "Anthropic Claude API",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid LLM adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
    {
        "capability": "llm",
        "provider_name": "openai",
        "display_name": "OpenAI API",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid LLM adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
    {
        "capability": "image",
        "provider_name": "comfyui",
        "display_name": "ComfyUI (Optional Local)",
        "execution_mode": "local",
        "requires_api_key": False,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Optional local diffusion server (disabled by default on 16 GB RAM).",
        "config_json": {"base_url": "http://127.0.0.1:8188"},
    },
    {
        "capability": "image",
        "provider_name": "openai_image",
        "display_name": "OpenAI Image Generation",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid image adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
    {
        "capability": "video",
        "provider_name": "veo",
        "display_name": "Google Veo",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid video adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
    {
        "capability": "video",
        "provider_name": "runway",
        "display_name": "Runway",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid video adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
    {
        "capability": "video",
        "provider_name": "kling",
        "display_name": "Kling AI",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid video adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
    {
        "capability": "tts",
        "provider_name": "elevenlabs",
        "display_name": "ElevenLabs TTS",
        "execution_mode": "paid",
        "requires_api_key": True,
        "is_enabled": False,
        "is_default": False,
        "model_name": "",
        "description": "Future paid TTS adapter. Disabled by default in zero-cost mode.",
        "config_json": {},
    },
]


def seed_defaults(session: Session) -> None:
    """Idempotently populate UserSettings, ProviderConfiguration, and local voices."""
    app_settings = get_settings()

    user_settings = session.get(UserSettings, "default")
    if user_settings is None:
        user_settings = UserSettings(
            id="default",
            default_output_dir=app_settings.default_output_dir,
            default_language="",
            default_subtitle_language="",
            default_voice=app_settings.local_tts_voice,
            default_aspect_ratio="16:9",
            zero_cost_mode=app_settings.zero_cost_mode,
            allow_paid_providers=False,
            default_budget_usd=0.0,
            theme="dark",
            hardware_profile_json={
                "architecture": "arm64",
                "chip": "Apple M2",
                "ram_gb": 16,
                "recommended_ollama_model": "qwen2.5:7b-instruct",
            },
        )
        session.add(user_settings)

    existing_providers = {
        (row.capability, row.provider_name)
        for row in session.scalars(select(ProviderConfiguration)).all()
    }
    for entry in DEFAULT_PROVIDERS:
        key = (str(entry["capability"]), str(entry["provider_name"]))
        if key not in existing_providers:
            session.add(ProviderConfiguration(**entry))

    existing_voices = {
        (row.provider, row.voice_id)
        for row in session.scalars(select(VoiceConfiguration)).all()
    }
    for voice in discover_local_voices():
        key = (voice["provider"], voice["voice_id"])
        if key not in existing_voices:
            session.add(
                VoiceConfiguration(
                    provider=voice["provider"],
                    voice_id=voice["voice_id"],
                    display_name=voice["display_name"],
                    language=voice["language"],
                    accent=voice["accent"],
                    gender=voice["gender"],
                    settings_json={"sample_text": voice["sample_text"]},
                )
            )

    session.commit()
