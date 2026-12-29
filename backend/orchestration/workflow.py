"""Phase 8: LangGraph end-to-end sequential orchestrator with checkpoint recovery."""

from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agents.audio_agents import SubtitleAgent, VoiceGenerationAgent
from backend.agents.core_agents import ResearchAgent, ScriptWriterAgent, TopicPlannerAgent
from backend.agents.media_agents import MediaGenerationAgent, QualityReviewAgent, StoryboardAgent
from backend.agents.render_agents import FinalQualityAgent, VideoEditingAgent
from backend.database.base import utc_now
from backend.models import (
    Chapter,
    GenerationJob,
    Project,
    ResearchDocument,
    Script,
    Storyboard,
    VideoOutput,
)
from backend.providers.registry import ProviderRegistry, get_provider_registry
from backend.providers.storage import StorageProvider, get_storage_provider
from backend.services.core import JobService, PolicyViolationError
from backend.services.series_service import SeriesService

PIPELINE_STAGES: tuple[str, ...] = (
    "research",
    "plan",
    "script",
    "quality_review",
    "storyboard",
    "media",
    "voice",
    "subtitles",
    "render",
    "final_qa",
)


class PipelineState(TypedDict, total=False):
    project_id: str
    job_id: str
    chapter_id: str | None
    completed_stages: list[str]
    current_stage: str
    stopped_for_approval: bool
    research_doc_id: str | None
    outline: dict[str, Any]
    script_id: str | None
    qa_report: dict[str, Any]
    storyboard_id: str | None
    voice_info: dict[str, Any]
    subtitle_info: dict[str, Any]
    render_bundle: dict[str, Any]
    video_output_id: str | None
    error: str | None


class VideoPipelineOrchestrator:
    """Sequential, low-RAM LangGraph orchestrator with persistent SQLite checkpoints."""

    def __init__(
        self,
        session: Session,
        registry: ProviderRegistry | None = None,
        storage: StorageProvider | None = None,
        llm_provider_name: str | None = None,
        research_provider_name: str | None = None,
        image_provider_name: str | None = None,
        tts_provider_name: str | None = None,
        video_provider_name: str | None = None,
    ) -> None:
        self.session = session
        self.registry = registry or get_provider_registry()
        self.storage = storage or get_storage_provider()
        self.job_service = JobService(session, self.storage)
        self.llm_name = llm_provider_name
        self.research_name = research_provider_name
        self.image_name = image_provider_name
        self.tts_name = tts_provider_name
        self.video_name = video_provider_name

    def _log(self, job: GenerationJob, stage: str, agent: str, message: str, level: str = "INFO") -> None:
        job.current_stage = stage
        job.current_agent = agent
        idx = PIPELINE_STAGES.index(stage) if stage in PIPELINE_STAGES else 0
        job.progress_pct = round(((idx + 1) / len(PIPELINE_STAGES)) * 100.0, 1)
        job.checkpoint_ref = f"stage:{stage}"
        self.session.add(job)
        self.session.commit()
        self.job_service.append_log(job.id, stage, agent, level, message)

    def _load_existing_completed(self, project: Project, chapter: Chapter | None) -> list[str]:
        done: list[str] = []
        ch_id = chapter.id if chapter else None
        research = self.session.scalar(
            select(ResearchDocument).where(
                ResearchDocument.project_id == project.id, ResearchDocument.chapter_id == ch_id
            )
        )
        if research is not None:
            done.append("research")
        if (Path(project.output_dir) / "metadata" / "roadmap.json").exists():
            done.append("plan")
        script = self.session.scalar(
            select(Script).where(Script.project_id == project.id, Script.chapter_id == ch_id)
        )
        if script is not None:
            done.append("script")
            if script.qa_report_json:
                done.append("quality_review")
        sb = self.session.scalar(
            select(Storyboard).where(Storyboard.project_id == project.id, Storyboard.chapter_id == ch_id)
        )
        if sb is not None:
            done.append("storyboard")
        return done

    def run(
        self,
        project: Project,
        job: GenerationJob | None = None,
        chapter: Chapter | None = None,
        auto_approve_checkpoints: bool = False,
        force_stages: set[str] | None = None,
        quality_preset: str | None = None,
        burn_subtitles: bool = False,
        include_subtitles: bool = False,
        enable_web_visuals: bool = True,
        enable_waveform: bool = False,
    ) -> dict[str, Any]:
        if not project.output_dir_confirmed or not project.output_dir:
            raise PolicyViolationError("Output directory must be confirmed before running pipeline.")
        validation = self.storage.validate_directory(project.output_dir)
        if not validation.is_valid:
            raise PolicyViolationError(validation.error or "Output directory is not writable.")

        active_job = job or self.job_service.create_job(
            project.id, chapter_id=chapter.id if chapter else None, stage="research"
        )
        active_job.status = "running"
        active_job.error_message = None
        self.session.add(active_job)
        self.session.commit()

        llm = self.registry.get_llm(self.llm_name)
        research_prov = self.registry.get_research(self.research_name)
        image_prov = self.registry.get_image(self.image_name)
        tts_prov = self.registry.get_tts(self.tts_name)
        sub_prov = self.registry.get_subtitle()
        music_prov = self.registry.get_music()
        video_prov = self.registry.get_video(self.video_name)

        forced = force_stages or set()
        already_done = [
            s for s in self._load_existing_completed(project, chapter) if s not in forced
        ]
        series_svc = SeriesService(self.session)
        ch_id = chapter.id if chapter else None

        def _latest_research() -> ResearchDocument | None:
            return self.session.scalar(
                select(ResearchDocument)
                .where(ResearchDocument.project_id == project.id, ResearchDocument.chapter_id == ch_id)
                .order_by(ResearchDocument.created_at.desc())
            )

        def _latest_script() -> Script | None:
            return self.session.scalar(
                select(Script)
                .where(Script.project_id == project.id, Script.chapter_id == ch_id)
                .order_by(Script.version.desc())
            )

        def _latest_storyboard() -> Storyboard | None:
            return self.session.scalar(
                select(Storyboard)
                .where(Storyboard.project_id == project.id, Storyboard.chapter_id == ch_id)
                .order_by(Storyboard.version.desc())
            )

        def node_research(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval") or "research" in state.get("completed_stages", []):
                doc = _latest_research()
                return {**state, "research_doc_id": doc.id if doc else None}
            self._log(active_job, "research", ResearchAgent.name, f"Researching '{project.topic}' via {research_prov.provider_name}.")
            doc = ResearchAgent(self.session, research_prov, llm, self.storage).run(
                project, chapter=chapter, job_id=active_job.id
            )
            return {
                **state,
                "research_doc_id": doc.id,
                "completed_stages": [*state.get("completed_stages", []), "research"],
                "current_stage": "research",
            }

        def node_plan(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            if "plan" in state.get("completed_stages", []):
                return state
            self._log(active_job, "plan", TopicPlannerAgent.name, f"Planning structure via {llm.provider_name}.")
            outline = TopicPlannerAgent(self.session, llm, self.storage).run_outline(
                project, research=_latest_research(), job_id=active_job.id
            )
            return {
                **state,
                "outline": outline,
                "completed_stages": [*state.get("completed_stages", []), "plan"],
                "current_stage": "plan",
                "stopped_for_approval": not auto_approve_checkpoints,
            }

        def node_script(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            if "script" in state.get("completed_stages", []):
                sc = _latest_script()
                return {**state, "script_id": sc.id if sc else None}
            self._log(active_job, "script", ScriptWriterAgent.name, f"Drafting script in {project.language}.")
            continuity = series_svc.build_continuity_context(chapter) if chapter else ""
            sc = ScriptWriterAgent(self.session, llm, self.storage).run(
                project,
                research=_latest_research(),
                outline=state.get("outline"),
                chapter=chapter,
                continuity_context=continuity,
                job_id=active_job.id,
            )
            if chapter:
                series_svc.record_chapter_summary(chapter, f"Scripted {chapter.title} ({sc.word_count} words).")
            return {
                **state,
                "script_id": sc.id,
                "completed_stages": [*state.get("completed_stages", []), "script"],
                "current_stage": "script",
            }

        def node_quality(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            sc = _latest_script()
            if sc is None:
                return state
            self._log(active_job, "quality_review", QualityReviewAgent.name, "Running script QA checks.")
            qa = QualityReviewAgent(self.session, self.storage).review_script(project, sc, _latest_research())
            return {
                **state,
                "qa_report": qa,
                "completed_stages": [*state.get("completed_stages", []), "quality_review"],
                "current_stage": "quality_review",
                "stopped_for_approval": not auto_approve_checkpoints,
            }

        def node_storyboard(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            sc = _latest_script()
            if sc is None:
                return state
            if "storyboard" in state.get("completed_stages", []):
                sb = _latest_storyboard()
                return {**state, "storyboard_id": sb.id if sb else None}
            self._log(active_job, "storyboard", StoryboardAgent.name, "Building scene-wise storyboard.")
            sb = StoryboardAgent(self.session, llm, self.storage).run(project, sc, chapter=chapter)
            return {
                **state,
                "storyboard_id": sb.id,
                "completed_stages": [*state.get("completed_stages", []), "storyboard"],
                "current_stage": "storyboard",
                "stopped_for_approval": not auto_approve_checkpoints,
            }

        def node_media(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            sb = _latest_storyboard()
            if sb is None:
                return state
            self._log(active_job, "media", MediaGenerationAgent.name, f"Generating SVGs, PNGs & thumbnail via {image_prov.provider_name}.")
            MediaGenerationAgent(self.session, image_prov, self.storage).run(
                project,
                sb,
                job_id=active_job.id,
                enable_web_visuals=enable_web_visuals,
                burn_subtitles=burn_subtitles,
            )
            return {
                **state,
                "completed_stages": [*state.get("completed_stages", []), "media"],
                "current_stage": "media",
            }

        def node_voice(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            sb = _latest_storyboard()
            if sb is None:
                return state
            self._log(active_job, "voice", VoiceGenerationAgent.name, f"Synthesizing narration via {tts_prov.provider_name}.")
            voice_info = VoiceGenerationAgent(self.session, tts_prov).run(
                project, sb, job_id=active_job.id
            )
            return {
                **state,
                "voice_info": voice_info,
                "completed_stages": [*state.get("completed_stages", []), "voice"],
                "current_stage": "voice",
            }

        def node_subtitles(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            if not include_subtitles and not burn_subtitles:
                return {
                    **state,
                    "subtitle_info": {
                        "srt_path": None,
                        "vtt_path": None,
                        "language": project.subtitle_language or project.language,
                        "cue_count": 0,
                        "sync_status": "disabled_by_user",
                        "warnings": [],
                    },
                    "completed_stages": [*state.get("completed_stages", []), "subtitles"],
                    "current_stage": "subtitles",
                }
            sb = _latest_storyboard()
            if sb is None:
                return state
            self._log(active_job, "subtitles", SubtitleAgent.name, f"Generating SRT/VTT in {project.subtitle_language}.")
            durations = (state.get("voice_info") or {}).get("scene_durations", {})
            sub_info = SubtitleAgent(self.session, sub_prov, llm).run(
                project, sb, script=_latest_script(), scene_durations=durations
            )
            return {
                **state,
                "subtitle_info": sub_info,
                "completed_stages": [*state.get("completed_stages", []), "subtitles"],
                "current_stage": "subtitles",
            }

        def node_render(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval"):
                return state
            sb = _latest_storyboard()
            if sb is None:
                return state
            self._log(active_job, "render", VideoEditingAgent.name, f"Rendering video via {video_prov.provider_name}.")
            voice_info = state.get("voice_info") or {}
            sub_info = state.get("subtitle_info") or {}
            master = Path(voice_info["master_audio_path"]) if voice_info.get("master_audio_path") else None
            srt = (
                Path(sub_info["srt_path"])
                if (burn_subtitles and sub_info.get("srt_path"))
                else None
            )
            bundle = VideoEditingAgent(self.session, video_prov, music_prov, self.storage).run(
                project,
                sb,
                master_audio_path=master,
                subtitle_path=srt,
                scene_durations=voice_info.get("scene_durations", {}),
                quality_preset=quality_preset,
                burn_subtitles=burn_subtitles,
                enable_waveform=enable_waveform,
                job_id=active_job.id,
            )
            return {
                **state,
                "render_bundle": bundle,
                "completed_stages": [*state.get("completed_stages", []), "render"],
                "current_stage": "render",
            }

        def node_final_qa(state: PipelineState) -> PipelineState:
            if state.get("stopped_for_approval") or "render_bundle" not in state:
                return state
            self._log(active_job, "final_qa", FinalQualityAgent.name, "Generating final QA & cost reports.")
            out: VideoOutput = FinalQualityAgent(self.session, self.storage).run(
                project,
                state["render_bundle"],
                voice_info=state.get("voice_info"),
                subtitle_info=state.get("subtitle_info"),
                job_id=active_job.id,
            )
            return {
                **state,
                "video_output_id": out.id,
                "completed_stages": [*state.get("completed_stages", []), "final_qa"],
                "current_stage": "final_qa",
            }

        # Wire sequential LangGraph StateGraph
        graph = StateGraph(PipelineState)
        graph.add_node("research", node_research)
        graph.add_node("plan", node_plan)
        graph.add_node("script", node_script)
        graph.add_node("quality_review", node_quality)
        graph.add_node("storyboard", node_storyboard)
        graph.add_node("media", node_media)
        graph.add_node("voice", node_voice)
        graph.add_node("subtitles", node_subtitles)
        graph.add_node("render", node_render)
        graph.add_node("final_qa", node_final_qa)

        graph.add_edge(START, "research")
        graph.add_edge("research", "plan")
        graph.add_edge("plan", "script")
        graph.add_edge("script", "quality_review")
        graph.add_edge("quality_review", "storyboard")
        graph.add_edge("storyboard", "media")
        graph.add_edge("media", "voice")
        graph.add_edge("voice", "subtitles")
        graph.add_edge("subtitles", "render")
        graph.add_edge("render", "final_qa")
        graph.add_edge("final_qa", END)

        compiled = graph.compile()
        initial_state: PipelineState = {
            "project_id": project.id,
            "job_id": active_job.id,
            "chapter_id": ch_id,
            "completed_stages": already_done,
            "stopped_for_approval": False,
        }

        try:
            final_state = compiled.invoke(initial_state)
            if final_state.get("stopped_for_approval"):
                active_job.status = "awaiting_approval"
                project.status = "awaiting_approval"
            else:
                active_job.status = "completed"
                active_job.progress_pct = 100.0
                active_job.completed_at = utc_now()
                project.status = "completed"
            self.session.add(active_job)
            self.session.add(project)
            self.session.commit()
            return final_state
        except Exception as exc:
            active_job.status = "failed"
            active_job.error_message = str(exc)
            self.session.add(active_job)
            self.session.commit()
            self.job_service.append_log(
                active_job.id, active_job.current_stage, active_job.current_agent, "ERROR", str(exc)
            )
            raise
