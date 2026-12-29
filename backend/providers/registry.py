"""Phase 9: Central ProviderRegistry enabling config-driven adapter switching."""

from collections.abc import Callable
from typing import Any

from backend.config import get_settings
from backend.providers.cost_guard import PaidProviderDisabledError
from backend.providers.image import (
    ComfyUIProvider,
    LocalGraphicsProvider,
    MockImageProvider,
    OpenAIImageProvider,
)
from backend.providers.interfaces import (
    BaseProvider,
    ImageGenerationProvider,
    LLMProvider,
    MusicProvider,
    ProviderHealth,
    ResearchProvider,
    SubtitleProvider,
    TTSProvider,
    VideoGenerationProvider,
)
from backend.providers.llm import (
    ClaudeProvider,
    GeminiProvider,
    MockLLMProvider,
    OllamaProvider,
    OpenAIProvider,
)
from backend.providers.cinematic import CinematicHybridVideoProvider
from backend.providers.edge_tts_provider import EdgeTTSProvider
from backend.providers.manim_provider import OptionalManimProvider
from backend.providers.music import LocalMusicLibraryProvider
from backend.providers.remotion import RemotionVideoProvider
from backend.providers.research import FreeWebResearchProvider, MockResearchProvider
from backend.providers.subtitle import LocalSubtitleProvider
from backend.providers.tts import ElevenLabsTTSProvider, LocalTTSProvider, MockTTSProvider
from backend.providers.video import (
    KlingVideoProvider,
    LocalFFmpegVideoProvider,
    MockVideoProvider,
    RunwayVideoProvider,
    VeoVideoProvider,
)


class ProviderRegistry:
    """Maps (capability, provider_name) -> factory with zero-cost enforcement."""

    def __init__(self) -> None:
        self._factories: dict[str, dict[str, Callable[[], BaseProvider]]] = {
            "llm": {
                "ollama": OllamaProvider,
                "mock": MockLLMProvider,
                "openai": OpenAIProvider,
                "gemini": GeminiProvider,
                "anthropic": ClaudeProvider,
                "claude": ClaudeProvider,
            },
            "research": {
                "free_web": FreeWebResearchProvider,
                "mock": MockResearchProvider,
            },
            "image": {
                "local_graphics": LocalGraphicsProvider,
                "mock": MockImageProvider,
                "comfyui": ComfyUIProvider,
                "openai_image": OpenAIImageProvider,
            },
            "video": {
                "cinematic": CinematicHybridVideoProvider,
                "remotion": RemotionVideoProvider,
                "local_ffmpeg": LocalFFmpegVideoProvider,
                "mock": MockVideoProvider,
                "veo": VeoVideoProvider,
                "runway": RunwayVideoProvider,
                "kling": KlingVideoProvider,
            },
            "scientific_animation": {
                "manim_optional": OptionalManimProvider,
            },
            "tts": {
                "local": LocalTTSProvider,
                "local_tts": LocalTTSProvider,
                "macos_say": LocalTTSProvider,
                "edge_tts": EdgeTTSProvider,
                "mock": MockTTSProvider,
                "elevenlabs": ElevenLabsTTSProvider,
            },
            "subtitle": {
                "local_align": LocalSubtitleProvider,
            },
            "music": {
                "local_library": LocalMusicLibraryProvider,
            },
        }

    def register(self, capability: str, name: str, factory: Callable[[], BaseProvider]) -> None:
        self._factories.setdefault(capability, {})[name.lower()] = factory

    def _resolve(self, capability: str, name: str | None) -> BaseProvider:
        settings = get_settings()
        lookup = (name or "").strip().lower()
        table = self._factories.get(capability, {})
        if lookup not in table:
            raise KeyError(
                f"Unknown {capability} provider '{lookup}'. Available: {sorted(table.keys())}"
            )
        provider = table[lookup]()
        if provider.execution_mode == "paid" and not settings.paid_allowed:
            raise PaidProviderDisabledError(
                f"Provider '{capability}:{lookup}' is a paid adapter and is disabled in Zero-Cost Mode."
            )
        return provider

    def get_llm(self, name: str | None = None) -> LLMProvider:
        chosen = name or get_settings().ai_provider
        return self._resolve("llm", chosen)  # type: ignore[return-value]

    def get_research(self, name: str | None = None) -> ResearchProvider:
        chosen = name or get_settings().research_provider
        return self._resolve("research", chosen)  # type: ignore[return-value]

    def get_image(self, name: str | None = None) -> ImageGenerationProvider:
        chosen = name or get_settings().image_provider
        return self._resolve("image", chosen)  # type: ignore[return-value]

    def get_video(self, name: str | None = None) -> VideoGenerationProvider:
        chosen = name or get_settings().video_provider
        return self._resolve("video", chosen)  # type: ignore[return-value]

    def get_tts(self, name: str | None = None) -> TTSProvider:
        chosen = name or get_settings().tts_provider
        return self._resolve("tts", chosen)  # type: ignore[return-value]

    def get_subtitle(self, name: str | None = None) -> SubtitleProvider:
        chosen = name or get_settings().subtitle_provider
        return self._resolve("subtitle", chosen)  # type: ignore[return-value]

    def get_music(self, name: str | None = None) -> MusicProvider:
        chosen = name or get_settings().music_provider
        return self._resolve("music", chosen)  # type: ignore[return-value]

    def check_all_health(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        seen_ids: set[tuple[str, str]] = set()
        for capability, table in self._factories.items():
            for name, factory in table.items():
                if name == "claude" or name in {"local_tts", "macos_say"}:
                    continue
                key = (capability, name)
                if key in seen_ids:
                    continue
                seen_ids.add(key)
                health: ProviderHealth = factory().health_check()
                results.append(
                    {
                        "capability": health.capability,
                        "provider_name": health.provider_name,
                        "execution_mode": health.execution_mode,
                        "available": health.available,
                        "model_available": health.model_available,
                        "message": health.message,
                        "details": health.details,
                    }
                )
        return results


_registry = ProviderRegistry()


def get_provider_registry() -> ProviderRegistry:
    return _registry
