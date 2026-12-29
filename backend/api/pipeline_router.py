"""API routes for Phases 3–9: agents, series/chapters, media, audio, render, pipeline, health."""

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agents.audio_agents import SubtitleAgent, VoiceGenerationAgent
from backend.agents.core_agents import ResearchAgent, ScriptWriterAgent, TopicPlannerAgent
from backend.agents.media_agents import MediaGenerationAgent, QualityReviewAgent, StoryboardAgent
from backend.database.session import get_db
from backend.models import (
    Chapter,
    Project,
    ResearchDocument,
    Script,
    Storyboard,
    Subtitle,
    VideoOutput,
)
from backend.orchestration.workflow import VideoPipelineOrchestrator
from backend.providers.cost_guard import PaidProviderDisabledError
from backend.providers.registry import get_provider_registry
from backend.services.core import NotFoundError, PolicyViolationError, ProjectService
from backend.services.series_service import SeriesService

pipeline_router = APIRouter(prefix="/api")


def _err(exc: Exception) -> HTTPException:
    if isinstance(exc, NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, (PolicyViolationError, PaidProviderDisabledError, ValueError, KeyError)):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


# ---------------------------------------------------------------------------
# Phase 3 & 9: Provider Health & Individual Agent Endpoints
# ---------------------------------------------------------------------------
@pipeline_router.get("/llm/health")
def llm_health(provider: str | None = Query(default=None)) -> dict[str, Any]:
    try:
        llm = get_provider_registry().get_llm(provider)
        h = llm.health_check()
        return {
            "provider_name": h.provider_name,
            "execution_mode": h.execution_mode,
            "available": h.available,
            "model_available": h.model_available,
            "message": h.message,
            "details": h.details,
        }
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.get("/providers/health")
def all_providers_health() -> list[dict[str, Any]]:
    return get_provider_registry().check_all_health()


class StageRunRequest(BaseModel):
    llm_provider: str | None = None
    research_provider: str | None = None
    image_provider: str | None = None
    tts_provider: str | None = None
    video_provider: str | None = None
    chapter_id: str | None = None
    auto_approve_checkpoints: bool = False
    quality_preset: str | None = None
    burn_subtitles: bool = False
    include_subtitles: bool = False
    enable_web_visuals: bool = True
    enable_waveform: bool = False
    force_stages: list[str] = Field(default_factory=list)


class ApprovalRequest(BaseModel):
    status: str = Field(..., pattern="^(pending|approved|rejected)$")


class ChapterCreatePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    summary: str = ""
    key_concepts: list[str] = Field(default_factory=list)
    estimated_duration_sec: int = Field(default=300, ge=30, le=7200)


class ChapterUpdatePayload(BaseModel):
    title: str | None = None
    summary: str | None = None
    key_concepts: list[str] | None = None
    estimated_duration_sec: int | None = None
    continuity_summary: str | None = None


class RoadmapGeneratePayload(BaseModel):
    chapter_count: int = Field(default=10, ge=2, le=25)
    llm_provider: str | None = None
    research_provider: str | None = None


class ReorderPayload(BaseModel):
    ordered_chapter_ids: list[str]


@pipeline_router.post("/projects/{project_id}/research")
def run_research(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        reg = get_provider_registry()
        chapter = db.get(Chapter, body.chapter_id) if body.chapter_id else None
        doc = ResearchAgent(db, reg.get_research(body.research_provider), reg.get_llm(body.llm_provider)).run(project, chapter)
        return {
            "id": doc.id,
            "summary": doc.summary,
            "facts": doc.key_facts_json,
            "disputed_claims": doc.disputed_claims_json,
            "sources": [{"title": s.title, "url": s.url, "language": s.source_language} for s in doc.sources],
            "file_path": doc.file_path,
            "approval_status": doc.approval_status,
        }
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.get("/projects/{project_id}/research")
def list_research(project_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    docs = db.scalars(
        select(ResearchDocument)
        .where(ResearchDocument.project_id == project_id)
        .order_by(ResearchDocument.created_at.desc())
    ).all()
    return [
        {
            "id": d.id,
            "chapter_id": d.chapter_id,
            "language": d.language,
            "summary": d.summary,
            "facts": d.key_facts_json,
            "disputed_claims": d.disputed_claims_json,
            "sources": [{"title": s.title, "url": s.url} for s in d.sources],
            "file_path": d.file_path,
            "approval_status": d.approval_status,
        }
        for d in docs
    ]


@pipeline_router.post("/projects/{project_id}/plan")
def run_plan(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        llm = get_provider_registry().get_llm(body.llm_provider)
        research = db.scalar(
            select(ResearchDocument).where(ResearchDocument.project_id == project.id).order_by(ResearchDocument.created_at.desc())
        )
        return TopicPlannerAgent(db, llm).run_outline(project, research=research)
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/projects/{project_id}/scripts")
def run_script(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        llm = get_provider_registry().get_llm(body.llm_provider)
        chapter = db.get(Chapter, body.chapter_id) if body.chapter_id else None
        research = db.scalar(
            select(ResearchDocument).where(ResearchDocument.project_id == project.id).order_by(ResearchDocument.created_at.desc())
        )
        continuity = SeriesService(db).build_continuity_context(chapter) if chapter else ""
        script = ScriptWriterAgent(db, llm).run(project, research=research, chapter=chapter, continuity_context=continuity)
        return {
            "id": script.id,
            "version": script.version,
            "word_count": script.word_count,
            "estimated_duration_sec": script.estimated_duration_sec,
            "content_path": script.content_path,
            "approval_status": script.approval_status,
        }
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.get("/projects/{project_id}/scripts")
def list_scripts(project_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Script).where(Script.project_id == project_id).order_by(Script.version.desc())
    ).all()
    out = []
    for s in rows:
        content = {}
        if s.content_path and Path(s.content_path).exists():
            content = json.loads(Path(s.content_path).read_text(encoding="utf-8"))
        out.append(
            {
                "id": s.id,
                "version": s.version,
                "language": s.language,
                "word_count": s.word_count,
                "estimated_duration_sec": s.estimated_duration_sec,
                "approval_status": s.approval_status,
                "qa_report": s.qa_report_json,
                "content_path": s.content_path,
                "sections": content.get("sections", []),
                "is_mock": content.get("is_mock", False),
            }
        )
    return out


# ---------------------------------------------------------------------------
# Phase 4: Series & Chapter Management
# ---------------------------------------------------------------------------
def _serialize_chapter(ch: Chapter) -> dict[str, Any]:
    return {
        "id": ch.id,
        "series_id": ch.series_id,
        "chapter_number": ch.chapter_number,
        "title": ch.title,
        "summary": ch.summary,
        "key_concepts": ch.key_concepts_json,
        "estimated_duration_sec": ch.estimated_duration_sec,
        "approval_status": ch.approval_status,
        "generation_status": ch.generation_status,
        "continuity_summary": ch.continuity_summary,
    }


@pipeline_router.get("/projects/{project_id}/series")
def get_project_series(project_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        svc = SeriesService(db)
        series = svc.get_or_create_series(project_id)
        chapters = svc.list_chapters(series.id)
        return {
            "id": series.id,
            "project_id": series.project_id,
            "title": series.title,
            "description": series.description,
            "status": series.status,
            "glossary": series.glossary_json,
            "previous_summaries": series.previous_summaries_json,
            "chapters": [_serialize_chapter(c) for c in chapters],
        }
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/projects/{project_id}/series/roadmap")
def generate_series_roadmap(
    project_id: str, body: RoadmapGeneratePayload, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        reg = get_provider_registry()
        series, chapters = SeriesService(db).generate_roadmap(
            project_id=project_id,
            llm_provider=reg.get_llm(body.llm_provider),
            research_provider=reg.get_research(body.research_provider),
            chapter_count=body.chapter_count,
        )
        return {
            "id": series.id,
            "status": series.status,
            "chapters": [_serialize_chapter(c) for c in chapters],
        }
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/series/{series_id}/chapters", status_code=status.HTTP_201_CREATED)
def add_chapter(series_id: str, body: ChapterCreatePayload, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        ch = SeriesService(db).add_chapter(
            series_id, body.title, body.summary, body.key_concepts, body.estimated_duration_sec
        )
        return _serialize_chapter(ch)
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.patch("/chapters/{chapter_id}")
def update_chapter(chapter_id: str, body: ChapterUpdatePayload, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        ch = SeriesService(db).update_chapter(
            chapter_id,
            title=body.title,
            summary=body.summary,
            key_concepts=body.key_concepts,
            estimated_duration_sec=body.estimated_duration_sec,
            continuity_summary=body.continuity_summary,
        )
        return _serialize_chapter(ch)
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.delete("/chapters/{chapter_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chapter(chapter_id: str, db: Session = Depends(get_db)) -> None:
    try:
        SeriesService(db).delete_chapter(chapter_id)
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/series/{series_id}/chapters/reorder")
def reorder_chapters(series_id: str, body: ReorderPayload, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    try:
        return [_serialize_chapter(c) for c in SeriesService(db).reorder_chapters(series_id, body.ordered_chapter_ids)]
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/chapters/{chapter_id}/approval")
def approve_chapter(chapter_id: str, body: ApprovalRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return _serialize_chapter(SeriesService(db).set_chapter_approval(chapter_id, body.status))
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/series/{series_id}/approve-all")
def approve_all_chapters(series_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    try:
        return [_serialize_chapter(c) for c in SeriesService(db).approve_all_chapters(series_id)]
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/chapters/{chapter_id}/generate")
def generate_chapter(chapter_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        ch = SeriesService(db).get_chapter(chapter_id)
        if ch.approval_status != "approved":
            raise PolicyViolationError("Approve the chapter before generating it.")
        project = db.get(Project, ch.series.project_id)
        if project is None:
            raise NotFoundError("Parent project not found.")
        orch = VideoPipelineOrchestrator(
            db,
            llm_provider_name=body.llm_provider,
            research_provider_name=body.research_provider,
            image_provider_name=body.image_provider,
            tts_provider_name=body.tts_provider,
            video_provider_name=body.video_provider,
        )
        state = orch.run(
            project=project,
            chapter=ch,
            auto_approve_checkpoints=body.auto_approve_checkpoints,
            force_stages=set(body.force_stages),
            quality_preset=body.quality_preset,
            burn_subtitles=body.burn_subtitles,
            include_subtitles=body.include_subtitles,
            enable_web_visuals=body.enable_web_visuals,
            enable_waveform=body.enable_waveform,
        )
        return {"chapter_id": ch.id, "job_id": state.get("job_id"), "completed_stages": state.get("completed_stages", [])}
    except Exception as exc:
        raise _err(exc) from exc


# ---------------------------------------------------------------------------
# Phase 5–8: Storyboard, QA, Media, Voice, Subtitles, Full Pipeline & Reports
# ---------------------------------------------------------------------------
@pipeline_router.post("/projects/{project_id}/storyboards")
def build_storyboard(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        script = db.scalar(select(Script).where(Script.project_id == project.id).order_by(Script.version.desc()))
        if script is None:
            raise PolicyViolationError("Generate a script before creating a storyboard.")
        sb = StoryboardAgent(db, get_provider_registry().get_llm(body.llm_provider)).run(project, script)
        return {"id": sb.id, "scene_count": len(sb.scenes), "content_path": sb.content_path}
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.get("/projects/{project_id}/storyboards")
def list_storyboards(project_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Storyboard).where(Storyboard.project_id == project_id).order_by(Storyboard.version.desc())
    ).all()
    return [
        {
            "id": sb.id,
            "version": sb.version,
            "visual_style": sb.visual_style,
            "aspect_ratio": sb.aspect_ratio,
            "approval_status": sb.approval_status,
            "scenes": [
                {
                    "id": s.id,
                    "scene_number": s.scene_number,
                    "start_sec": s.start_sec,
                    "end_sec": s.end_sec,
                    "duration_sec": s.duration_sec,
                    "overlay_text": s.overlay_text,
                    "visual_prompt": s.visual_prompt,
                    "animation_spec": s.animation_spec_json,
                    "narration_text": s.narration_text,
                }
                for s in sb.scenes
            ],
        }
        for sb in rows
    ]


@pipeline_router.post("/projects/{project_id}/quality-review")
def run_quality_review(project_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        script = db.scalar(select(Script).where(Script.project_id == project.id).order_by(Script.version.desc()))
        if script is None:
            raise PolicyViolationError("No script available to review.")
        research = db.scalar(select(ResearchDocument).where(ResearchDocument.project_id == project.id).order_by(ResearchDocument.created_at.desc()))
        return QualityReviewAgent(db).review_script(project, script, research)
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/projects/{project_id}/media/generate")
def generate_media(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        sb = db.scalar(select(Storyboard).where(Storyboard.project_id == project.id).order_by(Storyboard.version.desc()))
        if sb is None:
            raise PolicyViolationError("Create a storyboard before generating media assets.")
        assets = MediaGenerationAgent(db, get_provider_registry().get_image(body.image_provider)).run(
            project,
            sb,
            enable_web_visuals=body.enable_web_visuals,
            burn_subtitles=body.burn_subtitles,
        )
        return {"asset_count": len(assets)}
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/projects/{project_id}/voice/generate")
def generate_voice(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        sb = db.scalar(select(Storyboard).where(Storyboard.project_id == project.id).order_by(Storyboard.version.desc()))
        if sb is None:
            raise PolicyViolationError("Create a storyboard before generating voice narration.")
        return VoiceGenerationAgent(db, get_provider_registry().get_tts(body.tts_provider)).run(project, sb)
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.post("/projects/{project_id}/subtitles/generate")
def generate_subtitles(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        sb = db.scalar(select(Storyboard).where(Storyboard.project_id == project.id).order_by(Storyboard.version.desc()))
        if sb is None:
            raise PolicyViolationError("Create a storyboard before generating subtitles.")
        reg = get_provider_registry()
        return SubtitleAgent(db, reg.get_subtitle(), reg.get_llm(body.llm_provider)).run(project, sb)
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.get("/projects/{project_id}/subtitles")
def list_subtitles(project_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Subtitle).where(Subtitle.project_id == project_id)).all()
    return [
        {"id": r.id, "language": r.language, "format": r.format, "file_path": r.file_path, "sync_status": r.sync_status}
        for r in rows
    ]


@pipeline_router.get("/subtitles/{subtitle_id}/preview")
def preview_subtitle(subtitle_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    row = db.get(Subtitle, subtitle_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Subtitle not found.")
    path = Path(row.file_path)
    content = path.read_text(encoding="utf-8")[:6000] if path.exists() else ""
    return {"id": row.id, "language": row.language, "format": row.format, "content": content}


@pipeline_router.post("/projects/{project_id}/pipeline/run")
def run_full_pipeline(project_id: str, body: StageRunRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        project = ProjectService(db).get_project(project_id)
        chapter = db.get(Chapter, body.chapter_id) if body.chapter_id else None
        orch = VideoPipelineOrchestrator(
            db,
            llm_provider_name=body.llm_provider,
            research_provider_name=body.research_provider,
            image_provider_name=body.image_provider,
            tts_provider_name=body.tts_provider,
            video_provider_name=body.video_provider,
        )
        state = orch.run(
            project=project,
            chapter=chapter,
            auto_approve_checkpoints=body.auto_approve_checkpoints,
            force_stages=set(body.force_stages),
            quality_preset=body.quality_preset,
            burn_subtitles=body.burn_subtitles,
            include_subtitles=body.include_subtitles,
            enable_web_visuals=body.enable_web_visuals,
            enable_waveform=body.enable_waveform,
        )
        video_out_id = state.get("video_output_id")
        video_file_path = None
        if video_out_id:
            vo = db.get(VideoOutput, video_out_id)
            if vo and vo.file_path:
                video_file_path = vo.file_path
        return {
            "job_id": state.get("job_id"),
            "completed_stages": state.get("completed_stages", []),
            "current_stage": state.get("current_stage"),
            "stopped_for_approval": state.get("stopped_for_approval", False),
            "video_output_id": video_out_id,
            "video_file_path": video_file_path,
        }
    except Exception as exc:
        raise _err(exc) from exc


@pipeline_router.get("/projects/{project_id}/reports")
def get_project_reports(project_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    base = Path(project.output_dir)

    def _read_json(rel: str) -> Any:
        p = base / rel
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    outputs = db.scalars(select(VideoOutput).where(VideoOutput.project_id == project_id)).all()
    return {
        "quality_review": _read_json("reports/quality_review.json"),
        "final_quality_report": _read_json("reports/final_quality_report.json"),
        "cost_report": _read_json("reports/cost_report.json"),
        "youtube_metadata": _read_json("metadata/youtube_metadata.json"),
        "licenses": _read_json("metadata/licenses.json"),
        "video_outputs": [
            {
                "id": o.id,
                "file_path": o.file_path,
                "thumbnail_path": o.thumbnail_path,
                "duration_sec": o.duration_sec,
                "resolution": o.resolution,
                "codec": o.codec,
                "qa_passed": o.qa_passed,
            }
            for o in outputs
        ],
    }
