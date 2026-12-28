"""FFmpeg incremental low-RAM video renderer, mock adapter, and future paid stubs."""

import json
from pathlib import Path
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

QUALITY_PRESETS: dict[str, dict[str, Any]] = {
    "lightweight_480p": {"long": 854, "short": 480, "square": 480, "fps": 24, "crf": "28", "preset": "ultrafast"},
    "draft_720p_cpu": {"long": 1280, "short": 720, "square": 720, "fps": 24, "crf": "24", "preset": "veryfast"},
    "standard_1080p": {"long": 1920, "short": 1080, "square": 1080, "fps": 30, "crf": "21", "preset": "medium"},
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


class LocalFFmpegVideoProvider(VideoGenerationProvider):
    """Incremental scene-by-scene FFmpeg renderer optimized for 8 GB RAM CPU laptops."""

    provider_name = "local_ffmpeg"
    execution_mode = "local"
    requires_api_key = False

    def __init__(self, ffmpeg_bin: str | None = None, ffprobe_bin: str | None = None) -> None:
        settings = get_settings()
        self.ffmpeg = ffmpeg_bin or settings.ffmpeg_binary
        self.ffprobe = ffprobe_bin or settings.ffprobe_binary

    def _has_ffmpeg(self) -> bool:
        return bool(shutil.which(self.ffmpeg))

    def _has_ffprobe(self) -> bool:
        return bool(shutil.which(self.ffprobe))

    def health_check(self) -> ProviderHealth:
        ok = self._has_ffmpeg()
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=ok,
            model_available=ok,
            message=(
                "FFmpeg available for local MP4 rendering."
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
        data = json.loads(res.stdout or "{}")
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
        temp_dir.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        clip_paths: list[Path] = []
        warnings: list[str] = []

        # Process ONE scene at a time to stay within 8 GB RAM budget
        for scene in scenes:
            img_path = Path(scene["image_path"])
            if not img_path.exists():
                warnings.append(f"Missing image for scene {scene['scene_number']}: {img_path}")
                continue
            dur = max(1.0, float(scene.get("duration_sec", 5.0)))
            frames = max(fps, int(round(dur * fps)))
            clip_path = temp_dir / f"clip_{int(scene['scene_number']):03d}.mp4"
            motion = str(scene.get("motion_effect", "zoom_in_slow"))
            if "pan" in motion:
                zp = f"zoompan=z='1.08':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
            else:
                zp = f"zoompan=z='min(zoom+0.0008,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
            fade_out_start = max(0.0, dur - 0.5)
            vf = (
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},{zp},"
                f"fade=t=in:st=0:d=0.4,fade=t=out:st={fade_out_start:.2f}:d=0.4,format=yuv420p"
            )
            cmd = [
                self.ffmpeg, "-y", "-loop", "1", "-i", str(img_path),
                "-vf", vf,
                "-t", f"{dur:.3f}",
                "-c:v", "libx264", "-preset", preset_cfg["preset"], "-crf", preset_cfg["crf"],
                "-an", str(clip_path),
            ]
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=600)
            clip_paths.append(clip_path)

        if not clip_paths:
            return RenderResult(
                output_path=None,
                is_playable_mp4=False,
                is_mock=False,
                provider_name=self.provider_name,
                warnings=warnings or ["No valid scene images available for rendering."],
            )

        concat_list = temp_dir / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{escape_concat_path(p)}'" for p in clip_paths), encoding="utf-8"
        )
        silent_video = temp_dir / "video_only.mp4"
        subprocess.run(
            [self.ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(silent_video)],
            check=True,
            capture_output=True,
            text=True,
            timeout=600,
        )

        # Mux narration + optional ducked background music + optional subtitle track
        inputs = ["-i", str(silent_video)]
        filter_parts: list[str] = []
        audio_map: list[str] = []

        if master_audio_path and master_audio_path.exists():
            inputs.extend(["-i", str(master_audio_path)])
            if music_path and music_path.exists():
                inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
                filter_parts.append(
                    "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar];"
                    "[2:a]volume=0.12[mus];"
                    "[nar][mus]amix=inputs=2:duration=first:dropout_transition=2[aout]"
                )
                audio_map = ["-map", "0:v", "-map", "[aout]"]
            else:
                filter_parts.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
                audio_map = ["-map", "0:v", "-map", "[aout]"]
        elif music_path and music_path.exists():
            inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
            audio_map = ["-map", "0:v", "-map", "1:a"]

        mux_cmd = [self.ffmpeg, "-y", *inputs]
        if filter_parts:
            mux_cmd.extend(["-filter_complex", ";".join(filter_parts)])
        mux_cmd.extend(audio_map or ["-map", "0:v"])

        if subtitle_path and subtitle_path.exists() and burn_subtitles:
            esc = escape_ffmpeg_filter_path(subtitle_path)
            mux_cmd.extend(["-vf", f"subtitles='{esc}'", "-c:v", "libx264", "-preset", preset_cfg["preset"]])
        else:
            mux_cmd.extend(["-c:v", "copy"])

        if audio_map:
            mux_cmd.extend(["-c:a", "aac", "-b:a", "128k", "-shortest"])
        mux_cmd.extend(["-movflags", "+faststart", str(output_path)])

        subprocess.run(mux_cmd, check=True, capture_output=True, text=True, timeout=600)

        # Clean up intermediate clip & concat files to conserve disk space on 8 GB laptops
        for clip in clip_paths:
            clip.unlink(missing_ok=True)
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
