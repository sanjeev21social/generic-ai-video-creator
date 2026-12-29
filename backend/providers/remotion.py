"""Remotion programmatic motion-graphics video provider (React + TypeScript + SVG/CSS).

Zero-cost local renderer tuned for 8 GB RAM CPU laptops:
- Default preset: 1280x720 @ 24 FPS, concurrency=1.
- Optional high quality: 1920x1080 @ 30 FPS.
- Reuses an existing Chrome/Edge/Chromium binary when present to save disk & download time.
- Uses Remotion's built-in compositor when system FFmpeg is unavailable, or muxes with system FFmpeg.
"""

import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
from typing import Any

from backend.config import PROJECT_ROOT
from backend.providers.interfaces import (
    ProviderHealth,
    RenderResult,
    VideoGenerationProvider,
    VideoProbeResult,
)
from backend.providers.manim_provider import OptionalManimProvider
from backend.providers.video import LocalFFmpegVideoProvider, escape_concat_path, target_dimensions
from backend.schemas.scene_plan import (
    ScenePlanDocument,
    StructuredSceneSpec,
    build_fallback_scene_spec,
)

REMOTION_DIR = PROJECT_ROOT / "remotion"


def _find_browser_executable() -> str | None:
    """Locate an already-installed Chrome/Edge/Chromium executable to avoid huge downloads."""
    system = platform.system()
    candidates: list[str] = []
    if system == "Darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
    elif system == "Windows":
        pf = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        pf86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            os.path.join(pf, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(pf86, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(local_app, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(pf86, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
        ]
    else:
        for name in ("google-chrome", "chromium", "chromium-browser"):
            found = shutil.which(name)
            if found:
                return found

    for path in candidates:
        if path and Path(path).exists():
            return path
    return None


def _remotion_cli_cmd(remotion_dir: Path) -> list[str] | None:
    """Resolve local Remotion CLI command cross-platform."""
    bin_dir = remotion_dir / "node_modules" / ".bin"
    if platform.system() == "Windows":
        win_bin = bin_dir / "remotion.cmd"
        if win_bin.exists():
            return [str(win_bin)]
    unix_bin = bin_dir / "remotion"
    if unix_bin.exists():
        return [str(unix_bin)]
    if shutil.which("npx"):
        return ["npx", "remotion"]
    return None


def _parse_srt_to_cues(srt_path: Path | None) -> list[dict[str, Any]]:
    """Parse an SRT file into lightweight subtitle cue dicts for Remotion SubtitleOverlay."""
    if not srt_path or not srt_path.exists():
        return []
    raw = srt_path.read_text(encoding="utf-8", errors="replace")
    cues: list[dict[str, Any]] = []
    for block in raw.strip().split("\n\n"):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        time_line = lines[1] if "-->" in lines[1] else (lines[0] if "-->" in lines[0] else "")
        if "-->" not in time_line:
            continue
        text_lines = lines[2:] if time_line == lines[1] else lines[1:]
        try:
            start_s, end_s = [p.strip() for p in time_line.split("-->", 1)]
            def _to_sec(ts: str) -> float:
                h, m, rest = ts.split(":")
                s, ms = rest.replace(".", ",").split(",")
                return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0
            cues.append(
                {
                    "start_sec": round(_to_sec(start_s), 3),
                    "end_sec": round(_to_sec(end_s), 3),
                    "text": " ".join(text_lines),
                }
            )
        except Exception:
            continue
    return cues


class RemotionVideoProvider(VideoGenerationProvider):
    """Primary programmatic motion-graphics engine using Remotion (React + TypeScript + SVG)."""

    provider_name = "remotion"
    execution_mode = "local"
    requires_api_key = False

    def __init__(self, remotion_dir: Path | None = None) -> None:
        self.remotion_dir = remotion_dir or REMOTION_DIR
        self._ffmpeg_helper = LocalFFmpegVideoProvider()

    def _is_installed(self) -> bool:
        return (self.remotion_dir / "node_modules" / "remotion").exists()

    def health_check(self) -> ProviderHealth:
        node_ok = bool(shutil.which("node"))
        rem_ok = self._is_installed()
        browser = _find_browser_executable()
        ok = node_ok and rem_ok
        if ok:
            msg = (
                "Remotion motion-graphics engine ready"
                + (f" (reusing browser: {Path(browser).name})." if browser else " (Remotion headless shell).")
            )
        elif not node_ok:
            msg = "Node.js 18+ required for Remotion. Install with `winget install OpenJS.NodeJS.LTS`."
        else:
            msg = "Remotion packages not installed. Run `npm --prefix remotion install`."
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=ok,
            model_available=ok,
            message=msg,
            details={
                "node_found": node_ok,
                "remotion_installed": rem_ok,
                "browser_found": browser,
                "remotion_dir": str(self.remotion_dir),
            },
        )

    def probe_video(self, path: Path) -> VideoProbeResult:
        return self._ffmpeg_helper.probe_video(path)

    def _build_scene_plan_doc(
        self,
        scenes: list[dict[str, Any]],
        aspect_ratio: str,
        quality_preset: str,
        subtitle_path: Path | None,
        music_path: Path | None,
        topic: str = "Educational Explainer",
        category: str = "Education",
        language: str = "English",
    ) -> ScenePlanDocument:
        width, height, fps = target_dimensions(aspect_ratio, quality_preset)
        width = width - (width % 2)
        height = height - (height % 2)
        structured: list[StructuredSceneSpec] = []
        for idx, s in enumerate(scenes, start=1):
            raw_spec = s.get("structured_scene")
            dur = max(2.0, float(s.get("duration_sec", 6.0)))
            if isinstance(raw_spec, dict):
                merged = {**raw_spec, "duration_sec": dur, "scene_number": idx}
                try:
                    spec = StructuredSceneSpec.model_validate(merged)
                except Exception:
                    spec = build_fallback_scene_spec(
                        scene_number=idx,
                        duration_sec=dur,
                        title=str(s.get("title") or s.get("overlay_text") or f"Scene {idx}"),
                        narration=str(s.get("narration_text", "")),
                        topic=topic,
                        category=category,
                        keywords=s.get("keywords"),
                    )
            else:
                spec = build_fallback_scene_spec(
                    scene_number=idx,
                    duration_sec=dur,
                    title=str(s.get("title") or s.get("overlay_text") or f"Scene {idx}"),
                    narration=str(s.get("narration_text", "")),
                    topic=topic,
                    category=category,
                    keywords=s.get("keywords"),
                )
            structured.append(spec)

        return ScenePlanDocument(
            topic=topic,
            category=category,
            language=language,
            aspect_ratio=aspect_ratio if aspect_ratio in {"16:9", "9:16", "1:1"} else "16:9",  # type: ignore[arg-type]
            width=width,
            height=height,
            fps=fps,
            music_enabled=bool(music_path and music_path.exists()),
            music_path=None,
            subtitles=_parse_srt_to_cues(subtitle_path),
            scenes=structured,
        )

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
        topic: str = "Educational Explainer",
        category: str = "Education",
        language: str = "English",
    ) -> RenderResult:
        if not self._is_installed():
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=[
                    "Remotion dependencies are not installed. Run `npm --prefix remotion install` "
                    "or switch video_provider to `local_ffmpeg`."
                ],
            )

        cli = _remotion_cli_cmd(self.remotion_dir)
        if not cli:
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=["Neither local Remotion binary nor npx found on PATH."],
            )

        temp_dir.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        warnings: list[str] = []

        plan = self._build_scene_plan_doc(
            scenes=scenes,
            aspect_ratio=aspect_ratio,
            quality_preset=quality_preset,
            subtitle_path=subtitle_path if burn_subtitles else None,
            music_path=music_path,
            topic=topic,
            category=category,
            language=language,
        )

        # Save props JSON inside temp_dir for reproducibility & debugging
        props_path = temp_dir / "remotion_props.json"
        props_path.write_text(
            json.dumps(plan.model_dump(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        has_ffmpeg = bool(shutil.which(self._ffmpeg_helper.ffmpeg))
        browser = _find_browser_executable()
        crf = "20" if quality_preset == "standard_1080p" else "23"
        total_dur = round(sum(s.duration_sec for s in plan.scenes), 3)

        silent_target = (
            temp_dir / "remotion_silent.mp4"
            if (has_ffmpeg and (master_audio_path or music_path))
            else output_path
        )

        # Low-RAM scene-by-scene rendering (8 GB Windows friendly + crash recovery!)
        # Used whenever multiple scenes exist and FFmpeg is available for lossless concat.
        scene_clips: list[Path] = []
        used_manim_scenes: list[int] = []
        if has_ffmpeg and len(plan.scenes) > 1:
            manim = OptionalManimProvider()
            manim_ready = manim.is_available()
            cursor_sec = 0.0

            for scene in plan.scenes:
                clip_path = temp_dir / f"remotion_scene_{scene.scene_number:03d}.mp4"
                rendered_ok = clip_path.exists() and clip_path.stat().st_size > 10_000

                # Optional scientific animation via audited Manim Community templates
                if not rendered_ok and manim_ready and scene.engine_hint == "manim_optional":
                    tmpl = (
                        "spacetime_curvature"
                        if scene.animation_type == "black_hole"
                        else (
                            "equation_reveal"
                            if scene.animation_type == "equation_graph"
                            else "gravitational_field"
                        )
                    )
                    raw_manim = temp_dir / f"manim_raw_{scene.scene_number:03d}.mp4"
                    m_out = manim.render_template(
                        template=tmpl,  # type: ignore[arg-type]
                        title=scene.title or topic,
                        output_path=raw_manim,
                        work_dir=temp_dir / f"_manim_{scene.scene_number:03d}",
                        duration_sec=scene.duration_sec,
                        equation=scene.equation or "Rs = 2GM / c^2",
                        quality_flag="-qh" if quality_preset == "standard_1080p" else "-qm",
                    )
                    if m_out and m_out.exists():
                        norm_cmd = [
                            self._ffmpeg_helper.ffmpeg, "-y", "-i", str(m_out),
                            "-vf",
                            f"scale={plan.width}:{plan.height}:force_original_aspect_ratio=decrease,"
                            f"pad={plan.width}:{plan.height}:(ow-iw)/2:(oh-ih)/2,fps={plan.fps},format=yuv420p",
                            "-t", f"{scene.duration_sec:.3f}",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-an",
                            str(clip_path),
                        ]
                        nres = subprocess.run(norm_cmd, capture_output=True, text=True, check=False, timeout=300)
                        if nres.returncode == 0 and clip_path.exists() and clip_path.stat().st_size > 0:
                            rendered_ok = True
                            used_manim_scenes.append(scene.scene_number)
                        raw_manim.unlink(missing_ok=True)

                # Primary Remotion SingleScene render
                if not rendered_ok:
                    single_props = {
                        "scene": scene.model_dump(),
                        "topic": topic,
                        "category": category,
                        "accent_color": plan.accent_color,
                        "secondary_color": plan.secondary_color,
                        "width": plan.width,
                        "height": plan.height,
                        "fps": plan.fps,
                        "subtitles": plan.subtitles,
                        "show_progress": True,
                        "scene_offset_sec": round(cursor_sec, 3),
                        "total_duration_sec": total_dur,
                    }
                    s_props_path = temp_dir / f"scene_props_{scene.scene_number:03d}.json"
                    s_props_path.write_text(
                        json.dumps(single_props, indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
                    s_cmd = [
                        *cli,
                        "render",
                        "src/index.ts",
                        "SingleScene",
                        str(clip_path.resolve()),
                        f"--props={s_props_path.resolve()}",
                        "--concurrency=1",
                        "--codec=h264",
                        "--pixel-format=yuv420p",
                        f"--crf={crf}",
                        "--overwrite",
                    ]
                    if browser:
                        s_cmd.append(f"--browser-executable={browser}")
                    s_res = subprocess.run(
                        s_cmd,
                        cwd=str(self.remotion_dir),
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=600,
                    )
                    s_props_path.unlink(missing_ok=True)
                    if s_res.returncode != 0 or not clip_path.exists():
                        err_tail = " | ".join((s_res.stderr or s_res.stdout or "").strip().splitlines()[-4:])[:400]
                        return RenderResult(
                            output_path=None,
                            is_playable_mp4=False,
                            is_mock=False,
                            provider_name=self.provider_name,
                            warnings=[
                                f"Remotion scene {scene.scene_number} render failed ({s_res.returncode}): {err_tail}"
                            ],
                        )

                scene_clips.append(clip_path)
                cursor_sec += scene.duration_sec

            if used_manim_scenes:
                warnings.append(f"Rendered scientific animation scene(s) via optional Manim: {used_manim_scenes}")

            concat_list = temp_dir / "remotion_concat.txt"
            concat_list.write_text(
                "\n".join(f"file '{escape_concat_path(p)}'" for p in scene_clips),
                encoding="utf-8",
            )
            cat_res = subprocess.run(
                [
                    self._ffmpeg_helper.ffmpeg, "-y", "-f", "concat", "-safe", "0",
                    "-i", str(concat_list), "-c", "copy", str(silent_target),
                ],
                capture_output=True, text=True, check=False, timeout=600,
            )
            concat_list.unlink(missing_ok=True)
            if cat_res.returncode != 0 or not silent_target.exists():
                err_tail = " | ".join((cat_res.stderr or "").strip().splitlines()[-3:])[:300]
                return RenderResult(
                    output_path=None,
                    is_playable_mp4=False,
                    is_mock=False,
                    provider_name=self.provider_name,
                    warnings=[f"FFmpeg concat of Remotion scenes failed: {err_tail}"],
                )
        else:
            # Single-pass MotionVideo render (short single-scene videos or no system FFmpeg)
            cmd = [
                *cli,
                "render",
                "src/index.ts",
                "MotionVideo",
                str(silent_target.resolve()),
                f"--props={props_path.resolve()}",
                "--concurrency=1",
                "--codec=h264",
                "--pixel-format=yuv420p",
                f"--crf={crf}",
                "--overwrite",
            ]
            if browser:
                cmd.append(f"--browser-executable={browser}")

            res = subprocess.run(
                cmd,
                cwd=str(self.remotion_dir),
                capture_output=True,
                text=True,
                check=False,
                timeout=1200,
            )
            if res.returncode != 0:
                err_tail = " | ".join((res.stderr or res.stdout or "").strip().splitlines()[-4:])[:400]
                return RenderResult(
                    output_path=None,
                    is_playable_mp4=False,
                    is_mock=False,
                    provider_name=self.provider_name,
                    warnings=[f"Remotion render failed ({res.returncode}): {err_tail}"],
                )

        # Clean up individual scene clips only after concat/mux target is ready
        if silent_target != output_path and has_ffmpeg:
            has_nar = bool(master_audio_path and master_audio_path.exists())
            has_mus = bool(music_path and music_path.exists())
            inputs = ["-i", str(silent_target)]
            fc: list[str] = []
            audio_map: list[str] = []
            if has_nar:
                inputs.extend(["-i", str(master_audio_path)])
                if has_mus:
                    inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
                    fc.append(
                        "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar];"
                        "[2:a]volume=0.14[mus];"
                        "[nar][mus]amix=inputs=2:duration=first:dropout_transition=2[aout]"
                    )
                    audio_map = ["-map", "[aout]"]
                else:
                    fc.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
                    audio_map = ["-map", "[aout]"]
            elif has_mus:
                inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
                audio_map = ["-map", "1:a"]

            mux_cmd = [self._ffmpeg_helper.ffmpeg, "-y", *inputs]
            if fc:
                mux_cmd.extend(["-filter_complex", ";".join(fc)])
            mux_cmd.extend(["-map", "0:v", *audio_map, "-c:v", "copy"])
            if audio_map:
                mux_cmd.extend(["-c:a", "aac", "-b:a", "128k", "-shortest"])
            mux_cmd.extend(["-movflags", "+faststart", str(output_path)])

            mux_res = subprocess.run(mux_cmd, capture_output=True, text=True, check=False, timeout=600)
            if mux_res.returncode != 0:
                shutil.copy2(silent_target, output_path)
                detail = " | ".join((mux_res.stderr or "").strip().splitlines()[-3:])[:260]
                warnings.append(f"Audio mux failed; saved animated video without muxed audio ({detail}).")
            else:
                for cp in scene_clips:
                    cp.unlink(missing_ok=True)
            silent_target.unlink(missing_ok=True)
        elif (master_audio_path or music_path) and not has_ffmpeg:
            warnings.append(
                "System FFmpeg not found to mux separate narration WAV; install FFmpeg (`winget install Gyan.FFmpeg` or `brew install ffmpeg`)."
            )
        else:
            for cp in scene_clips:
                cp.unlink(missing_ok=True)

        probe = self.probe_video(output_path)
        return RenderResult(
            output_path=output_path,
            is_playable_mp4=output_path.exists() and output_path.stat().st_size > 0,
            is_mock=False,
            provider_name=self.provider_name,
            duration_sec=probe.duration_sec or total_dur,
            resolution=f"{probe.width}x{probe.height}" if probe.width else f"{plan.width}x{plan.height}",
            fps=probe.fps or float(plan.fps),
            codec=probe.video_codec or "h264",
            size_bytes=output_path.stat().st_size if output_path.exists() else 0,
            warnings=warnings,
        )
