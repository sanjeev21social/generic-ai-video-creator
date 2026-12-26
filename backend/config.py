"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed settings enforcing zero-cost defaults."""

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
    default_budget_usd: float = Field(default=0.0, ge=0.0)
    require_paid_approval: bool = True

    # Default local/free providers
    llm_provider: str = "ollama"
    research_provider: str = "free_web"
    image_provider: str = "local_graphics"
    video_provider: str = "local_ffmpeg"
    tts_provider: str = "macos_say"
    subtitle_provider: str = "local_align"
    music_provider: str = "local_library"

    # Local provider endpoints
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b-instruct"
    ollama_request_timeout_seconds: int = 180
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    local_tts_voice: str = "Daniel"
    local_music_dir: str = str(PROJECT_ROOT / "assets" / "music")
    comfyui_enabled: bool = False
    comfyui_base_url: str = "http://127.0.0.1:8188"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
