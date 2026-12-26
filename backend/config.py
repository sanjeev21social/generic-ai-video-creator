"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed settings tuned for zero-cost local CPU execution (8 GB RAM baseline)."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Generic AI Video Creation Agent"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    frontend_origin: str = "http://localhost:5173"
    log_level: str = "INFO"

    # Database (SQLite MVP; swap to PostgreSQL URL without changing core logic)
    database_url: str = f"sqlite:///{PROJECT_ROOT / 'data' / 'video_creator.db'}"

    # Storage
    storage_provider: str = "local"
    default_output_dir: str = ""

    # Zero-cost enforcement (mandatory default)
    zero_cost_mode: bool = True
    allow_paid_providers: bool = False
    paid_providers_enabled: bool = False
    default_budget_usd: float = Field(default=0.0, ge=0.0)
    max_budget_usd: float = Field(default=0.0, ge=0.0)
    require_paid_approval: bool = True

    # Continuation prompt standard AI configuration (8 GB RAM CPU-friendly defaults)
    ai_provider: str = "ollama"  # ollama | mock (paid providers disabled)
    ai_model: str = "qwen2.5:1.5b"  # optional: qwen2.5:3b
    ai_base_url: str = "http://localhost:11434"
    ai_context_length: int = Field(default=4096, ge=512, le=32768)
    ai_request_timeout_seconds: int = Field(default=180, ge=10, le=900)
    ai_max_retries: int = Field(default=2, ge=0, le=5)

    # Provider selection per capability (free/local/mock defaults)
    research_provider: str = "free_web"  # free_web | mock
    image_provider: str = "local_graphics"  # local_graphics | mock
    video_provider: str = "local_ffmpeg"  # local_ffmpeg | mock
    tts_provider: str = "local"  # local | mock
    subtitle_provider: str = "local_align"
    music_provider: str = "local_library"

    # Rendering & local media settings (CPU-friendly presets for 8 GB Windows)
    video_quality_preset: str = "draft_720p_cpu"  # lightweight_480p | draft_720p_cpu | standard_1080p
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    local_tts_voice: str = ""
    local_music_dir: str = str(PROJECT_ROOT / "assets" / "music")

    # Optional heavy local server (disabled by default on 8 GB RAM)
    comfyui_enabled: bool = False
    comfyui_base_url: str = "http://127.0.0.1:8188"

    # Backward-compatible aliases (read if set in older .env files)
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    ollama_request_timeout_seconds: int | None = None

    @property
    def effective_ai_base_url(self) -> str:
        return self.ollama_base_url or self.ai_base_url

    @property
    def effective_ai_model(self) -> str:
        return self.ollama_model or self.ai_model

    @property
    def effective_ai_timeout(self) -> int:
        return self.ollama_request_timeout_seconds or self.ai_request_timeout_seconds

    @property
    def paid_allowed(self) -> bool:
        return (
            not self.zero_cost_mode
            and self.allow_paid_providers
            and self.paid_providers_enabled
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
