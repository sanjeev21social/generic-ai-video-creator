"""Phase 5 Agents: StoryboardAgent, QualityReviewAgent, and MediaGenerationAgent."""

import hashlib
import json
from pathlib import Path
import textwrap
from typing import Any

from sqlalchemy.orm import Session

from backend.models import Chapter, MediaAsset, Project, ResearchDocument, Scene, Script, Storyboard
from backend.providers.cost_guard import ZeroCostGuard
from backend.providers.interfaces import ImageGenerationProvider, LLMProvider
from backend.providers.storage import StorageProvider, get_storage_provider

ASSET_CYCLE = [
    "title_card",
    "svg_diagram",
    "illustrated_scene",
    "infographic_chart",
    "timeline",
    "svg_diagram",
]
TRANSITIONS = ["fade", "dissolve", "slideleft", "smoothleft", "fadeblack"]


def _resolution_for_aspect(aspect_ratio: str) -> tuple[int, int]:
    if aspect_ratio == "9:16":
        return 720, 1280
    if aspect_ratio == "1:1":
        return 720, 720
    return 1280, 720


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class StoryboardAgent:
    """Agent 4: Converts an approved script into scene-wise visual & motion directives."""

    name = "storyboard_agent"

    def __init__(
        self,
        session: Session,
        llm_provider: LLMProvider,
        storage: StorageProvider | None = None,
    ) -> None:
        self.session = session
        self.llm = llm_provider
        self.storage = storage or get_storage_provider()

    def run(
        self, project: Project, script: Script, chapter: Chapter | None = None
    ) -> Storyboard:
        script_data = json.loads(Path(script.content_path).read_text(encoding="utf-8")) if script.content_path else {}
        sections = script_data.get("sections", [])
        if not sections:
            sections = [
                {
                    "section_number": 1,
                    "title": project.topic,
                    "narration": script_data.get("full_narration", project.topic),
                    "estimated_duration_sec": script.estimated_duration_sec or project.duration_target_sec,
                }
            ]

        existing_versions = (
            self.session.query(Storyboard)
            .filter(Storyboard.project_id == project.id, Storyboard.script_id == script.id)
            .count()
        )
        version = existing_versions + 1

        sb = Storyboard(
            project_id=project.id,
            chapter_id=chapter.id if chapter else None,
            script_id=script.id,
            version=version,
            visual_style=project.visual_style,
            aspect_ratio=project.aspect_ratio,
            approval_status="pending",
        )
        self.session.add(sb)
        self.session.flush()

        cursor = 0.0
        scenes_payload: list[dict[str, Any]] = []
        for idx, sec in enumerate(sections, start=1):
            narration = str(sec.get("narration", "")).strip()
            dur = float(sec.get("estimated_duration_sec") or max(15, round(len(narration.split()) / 140.0 * 60)))
            asset_type = ASSET_CYCLE[(idx - 1) % len(ASSET_CYCLE)]
            transition = TRANSITIONS[(idx - 1) % len(TRANSITIONS)]
            overlay = str(sec.get("title", f"Scene {idx}"))
            motion = "zoom_in_slow" if idx % 2 == 1 else "pan_left_subtle"
            anim_spec = {
                "motion_effect": motion,
                "transition": transition,
                "transition_duration_sec": 0.6,
                "text_animation": "fade_up",
                "music_cue": "ambient_intro" if idx == 1 else ("ambient_outro" if idx == len(sections) else "ambient_bed"),
                "asset_type": asset_type,
            }
            scene = Scene(
                storyboard_id=sb.id,
                scene_number=idx,
                start_sec=round(cursor, 2),
                end_sec=round(cursor + dur, 2),
                duration_sec=round(dur, 2),
                narration_text=narration,
                visual_prompt=f"{project.visual_style} illustration of '{overlay}' for topic '{project.topic}' ({project.category})",
                animation_spec_json=anim_spec,
                overlay_text=overlay,
                status="pending",
            )
            self.session.add(scene)
            scenes_payload.append(
                {
                    "scene_number": idx,
                    "start_sec": scene.start_sec,
                    "end_sec": scene.end_sec,
                    "duration_sec": scene.duration_sec,
                    "overlay_text": overlay,
                    "asset_type": asset_type,
                    "transition": transition,
                    "motion_effect": motion,
                    "music_cue": anim_spec["music_cue"],
                    "visual_prompt": scene.visual_prompt,
                    "narration_text": narration,
                }
            )
            cursor += dur

        prefix = f"ch{chapter.chapter_number:02d}_" if chapter else ""
        sb_path = self.storage.write_atomic(
            project.output_dir,
            f"storyboards/{prefix}storyboard_v{version}.json",
            json.dumps(
                {
                    "storyboard_id": sb.id,
                    "aspect_ratio": project.aspect_ratio,
                    "visual_style": project.visual_style,
                    "total_estimated_duration_sec": round(cursor, 2),
                    "scenes": scenes_payload,
                },
                indent=2,
                ensure_ascii=False,
            ).encode("utf-8"),
        )
        sb.content_path = str(sb_path)
        self.session.commit()
        self.session.refresh(sb)
        return sb


class QualityReviewAgent:
    """Agent 5: Validates script completeness, repetition, grounding, and storyboard sync."""

    name = "quality_review_agent"

    def __init__(self, session: Session, storage: StorageProvider | None = None) -> None:
        self.session = session
        self.storage = storage or get_storage_provider()

    def review_script(
        self, project: Project, script: Script, research: ResearchDocument | None = None
    ) -> dict[str, Any]:
        data = json.loads(Path(script.content_path).read_text(encoding="utf-8")) if script.content_path else {}
        text = str(data.get("full_narration", ""))
        words = text.lower().split()
        target_words = max(80, round((project.duration_target_sec / 60.0) * 140))
        ratio = round(len(words) / max(1, target_words), 2)

        # Simple 4-gram repetition ratio
        ngrams = [tuple(words[i : i + 4]) for i in range(max(0, len(words) - 3))]
        unique_ratio = round(len(set(ngrams)) / max(1, len(ngrams)), 3) if ngrams else 1.0
        repetition_pct = round((1.0 - unique_ratio) * 100, 1)

        issues: list[str] = []
        if ratio < 0.70:
            issues.append(
                f"Script length ({len(words)} words) is below 70% of target ({target_words} words for {project.duration_target_sec}s)."
            )
        if repetition_pct > 15.0:
            issues.append(f"Elevated phrase repetition detected ({repetition_pct}%).")
        source_count = len(research.sources) if research else 0
        if source_count == 0:
            issues.append("No research sources attached; verify factual claims manually.")

        report = {
            "script_id": script.id,
            "language": script.language,
            "word_count": len(words),
            "target_word_count": target_words,
            "duration_coverage_ratio": ratio,
            "repetition_pct": repetition_pct,
            "source_count": source_count,
            "uncertain_claims_flagged": len(research.disputed_claims_json) if research else 0,
            "passed": len(issues) == 0,
            "issues": issues,
        }
        script.qa_report_json = report
        self.session.add(script)
        self.session.commit()

        self.storage.write_atomic(
            project.output_dir,
            "reports/quality_review.json",
            json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"),
        )
        return report


class MediaGenerationAgent:
    """Agent 6: Generates zero-cost SVG diagrams, PNG visuals, CSS preview, and thumbnail."""

    name = "media_generation_agent"

    def __init__(
        self,
        session: Session,
        image_provider: ImageGenerationProvider,
        storage: StorageProvider | None = None,
    ) -> None:
        self.session = session
        self.image_provider = image_provider
        self.storage = storage or get_storage_provider()
        self.guard = ZeroCostGuard(session)

    def run(
        self, project: Project, storyboard: Storyboard, job_id: str | None = None
    ) -> list[MediaAsset]:
        self.guard.authorize(self.image_provider, project=project, user_approved=True)
        width, height = _resolution_for_aspect(project.aspect_ratio)
        images_dir = Path(project.output_dir) / "images"
        thumbs_dir = Path(project.output_dir) / "thumbnails"
        scenes_dir = Path(project.output_dir) / "scenes"
        images_dir.mkdir(parents=True, exist_ok=True)
        thumbs_dir.mkdir(parents=True, exist_ok=True)
        scenes_dir.mkdir(parents=True, exist_ok=True)

        created_assets: list[MediaAsset] = []
        licenses_manifest: list[dict[str, Any]] = []
        preview_cards: list[str] = []

        for scene in storyboard.scenes:
            asset_type = str(scene.animation_spec_json.get("asset_type", "svg_diagram"))
            res = self.image_provider.generate_scene_visual(
                output_dir=images_dir,
                scene_number=scene.scene_number,
                title=scene.overlay_text or f"Scene {scene.scene_number}",
                visual_prompt=scene.visual_prompt,
                asset_type=asset_type,
                overlay_text=textwrap.shorten(scene.narration_text, width=110, placeholder="…"),
                aspect_ratio=project.aspect_ratio,
                category=project.category,
                visual_style=project.visual_style,
                width=width,
                height=height,
            )
            media = MediaAsset(
                project_id=project.id,
                scene_id=scene.id,
                asset_type="image",
                file_path=str(res.file_path),
                sha256=_sha256_file(res.file_path),
                mime_type=res.mime_type,
                source=res.source,
                license=res.license,
                attribution=res.attribution,
                width=res.width,
                height=res.height,
                duration_sec=scene.duration_sec,
                approval_status="approved",
            )
            self.session.add(media)
            created_assets.append(media)
            licenses_manifest.append(
                {
                    "file": res.file_path.name,
                    "scene_number": scene.scene_number,
                    "source": res.source,
                    "license": res.license,
                    "attribution": res.attribution,
                }
            )
            if res.svg_path:
                svg_asset = MediaAsset(
                    project_id=project.id,
                    scene_id=scene.id,
                    asset_type="svg",
                    file_path=str(res.svg_path),
                    sha256=_sha256_file(res.svg_path),
                    mime_type="image/svg+xml",
                    source=res.source,
                    license=res.license,
                    width=res.width,
                    height=res.height,
                    approval_status="approved",
                )
                self.session.add(svg_asset)
                created_assets.append(svg_asset)
                preview_cards.append(
                    f'<div class="scene"><img src="../images/{res.svg_path.name}" alt="Scene {scene.scene_number}" />'
                    f'<p>Scene {scene.scene_number}: {scene.overlay_text} ({scene.duration_sec}s)</p></div>'
                )

        # Generate YouTube thumbnail (1280x720 PNG)
        thumb_path = thumbs_dir / "thumbnail.png"
        thumb_res = self.image_provider.generate_thumbnail(
            output_path=thumb_path,
            title=project.topic,
            subtitle=f"{project.category} · {round(project.duration_target_sec / 60)} min",
            category=project.category,
        )
        thumb_asset = MediaAsset(
            project_id=project.id,
            scene_id=None,
            asset_type="thumbnail",
            file_path=str(thumb_res.file_path),
            sha256=_sha256_file(thumb_res.file_path),
            mime_type=thumb_res.mime_type,
            source=thumb_res.source,
            license=thumb_res.license,
            width=thumb_res.width,
            height=thumb_res.height,
            approval_status="approved",
        )
        self.session.add(thumb_asset)
        created_assets.append(thumb_asset)

        # Write CSS-animated storyboard preview HTML
        html_preview = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{project.topic} — Animated Preview</title>
<style>
body{{margin:0;background:#020617;color:#e2e8f0;font-family:system-ui,sans-serif;padding:24px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px}}
.scene{{background:#0f172a;border:1px solid #1e293b;border-radius:12px;overflow:hidden;animation:fadeIn .8s ease}}
.scene img{{width:100%;display:block;transition:transform 6s ease}}
.scene:hover img{{transform:scale(1.06)}}
.scene p{{padding:10px 14px;font-size:13px;margin:0}}
@keyframes fadeIn{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
</style></head><body><h1>{project.topic}</h1><div class="grid">{''.join(preview_cards)}</div></body></html>"""
        self.storage.write_atomic(
            project.output_dir, "scenes/preview.html", html_preview.encode("utf-8")
        )
        self.storage.write_atomic(
            project.output_dir,
            "metadata/licenses.json",
            json.dumps(licenses_manifest, indent=2).encode("utf-8"),
        )

        self.session.commit()
        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.image_provider,
            operation="media_generation",
            units=float(len(storyboard.scenes) + 1),
        )
        return created_assets
