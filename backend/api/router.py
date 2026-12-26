"""REST API router for Phase 2 backend functionality."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database.session import get_db
from backend.providers.storage import StorageProvider, get_storage_provider
from backend.repositories.base import MediaRepository, SettingsRepository
from backend.schemas.api import (
    ConfirmOutputDirRequest,
    DashboardResponse,
    DirectoryBrowseResponse,
    DirectoryMkdirRequest,
    DirectoryValidateRequest,
    DirectoryValidationResponse,
    GenerationLogResponse,
    JobCreateRequest,
    JobResponse,
    MediaAssetResponse,
    ProjectCreateRequest,
    ProjectDetailResponse,
    ProjectResponse,
    ProjectUpdateRequest,
    ProviderConfigResponse,
    ProviderConfigUpdateRequest,
    UserSettingsResponse,
    UserSettingsUpdateRequest,
    VoiceResponse,
)
from backend.services.core import (
    DashboardService,
    JobService,
    NotFoundError,
    PolicyViolationError,
    ProjectService,
    SettingsService,
)

api_router = APIRouter(prefix="/api")


def _handle_service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, (PolicyViolationError, ValueError)):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


# ---------------------------------------------------------------------------
# Health & Dashboard
# ---------------------------------------------------------------------------
@api_router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, object]:
    settings_repo = SettingsRepository(db)
    user_settings = settings_repo.get_user_settings()
    voice_count = len(settings_repo.list_voices())
    app_settings = get_settings()
    return {
        "status": "ok",
        "app": app_settings.app_name,
        "phase": 2,
        "zero_cost_mode": user_settings.zero_cost_mode,
        "database": "connected",
        "local_voices_detected": voice_count,
    }


@api_router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(db: Session = Depends(get_db)) -> DashboardResponse:
    return DashboardService(db).get_summary()


# ---------------------------------------------------------------------------
# Output Folder Selection & Validation (StorageProvider)
# ---------------------------------------------------------------------------
@api_router.get("/storage/default")
def get_default_output_dir(db: Session = Depends(get_db)) -> dict[str, str]:
    settings = SettingsRepository(db).get_user_settings()
    return {"default_output_dir": settings.default_output_dir}


@api_router.post("/storage/select-native")
def select_output_dir_native(
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> dict[str, object]:
    default_dir = SettingsRepository(db).get_user_settings().default_output_dir or None
    chosen = storage.select_directory_native(initial_dir=default_dir)
    if not chosen:
        return {"selected": False, "path": None, "validation": None}
    val = storage.validate_directory(chosen)
    return {
        "selected": True,
        "path": val.path,
        "validation": DirectoryValidationResponse(
            path=val.path,
            exists=val.exists,
            is_directory=val.is_directory,
            is_writable=val.is_writable,
            free_space_gb=val.free_space_gb,
            is_valid=val.is_valid,
            error=val.error,
        ),
    }


@api_router.get("/storage/browse", response_model=DirectoryBrowseResponse)
def browse_directory(
    path: str | None = Query(default=None),
    storage: StorageProvider = Depends(get_storage_provider),
) -> DirectoryBrowseResponse:
    return DirectoryBrowseResponse(**storage.browse_directory(path))


@api_router.post("/storage/mkdir", response_model=DirectoryValidationResponse)
def create_directory(
    payload: DirectoryMkdirRequest,
    storage: StorageProvider = Depends(get_storage_provider),
) -> DirectoryValidationResponse:
    val = storage.create_directory(payload.parent_path, payload.folder_name)
    if not val.is_valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=val.error or "Failed to create folder.")
    return DirectoryValidationResponse(
        path=val.path,
        exists=val.exists,
        is_directory=val.is_directory,
        is_writable=val.is_writable,
        free_space_gb=val.free_space_gb,
        is_valid=val.is_valid,
        error=val.error,
    )


@api_router.post("/storage/validate", response_model=DirectoryValidationResponse)
def validate_directory(
    payload: DirectoryValidateRequest,
    storage: StorageProvider = Depends(get_storage_provider),
) -> DirectoryValidationResponse:
    val = storage.validate_directory(payload.path)
    return DirectoryValidationResponse(
        path=val.path,
        exists=val.exists,
        is_directory=val.is_directory,
        is_writable=val.is_writable,
        free_space_gb=val.free_space_gb,
        is_valid=val.is_valid,
        error=val.error,
    )


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
@api_router.get("/projects", response_model=list[ProjectResponse])
def list_projects(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ProjectResponse]:
    projects = ProjectService(db).list_projects(limit=limit, offset=offset)
    return [ProjectResponse.model_validate(p) for p in projects]


@api_router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    try:
        project = ProjectService(db).create_project(payload)
        return ProjectResponse.model_validate(project)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.get("/projects/{project_id}", response_model=ProjectDetailResponse)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectDetailResponse:
    try:
        svc = ProjectService(db)
        project = svc.get_project(project_id)
        meta = svc.get_project_details_meta(project)
        base = ProjectResponse.model_validate(project).model_dump()
        return ProjectDetailResponse(**base, **meta)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.patch("/projects/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    try:
        project = ProjectService(db).update_project(project_id, payload)
        return ProjectResponse.model_validate(project)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.post("/projects/{project_id}/confirm-output-dir", response_model=ProjectResponse)
def confirm_output_dir(
    project_id: str,
    payload: ConfirmOutputDirRequest,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    try:
        project = ProjectService(db).confirm_output_dir(project_id, payload.output_base_dir)
        return ProjectResponse.model_validate(project)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, db: Session = Depends(get_db)) -> None:
    try:
        ProjectService(db).delete_project(project_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.get("/projects/{project_id}/jobs", response_model=list[JobResponse])
def list_project_jobs(project_id: str, db: Session = Depends(get_db)) -> list[JobResponse]:
    try:
        ProjectService(db).get_project(project_id)
        jobs = JobService(db).list_jobs(project_id=project_id)
        return [JobResponse.model_validate(j) for j in jobs]
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.post(
    "/projects/{project_id}/jobs",
    response_model=JobResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project_job(
    project_id: str,
    payload: JobCreateRequest,
    db: Session = Depends(get_db),
) -> JobResponse:
    try:
        job = JobService(db).create_job(
            project_id=project_id, chapter_id=payload.chapter_id, stage=payload.stage
        )
        return JobResponse.model_validate(job)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


# ---------------------------------------------------------------------------
# Generation Jobs
# ---------------------------------------------------------------------------
@api_router.get("/jobs", response_model=list[JobResponse])
def list_jobs(
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[JobResponse]:
    jobs = JobService(db).list_jobs(project_id=project_id)
    return [JobResponse.model_validate(j) for j in jobs]


@api_router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str, db: Session = Depends(get_db)) -> JobResponse:
    try:
        return JobResponse.model_validate(JobService(db).get_job(job_id))
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.post("/jobs/{job_id}/pause", response_model=JobResponse)
def pause_job(job_id: str, db: Session = Depends(get_db)) -> JobResponse:
    try:
        return JobResponse.model_validate(JobService(db).pause_job(job_id))
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.post("/jobs/{job_id}/resume", response_model=JobResponse)
def resume_job(job_id: str, db: Session = Depends(get_db)) -> JobResponse:
    try:
        return JobResponse.model_validate(JobService(db).resume_job(job_id))
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
def cancel_job(job_id: str, db: Session = Depends(get_db)) -> JobResponse:
    try:
        return JobResponse.model_validate(JobService(db).cancel_job(job_id))
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.get("/jobs/{job_id}/logs", response_model=list[GenerationLogResponse])
def list_job_logs(job_id: str, db: Session = Depends(get_db)) -> list[GenerationLogResponse]:
    try:
        logs = JobService(db).list_logs(job_id)
        return [GenerationLogResponse.model_validate(entry) for entry in logs]
    except Exception as exc:
        raise _handle_service_error(exc) from exc


# ---------------------------------------------------------------------------
# Settings, Providers, Voices & Media Assets
# ---------------------------------------------------------------------------
@api_router.get("/settings", response_model=UserSettingsResponse)
def get_user_settings(db: Session = Depends(get_db)) -> UserSettingsResponse:
    return UserSettingsResponse.model_validate(SettingsService(db).get_settings())


@api_router.patch("/settings", response_model=UserSettingsResponse)
def update_user_settings(
    payload: UserSettingsUpdateRequest,
    db: Session = Depends(get_db),
) -> UserSettingsResponse:
    try:
        return UserSettingsResponse.model_validate(SettingsService(db).update_settings(payload))
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.get("/providers", response_model=list[ProviderConfigResponse])
def list_providers(
    capability: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ProviderConfigResponse]:
    providers = SettingsService(db).list_providers(capability=capability)
    return [ProviderConfigResponse.model_validate(p) for p in providers]


@api_router.patch("/providers/{provider_id}", response_model=ProviderConfigResponse)
def update_provider(
    provider_id: str,
    payload: ProviderConfigUpdateRequest,
    db: Session = Depends(get_db),
) -> ProviderConfigResponse:
    try:
        return ProviderConfigResponse.model_validate(
            SettingsService(db).update_provider(provider_id, payload)
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@api_router.get("/voices", response_model=list[VoiceResponse])
def list_voices(
    language: str | None = Query(default=None),
    gender: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[VoiceResponse]:
    voices = SettingsRepository(db).list_voices(language=language, gender=gender)
    return [VoiceResponse.model_validate(v) for v in voices]


@api_router.get("/assets", response_model=list[MediaAssetResponse])
def list_assets(
    project_id: str | None = Query(default=None),
    asset_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[MediaAssetResponse]:
    assets = MediaRepository(db).list_assets(project_id=project_id, asset_type=asset_type)
    return [MediaAssetResponse.model_validate(a) for a in assets]
