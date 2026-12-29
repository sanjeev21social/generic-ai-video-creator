"""Pydantic v2 API schemas covering all 16 creation inputs and studio resources."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Storage / Output Folder Schemas
# ---------------------------------------------------------------------------
class DirectoryValidateRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=2048)


class DirectoryMkdirRequest(BaseModel):
    parent_path: str = Field(..., min_length=1, max_length=2048)
    folder_name: str = Field(..., min_length=1, max_length=120)


class DirectoryValidationResponse(BaseModel):
    path: str
    exists: bool
    is_directory: bool
    is_writable: bool
    free_space_gb: float
    is_valid: bool
    error: str | None = None


class DirectoryBrowseEntry(BaseModel):
    name: str
    path: str
    writable: bool


class DirectoryBrowseResponse(BaseModel):
    current_path: str
    parent_path: str | None = None
    home_path: str
    entries: list[DirectoryBrowseEntry]


class DirectoryTreeItem(BaseModel):
    name: str
    path: str
    exists: bool
    file_count: int


# ---------------------------------------------------------------------------
# Project Schemas (all 16 required inputs)
# ---------------------------------------------------------------------------
VideoType = Literal["individual", "series"]
AspectRatio = Literal["16:9", "9:16", "1:1"]


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    topic: str = Field(..., min_length=1, max_length=500)
    category: str = Field(..., min_length=1, max_length=120)
    video_type: VideoType = "individual"
    duration_target_sec: int = Field(default=300, ge=30, le=7200)
    language: str = Field(..., min_length=1, max_length=64)
    subtitle_language: str | None = Field(default=None, max_length=64)
    audience: str = Field(default="general", min_length=1, max_length=120)
    narration_voice: str = Field(default="", max_length=128)
    accent: str = Field(default="", max_length=64)
    visual_style: str = Field(default="animated_explainer", min_length=1, max_length=120)
    aspect_ratio: AspectRatio = "16:9"
    music_enabled: bool = False
    music_track_id: str | None = Field(default=None, max_length=128)
    additional_instructions: str = Field(default="", max_length=20000)
    output_base_dir: str = Field(..., min_length=1, max_length=2048)
    output_dir_confirmed: bool = False
    zero_cost_mode: bool = True
    budget_usd: float = Field(default=0.0, ge=0.0, le=10000.0)

    @field_validator("name", "topic", "category", "language", "output_base_dir")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace.")
        return stripped


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    topic: str | None = Field(default=None, min_length=1, max_length=500)
    category: str | None = Field(default=None, min_length=1, max_length=120)
    duration_target_sec: int | None = Field(default=None, ge=30, le=7200)
    language: str | None = Field(default=None, min_length=1, max_length=64)
    subtitle_language: str | None = Field(default=None, max_length=64)
    audience: str | None = Field(default=None, min_length=1, max_length=120)
    narration_voice: str | None = Field(default=None, max_length=128)
    accent: str | None = Field(default=None, max_length=64)
    visual_style: str | None = Field(default=None, min_length=1, max_length=120)
    aspect_ratio: AspectRatio | None = None
    music_enabled: bool | None = None
    music_track_id: str | None = None
    additional_instructions: str | None = None


class ConfirmOutputDirRequest(BaseModel):
    output_base_dir: str = Field(..., min_length=1, max_length=2048)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    topic: str
    category: str
    video_type: str
    duration_target_sec: int
    language: str
    subtitle_language: str
    audience: str
    narration_voice: str
    accent: str
    visual_style: str
    aspect_ratio: str
    music_enabled: bool
    music_track_id: str | None
    additional_instructions: str
    output_base_dir: str
    output_dir: str
    output_dir_confirmed: bool
    zero_cost_mode: bool
    budget_usd: float
    status: str
    created_at: datetime
    updated_at: datetime


class ProjectDetailResponse(ProjectResponse):
    directory_tree: list[DirectoryTreeItem] = []
    job_count: int = 0
    asset_count: int = 0
    chapter_count: int = 0


# ---------------------------------------------------------------------------
# Generation Job Schemas
# ---------------------------------------------------------------------------
class JobCreateRequest(BaseModel):
    chapter_id: str | None = None
    stage: str = Field(default="research", max_length=64)


class GenerationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_id: str
    stage: str
    agent: str
    level: str
    message: str
    details_json: dict[str, Any]
    created_at: datetime


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    chapter_id: str | None
    current_stage: str
    current_agent: str
    status: str
    progress_pct: float
    checkpoint_ref: str | None
    output_dir: str
    error_message: str | None
    retry_count: int
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Settings, Providers, Voices & Assets
# ---------------------------------------------------------------------------
class UserSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    default_output_dir: str
    default_language: str
    default_subtitle_language: str
    default_voice: str
    default_aspect_ratio: str
    zero_cost_mode: bool
    allow_paid_providers: bool
    default_budget_usd: float
    theme: str
    hardware_profile_json: dict[str, Any]
    updated_at: datetime


class UserSettingsUpdateRequest(BaseModel):
    default_output_dir: str | None = None
    default_language: str | None = None
    default_subtitle_language: str | None = None
    default_voice: str | None = None
    default_aspect_ratio: AspectRatio | None = None
    zero_cost_mode: bool | None = None
    allow_paid_providers: bool | None = None
    default_budget_usd: float | None = Field(default=None, ge=0.0, le=10000.0)
    theme: Literal["dark", "light"] | None = None
    explicit_paid_confirmation: bool = False


class ProviderConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    capability: str
    provider_name: str
    display_name: str
    execution_mode: str
    requires_api_key: bool
    is_enabled: bool
    is_default: bool
    model_name: str
    description: str
    config_json: dict[str, Any]


class ProviderConfigUpdateRequest(BaseModel):
    is_enabled: bool | None = None
    is_default: bool | None = None
    model_name: str | None = None
    explicit_paid_approval: bool = False


class VoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    provider: str
    voice_id: str
    display_name: str
    language: str
    accent: str
    gender: str


class MediaAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    scene_id: str | None
    asset_type: str
    file_path: str
    mime_type: str
    source: str
    license: str
    width: int | None
    height: int | None
    duration_sec: float | None
    approval_status: str
    created_at: datetime


class DashboardResponse(BaseModel):
    total_projects: int
    videos_generated: int
    active_jobs: int
    completed_projects: int
    failed_jobs: int
    zero_cost_mode: bool
    default_output_dir: str
    recent_projects: list[ProjectResponse]
