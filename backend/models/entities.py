"""ORM models for all 17 core database entities."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class VoiceConfiguration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "voice_configurations"
    __table_args__ = (
        UniqueConstraint("provider", "voice_id", name="uq_voice_provider_id"),
    )

    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    voice_id: Mapped[str] = mapped_column(String(128), nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    language: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    accent: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    gender: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")
    sample_rate: Mapped[int] = mapped_column(Integer, nullable=False, default=22050)
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class Project(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(500), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    video_type: Mapped[str] = mapped_column(String(32), nullable=False, default="individual")
    duration_target_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    language: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    subtitle_language: Mapped[str] = mapped_column(String(64), nullable=False)
    audience: Mapped[str] = mapped_column(String(120), nullable=False, default="general")
    narration_voice: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    voice_config_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("voice_configurations.id", ondelete="SET NULL"), nullable=True
    )
    accent: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    visual_style: Mapped[str] = mapped_column(String(120), nullable=False, default="animated_explainer")
    aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False, default="16:9")
    music_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    music_track_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    additional_instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # Mandatory output directory fields
    output_base_dir: Mapped[str] = mapped_column(Text, nullable=False)
    output_dir: Mapped[str] = mapped_column(Text, nullable=False)
    output_dir_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Zero-cost enforcement
    zero_cost_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    budget_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)

    series: Mapped[list["Series"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    jobs: Mapped[list["GenerationJob"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    research_documents: Mapped[list["ResearchDocument"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    scripts: Mapped[list["Script"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    storyboards: Mapped[list["Storyboard"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    media_assets: Mapped[list["MediaAsset"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    subtitles: Mapped[list["Subtitle"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    video_outputs: Mapped[list["VideoOutput"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    cost_records: Mapped[list["CostRecord"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class Series(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "series"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    visual_identity_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    glossary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    previous_summaries_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    voice_config_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("voice_configurations.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")

    project: Mapped["Project"] = relationship(back_populates="series")
    chapters: Mapped[list["Chapter"]] = relationship(
        back_populates="series", cascade="all, delete-orphan", order_by="Chapter.chapter_number"
    )


class Chapter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "chapters"
    __table_args__ = (
        UniqueConstraint("series_id", "chapter_number", name="uq_series_chapter_number"),
    )

    series_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("series.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    key_concepts_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    estimated_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    generation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    continuity_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")

    series: Mapped["Series"] = relationship(back_populates="chapters")
    jobs: Mapped[list["GenerationJob"]] = relationship(back_populates="chapter")


class ProviderConfiguration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "provider_configurations"
    __table_args__ = (
        UniqueConstraint("capability", "provider_name", name="uq_capability_provider"),
    )

    capability: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="local")
    requires_api_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class GenerationJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "generation_jobs"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider_config_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("provider_configurations.id", ondelete="SET NULL"), nullable=True
    )
    current_stage: Mapped[str] = mapped_column(String(64), nullable=False, default="initialized")
    current_agent: Mapped[str] = mapped_column(String(64), nullable=False, default="orchestrator")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    progress_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    checkpoint_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    output_dir: Mapped[str] = mapped_column(Text, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project"] = relationship(back_populates="jobs")
    chapter: Mapped["Chapter | None"] = relationship(back_populates="jobs")
    logs: Mapped[list["GenerationLog"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="GenerationLog.created_at"
    )
    cost_records: Mapped[list["CostRecord"]] = relationship(back_populates="job")


class ResearchDocument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "research_documents"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True
    )
    language: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    key_facts_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    disputed_claims_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")

    project: Mapped["Project"] = relationship(back_populates="research_documents")
    sources: Mapped[list["ResearchSource"]] = relationship(
        back_populates="research_document", cascade="all, delete-orphan"
    )


class ResearchSource(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "research_sources"

    research_doc_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    source_language: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    credibility_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    research_document: Mapped["ResearchDocument"] = relationship(back_populates="sources")


class Script(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "scripts"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    language: Mapped[str] = mapped_column(String(64), nullable=False)
    estimated_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    qa_report_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")

    project: Mapped["Project"] = relationship(back_populates="scripts")
    storyboards: Mapped[list["Storyboard"]] = relationship(back_populates="script")
    subtitles: Mapped[list["Subtitle"]] = relationship(back_populates="script")


class Storyboard(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "storyboards"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True
    )
    script_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    visual_style: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False, default="16:9")
    content_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")

    project: Mapped["Project"] = relationship(back_populates="storyboards")
    script: Mapped["Script | None"] = relationship(back_populates="storyboards")
    scenes: Mapped[list["Scene"]] = relationship(
        back_populates="storyboard", cascade="all, delete-orphan", order_by="Scene.scene_number"
    )


class Scene(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "scenes"
    __table_args__ = (
        UniqueConstraint("storyboard_id", "scene_number", name="uq_storyboard_scene_number"),
    )

    storyboard_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("storyboards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scene_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    end_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    narration_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    visual_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    animation_spec_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    overlay_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")

    storyboard: Mapped["Storyboard"] = relationship(back_populates="scenes")
    media_assets: Mapped[list["MediaAsset"]] = relationship(back_populates="scene")


class MediaAsset(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "media_assets"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scene_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    source: Mapped[str] = mapped_column(String(240), nullable=False, default="local_generated")
    license: Mapped[str] = mapped_column(String(120), nullable=False, default="Original / Local")
    attribution: Mapped[str] = mapped_column(Text, nullable=False, default="")
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")

    project: Mapped["Project"] = relationship(back_populates="media_assets")
    scene: Mapped["Scene | None"] = relationship(back_populates="media_assets")


class Subtitle(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "subtitles"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    script_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True
    )
    language: Mapped[str] = mapped_column(String(64), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False, default="srt")
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    sync_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    offset_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    project: Mapped["Project"] = relationship(back_populates="subtitles")
    script: Mapped["Script | None"] = relationship(back_populates="subtitles")


class VideoOutput(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "video_outputs"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    thumbnail_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    qa_report_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost_report_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    resolution: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    fps: Mapped[float] = mapped_column(Float, nullable=False, default=30.0)
    codec: Mapped[str] = mapped_column(String(32), nullable=False, default="h264")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qa_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")

    project: Mapped["Project"] = relationship(back_populates="video_outputs")


class GenerationLog(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "generation_logs"

    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("generation_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stage: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    agent: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    job: Mapped["GenerationJob"] = relationship(back_populates="logs")


class CostRecord(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "cost_records"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("generation_jobs.id", ondelete="SET NULL"), nullable=True
    )
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="local")
    operation: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    units: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    actual_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    user_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="cost_records")
    job: Mapped["GenerationJob | None"] = relationship(back_populates="cost_records")


class UserSettings(Base, TimestampMixin):
    __tablename__ = "user_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default="default")
    default_output_dir: Mapped[str] = mapped_column(Text, nullable=False, default="")
    default_language: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    default_subtitle_language: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    default_voice: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    default_aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False, default="16:9")
    zero_cost_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allow_paid_providers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_budget_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    theme: Mapped[str] = mapped_column(String(24), nullable=False, default="dark")
    hardware_profile_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
