"""Abstract provider interfaces and shared contracts for all capabilities."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

ExecutionMode = Literal["local", "free_remote", "mock", "paid"]


@dataclass
class CostEstimate:
    provider_name: str
    model_name: str
    execution_mode: ExecutionMode
    estimated_usd: float = 0.0
    units: float = 0.0
    unit_label: str = "request"
    note: str = ""


@dataclass
class ProviderHealth:
    provider_name: str
    capability: str
    execution_mode: ExecutionMode
    available: bool
    model_available: bool = True
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    text: str
    provider_name: str
    model_name: str
    execution_mode: ExecutionMode
    is_mock: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResearchFact:
    statement: str
    source_url: str
    confidence: str = "high"


@dataclass
class ResearchSourceItem:
    title: str
    url: str
    source_language: str
    credibility_note: str = "Public reference source"


@dataclass
class ResearchResult:
    topic: str
    language: str
    summary: str
    facts: list[ResearchFact]
    uncertain_claims: list[str]
    sources: list[ResearchSourceItem]
    provider_name: str
    is_mock: bool = False


@dataclass
class VisualAssetResult:
    file_path: Path
    svg_path: Path | None
    asset_type: str
    mime_type: str
    width: int
    height: int
    source: str
    license: str
    attribution: str = ""
    is_mock: bool = False


@dataclass
class TTSResult:
    file_path: Path
    duration_sec: float
    sample_rate: int
    provider_name: str
    voice_id: str
    language: str
    is_mock: bool = False


@dataclass
class SubtitleCue:
    index: int
    start_sec: float
    end_sec: float
    text: str


@dataclass
class SubtitleResult:
    srt_path: Path
    vtt_path: Path
    language: str
    cues: list[SubtitleCue]
    sync_status: str
    warnings: list[str] = field(default_factory=list)


@dataclass
class VideoProbeResult:
    exists: bool
    duration_sec: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_codec: str = ""
    size_bytes: int = 0
    has_audio: bool = False


@dataclass
class RenderResult:
    output_path: Path | None
    is_playable_mp4: bool
    is_mock: bool
    provider_name: str
    duration_sec: float = 0.0
    resolution: str = ""
    fps: float = 0.0
    codec: str = ""
    size_bytes: int = 0
    warnings: list[str] = field(default_factory=list)


class BaseProvider(ABC):
    """Common metadata required for ZeroCostGuard and health checks."""

    capability: str = ""
    provider_name: str = ""
    execution_mode: ExecutionMode = "local"
    requires_api_key: bool = False

    def estimate_cost(self, units: float = 1.0, model_name: str = "") -> CostEstimate:
        return CostEstimate(
            provider_name=self.provider_name,
            model_name=model_name,
            execution_mode=self.execution_mode,
            estimated_usd=0.0,
            units=units,
        )

    @abstractmethod
    def health_check(self) -> ProviderHealth:
        """Return connectivity/availability status without downloading models."""


class LLMProvider(BaseProvider):
    capability = "llm"

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """Generate text from the configured LLM."""

    @abstractmethod
    def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> dict[str, Any]:
        """Generate a validated JSON object from the configured LLM."""


class ResearchProvider(BaseProvider):
    capability = "research"

    @abstractmethod
    def research(
        self, topic: str, category: str, language: str, max_sources: int = 5
    ) -> ResearchResult:
        """Gather factual references and uncertain claims from permitted sources."""


class ImageGenerationProvider(BaseProvider):
    capability = "image"

    @abstractmethod
    def generate_scene_visual(
        self,
        output_dir: Path,
        scene_number: int,
        title: str,
        visual_prompt: str,
        asset_type: str,
        overlay_text: str,
        aspect_ratio: str,
        category: str,
        visual_style: str,
        accent_color: str = "#6366f1",
        width: int = 1280,
        height: int = 720,
    ) -> VisualAssetResult:
        """Generate a scene visual asset (SVG + PNG)."""

    @abstractmethod
    def generate_thumbnail(
        self,
        output_path: Path,
        title: str,
        subtitle: str,
        category: str,
        accent_color: str = "#6366f1",
    ) -> VisualAssetResult:
        """Generate a 1280x720 YouTube-ready thumbnail PNG."""


class VideoGenerationProvider(BaseProvider):
    capability = "video"

    @abstractmethod
    def render_video(
        self,
        scenes: list[dict[str, Any]],
        master_audio_path: Path | None,
        music_path: Path | None,
        subtitle_path: Path | None,
        output_path: Path,
        temp_dir: Path,
        aspect_ratio: str,
        quality_preset: str = "draft_720p_cpu",
        burn_subtitles: bool = False,
    ) -> RenderResult:
        """Assemble scenes, narration, music, and subtitles into an MP4."""

    @abstractmethod
    def probe_video(self, path: Path) -> VideoProbeResult:
        """Inspect rendered video metadata."""


class TTSProvider(BaseProvider):
    capability = "tts"

    @abstractmethod
    def list_voices(self, language: str | None = None) -> list[dict[str, Any]]:
        """List available offline voices."""

    @abstractmethod
    def synthesize(
        self,
        text: str,
        output_path: Path,
        language: str = "English",
        voice_id: str = "",
        accent: str = "",
        expected_duration_sec: float | None = None,
    ) -> TTSResult:
        """Synthesize narration text into a normalized WAV audio file."""


class SubtitleProvider(BaseProvider):
    capability = "subtitle"

    @abstractmethod
    def generate_subtitles(
        self,
        scenes: list[dict[str, Any]],
        output_dir: Path,
        subtitle_language: str,
        source_language: str,
        llm_provider: LLMProvider | None = None,
    ) -> SubtitleResult:
        """Generate synced SRT and VTT subtitle files."""


class MusicProvider(BaseProvider):
    capability = "music"

    @abstractmethod
    def list_tracks(self) -> list[dict[str, Any]]:
        """List available copyright-safe local music tracks."""

    @abstractmethod
    def ensure_background_track(
        self, output_path: Path, duration_sec: float, track_id: str | None = None, mood: str = "ambient"
    ) -> dict[str, Any]:
        """Return a licensed local track path or generate a CC0 ambient bed."""
