"""Phase 6 Agents: VoiceGenerationAgent and SubtitleAgent."""

import logging
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from backend.models import MediaAsset, Project, Script, Storyboard, Subtitle
from backend.providers.cost_guard import ZeroCostGuard
from backend.providers.interfaces import LLMProvider, SubtitleProvider, TTSProvider
from backend.providers.tts import LocalTTSProvider, concatenate_wavs

logger = logging.getLogger(__name__)


class VoiceGenerationAgent:
    """Agent 7: Generates normalized scene-by-scene narration WAV files and master track."""

    name = "voice_generation_agent"

    def __init__(self, session: Session, tts_provider: TTSProvider) -> None:
        self.session = session
        self.tts = tts_provider
        self.guard = ZeroCostGuard(session)

    def run(
        self,
        project: Project,
        storyboard: Storyboard,
        job_id: str | None = None,
    ) -> dict[str, Any]:
        self.guard.authorize(self.tts, project=project, user_approved=True)
        audio_dir = Path(project.output_dir) / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)

        segment_paths: list[Path] = []
        failed_segments: list[int] = []
        errors: list[str] = []
        scene_durations: dict[int, float] = {}
        engine_used = self.tts.provider_name
        voice_used = project.narration_voice
        is_mock = self.tts.execution_mode == "mock"

        for scene in storyboard.scenes:
            seg_path = audio_dir / f"scene_{scene.scene_number:03d}.wav"
            clean_narr = (scene.narration_text or "").strip()
            if not clean_narr:
                err_msg = f"Scene {scene.scene_number} skipped: empty narration text."
                logger.warning(err_msg)
                failed_segments.append(scene.scene_number)
                errors.append(err_msg)
                continue

            res = None
            last_exc: Exception | None = None
            # Attempt selected provider with 1 automatic retry (handles brief edge-tts network blips)
            for attempt in range(2):
                try:
                    res = self.tts.synthesize(
                        text=clean_narr,
                        output_path=seg_path,
                        language=project.language,
                        voice_id=project.narration_voice,
                        accent=project.accent,
                        expected_duration_sec=scene.duration_sec if is_mock else None,
                    )
                    break
                except Exception as exc:
                    last_exc = exc

            # Free offline safety fallback: if edge_tts fails (e.g., not installed / offline),
            # fall back to local OS TTS (Windows SAPI5 / macOS say / espeak-ng) so videos are never silent.
            if res is None and self.tts.provider_name == "edge_tts":
                try:
                    fallback_tts = LocalTTSProvider()
                    res = fallback_tts.synthesize(
                        text=clean_narr,
                        output_path=seg_path,
                        language=project.language,
                        voice_id="",
                        accent=project.accent,
                    )
                    warn_msg = (
                        f"Scene {scene.scene_number}: edge_tts failed ({last_exc}); "
                        f"fell back to offline {res.provider_name}."
                    )
                    logger.warning(warn_msg)
                    errors.append(warn_msg)
                except Exception as fb_exc:
                    last_exc = fb_exc

            if res is None:
                err_msg = f"Scene {scene.scene_number} TTS failed ({self.tts.provider_name}): {last_exc}"
                logger.warning(err_msg)
                failed_segments.append(scene.scene_number)
                errors.append(err_msg)
                continue

            segment_paths.append(res.file_path)
            scene_durations[scene.scene_number] = res.duration_sec
            engine_used = res.provider_name
            voice_used = res.voice_id
            is_mock = res.is_mock
            self.session.add(
                MediaAsset(
                    project_id=project.id,
                    scene_id=scene.id,
                    asset_type="audio",
                    file_path=str(res.file_path),
                    mime_type="audio/wav",
                    source=f"Local TTS ({res.provider_name}: {res.voice_id})",
                    license="Original / Local",
                    duration_sec=res.duration_sec,
                    approval_status="approved",
                )
            )

        master_path = audio_dir / "narration_master.wav"
        total_duration = concatenate_wavs(segment_paths, master_path, pause_sec=0.25) if segment_paths else 0.0
        if segment_paths:
            self.session.add(
                MediaAsset(
                    project_id=project.id,
                    scene_id=None,
                    asset_type="audio",
                    file_path=str(master_path),
                    mime_type="audio/wav",
                    source=f"Master narration ({engine_used})",
                    license="Original / Local",
                    duration_sec=total_duration,
                    approval_status="approved",
                )
            )
        self.session.commit()
        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.tts,
            operation="voice_generation",
            model_name=voice_used,
            units=total_duration,
        )
        return {
            "master_audio_path": str(master_path) if segment_paths else None,
            "segment_paths": [str(p) for p in segment_paths],
            "scene_durations": scene_durations,
            "total_duration_sec": total_duration,
            "failed_segments": failed_segments,
            "errors": errors,
            "engine": engine_used,
            "voice_id": voice_used,
            "is_mock": is_mock,
        }


class SubtitleAgent:
    """Agent 8: Builds synced SRT and VTT subtitles in the chosen subtitle language."""

    name = "subtitle_agent"

    def __init__(
        self,
        session: Session,
        subtitle_provider: SubtitleProvider,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.session = session
        self.subtitles = subtitle_provider
        self.llm = llm_provider

    def run(
        self,
        project: Project,
        storyboard: Storyboard,
        script: Script | None = None,
        scene_durations: dict[int, float] | None = None,
    ) -> dict[str, Any]:
        sub_dir = Path(project.output_dir) / "subtitles"
        payload = [
            {
                "scene_number": s.scene_number,
                "narration_text": s.narration_text,
                "duration_sec": s.duration_sec,
                "audio_duration_sec": (scene_durations or {}).get(s.scene_number, s.duration_sec),
                "pause_sec": 0.25,
            }
            for s in storyboard.scenes
        ]
        try:
            result = self.subtitles.generate_subtitles(
                scenes=payload,
                output_dir=sub_dir,
                subtitle_language=project.subtitle_language or project.language,
                source_language=project.language,
                llm_provider=self.llm,
                aspect_ratio=project.aspect_ratio,
            )
        except TypeError:
            result = self.subtitles.generate_subtitles(
                scenes=payload,
                output_dir=sub_dir,
                subtitle_language=project.subtitle_language or project.language,
                source_language=project.language,
                llm_provider=self.llm,
            )

        srt_row = Subtitle(
            project_id=project.id,
            script_id=script.id if script else None,
            language=result.language,
            format="srt",
            file_path=str(result.srt_path),
            sync_status=result.sync_status,
        )
        vtt_row = Subtitle(
            project_id=project.id,
            script_id=script.id if script else None,
            language=result.language,
            format="vtt",
            file_path=str(result.vtt_path),
            sync_status=result.sync_status,
        )
        self.session.add(srt_row)
        self.session.add(vtt_row)
        self.session.commit()
        return {
            "srt_path": str(result.srt_path),
            "vtt_path": str(result.vtt_path),
            "language": result.language,
            "cue_count": len(result.cues),
            "sync_status": result.sync_status,
            "warnings": result.warnings,
        }
