"""Cinematic hybrid documentary video provider (REAL HD B-Roll + Remotion + SFX + Grading + Captions).

Zero-cost ($0.00), Windows 8 GB RAM CPU friendly:
- Rapid 4-6s shots mixing:
  1. Real HD moving MP4 B-roll from NASA Video Library (no key!) + optional Pexels/Pixabay free keys
  2. Real animated Remotion vector scenes (when Remotion is installed) for diagrams/data/equations
  3. High-res Wikimedia Commons photos with smooth cinematic push-in/drift
  4. Offline procedural graphics fallback (never crashes offline)
- Category-tuned theatrical color grading + subtle vignette + optional subtle 16:9 cinema bars
- Real movie-style sound design: cold-open sub-bass impact, transition whooshes, climax riser
- Word-by-word kinetic karaoke .ass captions + ducked background music + loudnorm narration
"""

import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

from backend.providers.broll import broll_sources_status, fetch_best_broll
from backend.providers.image import LocalGraphicsProvider
from backend.providers.interfaces import (
    ProviderHealth,
    RenderResult,
    VideoGenerationProvider,
    VideoProbeResult,
)
from backend.providers.remotion import RemotionVideoProvider
from backend.providers.sfx import ensure_sfx_pack
from backend.providers.subtitle import find_ass_sibling
from backend.providers.video import (
    LocalFFmpegVideoProvider,
    QUALITY_PRESETS,
    _build_motion_zoompan,
    escape_concat_path,
    escape_ffmpeg_filter_path,
    target_dimensions,
)
from backend.providers.visual_fetcher import fetch_wikimedia_image, split_scene_into_beats

CINEMA_XFADES = ("fade", "dissolve", "smoothleft", "zoomin", "wipeleft", "circleopen")
CINEMA_MOTIONS = ("zoom_in_slow", "diagonal_drift", "zoom_out_reveal", "pan_left_to_right", "pan_right_to_left")


def _cinema_grade_filter(category: str) -> str:
    """Subtle filmic color grade tuned to documentary category (universally supported FFmpeg eq/colorbalance)."""
    low = (category or "").lower()
    if any(k in low for k in ("space", "science", "physics", "astronomy", "universe")):
        return "eq=contrast=1.08:saturation=1.16:brightness=-0.02,colorbalance=bs=0.06:bh=0.04:rh=0.05"
    if any(k in low for k in ("history", "mythology", "ancient", "culture")):
        return "eq=contrast=1.09:saturation=0.92:brightness=-0.02,colorbalance=rs=0.08:gs=0.03:bs=-0.05"
    if any(k in low for k in ("nature", "wildlife", "geography", "earth")):
        return "eq=contrast=1.06:saturation=1.18:brightness=0.0,colorbalance=gs=0.05:bh=0.03"
    if any(k in low for k in ("tech", "ai", "cyber", "software", "finance")):
        return "eq=contrast=1.10:saturation=1.12:brightness=-0.02,colorbalance=bs=0.08:gs=0.03:rs=-0.03"
    return "eq=contrast=1.07:saturation=1.10:brightness=-0.01"


def _build_sfx_filtergraph(
    sfx_events: list[tuple[int, float, float]],
    base_audio_label: str,
) -> tuple[list[str], str]:
    """Mix timed SFX inputs `(input_idx, delay_sec, volume)` gently over the base narration/music mix."""
    if not sfx_events:
        return [], base_audio_label
    lines: list[str] = []
    mix_labels = [base_audio_label]
    for i, (inp_idx, delay_sec, vol) in enumerate(sfx_events):
        delay_ms = max(0, int(round(delay_sec * 1000)))
        lbl = f"[sfx{i}]"
        lines.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume={vol:.2f}{lbl}")
        mix_labels.append(lbl)
    joined = "".join(mix_labels)
    lines.append(f"{joined}amix=inputs={len(mix_labels)}:duration=first:normalize=0:dropout_transition=0[afinal]")
    return lines, "[afinal]"


class CinematicHybridVideoProvider(VideoGenerationProvider):
    """Produces movie-style documentary MP4s mixing real HD B-roll, optional Remotion graphics, grading & SFX."""

    provider_name = "cinematic"
    execution_mode = "local"
    requires_api_key = False

    def __init__(self) -> None:
        self._ff = LocalFFmpegVideoProvider()
        self._gfx = LocalGraphicsProvider()
        self._remotion = RemotionVideoProvider()

    def health_check(self) -> ProviderHealth:
        ff_ok = self._ff._has_ffmpeg()
        sources = broll_sources_status()
        rem_ok = self._remotion._is_installed()
        msg = (
            "Cinematic Hybrid engine ready (NASA free HD video"
            + (", Pexels" if sources["pexels_api_key_set"] else "")
            + (", Pixabay" if sources["pixabay_api_key_set"] else "")
            + (", Remotion" if rem_ok else "")
            + ", Wikimedia photos, grading, procedural SFX & kinetic captions)."
            if ff_ok
            else "FFmpeg is required for Cinematic Hybrid rendering. Install with `winget install Gyan.FFmpeg`."
        )
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=ff_ok,
            model_available=ff_ok,
            message=msg,
            details={"ffmpeg_found": ff_ok, "remotion_installed": rem_ok, **sources},
        )

    def probe_video(self, path: Path) -> VideoProbeResult:
        return self._ff.probe_video(path)

    def _encode_broll_shot(
        self,
        clip_path: Path,
        out_path: Path,
        duration_sec: float,
        width: int,
        height: int,
        fps: int,
        grade: str,
        filters: set[str],
        preset_cfg: dict[str, Any],
        letterbox_px: int,
        is_first: bool,
        is_last: bool,
    ) -> bool:
        vf_parts = [
            f"scale={width}:{height}:force_original_aspect_ratio=increase",
            f"crop={width}:{height}",
            f"fps={fps}",
        ]
        if "eq" in filters and "colorbalance" in filters:
            vf_parts.append(grade)
        elif "eq" in filters:
            vf_parts.append("eq=contrast=1.07:saturation=1.12")
        if "vignette" in filters:
            vf_parts.append("vignette=angle=PI/4.5")
        if letterbox_px > 0 and "drawbox" in filters:
            vf_parts.append(f"drawbox=x=0:y=0:w=iw:h={letterbox_px}:color=black:t=fill")
            vf_parts.append(f"drawbox=x=0:y=ih-{letterbox_px}:w=iw:h={letterbox_px}:color=black:t=fill")
        if is_first:
            vf_parts.append("fade=t=in:st=0:d=0.6")
        if is_last:
            vf_parts.append(f"fade=t=out:st={max(0.0, duration_sec - 0.8):.2f}:d=0.75")
        vf_parts.append("format=yuv420p")

        # -stream_loop -1 ensures even short 3s B-roll clips cover a 5-6s shot seamlessly
        cmd = [
            self._ff.ffmpeg, "-y", "-stream_loop", "-1", "-i", str(clip_path),
            "-vf", ",".join(vf_parts),
            "-t", f"{duration_sec:.3f}",
            "-c:v", "libx264", "-preset", preset_cfg["preset"], "-crf", preset_cfg["crf"],
            "-an", str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=300)
        return res.returncode == 0 and out_path.exists() and out_path.stat().st_size > 1000

    def _encode_image_shot(
        self,
        img_path: Path,
        out_path: Path,
        duration_sec: float,
        width: int,
        height: int,
        fps: int,
        motion: str,
        grade: str,
        filters: set[str],
        preset_cfg: dict[str, Any],
        letterbox_px: int,
        is_first: bool,
        is_last: bool,
    ) -> bool:
        frames = max(fps, int(round(duration_sec * fps)))
        pre_w = int(width * 1.18)
        pre_h = int(height * 1.18)
        vf_parts = [
            f"scale={pre_w}:{pre_h}:force_original_aspect_ratio=increase",
            f"crop={pre_w}:{pre_h}",
            _build_motion_zoompan(motion, frames, width, height, fps),
        ]
        if "eq" in filters and "colorbalance" in filters:
            vf_parts.append(grade)
        if "vignette" in filters:
            vf_parts.append("vignette=angle=PI/4.5")
        if letterbox_px > 0 and "drawbox" in filters:
            vf_parts.append(f"drawbox=x=0:y=0:w=iw:h={letterbox_px}:color=black:t=fill")
            vf_parts.append(f"drawbox=x=0:y=ih-{letterbox_px}:w=iw:h={letterbox_px}:color=black:t=fill")
        if is_first:
            vf_parts.append("fade=t=in:st=0:d=0.6")
        if is_last:
            vf_parts.append(f"fade=t=out:st={max(0.0, duration_sec - 0.8):.2f}:d=0.75")
        vf_parts.append("format=yuv420p")

        cmd = [
            self._ff.ffmpeg, "-y", "-loop", "1", "-i", str(img_path),
            "-vf", ",".join(vf_parts),
            "-t", f"{duration_sec:.3f}",
            "-c:v", "libx264", "-preset", preset_cfg["preset"], "-crf", preset_cfg["crf"],
            "-an", str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=300)
        return res.returncode == 0 and out_path.exists() and out_path.stat().st_size > 1000

    def render_video(
        self,
        scenes: list[dict[str, Any]],
        master_audio_path: Path | None,
        music_path: Path | None,
        subtitle_path: Path | None,
        output_path: Path,
        temp_dir: Path,
        aspect_ratio: str,
        quality_preset: str = "draft_720p_cpu",
        burn_subtitles: bool = False,
        enable_waveform: bool = False,
        topic: str = "Documentary",
        category: str = "Space and Science",
        language: str = "English",
    ) -> RenderResult:
        if not self._ff._has_ffmpeg():
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=[
                    "FFmpeg is not installed. Run `winget install Gyan.FFmpeg` on Windows to enable Cinematic Hybrid rendering."
                ],
            )

        preset_cfg = QUALITY_PRESETS.get(quality_preset, QUALITY_PRESETS["draft_720p_cpu"])
        width, height, fps = target_dimensions(aspect_ratio, quality_preset)
        width -= width % 2
        height -= height % 2
        # Subtle theatrical widescreen bars on 16:9 (~4.5% top & bottom — cinematic without hiding captions!)
        letterbox_px = int(height * 0.042) if aspect_ratio == "16:9" else 0
        grade = _cinema_grade_filter(category)
        filters = self._ff._available_filters()
        can_xfade = "xfade" in filters

        project_root = output_path.parent.parent
        broll_dir = project_root / "broll"
        sfx_dir = project_root / "audio" / "_sfx"
        temp_dir.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        warnings: list[str] = []

        # Step 1: Break scenes into tight 4-6 second cinematic shots!
        shot_plan: list[dict[str, Any]] = []
        for s_idx, scene in enumerate(scenes):
            s_dur = max(2.5, float(scene.get("duration_sec", 6.0)))
            s_title = str(scene.get("title") or scene.get("overlay_text") or f"Scene {s_idx + 1}")
            s_narr = str(scene.get("narration_text", ""))
            if s_narr.strip() and s_dur >= 9.0:
                beats = split_scene_into_beats(s_narr, s_title, s_dur, target_beat_sec=5.5, max_beats_per_scene=10)
                for b_idx, beat in enumerate(beats):
                    shot_plan.append(
                        {
                            "scene_number": int(scene.get("scene_number", s_idx + 1)),
                            "beat_index": b_idx,
                            "duration_sec": max(2.5, float(beat["duration_sec"])),
                            "title": beat["headline"],
                            "narration_text": beat["text"],
                            "keywords": beat["keywords"],
                            "fallback_image": scene.get("image_path"),
                            "structured_scene": scene.get("structured_scene") if b_idx == 0 else None,
                            "use_remotion_slot": (b_idx == 1 and s_idx % 2 == 0),
                        }
                    )
            else:
                shot_plan.append(
                    {
                        "scene_number": int(scene.get("scene_number", s_idx + 1)),
                        "beat_index": 0,
                        "duration_sec": s_dur,
                        "title": s_title,
                        "narration_text": s_narr,
                        "keywords": scene.get("keywords") or [],
                        "fallback_image": scene.get("image_path"),
                        "structured_scene": scene.get("structured_scene"),
                        "use_remotion_slot": (s_idx % 2 == 1),
                    }
                )

        if not shot_plan:
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=["No scenes available to render."],
            )

        # Step 2: Fetch real HD moving B-roll / photos / optional Remotion shots and encode ONE at a time
        used_broll_ids: set[str] = set()
        used_wiki_urls: set[str] = set()
        remotion_ready = self._remotion._is_installed()
        xfade_dur = 0.45
        chunk_size = 6
        rendered_clips: list[tuple[Path, float, str]] = []
        transition_times: list[float] = []
        broll_hits = 0
        photo_hits = 0
        total_video_dur = 0.0
        cur_time = 0.0

        for idx, shot in enumerate(shot_plan):
            base_dur = float(shot["duration_sec"])
            total_video_dur += base_dur
            is_first = idx == 0
            is_last = idx == len(shot_plan) - 1
            is_chunk_end = ((idx + 1) % chunk_size == 0) or is_last
            pad_dur = xfade_dur if (can_xfade and len(shot_plan) > 1 and not is_chunk_end) else 0.0
            clip_dur = base_dur + pad_dur
            clip_out = temp_dir / f"cin_shot_{idx:04d}.mp4"
            stem = f"s{shot['scene_number']:02d}_b{shot['beat_index']:02d}"
            encoded = False

            if idx > 0:
                transition_times.append(round(cur_time, 3))

            # Option A: Real HD moving video B-roll (NASA no-key / Pexels / Pixabay free!)
            broll = fetch_best_broll(
                topic=topic,
                category=category,
                keywords=shot["keywords"],
                dest_dir=broll_dir,
                file_stem=stem,
                aspect_ratio=aspect_ratio,
                used_ids=used_broll_ids,
            )
            if broll and broll.file_path.exists():
                encoded = self._encode_broll_shot(
                    broll.file_path, clip_out, clip_dur, width, height, fps,
                    grade, filters, preset_cfg, letterbox_px, is_first, is_last,
                )
                if encoded:
                    broll_hits += 1

            # Option B: Intercut real Remotion animated scene for selected scientific/data beats
            if not encoded and remotion_ready and shot.get("use_remotion_slot") and shot.get("structured_scene"):
                rem_tmp = temp_dir / f"rem_slot_{idx:04d}.mp4"
                rres = self._remotion.render_video(
                    scenes=[{
                        "scene_number": shot["scene_number"],
                        "duration_sec": clip_dur,
                        "title": shot["title"],
                        "narration_text": shot["narration_text"],
                        "keywords": shot["keywords"],
                        "structured_scene": shot["structured_scene"],
                    }],
                    master_audio_path=None,
                    music_path=None,
                    subtitle_path=None,
                    output_path=rem_tmp,
                    temp_dir=temp_dir / f"_rem_{idx:04d}",
                    aspect_ratio=aspect_ratio,
                    quality_preset=quality_preset,
                    burn_subtitles=False,
                    topic=topic,
                    category=category,
                    language=language,
                )
                if rres.is_playable_mp4 and rem_tmp.exists():
                    rem_tmp.replace(clip_out)
                    encoded = True

            # Option C: Real high-res Wikimedia Commons photo with smooth cinematic Ken Burns push-in
            if not encoded:
                q_str = " ".join([topic, *(shot["keywords"][:2])])[:80]
                wiki = fetch_wikimedia_image(q_str, broll_dir, f"wiki_{stem}", used_urls=used_wiki_urls)
                if wiki and wiki.file_path.exists():
                    motion = CINEMA_MOTIONS[idx % len(CINEMA_MOTIONS)]
                    encoded = self._encode_image_shot(
                        wiki.file_path, clip_out, clip_dur, width, height, fps,
                        motion, grade, filters, preset_cfg, letterbox_px, is_first, is_last,
                    )
                    if encoded:
                        photo_hits += 1

            # Option D: Local procedural graphic fallback (guaranteed offline resilience!)
            if not encoded:
                fb_img = Path(str(shot["fallback_image"])) if shot.get("fallback_image") else None
                if not fb_img or not fb_img.exists():
                    gfx_res = self._gfx.generate_scene_visual(
                        output_dir=temp_dir / "_gfx",
                        scene_number=shot["scene_number"],
                        title=shot["title"],
                        visual_prompt=shot["narration_text"][:100],
                        asset_type="hero_hook" if is_first else "orbital_diagram",
                        overlay_text=shot["narration_text"][:110],
                        aspect_ratio=aspect_ratio,
                        category=category,
                        visual_style="cinematic_documentary",
                        width=width,
                        height=height,
                        file_stem=stem,
                        keywords=shot["keywords"],
                        reserve_caption_zone=burn_subtitles,
                        minimal_text=True,
                        write_svg=False,
                    )
                    fb_img = gfx_res.file_path
                motion = CINEMA_MOTIONS[idx % len(CINEMA_MOTIONS)]
                encoded = self._encode_image_shot(
                    fb_img, clip_out, clip_dur, width, height, fps,
                    motion, grade, filters, preset_cfg, letterbox_px, is_first, is_last,
                )

            if encoded:
                trans = CINEMA_XFADES[idx % len(CINEMA_XFADES)]
                rendered_clips.append((clip_out, clip_dur, trans))
            else:
                warnings.append(f"Shot {idx + 1} failed to encode and was skipped.")
            cur_time += base_dur

        if not rendered_clips:
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=warnings or ["No cinematic shots could be rendered."],
            )

        warnings.append(
            f"Cinematic shot breakdown: {len(rendered_clips)} shots "
            f"({broll_hits} real HD video B-roll, {photo_hits} Wikimedia photos, "
            f"{len(rendered_clips) - broll_hits - photo_hits} motion-graphic fallbacks)."
        )

        # Step 3: Chunked xfade assembly (flat RAM on 8 GB Windows!)
        chunk_paths: list[Path] = []
        used_xfade = False
        if can_xfade and len(rendered_clips) > 1:
            used_xfade = True
            for c_idx in range(0, len(rendered_clips), chunk_size):
                batch = rendered_clips[c_idx : c_idx + chunk_size]
                batch_out = temp_dir / f"cin_chunk_{c_idx // chunk_size:03d}.mp4"
                ok = self._ff._xfade_chunk(batch, batch_out, xfade_dur, preset_cfg)
                if not ok:
                    used_xfade = False
                    for cp in chunk_paths:
                        cp.unlink(missing_ok=True)
                    chunk_paths.clear()
                    warnings.append("xfade fallback triggered; using clean concat.")
                    break
                chunk_paths.append(batch_out)

        silent_video = temp_dir / "cinematic_silent.mp4"
        concat_list = temp_dir / "cin_concat.txt"
        if used_xfade and chunk_paths:
            if len(chunk_paths) == 1:
                chunk_paths[0].replace(silent_video)
            else:
                concat_list.write_text("\n".join(f"file '{escape_concat_path(p)}'" for p in chunk_paths), encoding="utf-8")
                subprocess.run(
                    [self._ff.ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(silent_video)],
                    check=True, capture_output=True, text=True, timeout=600,
                )
        else:
            concat_list.write_text("\n".join(f"file '{escape_concat_path(p)}'" for p, _, _ in rendered_clips), encoding="utf-8")
            subprocess.run(
                [self._ff.ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(silent_video)],
                check=True, capture_output=True, text=True, timeout=600,
            )

        # Step 4: Movie-style sound design (narration + ducked music + impact/whoosh/riser SFX) + kinetic captions
        sfx_files = ensure_sfx_pack(sfx_dir)
        has_audio = bool(master_audio_path and master_audio_path.exists())
        has_music = bool(music_path and music_path.exists())
        ass_file = find_ass_sibling(subtitle_path) if burn_subtitles else None
        burn_target = ass_file or (subtitle_path if (burn_subtitles and subtitle_path and subtitle_path.exists()) else None)
        can_burn = bool(burn_target and (("ass" in filters) or ("subtitles" in filters) or not filters))

        def _mux_final(with_sfx: bool, with_subs: bool) -> subprocess.CompletedProcess[str]:
            inputs = ["-i", str(silent_video)]
            fc: list[str] = []
            next_idx = 1
            audio_label: str | None = None

            if has_audio:
                nar_idx = next_idx; next_idx += 1
                inputs.extend(["-i", str(master_audio_path)])
                if has_music:
                    mus_idx = next_idx; next_idx += 1
                    inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
                    fc.append(
                        f"[{nar_idx}:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar];"
                        f"[{mus_idx}:a]volume=0.14[mus];"
                        f"[nar][mus]amix=inputs=2:duration=first:dropout_transition=2[abase]"
                    )
                else:
                    fc.append(f"[{nar_idx}:a]loudnorm=I=-16:TP=-1.5:LRA=11[abase]")
                audio_label = "[abase]"
            elif has_music:
                mus_idx = next_idx; next_idx += 1
                inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
                fc.append(f"[{mus_idx}:a]volume=0.22[abase]")
                audio_label = "[abase]"

            if with_sfx and audio_label is not None and "adelay" in filters:
                sfx_events: list[tuple[int, float, float]] = []
                # Opening cinema boom!
                imp_idx = next_idx; next_idx += 1
                inputs.extend(["-i", str(sfx_files["impact"])])
                sfx_events.append((imp_idx, 0.0, 0.50))
                # Whoosh hits synced to major transitions (tastefully capped at 6 hits)
                whoosh_times = [t for t in transition_times if t > 2.5][:6]
                for wt in whoosh_times:
                    wh_idx = next_idx
                    next_idx += 1
                    inputs.extend(["-i", str(sfx_files["whoosh"])])
                    sfx_events.append((wh_idx, max(0.0, wt - 0.18), 0.28))
                # Subtle riser before closing beat
                if total_video_dur > 14.0:
                    ris_idx = next_idx; next_idx += 1
                    inputs.extend(["-i", str(sfx_files["riser"])])
                    sfx_events.append((ris_idx, max(1.0, total_video_dur - 8.0), 0.26))
                sfx_lines, audio_label = _build_sfx_filtergraph(sfx_events, audio_label)
                fc.extend(sfx_lines)

            video_map = "0:v"
            reencode_v = False
            if with_subs and can_burn and burn_target is not None:
                esc = escape_ffmpeg_filter_path(burn_target)
                if burn_target.suffix.lower() == ".ass" and ("ass" in filters or not filters):
                    fc.append(f"[0:v]ass='{esc}'[vsub]")
                else:
                    fc.append(f"[0:v]subtitles='{esc}'[vsub]")
                video_map = "[vsub]"
                reencode_v = True

            cmd = [self._ff.ffmpeg, "-y", *inputs]
            if fc:
                cmd.extend(["-filter_complex", ";".join(fc)])
            cmd.extend(["-map", video_map])
            if audio_label:
                cmd.extend(["-map", audio_label])
            if reencode_v:
                cmd.extend(["-c:v", "libx264", "-preset", preset_cfg["preset"], "-crf", preset_cfg["crf"], "-pix_fmt", "yuv420p"])
            else:
                cmd.extend(["-c:v", "copy"])
            if audio_label:
                cmd.extend(["-c:a", "aac", "-b:a", "128k", "-shortest"])
            cmd.extend(["-movflags", "+faststart", str(output_path)])
            return subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=900)

        mux_res = _mux_final(with_sfx=True, with_subs=burn_subtitles)
        if mux_res.returncode != 0:
            detail = " | ".join((mux_res.stderr or "").strip().splitlines()[-3:])[:260]
            warnings.append(f"Cinematic SFX/caption pass fell back to clean mux ({detail}).")
            mux_res = _mux_final(with_sfx=False, with_subs=False)
            if mux_res.returncode != 0:
                raise subprocess.CalledProcessError(mux_res.returncode, mux_res.args, mux_res.stdout, mux_res.stderr)

        # Clean up temp clips to keep disk usage tiny on 8 GB Windows laptops
        for cp, _, _ in rendered_clips:
            cp.unlink(missing_ok=True)
        for ch in chunk_paths:
            ch.unlink(missing_ok=True)
        silent_video.unlink(missing_ok=True)
        concat_list.unlink(missing_ok=True)

        probe = self.probe_video(output_path)
        return RenderResult(
            output_path=output_path,
            is_playable_mp4=probe.exists and probe.size_bytes > 0,
            is_mock=False,
            provider_name=self.provider_name,
            duration_sec=probe.duration_sec or round(total_video_dur, 3),
            resolution=f"{probe.width}x{probe.height}" if probe.width else f"{width}x{height}",
            fps=probe.fps or float(fps),
            codec=probe.video_codec or "h264",
            size_bytes=probe.size_bytes,
            warnings=warnings,
        )
