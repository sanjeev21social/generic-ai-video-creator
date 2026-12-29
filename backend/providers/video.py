"""FFmpeg dynamic low-RAM motion-graphics renderer, mock adapter, and future paid stubs."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any

from backend.config import get_settings
from backend.providers.cost_guard import PaidProviderDisabledError
from backend.providers.interfaces import (
    CostEstimate,
    ProviderHealth,
    RenderResult,
    VideoGenerationProvider,
    VideoProbeResult,
)
from backend.providers.subtitle import find_ass_sibling

QUALITY_PRESETS: dict[str, dict[str, Any]] = {
    "lightweight_480p": {"long": 854, "short": 480, "square": 480, "fps": 24, "crf": "28", "preset": "ultrafast"},
    "draft_720p_cpu": {"long": 1280, "short": 720, "square": 720, "fps": 24, "crf": "24", "preset": "veryfast"},
    "standard_1080p": {"long": 1920, "short": 1080, "square": 1080, "fps": 30, "crf": "21", "preset": "medium"},
}

XFADE_TRANSITIONS = (
    "fade",
    "slideleft",
    "smoothleft",
    "circleopen",
    "wipeleft",
    "dissolve",
    "slideright",
    "zoomin",
)

_ALLOWED_XFADES = set(XFADE_TRANSITIONS) | {
    "fadeblack", "fadewhite", "wiperight", "wipeup", "wipedown",
    "smoothright", "smoothup", "smoothdown", "radial", "pixelize",
}


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path (including Windows drive colons/backslashes) for FFmpeg filters."""
    posix = path.resolve().as_posix()
    posix = posix.replace("\\", "/")
    posix = posix.replace(":", "\\:")
    posix = posix.replace("'", "\\'")
    return posix


def escape_concat_path(path: Path) -> str:
    """Escape a filesystem path for FFmpeg concat demuxer list files."""
    return path.resolve().as_posix().replace("'", "'\\''")


def target_dimensions(aspect_ratio: str, quality_preset: str = "draft_720p_cpu") -> tuple[int, int, int]:
    p = QUALITY_PRESETS.get(quality_preset, QUALITY_PRESETS["draft_720p_cpu"])
    if aspect_ratio == "9:16":
        return p["short"], p["long"], p["fps"]
    if aspect_ratio == "1:1":
        return p["square"], p["square"], p["fps"]
    return p["long"], p["short"], p["fps"]


def _build_motion_zoompan(motion: str, frames: int, width: int, height: int, fps: int) -> str:
    """Generate smooth full-duration Ken Burns expressions that NEVER freeze mid-clip."""
    n = max(2, frames)
    prog = f"(on/{n - 1})"
    m = (motion or "zoom_in_slow").lower()
    if m == "zoom_out_reveal":
        z = f"1.16-0.16*{prog}"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif m in {"pan_left_to_right", "pan_right"}:
        z = "1.14"
        x = f"(iw-iw/zoom)*{prog}"
        y = "ih/2-(ih/zoom/2)"
    elif m in {"pan_right_to_left", "pan_left_subtle", "pan_left"}:
        z = "1.14"
        x = f"(iw-iw/zoom)*(1-{prog})"
        y = "ih/2-(ih/zoom/2)"
    elif m == "pan_tilt_up":
        z = "1.15"
        x = "iw/2-(iw/zoom/2)"
        y = f"(ih-ih/zoom)*(1-{prog})"
    elif m == "diagonal_drift":
        z = f"1.04+0.12*{prog}"
        x = f"(iw-iw/zoom)*{prog}"
        y = f"(ih-ih/zoom)*(1-{prog}*0.6)"
    else:  # zoom_in_slow (default)
        z = f"1.0+0.15*{prog}"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={width}x{height}:fps={fps}"


class LocalFFmpegVideoProvider(VideoGenerationProvider):
    """Dynamic beat-based FFmpeg renderer optimized for 8 GB RAM CPU laptops."""

    provider_name = "local_ffmpeg"
    execution_mode = "local"
    requires_api_key = False

    def __init__(self, ffmpeg_bin: str | None = None, ffprobe_bin: str | None = None) -> None:
        settings = get_settings()
        self.ffmpeg = ffmpeg_bin or settings.ffmpeg_binary
        self.ffprobe = ffprobe_bin or settings.ffprobe_binary
        self._filter_cache: set[str] | None = None

    def _has_ffmpeg(self) -> bool:
        return bool(shutil.which(self.ffmpeg))

    def _has_ffprobe(self) -> bool:
        return bool(shutil.which(self.ffprobe))

    def _available_filters(self) -> set[str]:
        if self._filter_cache is not None:
            return self._filter_cache
        if not self._has_ffmpeg():
            self._filter_cache = set()
            return self._filter_cache
        try:
            res = subprocess.run(
                [self.ffmpeg, "-hide_banner", "-filters"],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            names: set[str] = set()
            for line in (res.stdout or "").splitlines():
                parts = line.split()
                if len(parts) >= 3 and re.fullmatch(r"[TSC.]{3}", parts[0]):
                    names.add(parts[1])
            self._filter_cache = names
        except Exception:
            self._filter_cache = set()
        return self._filter_cache

    def health_check(self) -> ProviderHealth:
        ok = self._has_ffmpeg()
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=ok,
            model_available=ok,
            message=(
                "FFmpeg available for dynamic local MP4 rendering (Ken Burns, xfade, kinetic ASS captions, waveform)."
                if ok
                else "FFmpeg not installed. Install with `winget install Gyan.FFmpeg` (Windows) or `brew install ffmpeg` (macOS)."
            ),
            details={"ffmpeg_found": ok, "ffprobe_found": self._has_ffprobe()},
        )

    def probe_video(self, path: Path) -> VideoProbeResult:
        if not path.exists():
            return VideoProbeResult(exists=False)
        size_bytes = path.stat().st_size
        if not self._has_ffprobe():
            return VideoProbeResult(exists=True, size_bytes=size_bytes)
        cmd = [
            self.ffprobe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        res = None
        for attempt in range(2):
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
                break
            except subprocess.TimeoutExpired:
                if attempt == 0:
                    time.sleep(2)
        if res is None or res.returncode != 0:
            return VideoProbeResult(exists=True, size_bytes=size_bytes)
        try:
            data = json.loads(res.stdout or "{}")
        except json.JSONDecodeError:
            return VideoProbeResult(exists=True, size_bytes=size_bytes)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        vstream = next((s for s in streams if s.get("codec_type") == "video"), {})
        astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        fps_str = str(vstream.get("r_frame_rate", "0/1"))
        fps = 0.0
        if "/" in fps_str:
            num, den = fps_str.split("/", 1)
            fps = round(float(num) / float(den), 2) if float(den) else 0.0
        return VideoProbeResult(
            exists=True,
            duration_sec=round(float(fmt.get("duration", 0.0) or 0.0), 3),
            width=int(vstream.get("width", 0) or 0),
            height=int(vstream.get("height", 0) or 0),
            fps=fps,
            video_codec=str(vstream.get("codec_name", "")),
            audio_codec=str(astream.get("codec_name", "")) if astream else "",
            size_bytes=size_bytes,
            has_audio=astream is not None,
        )

    def _xfade_chunk(
        self,
        clips: list[tuple[Path, float, str]],
        output_path: Path,
        transition_dur: float,
        preset_cfg: dict[str, Any],
    ) -> bool:
        """Join a small batch (<=6) of clips with smooth xfade transitions while preserving exact duration."""
        if len(clips) == 1:
            shutil.copy2(clips[0][0], output_path)
            return True

        inputs: list[str] = []
        for clip_path, _, _ in clips:
            inputs.extend(["-i", str(clip_path)])

        filter_lines: list[str] = []
        prev_label = "[0:v]"
        running_dur = clips[0][1]
        for idx in range(1, len(clips)):
            next_label = f"[{idx}:v]"
            out_label = f"[xf{idx}]"
            trans = clips[idx][2] if clips[idx][2] in _ALLOWED_XFADES else "fade"
            # Ensure overlap never exceeds 25% of either clip even on very short beats
            td = min(transition_dur, max(0.15, min(clips[idx - 1][1], clips[idx][1]) * 0.25))
            offset = max(0.1, running_dur - td)
            filter_lines.append(
                f"{prev_label}{next_label}xfade=transition={trans}:duration={td:.3f}:offset={offset:.3f}{out_label}"
            )
            prev_label = out_label
            running_dur = offset + clips[idx][1]

        cmd = [
            self.ffmpeg, "-y", *inputs,
            "-filter_complex", ";".join(filter_lines),
            "-map", prev_label,
            "-c:v", "libx264", "-preset", preset_cfg["preset"], "-crf", preset_cfg["crf"],
            "-pix_fmt", "yuv420p", "-an",
            str(output_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=600)
        return res.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0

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
        enable_waveform: bool = True,
    ) -> RenderResult:
        if not self._has_ffmpeg():
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=[
                    "FFmpeg is not installed on this machine. Install FFmpeg "
                    "(`winget install Gyan.FFmpeg` on Windows or `brew install ffmpeg` on macOS) "
                    "to render the final playable MP4 from the generated scenes, audio, and subtitles."
                ],
            )

        preset_cfg = QUALITY_PRESETS.get(quality_preset, QUALITY_PRESETS["draft_720p_cpu"])
        width, height, fps = target_dimensions(aspect_ratio, quality_preset)
        # Ensure even dimensions for yuv420p
        width = width - (width % 2)
        height = height - (height % 2)
        temp_dir.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        filters = self._available_filters()
        can_xfade = "xfade" in filters
        warnings: list[str] = []

        # Build valid beat/scene list
        valid_items: list[dict[str, Any]] = []
        for s in scenes:
            p = Path(s["image_path"])
            if not p.exists():
                warnings.append(f"Missing image for scene {s.get('scene_number')}: {p}")
                continue
            valid_items.append(s)

        if not valid_items:
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=warnings or ["No valid scene images available for rendering."],
            )

        # Render ONE beat clip at a time (keeps RAM flat on 8 GB Windows laptops!)
        # Pad internal clip durations slightly by xfade overlap so audio stays 100% synced
        xfade_dur = 0.45
        chunk_size = 6
        rendered_clips: list[tuple[Path, float, str]] = []
        total_video_dur = 0.0
        for idx, item in enumerate(valid_items):
            img_path = Path(item["image_path"])
            base_dur = max(1.0, float(item.get("duration_sec", 5.0)))
            total_video_dur += base_dur
            is_chunk_end = ((idx + 1) % chunk_size == 0) or (idx == len(valid_items) - 1)
            pad_dur = xfade_dur if (can_xfade and len(valid_items) > 1 and not is_chunk_end) else 0.0
            clip_dur = base_dur + pad_dur
            frames = max(fps, int(round(clip_dur * fps)))

            clip_path = temp_dir / f"clip_{idx:04d}.mp4"
            motion = str(item.get("motion_effect", "zoom_in_slow"))
            transition = str(item.get("transition", XFADE_TRANSITIONS[idx % len(XFADE_TRANSITIONS)]))
            zp = _build_motion_zoompan(motion, frames, width, height, fps)

            # Overscale slightly before zoompan so sub-pixel camera drift stays razor sharp
            pre_w = int(width * 1.18)
            pre_h = int(height * 1.18)
            vf_parts = [
                f"scale={pre_w}:{pre_h}:force_original_aspect_ratio=increase",
                f"crop={pre_w}:{pre_h}",
                zp,
            ]
            if "eq" in filters:
                vf_parts.append("eq=contrast=1.05:saturation=1.10")
            if "vignette" in filters:
                vf_parts.append("vignette=angle=PI/5")
            if not can_xfade:
                fade_out_start = max(0.0, clip_dur - 0.4)
                vf_parts.extend([f"fade=t=in:st=0:d=0.35", f"fade=t=out:st={fade_out_start:.2f}:d=0.35"])
            # Crisp subtle intro fade on very first beat & outro fade on final beat
            if can_xfade and idx == 0:
                vf_parts.append("fade=t=in:st=0:d=0.45")
            if can_xfade and idx == len(valid_items) - 1:
                vf_parts.append(f"fade=t=out:st={max(0.0, clip_dur - 0.6):.2f}:d=0.55")
            vf_parts.append("format=yuv420p")

            cmd = [
                self.ffmpeg, "-y", "-loop", "1", "-i", str(img_path),
                "-vf", ",".join(vf_parts),
                "-t", f"{clip_dur:.3f}",
                "-c:v", "libx264", "-preset", preset_cfg["preset"], "-crf", preset_cfg["crf"],
                "-an", str(clip_path),
            ]
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=600)
            rendered_clips.append((clip_path, clip_dur, transition))

        # Assemble clips with chunked xfade (safe memory footprint) or fallback concat
        chunk_paths: list[Path] = []
        used_xfade = False
        if can_xfade and len(rendered_clips) > 1:
            used_xfade = True
            for c_idx in range(0, len(rendered_clips), chunk_size):
                batch = rendered_clips[c_idx : c_idx + chunk_size]
                batch_out = temp_dir / f"chunk_{c_idx // chunk_size:03d}.mp4"
                ok = self._xfade_chunk(batch, batch_out, xfade_dur, preset_cfg)
                if not ok:
                    used_xfade = False
                    for cp in chunk_paths:
                        cp.unlink(missing_ok=True)
                    chunk_paths.clear()
                    warnings.append("FFmpeg xfade transition fallback triggered; using clean cuts.")
                    break
                chunk_paths.append(batch_out)

        silent_video = temp_dir / "video_only.mp4"
        concat_list = temp_dir / "concat.txt"
        if used_xfade and chunk_paths:
            if len(chunk_paths) == 1:
                chunk_paths[0].replace(silent_video)
            else:
                concat_list.write_text(
                    "\n".join(f"file '{escape_concat_path(p)}'" for p in chunk_paths), encoding="utf-8"
                )
                subprocess.run(
                    [self.ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(silent_video)],
                    check=True, capture_output=True, text=True, timeout=600,
                )
        else:
            existing_clips = [p for p, _, _ in rendered_clips if p.exists()]
            concat_list.write_text(
                "\n".join(f"file '{escape_concat_path(p)}'" for p in existing_clips), encoding="utf-8"
            )
            subprocess.run(
                [self.ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(silent_video)],
                check=True, capture_output=True, text=True, timeout=600,
            )

        # Final polish pass: audio mix + live waveform + progress bar + kinetic ASS captions
        has_audio = bool(master_audio_path and master_audio_path.exists())
        has_music = bool(music_path and music_path.exists())
        ass_file = find_ass_sibling(subtitle_path) if burn_subtitles else None
        burn_target = ass_file or (subtitle_path if (burn_subtitles and subtitle_path and subtitle_path.exists()) else None)
        can_burn = bool(burn_target and (("ass" in filters) or ("subtitles" in filters) or not filters))
        if burn_subtitles and subtitle_path and not can_burn:
            warnings.append("FFmpeg build lacks libass (`subtitles`/`ass` filter); skipping burned-in captions.")

        can_waveform = bool(enable_waveform and has_audio and "showwaves" in filters)
        can_progress_bar = "color" in filters and "overlay" in filters and total_video_dur > 1.0

        def _run_mux(with_visual_fx: bool) -> subprocess.CompletedProcess[str]:
            inputs = ["-i", str(silent_video)]
            fc: list[str] = []
            audio_label: str | None = None

            if has_audio:
                inputs.extend(["-i", str(master_audio_path)])
                if has_music:
                    inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
                    if with_visual_fx and can_waveform:
                        fc.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,asplit=2[nar][nar_w]")
                    else:
                        fc.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar]")
                    fc.append("[2:a]volume=0.14[mus]")
                    fc.append("[nar][mus]amix=inputs=2:duration=first:dropout_transition=2[aout]")
                    audio_label = "[aout]"
                else:
                    if with_visual_fx and can_waveform:
                        fc.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,asplit=2[aout][nar_w]")
                    else:
                        fc.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
                    audio_label = "[aout]"
            elif has_music:
                inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
                audio_label = "1:a"

            video_label = "[0:v]"
            video_map = "0:v"
            reencode_video = False

            if with_visual_fx and (can_progress_bar or can_waveform or can_burn):
                reencode_video = True
                if can_waveform:
                    wave_w = max(140, int(width * 0.22))
                    wave_h = max(32, int(height * 0.065))
                    wx = width - wave_w - max(18, int(width * 0.03))
                    wy = max(18, int(height * 0.045))
                    fc.append(
                        f"[nar_w]showwaves=s={wave_w}x{wave_h}:mode=cline:rate={fps}:"
                        f"colors=0x38bdf8@0.85|0xfbbf24@0.85[wave]"
                    )
                    fc.append(f"{video_label}[wave]overlay={wx}:{wy}:format=auto:eof_action=pass[vwave]")
                    video_label = "[vwave]"
                    video_map = "[vwave]"

                if can_progress_bar:
                    bar_h = max(5, height // 120)
                    dur_safe = max(1.0, total_video_dur)
                    fc.append(
                        f"color=c=0x38bdf8@0.92:s={width}x{bar_h}:d={dur_safe + 5.0:.2f}:r={fps}[pbar]"
                    )
                    fc.append(
                        f"{video_label}[pbar]overlay=x='-w+w*(t/{dur_safe:.3f})':y=H-h:eof_action=pass:shortest=1[vbar]"
                    )
                    video_label = "[vbar]"
                    video_map = "[vbar]"

                if can_burn and burn_target is not None:
                    esc = escape_ffmpeg_filter_path(burn_target)
                    if burn_target.suffix.lower() == ".ass" and ("ass" in filters or not filters):
                        fc.append(f"{video_label}ass='{esc}'[vsub]")
                    else:
                        fc.append(f"{video_label}subtitles='{esc}'[vsub]")
                    video_label = "[vsub]"
                    video_map = "[vsub]"

            mux_cmd = [self.ffmpeg, "-y", *inputs]
            if fc:
                mux_cmd.extend(["-filter_complex", ";".join(fc)])
            mux_cmd.extend(["-map", video_map])
            if audio_label:
                mux_cmd.extend(["-map", audio_label])
            if reencode_video:
                mux_cmd.extend([
                    "-c:v", "libx264", "-preset", preset_cfg["preset"], "-crf", preset_cfg["crf"],
                    "-pix_fmt", "yuv420p",
                ])
            else:
                mux_cmd.extend(["-c:v", "copy"])
            if audio_label:
                mux_cmd.extend(["-c:a", "aac", "-b:a", "128k", "-shortest"])
            mux_cmd.extend(["-movflags", "+faststart", str(output_path)])
            return subprocess.run(mux_cmd, capture_output=True, text=True, check=False, timeout=900)

        mux_res = _run_mux(with_visual_fx=True)
        if mux_res.returncode != 0:
            detail = (mux_res.stderr or "").strip().splitlines()
            tail = " | ".join(detail[-3:])[:260] if detail else f"exit {mux_res.returncode}"
            warnings.append(f"Advanced overlay pass fell back to clean mux ({tail}).")
            mux_res = _run_mux(with_visual_fx=False)
            if mux_res.returncode != 0:
                raise subprocess.CalledProcessError(mux_res.returncode, mux_res.args, mux_res.stdout, mux_res.stderr)

        # Clean up intermediate clip & concat files to conserve disk space on 8 GB laptops
        for clip, _, _ in rendered_clips:
            clip.unlink(missing_ok=True)
        for ch in chunk_paths:
            ch.unlink(missing_ok=True)
        silent_video.unlink(missing_ok=True)
        concat_list.unlink(missing_ok=True)
        try:
            if temp_dir.exists() and not any(temp_dir.iterdir()):
                temp_dir.rmdir()
        except OSError:
            pass

        probe = self.probe_video(output_path)
        return RenderResult(
            output_path=output_path,
            is_playable_mp4=probe.exists and probe.size_bytes > 0,
            is_mock=False,
            provider_name=self.provider_name,
            duration_sec=probe.duration_sec,
            resolution=f"{probe.width}x{probe.height}" if probe.width else f"{width}x{height}",
            fps=probe.fps or float(fps),
            codec=probe.video_codec or "h264",
            size_bytes=probe.size_bytes,
            warnings=warnings,
        )


class MockVideoProvider(VideoGenerationProvider):
    """Test-only adapter that records a render manifest without claiming a real MP4."""

    provider_name = "mock"
    execution_mode = "mock"
    requires_api_key = False

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            model_available=True,
            message="MockVideoProvider ready (dev manifest only — NOT a playable MP4).",
            details={"is_mock": True},
        )

    def probe_video(self, path: Path) -> VideoProbeResult:
        return VideoProbeResult(exists=path.exists(), size_bytes=path.stat().st_size if path.exists() else 0)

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
        enable_waveform: bool = True,
    ) -> RenderResult:
        width, height, fps = target_dimensions(aspect_ratio, quality_preset)
        total_dur = sum(float(s.get("duration_sec", 0.0)) for s in scenes)
        manifest_path = output_path.with_suffix(".mock.json")
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(
                {
                    "mock": True,
                    "note": "MockVideoProvider does NOT produce a real playable MP4. Install FFmpeg and use local_ffmpeg.",
                    "intended_output": str(output_path),
                    "scene_count": len(scenes),
                    "duration_sec": round(total_dur, 2),
                    "resolution": f"{width}x{height}",
                    "fps": fps,
                    "burn_subtitles": burn_subtitles,
                    "enable_waveform": enable_waveform,
                    "master_audio": str(master_audio_path) if master_audio_path else None,
                    "music": str(music_path) if music_path else None,
                    "subtitles": str(subtitle_path) if subtitle_path else None,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return RenderResult(
            output_path=manifest_path,
            is_playable_mp4=False,
            is_mock=True,
            provider_name=self.provider_name,
            duration_sec=round(total_dur, 2),
            resolution=f"{width}x{height}",
            fps=float(fps),
            codec="mock_manifest",
            size_bytes=manifest_path.stat().st_size,
            warnings=["MockVideoProvider wrote a render manifest only (not a playable MP4)."],
        )


class _DisabledPaidVideoProvider(VideoGenerationProvider):
    execution_mode = "paid"
    requires_api_key = True

    def __init__(self, provider_name: str, display_name: str) -> None:
        self.provider_name = provider_name
        self.display_name = display_name

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=False,
            model_available=False,
            message=f"{self.display_name} is disabled by default in Zero-Cost Mode.",
        )

    def estimate_cost(self, units: float = 1.0, model_name: str = "") -> CostEstimate:
        return CostEstimate(
            provider_name=self.provider_name,
            model_name=model_name,
            execution_mode="paid",
            estimated_usd=round(units * 0.05, 4),
            units=units,
            unit_label="second",
        )

    def probe_video(self, path: Path) -> VideoProbeResult:
        return VideoProbeResult(exists=False)

    def render_video(self, *args: Any, **kwargs: Any) -> RenderResult:
        raise PaidProviderDisabledError(f"Paid video provider '{self.provider_name}' is disabled.")


def VeoVideoProvider() -> VideoGenerationProvider:
    return _DisabledPaidVideoProvider("veo", "Google Veo")


def RunwayVideoProvider() -> VideoGenerationProvider:
    return _DisabledPaidVideoProvider("runway", "Runway")


def KlingVideoProvider() -> VideoGenerationProvider:
    return _DisabledPaidVideoProvider("kling", "Kling AI")
