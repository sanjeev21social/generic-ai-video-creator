"""Phase 5 Agents: StoryboardAgent, QualityReviewAgent, and MediaGenerationAgent (with dynamic beats & Wikimedia)."""

import hashlib
import html
import inspect
import json
from pathlib import Path
import textwrap
from typing import Any

from sqlalchemy.orm import Session

from backend.models import Chapter, MediaAsset, Project, ResearchDocument, Scene, Script, Storyboard
from backend.providers.cost_guard import ZeroCostGuard
from backend.providers.interfaces import ImageGenerationProvider, LLMProvider
from backend.providers.storage import StorageProvider, get_storage_provider
from backend.providers.visual_fetcher import (
    extract_keywords,
    fetch_wikimedia_image,
    pick_beat_template,
    split_scene_into_beats,
)
from backend.schemas.scene_plan import (
    ALLOWED_TEMPLATES,
    StructuredSceneSpec,
    build_fallback_scene_spec,
)

ASSET_CYCLE = [
    "hero_hook",
    "orbital_diagram",
    "network_nodes",
    "infographic_bars",
    "process_timeline",
    "split_comparison",
    "key_stat_card",
    "quote_spotlight",
]
TRANSITIONS = ["fade", "slideleft", "smoothleft", "circleopen", "wipeleft", "dissolve", "slideright"]
MOTIONS = [
    "zoom_in_slow",
    "pan_left_to_right",
    "zoom_out_reveal",
    "pan_right_to_left",
    "diagonal_drift",
    "pan_tilt_up",
]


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


def _supports_extended_visual_kwargs(provider: ImageGenerationProvider) -> bool:
    try:
        sig = inspect.signature(provider.generate_scene_visual)
        return "file_stem" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except (TypeError, ValueError):
        return False


def _build_interactive_preview_html(topic: str, preview_slides: list[dict[str, Any]], aspect_ratio: str) -> str:
    ratio_css = "9 / 16" if aspect_ratio == "9:16" else ("1 / 1" if aspect_ratio == "1:1" else "16 / 9")
    slides_json = json.dumps(preview_slides, ensure_ascii=False)
    safe_topic = html.escape(topic)
    grid_cards = "\n".join(
        f'<button type="button" class="thumb" onclick="jumpTo({i})">'
        f'<img src="../images/{html.escape(s["image"])}" alt="Beat {i + 1}" />'
        f'<span>{html.escape(s["label"])} · {s["duration_sec"]:.1f}s</span></button>'
        for i, s in enumerate(preview_slides)
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_topic} — Interactive Storyboard Preview</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#020617;color:#e2e8f0;font-family:system-ui,-apple-system,sans-serif;padding:24px}}
.wrap{{max-width:1080px;margin:0 auto}}
h1{{margin:0 0 6px;font-size:22px}}
.sub{{color:#94a3b8;font-size:13px;margin:0 0 18px}}
.stage{{position:relative;aspect-ratio:{ratio_css};max-height:70vh;margin:0 auto;overflow:hidden;border-radius:16px;border:1px solid #1e293b;background:#000;box-shadow:0 24px 60px rgba(0,0,0,.55)}}
.stage img{{width:100%;height:100%;object-fit:cover;transition:opacity .55s ease,transform 8s linear;transform:scale(1)}}
.stage img.kb{{transform:scale(1.12)}}
.caption{{position:absolute;left:6%;right:6%;bottom:10%;text-align:center;font-weight:800;font-size:clamp(16px,2.4vw,26px);color:#fff;text-shadow:0 2px 10px #000,0 0 3px #000;background:rgba(2,6,23,.55);padding:8px 16px;border-radius:10px;backdrop-filter:blur(4px)}}
.bar{{position:absolute;left:0;bottom:0;height:5px;background:linear-gradient(90deg,#38bdf8,#f59e0b);width:0%;transition:width .15s linear}}
.controls{{display:flex;align-items:center;justify-content:center;gap:10px;margin:14px 0 22px;flex-wrap:wrap}}
button.ctrl{{background:#1e293b;color:#f8fafc;border:1px solid #334155;padding:8px 16px;border-radius:10px;cursor:pointer;font-size:13px;font-weight:600}}
button.ctrl.primary{{background:#4f46e5;border-color:#6366f1}}
.meta{{font-size:12px;color:#94a3b8;font-family:ui-monospace,monospace}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px}}
.thumb{{background:#0f172a;border:1px solid #1e293b;border-radius:10px;overflow:hidden;padding:0;color:#cbd5e1;text-align:left;cursor:pointer;transition:border-color .2s,transform .2s}}
.thumb:hover,.thumb.active{{border-color:#38bdf8;transform:translateY(-2px)}}
.thumb img{{width:100%;display:block;aspect-ratio:16/9;object-fit:cover}}
.thumb span{{display:block;padding:6px 8px;font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
</style></head><body><div class="wrap">
<h1>{safe_topic}</h1>
<p class="sub">Interactive Beat Preview ({len(preview_slides)} dynamic visual beats · click Play to preview pacing & Ken Burns motion)</p>
<div class="stage">
  <img id="slideImg" alt="Scene preview" />
  <div id="caption" class="caption"></div>
  <div id="bar" class="bar"></div>
</div>
<div class="controls">
  <button class="ctrl" onclick="prev()">◀ Prev</button>
  <button id="playBtn" class="ctrl primary" onclick="togglePlay()">▶ Play Preview</button>
  <button class="ctrl" onclick="next()">Next ▶</button>
  <span id="meta" class="meta"></span>
</div>
<div class="grid">{grid_cards}</div>
</div>
<script>
const SLIDES = {slides_json};
let idx = 0, playing = false, timer = null, tick = null, startMs = 0;
const img = document.getElementById('slideImg'), cap = document.getElementById('caption'), bar = document.getElementById('bar'), meta = document.getElementById('meta'), btn = document.getElementById('playBtn');
function render(){{
  if(!SLIDES.length) return;
  const s = SLIDES[idx];
  img.style.transition = 'opacity .35s ease, transform 0s linear';
  img.classList.remove('kb');
  img.style.opacity = .25;
  setTimeout(()=>{{
    img.src = '../images/' + s.image;
    img.style.opacity = 1;
    img.style.transition = `opacity .45s ease, transform ${{Math.max(2,s.duration_sec)}}s linear`;
    requestAnimationFrame(()=>img.classList.add('kb'));
  }}, 80);
  cap.textContent = s.caption;
  meta.textContent = `Beat ${{idx+1}}/${{SLIDES.length}} · ${{s.template}} · ${{s.motion}} · ${{s.duration_sec.toFixed(1)}}s`;
  document.querySelectorAll('.thumb').forEach((el,i)=>el.classList.toggle('active', i===idx));
  bar.style.width = ((idx+1)/SLIDES.length*100)+'%';
}}
function schedule(){{
  clearTimeout(timer); clearInterval(tick);
  if(!playing) return;
  const durMs = Math.max(1500, SLIDES[idx].duration_sec * 1000);
  startMs = Date.now();
  tick = setInterval(()=>{{
    const f = Math.min(1, (Date.now()-startMs)/durMs);
    bar.style.width = ((idx + f)/SLIDES.length*100)+'%';
  }}, 100);
  timer = setTimeout(()=>{{ idx = (idx + 1) % SLIDES.length; render(); schedule(); }}, durMs);
}}
function togglePlay(){{ playing = !playing; btn.textContent = playing ? '⏸ Pause' : '▶ Play Preview'; if(playing) schedule(); else {{ clearTimeout(timer); clearInterval(tick); }} }}
function jumpTo(i){{ idx = i; render(); if(playing) schedule(); }}
function next(){{ idx = (idx + 1) % SLIDES.length; render(); if(playing) schedule(); }}
function prev(){{ idx = (idx - 1 + SLIDES.length) % SLIDES.length; render(); if(playing) schedule(); }}
render();
</script></body></html>"""


class StoryboardAgent:
    """Agent 4: Converts an approved script into dynamic scene-wise visual & motion directives."""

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
        structured_specs: list[dict[str, Any]] = []
        for idx, sec in enumerate(sections, start=1):
            narration = str(sec.get("narration", "")).strip()
            dur = float(sec.get("estimated_duration_sec") or max(15, round(len(narration.split()) / 140.0 * 60)))
            overlay = str(sec.get("title", f"Scene {idx}"))
            keywords = extract_keywords(f"{overlay} {narration}", limit=5)
            beats = split_scene_into_beats(narration, overlay, dur, target_beat_sec=8.0)

            # Build validated structured motion-graphics spec (Ollama JSON -> Pydantic validate -> safe fallback)
            spec = build_fallback_scene_spec(
                scene_number=idx,
                duration_sec=dur,
                title=overlay,
                narration=narration,
                topic=project.topic,
                category=project.category,
                keywords=keywords,
            )
            if self.llm.execution_mode != "mock":
                try:
                    llm_plan = self.llm.generate_json(
                        prompt=(
                            f"Plan the visual motion-graphics scene for topic '{project.topic}' ({project.category}).\n"
                            f"Scene title: '{overlay}'\n"
                            f"Narration: '{narration[:450]}'\n"
                            f"Allowed animation_type values: {', '.join(ALLOWED_TEMPLATES)}\n"
                            "Return JSON with keys: animation_type, visual_description, camera_movement "
                            "(static|push_in|pull_out|pan_left|pan_right|orbit_drift|tilt_up), "
                            "transition (fade|slide_left|slide_right|zoom_in|wipe), "
                            "background_style (deep_space|nebula_cosmic|obsidian_gold|emerald_earth|cyber_grid|bio_slate|clean_studio), "
                            "labels (array of up to 4 short explanatory label strings)."
                        ),
                        max_tokens=420,
                    )
                    if isinstance(llm_plan, dict):
                        merged = spec.model_dump()
                        for key in ("animation_type", "visual_description", "camera_movement", "transition", "background_style"):
                            if llm_plan.get(key):
                                merged[key] = str(llm_plan[key])
                        if isinstance(llm_plan.get("labels"), list):
                            labels = [str(l).strip()[:50] for l in llm_plan["labels"] if str(l).strip()][:4]
                            if labels:
                                merged["text_overlays"] = [
                                    {"text": overlay[:80], "role": "title", "start_sec": 0.0, "position": "top", "color": "#f8fafc"},
                                    *[
                                        {
                                            "text": lbl,
                                            "role": "label",
                                            "start_sec": round(min(dur * 0.7, 0.8 + i * max(1.0, dur * 0.2)), 2),
                                            "position": "left" if i % 2 == 0 else "right",
                                            "color": "#38bdf8" if i % 2 == 0 else "#fbbf24",
                                        }
                                        for i, lbl in enumerate(labels)
                                    ],
                                ]
                        spec = StructuredSceneSpec.model_validate(merged)
                except Exception:
                    pass  # Keep validated deterministic fallback spec

            asset_type = "hero_hook" if idx == 1 else (
                "quote_spotlight" if idx == len(sections) else ASSET_CYCLE[(idx - 1) % len(ASSET_CYCLE)]
            )
            transition = TRANSITIONS[(idx - 1) % len(TRANSITIONS)]
            motion = MOTIONS[(idx - 1) % len(MOTIONS)]
            search_query = " ".join([project.topic, *keywords[:2]])[:80].strip()

            anim_spec = {
                "motion_effect": motion,
                "transition": transition,
                "transition_duration_sec": 0.55,
                "text_animation": "kinetic_karaoke",
                "music_cue": "ambient_intro" if idx == 1 else ("ambient_outro" if idx == len(sections) else "ambient_bed"),
                "asset_type": asset_type,
                "beat_count": len(beats),
                "keywords": keywords,
                "search_query": search_query,
                "structured_scene": spec.model_dump(),
            }
            structured_specs.append(spec.model_dump())
            scene = Scene(
                storyboard_id=sb.id,
                scene_number=idx,
                start_sec=round(cursor, 2),
                end_sec=round(cursor + dur, 2),
                duration_sec=round(dur, 2),
                narration_text=narration,
                visual_prompt=spec.visual_description,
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
                    "animation_type": spec.animation_type,
                    "camera_movement": spec.camera_movement,
                    "background_style": spec.background_style,
                    "transition": spec.transition,
                    "motion_effect": motion,
                    "music_cue": anim_spec["music_cue"],
                    "visual_prompt": scene.visual_prompt,
                    "narration_text": narration,
                    "keywords": keywords,
                    "beat_count": len(beats),
                    "search_query": search_query,
                }
            )
            cursor += dur

        prefix = f"ch{chapter.chapter_number:02d}_" if chapter else ""
        self.storage.write_atomic(
            project.output_dir,
            f"storyboards/{prefix}scene_plan.json",
            json.dumps(
                {
                    "topic": project.topic,
                    "category": project.category,
                    "language": project.language,
                    "aspect_ratio": project.aspect_ratio,
                    "scenes": structured_specs,
                },
                indent=2,
                ensure_ascii=False,
            ).encode("utf-8"),
        )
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
    """Agent 6: Generates dynamic multi-beat graphics, optional Wikimedia photos, preview player, and thumbnail."""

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
        self,
        project: Project,
        storyboard: Storyboard,
        job_id: str | None = None,
        enable_web_visuals: bool = True,
        burn_subtitles: bool = True,
    ) -> list[MediaAsset]:
        self.guard.authorize(self.image_provider, project=project, user_approved=True)
        width, height = _resolution_for_aspect(project.aspect_ratio)
        images_dir = Path(project.output_dir) / "images"
        fetched_dir = images_dir / "_fetched"
        thumbs_dir = Path(project.output_dir) / "thumbnails"
        scenes_dir = Path(project.output_dir) / "scenes"
        images_dir.mkdir(parents=True, exist_ok=True)
        thumbs_dir.mkdir(parents=True, exist_ok=True)
        scenes_dir.mkdir(parents=True, exist_ok=True)

        extended = _supports_extended_visual_kwargs(self.image_provider)
        created_assets: list[MediaAsset] = []
        licenses_manifest: list[dict[str, Any]] = []
        preview_slides: list[dict[str, Any]] = []
        beats_manifest: dict[str, list[dict[str, Any]]] = {}
        used_urls: set[str] = set()
        total_scenes = len(storyboard.scenes)
        use_live_web = enable_web_visuals and self.image_provider.execution_mode != "mock"
        global_beat_idx = 0

        for s_idx, scene in enumerate(storyboard.scenes):
            beats = split_scene_into_beats(
                narration_text=scene.narration_text,
                scene_title=scene.overlay_text or f"Scene {scene.scene_number}",
                scene_duration_sec=scene.duration_sec,
                target_beat_sec=8.0,
            )
            scene_beats_meta: list[dict[str, Any]] = []

            for b_idx, beat in enumerate(beats):
                template = pick_beat_template(
                    beat=beat,
                    scene_index=s_idx,
                    total_scenes=total_scenes,
                    beat_index=b_idx,
                    total_beats=len(beats),
                    category=project.category,
                )
                motion = MOTIONS[global_beat_idx % len(MOTIONS)]
                transition = TRANSITIONS[global_beat_idx % len(TRANSITIONS)]
                stem = f"scene_{scene.scene_number:03d}" if b_idx == 0 else f"scene_{scene.scene_number:03d}_b{b_idx + 1:02d}"
                frac = float(beat["duration_sec"]) / max(0.1, float(scene.duration_sec))

                # Fetch a free public-domain/CC photo for alternating beats (mixes real photos + rich infographics!)
                fetched = None
                if use_live_web and extended and (b_idx == 0 or template not in {"infographic_bars", "process_timeline", "split_comparison"}):
                    q_terms = [project.topic]
                    if b_idx > 0 and beat["keywords"]:
                        q_terms.extend(beat["keywords"][:2])
                    elif scene.overlay_text:
                        q_terms.append(scene.overlay_text)
                    fetched = fetch_wikimedia_image(
                        query=" ".join(q_terms),
                        dest_dir=fetched_dir,
                        file_stem=stem,
                        used_urls=used_urls,
                    )

                extra_kwargs: dict[str, Any] = {}
                if extended:
                    extra_kwargs = {
                        "file_stem": stem,
                        "background_image_path": fetched.file_path if fetched else None,
                        "keywords": beat["keywords"],
                        "stat": beat["stat"],
                        "attribution": fetched.attribution if fetched else "",
                        "beat_label": f"SCENE {scene.scene_number:02d} • {b_idx + 1}/{len(beats)}" if len(beats) > 1 else f"SCENE {scene.scene_number:02d}",
                        "reserve_caption_zone": burn_subtitles,
                        "minimal_text": True,
                        "write_svg": (b_idx == 0),
                    }

                res = self.image_provider.generate_scene_visual(
                    output_dir=images_dir,
                    scene_number=scene.scene_number,
                    title=beat["headline"],
                    visual_prompt=scene.visual_prompt,
                    asset_type=template,
                    overlay_text=textwrap.shorten(beat["text"], width=110, placeholder="…"),
                    aspect_ratio=project.aspect_ratio,
                    category=project.category,
                    visual_style=project.visual_style,
                    width=width,
                    height=height,
                    **extra_kwargs,
                )

                scene_beats_meta.append(
                    {
                        "beat_index": b_idx,
                        "image_path": str(res.file_path),
                        "duration_fraction": round(frac, 5),
                        "estimated_duration_sec": beat["duration_sec"],
                        "motion_effect": motion,
                        "transition": transition,
                        "template": template,
                        "headline": beat["headline"],
                        "source": res.source,
                    }
                )
                preview_slides.append(
                    {
                        "image": res.file_path.name,
                        "label": f"S{scene.scene_number}.{b_idx + 1} {beat['headline']}",
                        "caption": textwrap.shorten(beat["text"], width=90, placeholder="…"),
                        "duration_sec": float(beat["duration_sec"]),
                        "template": template,
                        "motion": motion,
                    }
                )
                licenses_manifest.append(
                    {
                        "file": res.file_path.name,
                        "scene_number": scene.scene_number,
                        "beat_index": b_idx + 1,
                        "source": res.source,
                        "license": res.license,
                        "attribution": res.attribution,
                        "source_url": fetched.source_url if fetched else "",
                    }
                )

                # Store primary scene image (+ optional beat assets) in DB
                if b_idx == 0:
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
                        duration_sec=beat["duration_sec"],
                        approval_status="approved",
                    )
                    self.session.add(media)
                    created_assets.append(media)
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
                else:
                    beat_asset = MediaAsset(
                        project_id=project.id,
                        scene_id=scene.id,
                        asset_type="beat_image",
                        file_path=str(res.file_path),
                        sha256=_sha256_file(res.file_path),
                        mime_type=res.mime_type,
                        source=res.source,
                        license=res.license,
                        attribution=res.attribution,
                        width=res.width,
                        height=res.height,
                        duration_sec=beat["duration_sec"],
                        approval_status="approved",
                    )
                    self.session.add(beat_asset)
                    created_assets.append(beat_asset)

                global_beat_idx += 1

            beats_manifest[str(scene.scene_number)] = scene_beats_meta

        # Save dynamic beat manifest for FFmpeg renderer
        self.storage.write_atomic(
            project.output_dir,
            "scenes/beat_manifest.json",
            json.dumps(beats_manifest, indent=2, ensure_ascii=False).encode("utf-8"),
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

        # Write interactive animated HTML5 storyboard preview player
        html_preview = _build_interactive_preview_html(
            topic=project.topic,
            preview_slides=preview_slides,
            aspect_ratio=project.aspect_ratio,
        )
        self.storage.write_atomic(
            project.output_dir, "scenes/preview.html", html_preview.encode("utf-8")
        )
        self.storage.write_atomic(
            project.output_dir,
            "metadata/licenses.json",
            json.dumps(licenses_manifest, indent=2, ensure_ascii=False).encode("utf-8"),
        )

        self.session.commit()
        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.image_provider,
            operation="media_generation",
            units=float(len(preview_slides) + 1),
        )
        return created_assets
