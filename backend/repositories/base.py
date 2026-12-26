"""Repository abstractions isolating SQLAlchemy queries from services."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import (
    GenerationJob,
    GenerationLog,
    MediaAsset,
    Project,
    ProviderConfiguration,
    UserSettings,
    VideoOutput,
    VoiceConfiguration,
)


class ProjectRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, project: Project) -> Project:
        self.session.add(project)
        self.session.commit()
        self.session.refresh(project)
        return project

    def get(self, project_id: str) -> Project | None:
        return self.session.get(Project, project_id)

    def list_all(self, limit: int = 100, offset: int = 0) -> Sequence[Project]:
        stmt = select(Project).order_by(Project.created_at.desc()).offset(offset).limit(limit)
        return self.session.scalars(stmt).all()

    def count(self) -> int:
        return int(self.session.scalar(select(func.count(Project.id))) or 0)

    def count_by_status(self, status: str) -> int:
        stmt = select(func.count(Project.id)).where(Project.status == status)
        return int(self.session.scalar(stmt) or 0)

    def update(self, project: Project) -> Project:
        self.session.add(project)
        self.session.commit()
        self.session.refresh(project)
        return project

    def delete(self, project: Project) -> None:
        self.session.delete(project)
        self.session.commit()


class JobRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, job: GenerationJob) -> GenerationJob:
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job

    def get(self, job_id: str) -> GenerationJob | None:
        return self.session.get(GenerationJob, job_id)

    def list_all(self, project_id: str | None = None, limit: int = 100) -> Sequence[GenerationJob]:
        stmt = select(GenerationJob).order_by(GenerationJob.created_at.desc()).limit(limit)
        if project_id:
            stmt = stmt.where(GenerationJob.project_id == project_id)
        return self.session.scalars(stmt).all()

    def count_by_statuses(self, statuses: Sequence[str]) -> int:
        stmt = select(func.count(GenerationJob.id)).where(GenerationJob.status.in_(statuses))
        return int(self.session.scalar(stmt) or 0)

    def update(self, job: GenerationJob) -> GenerationJob:
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job

    def add_log(self, log: GenerationLog) -> GenerationLog:
        self.session.add(log)
        self.session.commit()
        self.session.refresh(log)
        return log

    def list_logs(self, job_id: str) -> Sequence[GenerationLog]:
        stmt = (
            select(GenerationLog)
            .where(GenerationLog.job_id == job_id)
            .order_by(GenerationLog.created_at.asc())
        )
        return self.session.scalars(stmt).all()


class SettingsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_user_settings(self) -> UserSettings:
        settings = self.session.get(UserSettings, "default")
        if settings is None:
            settings = UserSettings(id="default")
            self.session.add(settings)
            self.session.commit()
            self.session.refresh(settings)
        return settings

    def save_user_settings(self, settings: UserSettings) -> UserSettings:
        self.session.add(settings)
        self.session.commit()
        self.session.refresh(settings)
        return settings

    def list_providers(self, capability: str | None = None) -> Sequence[ProviderConfiguration]:
        stmt = select(ProviderConfiguration).order_by(
            ProviderConfiguration.capability.asc(),
            ProviderConfiguration.execution_mode.asc(),
            ProviderConfiguration.display_name.asc(),
        )
        if capability:
            stmt = stmt.where(ProviderConfiguration.capability == capability)
        return self.session.scalars(stmt).all()

    def get_provider(self, provider_id: str) -> ProviderConfiguration | None:
        return self.session.get(ProviderConfiguration, provider_id)

    def save_provider(self, provider: ProviderConfiguration) -> ProviderConfiguration:
        self.session.add(provider)
        self.session.commit()
        self.session.refresh(provider)
        return provider

    def list_voices(
        self, language: str | None = None, gender: str | None = None
    ) -> Sequence[VoiceConfiguration]:
        stmt = select(VoiceConfiguration).order_by(
            VoiceConfiguration.language.asc(), VoiceConfiguration.display_name.asc()
        )
        if language:
            lang_prefix = language.strip().lower().split("-")[0].split("_")[0]
            stmt = stmt.where(VoiceConfiguration.language.ilike(f"{lang_prefix}%"))
        if gender and gender.lower() in {"male", "female", "unknown"}:
            stmt = stmt.where(VoiceConfiguration.gender == gender.lower())
        return self.session.scalars(stmt).all()


class MediaRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def count_videos_generated(self) -> int:
        return int(self.session.scalar(select(func.count(VideoOutput.id))) or 0)

    def list_assets(
        self, project_id: str | None = None, asset_type: str | None = None
    ) -> Sequence[MediaAsset]:
        stmt = select(MediaAsset).order_by(MediaAsset.created_at.desc())
        if project_id:
            stmt = stmt.where(MediaAsset.project_id == project_id)
        if asset_type:
            stmt = stmt.where(MediaAsset.asset_type == asset_type)
        return self.session.scalars(stmt).all()
