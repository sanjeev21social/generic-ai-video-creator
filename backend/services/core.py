"""Core Phase 2 services enforcing zero-cost mode and mandatory output folders."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.base import utc_now
from backend.models import (
    Chapter,
    CostRecord,
    GenerationJob,
    GenerationLog,
    MediaAsset,
    Project,
    ProviderConfiguration,
    Series,
    UserSettings,
)
from backend.providers.storage import StorageProvider, get_storage_provider
from backend.repositories.base import (
    JobRepository,
    MediaRepository,
    ProjectRepository,
    SettingsRepository,
)
from backend.schemas.api import (
    DashboardResponse,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    ProviderConfigUpdateRequest,
    UserSettingsUpdateRequest,
)
from backend.utils.logging import redact_secrets


class PolicyViolationError(ValueError):
    """Raised when zero-cost or mandatory output-folder rules are violated."""


class NotFoundError(LookupError):
    """Raised when a requested entity does not exist."""


class ProjectService:
    def __init__(self, session: Session, storage: StorageProvider | None = None) -> None:
        self.session = session
        self.storage = storage or get_storage_provider()
        self.repo = ProjectRepository(session)
        self.settings_repo = SettingsRepository(session)

    def create_project(self, payload: ProjectCreateRequest) -> Project:
        if not payload.output_dir_confirmed:
            raise PolicyViolationError(
                "Output directory must be explicitly confirmed before creating a project."
            )

        user_settings = self.settings_repo.get_user_settings()
        if user_settings.zero_cost_mode and (not payload.zero_cost_mode or payload.budget_usd > 0):
            raise PolicyViolationError(
                "Zero-cost mode is active globally. Disable zero-cost mode in Settings with "
                "explicit confirmation before setting a paid budget."
            )

        tree = self.storage.ensure_project_tree(payload.output_base_dir, payload.name)
        subtitle_lang = (payload.subtitle_language or payload.language).strip()

        project = Project(
            name=payload.name,
            slug=tree["project_slug"],
            topic=payload.topic,
            category=payload.category,
            video_type=payload.video_type,
            duration_target_sec=payload.duration_target_sec,
            language=payload.language,
            subtitle_language=subtitle_lang,
            audience=payload.audience,
            narration_voice=payload.narration_voice,
            accent=payload.accent,
            visual_style=payload.visual_style,
            aspect_ratio=payload.aspect_ratio,
            music_enabled=payload.music_enabled,
            music_track_id=payload.music_track_id,
            additional_instructions=payload.additional_instructions,
            output_base_dir=tree["base_dir"],
            output_dir=tree["project_dir"],
            output_dir_confirmed=True,
            zero_cost_mode=payload.zero_cost_mode,
            budget_usd=0.0 if payload.zero_cost_mode else payload.budget_usd,
            status="draft",
        )
        created = self.repo.create(project)

        # Remember last used directory as default for the next project
        user_settings.default_output_dir = tree["base_dir"]
        self.settings_repo.save_user_settings(user_settings)

        # Initialize Series record if chapter-wise mode is selected
        if created.video_type == "series":
            series = Series(
                project_id=created.id,
                title=created.name,
                description=created.topic,
                visual_identity_json={
                    "visual_style": created.visual_style,
                    "aspect_ratio": created.aspect_ratio,
                },
                glossary_json={},
                previous_summaries_json=[],
                status="draft",
            )
            self.session.add(series)
            self.session.commit()

        return created

    def list_projects(self, limit: int = 100, offset: int = 0) -> Sequence[Project]:
        return self.repo.list_all(limit=limit, offset=offset)

    def get_project(self, project_id: str) -> Project:
        project = self.repo.get(project_id)
        if project is None:
            raise NotFoundError(f"Project '{project_id}' not found.")
        return project

    def get_project_details_meta(self, project: Project) -> dict[str, object]:
        directory_tree = (
            self.storage.inspect_project_tree(project.output_dir)
            if project.output_dir
            else []
        )
        job_count = len(project.jobs)
        asset_count = len(project.media_assets)
        chapter_count = sum(
            len(
                self.session.scalars(
                    select(Chapter).where(Chapter.series_id == s.id)
                ).all()
            )
            for s in project.series
        )
        return {
            "directory_tree": directory_tree,
            "job_count": job_count,
            "asset_count": asset_count,
            "chapter_count": chapter_count,
        }

    def update_project(self, project_id: str, payload: ProjectUpdateRequest) -> Project:
        project = self.get_project(project_id)
        for field_name, value in payload.model_dump(exclude_unset=True).items():
            setattr(project, field_name, value)
        return self.repo.update(project)

    def confirm_output_dir(self, project_id: str, output_base_dir: str) -> Project:
        project = self.get_project(project_id)
        tree = self.storage.ensure_project_tree(output_base_dir, project.name)
        project.output_base_dir = tree["base_dir"]
        project.output_dir = tree["project_dir"]
        project.slug = tree["project_slug"]
        project.output_dir_confirmed = True
        updated = self.repo.update(project)

        user_settings = self.settings_repo.get_user_settings()
        user_settings.default_output_dir = tree["base_dir"]
        self.settings_repo.save_user_settings(user_settings)
        return updated

    def delete_project(self, project_id: str) -> None:
        project = self.get_project(project_id)
        self.repo.delete(project)


class JobService:
    ACTIVE_STATUSES = ("pending", "running", "awaiting_approval")

    def __init__(self, session: Session, storage: StorageProvider | None = None) -> None:
        self.session = session
        self.storage = storage or get_storage_provider()
        self.repo = JobRepository(session)
        self.project_repo = ProjectRepository(session)

    def create_job(self, project_id: str, chapter_id: str | None = None, stage: str = "research") -> GenerationJob:
        project = self.project_repo.get(project_id)
        if project is None:
            raise NotFoundError(f"Project '{project_id}' not found.")

        if not project.output_dir_confirmed or not project.output_dir:
            raise PolicyViolationError(
                "Cannot start generation job until output directory is confirmed."
            )

        validation = self.storage.validate_directory(project.output_dir)
        if not validation.is_valid:
            raise PolicyViolationError(
                validation.error or "Configured output directory is unavailable or not writable."
            )

        job = GenerationJob(
            project_id=project.id,
            chapter_id=chapter_id,
            current_stage=stage,
            current_agent="orchestrator",
            status="pending",
            progress_pct=0.0,
            checkpoint_ref=f"stage:{stage}",
            output_dir=project.output_dir,
            started_at=utc_now(),
        )
        created = self.repo.create(job)
        self.append_log(
            created.id,
            stage=stage,
            agent="orchestrator",
            level="INFO",
            message=(
                f"Job queued with confirmed output directory '{created.output_dir}'. "
                "Agent execution begins in Phase 3+."
            ),
        )
        # Record zero-cost initialization row
        self.session.add(
            CostRecord(
                project_id=project.id,
                job_id=created.id,
                provider_name="local_orchestrator",
                model_name="",
                execution_mode="local",
                operation="job_initialized",
                units=0.0,
                estimated_usd=0.0,
                actual_usd=0.0,
                user_approved=True,
            )
        )
        project.status = "queued"
        self.session.add(project)
        self.session.commit()
        return created

    def list_jobs(self, project_id: str | None = None) -> Sequence[GenerationJob]:
        return self.repo.list_all(project_id=project_id)

    def get_job(self, job_id: str) -> GenerationJob:
        job = self.repo.get(job_id)
        if job is None:
            raise NotFoundError(f"Job '{job_id}' not found.")
        return job

    def pause_job(self, job_id: str) -> GenerationJob:
        job = self.get_job(job_id)
        if job.status in {"completed", "cancelled"}:
            raise PolicyViolationError(f"Cannot pause a job with status '{job.status}'.")
        job.status = "paused"
        updated = self.repo.update(job)
        self.append_log(job.id, job.current_stage, job.current_agent, "INFO", "Job paused by user.")
        return updated

    def resume_job(self, job_id: str) -> GenerationJob:
        job = self.get_job(job_id)
        if job.status not in {"paused", "failed"}:
            raise PolicyViolationError(f"Cannot resume a job with status '{job.status}'.")
        validation = self.storage.validate_directory(job.output_dir)
        if not validation.is_valid:
            raise PolicyViolationError(
                f"Cannot resume: stored output directory is invalid ({validation.error})."
            )
        job.status = "pending"
        job.error_message = None
        updated = self.repo.update(job)
        self.append_log(
            job.id,
            job.current_stage,
            job.current_agent,
            "INFO",
            f"Job resumed from checkpoint '{job.checkpoint_ref}' using '{job.output_dir}'.",
        )
        return updated

    def cancel_job(self, job_id: str) -> GenerationJob:
        job = self.get_job(job_id)
        if job.status == "completed":
            raise PolicyViolationError("Cannot cancel a completed job.")
        job.status = "cancelled"
        job.completed_at = utc_now()
        updated = self.repo.update(job)
        self.append_log(job.id, job.current_stage, job.current_agent, "WARNING", "Job cancelled by user.")
        return updated

    def append_log(
        self,
        job_id: str,
        stage: str,
        agent: str,
        level: str,
        message: str,
        details: dict[str, object] | None = None,
    ) -> GenerationLog:
        log = GenerationLog(
            job_id=job_id,
            stage=stage,
            agent=agent,
            level=level.upper(),
            message=redact_secrets(message),
            details_json=details or {},
        )
        return self.repo.add_log(log)

    def list_logs(self, job_id: str) -> Sequence[GenerationLog]:
        self.get_job(job_id)
        return self.repo.list_logs(job_id)


class SettingsService:
    def __init__(self, session: Session, storage: StorageProvider | None = None) -> None:
        self.session = session
        self.storage = storage or get_storage_provider()
        self.repo = SettingsRepository(session)

    def get_settings(self) -> UserSettings:
        return self.repo.get_user_settings()

    def update_settings(self, payload: UserSettingsUpdateRequest) -> UserSettings:
        settings = self.repo.get_user_settings()

        if payload.default_output_dir is not None and payload.default_output_dir.strip():
            validation = self.storage.validate_directory(payload.default_output_dir)
            if not validation.is_valid:
                raise PolicyViolationError(validation.error or "Invalid default output directory.")
            settings.default_output_dir = validation.path

        # Guard paid activation behind explicit confirmation
        turning_on_paid = (
            payload.allow_paid_providers is True
            or payload.zero_cost_mode is False
            or (payload.default_budget_usd is not None and payload.default_budget_usd > 0)
        )
        if turning_on_paid and not payload.explicit_paid_confirmation:
            raise PolicyViolationError(
                "Explicit confirmation is required to disable zero-cost mode or allow paid providers."
            )

        if payload.zero_cost_mode is not None:
            settings.zero_cost_mode = payload.zero_cost_mode
            if payload.zero_cost_mode:
                settings.allow_paid_providers = False
                settings.default_budget_usd = 0.0
                # Disable any enabled paid providers immediately
                for prov in self.repo.list_providers():
                    if prov.execution_mode == "paid" and prov.is_enabled:
                        prov.is_enabled = False
                        prov.is_default = False
                        self.session.add(prov)

        if payload.allow_paid_providers is not None:
            settings.allow_paid_providers = payload.allow_paid_providers
        if payload.default_budget_usd is not None and not settings.zero_cost_mode:
            settings.default_budget_usd = payload.default_budget_usd
        if payload.default_language is not None:
            settings.default_language = payload.default_language.strip()
        if payload.default_subtitle_language is not None:
            settings.default_subtitle_language = payload.default_subtitle_language.strip()
        if payload.default_voice is not None:
            settings.default_voice = payload.default_voice.strip()
        if payload.default_aspect_ratio is not None:
            settings.default_aspect_ratio = payload.default_aspect_ratio
        if payload.theme is not None:
            settings.theme = payload.theme

        return self.repo.save_user_settings(settings)

    def list_providers(self, capability: str | None = None) -> Sequence[ProviderConfiguration]:
        return self.repo.list_providers(capability=capability)

    def update_provider(
        self, provider_id: str, payload: ProviderConfigUpdateRequest
    ) -> ProviderConfiguration:
        provider = self.repo.get_provider(provider_id)
        if provider is None:
            raise NotFoundError(f"Provider '{provider_id}' not found.")

        settings = self.repo.get_user_settings()
        if provider.execution_mode == "paid" and (
            payload.is_enabled is True or payload.is_default is True
        ):
            if settings.zero_cost_mode or not settings.allow_paid_providers:
                raise PolicyViolationError(
                    f"Cannot enable paid provider '{provider.display_name}' while Zero-Cost Mode is active."
                )
            if not payload.explicit_paid_approval:
                raise PolicyViolationError(
                    f"Explicit user approval is required to activate paid provider '{provider.display_name}'."
                )

        if payload.is_enabled is not None:
            provider.is_enabled = payload.is_enabled
        if payload.model_name is not None:
            provider.model_name = payload.model_name.strip()
        if payload.is_default is True:
            for sibling in self.repo.list_providers(capability=provider.capability):
                if sibling.id != provider.id and sibling.is_default:
                    sibling.is_default = False
                    self.session.add(sibling)
            provider.is_default = True
            provider.is_enabled = True
        elif payload.is_default is False:
            provider.is_default = False

        return self.repo.save_provider(provider)


class DashboardService:
    def __init__(self, session: Session) -> None:
        self.project_repo = ProjectRepository(session)
        self.job_repo = JobRepository(session)
        self.media_repo = MediaRepository(session)
        self.settings_repo = SettingsRepository(session)

    def get_summary(self) -> DashboardResponse:
        user_settings = self.settings_repo.get_user_settings()
        recent = list(self.project_repo.list_all(limit=6))
        return DashboardResponse(
            total_projects=self.project_repo.count(),
            videos_generated=self.media_repo.count_videos_generated(),
            active_jobs=self.job_repo.count_by_statuses(JobService.ACTIVE_STATUSES),
            completed_projects=self.project_repo.count_by_status("completed"),
            failed_jobs=self.job_repo.count_by_statuses(("failed",)),
            zero_cost_mode=user_settings.zero_cost_mode,
            default_output_dir=user_settings.default_output_dir,
            recent_projects=recent,
        )
