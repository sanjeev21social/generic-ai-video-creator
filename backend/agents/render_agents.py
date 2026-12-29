"""Phase 7 Agents: VideoEditingAgent and FinalQualityAgent."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import CostRecord, MediaAsset, Project, Storyboard, VideoOutput
from backend.providers.cost_guard import ZeroCostGuard
from backend.providers.interfaces import MusicProvider, RenderResult, VideoGenerationProvider
from backend.providers.storage import StorageProvider, get_storage_provider
from backend.providers.subtitle import format_timestamp_vtt


def _pick_music_mood(category: str) -> str:
    low = (category or "").lower()
    if any(k in low for k in ("space", "science", "physics", "astronomy", "universe")):
        return "cosmic"
    if any(k in low for k in ("history", "mythology", "ancient", "culture", "mystery")):
        return "cinematic"
    if any(k in low for k in ("tech", "ai", "coding", "software", "finance", "business")):
        return "tech"
    if any(k in low for k in ("nature", "wildlife", "geography", "health")):
        return "calm"
    return "ambient"


def _build_youtube_metadata(project: Project, storyboard: Storyboard, scene_durations: dict[int, float]) -> dict[str, Any]:
    chapters = []
    cursor = 0.0
    for scene in storyboard.scenes:
        stamp = format_timestamp_vtt(cursor).split(".")[0]
        if stamp.startswith("00:"):
            stamp = stamp[3:]
        chapters.append(f"{stamp} {scene.overlay_text or f'Part {scene.scene_number}'}")
        cursor += float(scene_durations.get(scene.scene_number, scene.duration_sec)) + 0.25

    title = f"{project.topic} | {project.category} Explained ({round(project.duration_target_sec / 60)} Min)"
    description = (
        f"Explore {project.topic} in this {project.language} {project.visual_style.replace('_', ' ')} "
        f"created for {project.audience} audiences.\n\n"
        f"Chapters:\n" + "\n".join(chapters) + "\n\n"
        "Created with Generic AI Video Creation Agent (Zero-Cost Local First)."
    )
    tags = [
        project.topic,
        project.category,
        project.language,
        project.visual_style.replace("_", " "),
        "educational video",
        "animated explainer",
        "documentary",
    ]
    return {
        "title": title[:100],
        "description": description,
        "chapters": chapters,
        "tags": tags,
        "keywords": [t.lower() for t in tags],
        "language": project.language,
        "subtitle_language": project.subtitle_language,
    }


class VideoEditingAgent:
    """Agent 9: Combines scenes, narration, music, subtitles, and writes YouTube metadata."""

    name = "video_editing_agent"

    def __init__(
        self,
        session: Session,
        video_provider: VideoGenerationProvider,
        music_provider: MusicProvider | None = None,
        storage: StorageProvider | None = None,
    ) -> None:
        self.session = session
        self.video = video_provider
        self.music = music_provider
        self.storage = storage or get_storage_provider()
        self.guard = ZeroCostGuard(session)

    def run(
        self,
        project: Project,
        storyboard: Storyboard,
        master_audio_path: Path | None = None,
        subtitle_path: Path | None = None,
        scene_durations: dict[int, float] | None = None,
        quality_preset: str | None = None,
        burn_subtitles: bool = False,
        enable_waveform: bool = False,
        job_id: str | None = None,
    ) -> dict[str, Any]:
        self.guard.authorize(self.video, project=project, user_approved=True)
        preset = quality_preset or get_settings().video_quality_preset

        # Resolve per-scene rendered PNG images + optional dynamic beat manifest
        images_by_scene: dict[str, str] = {}
        for asset in self.session.scalars(
            select(MediaAsset).where(MediaAsset.project_id == project.id, MediaAsset.asset_type == "image")
        ).all():
            if asset.scene_id:
                images_by_scene[asset.scene_id] = asset.file_path

        beat_manifest_path = Path(project.output_dir) / "scenes" / "beat_manifest.json"
        beats_manifest: dict[str, list[dict[str, Any]]] = {}
        if beat_manifest_path.exists():
            try:
                beats_manifest = json.loads(beat_manifest_path.read_text(encoding="utf-8"))
            except Exception:
                beats_manifest = {}

        is_rich_engine = getattr(self.video, "provider_name", "") in {"remotion", "cinematic"}
        scenes_input: list[dict[str, Any]] = []
        missing_scenes: list[int] = []
        total_est = 0.0
        pause_between_scenes = 0.25 if master_audio_path else 0.0
        total_scenes = len(storyboard.scenes)
        for s_idx, scene in enumerate(storyboard.scenes):
            base_dur = float((scene_durations or {}).get(scene.scene_number, scene.duration_sec))
            # Match the inter-scene pause baked into narration_master.wav so captions & beats stay tightly synced
            scene_dur = base_dur + (pause_between_scenes if s_idx < total_scenes - 1 else 0.0)
            total_est += scene_dur

            if is_rich_engine:
                scenes_input.append(
                    {
                        "scene_number": scene.scene_number,
                        "duration_sec": scene_dur,
                        "title": scene.overlay_text or f"Scene {scene.scene_number}",
                        "overlay_text": scene.overlay_text or f"Scene {scene.scene_number}",
                        "narration_text": scene.narration_text,
                        "keywords": scene.animation_spec_json.get("keywords", []),
                        "image_path": images_by_scene.get(scene.id),
                        "structured_scene": scene.animation_spec_json.get("structured_scene"),
                        "motion_effect": scene.animation_spec_json.get("motion_effect", "zoom_in_slow"),
                        "transition": scene.animation_spec_json.get("transition", "fade"),
                    }
                )
                continue

            beat_entries = beats_manifest.get(str(scene.scene_number)) or []
            valid_beats = [b for b in beat_entries if Path(str(b.get("image_path", ""))).exists()]
            if valid_beats:
                frac_sum = sum(float(b.get("duration_fraction", 0.0)) for b in valid_beats) or float(len(valid_beats))
                allocated = 0.0
                for b_idx, beat in enumerate(valid_beats):
                    frac = float(beat.get("duration_fraction", 1.0)) / frac_sum
                    if b_idx == len(valid_beats) - 1:
                        bdur = max(1.0, scene_dur - allocated)
                    else:
                        bdur = max(1.0, round(scene_dur * frac, 3))
                        allocated += bdur
                    scenes_input.append(
                        {
                            "scene_number": scene.scene_number,
                            "beat_index": b_idx,
                            "image_path": beat["image_path"],
                            "duration_sec": bdur,
                            "motion_effect": beat.get("motion_effect", scene.animation_spec_json.get("motion_effect", "zoom_in_slow")),
                            "transition": beat.get("transition", scene.animation_spec_json.get("transition", "fade")),
                        }
                    )
                continue

            img_path = images_by_scene.get(scene.id)
            if not img_path:
                missing_scenes.append(scene.scene_number)
                continue
            scenes_input.append(
                {
                    "scene_number": scene.scene_number,
                    "image_path": img_path,
                    "duration_sec": scene_dur,
                    "motion_effect": scene.animation_spec_json.get("motion_effect", "zoom_in_slow"),
                    "transition": scene.animation_spec_json.get("transition", "fade"),
                }
            )

        music_meta: dict[str, Any] | None = None
        music_path: Path | None = None
        if project.music_enabled and self.music is not None:
            music_file = Path(project.output_dir) / "audio" / "background_music.wav"
            mood = _pick_music_mood(project.category)
            music_meta = self.music.ensure_background_track(
                output_path=music_file,
                duration_sec=max(10.0, total_est),
                track_id=project.music_track_id,
                mood=mood,
            )
            music_path = Path(music_meta["file_path"])

        final_mp4 = Path(project.output_dir) / "final-video" / f"{project.slug}.mp4"
        temp_dir = Path(project.output_dir) / "scenes" / "_tmp_render"
        render_kwargs: dict[str, Any] = {
            "scenes": scenes_input,
            "master_audio_path": master_audio_path,
            "music_path": music_path,
            "subtitle_path": subtitle_path,
            "output_path": final_mp4,
            "temp_dir": temp_dir,
            "aspect_ratio": project.aspect_ratio,
            "quality_preset": preset,
            "burn_subtitles": burn_subtitles,
        }
        try:
            render_res: RenderResult = self.video.render_video(
                **render_kwargs,
                enable_waveform=enable_waveform,
                topic=project.topic,
                category=project.category,
                language=project.language,
            )
        except TypeError:
            try:
                render_res = self.video.render_video(**render_kwargs, enable_waveform=enable_waveform)
            except TypeError:
                render_res = self.video.render_video(**render_kwargs)

        # Write YouTube metadata regardless of whether FFmpeg is installed locally
        yt_meta = _build_youtube_metadata(project, storyboard, scene_durations or {})
        meta_path = self.storage.write_atomic(
            project.output_dir,
            "metadata/youtube_metadata.json",
            json.dumps(yt_meta, indent=2, ensure_ascii=False).encode("utf-8"),
        )

        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.video,
            operation="video_rendering",
            units=render_res.duration_sec or total_est,
        )
        return {
            "render_result": render_res,
            "missing_scenes": missing_scenes,
            "music_meta": music_meta,
            "metadata_path": str(meta_path),
            "youtube_metadata": yt_meta,
        }


class FinalQualityAgent:
    """Agent 10: Validates output media, creates final QA & accurate cost report, persists VideoOutput."""

    name = "final_quality_agent"

    def __init__(self, session: Session, storage: StorageProvider | None = None) -> None:
        self.session = session
        self.storage = storage or get_storage_provider()

    def run(
        self,
        project: Project,
        render_bundle: dict[str, Any],
        voice_info: dict[str, Any] | None = None,
        subtitle_info: dict[str, Any] | None = None,
        job_id: str | None = None,
    ) -> VideoOutput:
        res: RenderResult = render_bundle["render_result"]
        missing_scenes: list[int] = render_bundle.get("missing_scenes", [])
        cost_rows = list(
            self.session.scalars(
                select(CostRecord).where(CostRecord.project_id == project.id)
            ).all()
        )
        paid_total = round(sum(r.actual_usd for r in cost_rows if r.execution_mode == "paid"), 4)
        local_ops = sum(1 for r in cost_rows if r.execution_mode == "local")
        free_remote_ops = sum(1 for r in cost_rows if r.execution_mode == "free_remote")
        mock_ops = sum(1 for r in cost_rows if r.execution_mode == "mock")

        cost_report = {
            "project_id": project.id,
            "project_name": project.name,
            "zero_cost_mode": project.zero_cost_mode,
            "paid_api_cost_usd": paid_total,
            "local_operations_count": local_ops,
            "free_external_operations_count": free_remote_ops,
            "mock_operations_count": mock_ops,
            "records": [
                {
                    "provider": r.provider_name,
                    "model": r.model_name,
                    "execution_mode": r.execution_mode,
                    "operation": r.operation,
                    "estimated_usd": r.estimated_usd,
                    "actual_usd": r.actual_usd,
                }
                for r in cost_rows
            ],
            "processing_limitations": [
                "Optimized for CPU-only 8 GB RAM Windows systems; rendering speed depends on CPU speed and scene count.",
                "Local SVG/Pillow/FFmpeg visuals are animated motion graphics, not generative diffusion video.",
            ],
        }
        cost_path = self.storage.write_atomic(
            project.output_dir,
            "reports/cost_report.json",
            json.dumps(cost_report, indent=2, ensure_ascii=False).encode("utf-8"),
        )

        audio_ok = bool(voice_info and voice_info.get("master_audio_path") and not voice_info.get("failed_segments"))
        sub_status = (subtitle_info or {}).get("sync_status", "missing")
        sub_ok = sub_status == "disabled_by_user" or bool(
            subtitle_info and subtitle_info.get("srt_path") and subtitle_info.get("vtt_path")
        )
        qa_report = {
            "project_id": project.id,
            "topic": project.topic,
            "requested_duration_sec": project.duration_target_sec,
            "actual_duration_sec": res.duration_sec or (voice_info or {}).get("total_duration_sec", 0.0),
            "resolution": res.resolution or project.aspect_ratio,
            "fps": res.fps or 24.0,
            "codec": res.codec,
            "render_engine": res.provider_name,
            "is_playable_mp4": res.is_playable_mp4,
            "is_mock_video": res.is_mock,
            "audio_status": "ok" if audio_ok else ("partial_or_failed" if voice_info else "missing"),
            "audio_engine": (voice_info or {}).get("engine", "none"),
            "audio_errors": (voice_info or {}).get("errors", []),
            "subtitle_status": (subtitle_info or {}).get("sync_status", "missing"),
            "missing_scenes": missing_scenes,
            "rendering_status": "completed_mp4" if res.is_playable_mp4 else ("mock_manifest" if res.is_mock else "pending_engine_install"),
            "final_file_location": str(res.output_path) if res.output_path else None,
            "generation_cost_usd": paid_total,
            "warnings": res.warnings,
            "qa_passed": res.is_playable_mp4 and audio_ok and sub_ok and not missing_scenes,
        }
        qa_path = self.storage.write_atomic(
            project.output_dir,
            "reports/final_quality_report.json",
            json.dumps(qa_report, indent=2, ensure_ascii=False).encode("utf-8"),
        )

        thumb_path = Path(project.output_dir) / "thumbnails" / "thumbnail.png"
        out = VideoOutput(
            project_id=project.id,
            file_path=str(res.output_path) if res.output_path else "",
            thumbnail_path=str(thumb_path) if thumb_path.exists() else None,
            metadata_path=render_bundle.get("metadata_path"),
            qa_report_path=str(qa_path),
            cost_report_path=str(cost_path),
            duration_sec=float(qa_report["actual_duration_sec"]),
            resolution=res.resolution or project.aspect_ratio,
            fps=res.fps or 24.0,
            codec=res.codec or "pending",
            size_bytes=res.size_bytes,
            qa_passed=bool(qa_report["qa_passed"]),
            approval_status="pending",
        )
        self.session.add(out)
        self.session.commit()
        self.session.refresh(out)
        return out
