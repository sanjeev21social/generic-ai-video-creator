"""Local SRT/VTT subtitle builder with independent subtitle-language support."""

from pathlib import Path
import textwrap
from typing import Any

from backend.providers.interfaces import (
    LLMProvider,
    ProviderHealth,
    SubtitleCue,
    SubtitleProvider,
    SubtitleResult,
)


def format_timestamp_srt(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_timestamp_vtt(seconds: float) -> str:
    return format_timestamp_srt(seconds).replace(",", ".")


def validate_cues(cues: list[SubtitleCue]) -> list[str]:
    warnings: list[str] = []
    prev_end = -0.01
    for cue in cues:
        if cue.end_sec <= cue.start_sec:
            warnings.append(f"Cue {cue.index}: end_sec ({cue.end_sec}) <= start_sec ({cue.start_sec}).")
        if cue.start_sec < prev_end - 0.05:
            warnings.append(f"Cue {cue.index}: overlaps previous cue ({cue.start_sec} < {prev_end}).")
        if not cue.text.strip():
            warnings.append(f"Cue {cue.index}: empty text.")
        prev_end = cue.end_sec
    return warnings


def _split_into_cues(text: str, start_sec: float, duration_sec: float, start_index: int) -> list[SubtitleCue]:
    clean = " ".join(text.split())
    if not clean:
        return []
    chunks = textwrap.wrap(clean, width=82) or [clean]
    total_chars = max(1, sum(len(c) for c in chunks))
    cues: list[SubtitleCue] = []
    cursor = start_sec
    for offset, chunk in enumerate(chunks):
        frac = len(chunk) / total_chars
        seg_dur = max(0.8, duration_sec * frac)
        end = cursor + seg_dur if offset < len(chunks) - 1 else start_sec + duration_sec
        if end <= cursor:
            end = cursor + 0.8
        wrapped = "\n".join(textwrap.wrap(chunk, width=42))
        cues.append(
            SubtitleCue(
                index=start_index + offset,
                start_sec=round(cursor, 3),
                end_sec=round(end, 3),
                text=wrapped,
            )
        )
        cursor = end
    return cues


class LocalSubtitleProvider(SubtitleProvider):
    """Generates synchronized SRT and VTT subtitles deterministically from audio timings."""

    provider_name = "local_align"
    execution_mode = "local"
    requires_api_key = False

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            model_available=True,
            message="LocalSubtitleProvider ready (SRT/VTT generation & validation).",
        )

    def generate_subtitles(
        self,
        scenes: list[dict[str, Any]],
        output_dir: Path,
        subtitle_language: str,
        source_language: str,
        llm_provider: LLMProvider | None = None,
    ) -> SubtitleResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        cues: list[SubtitleCue] = []
        warnings: list[str] = []
        translate_needed = subtitle_language.strip().lower() != source_language.strip().lower()

        cursor = 0.0
        idx = 1
        for scene in scenes:
            text = str(scene.get("narration_text", "")).strip()
            dur = float(scene.get("audio_duration_sec") or scene.get("duration_sec") or 5.0)
            if translate_needed and text:
                if llm_provider is not None and llm_provider.execution_mode != "mock":
                    try:
                        resp = llm_provider.generate(
                            prompt=f"Translate the following narration accurately into {subtitle_language}. Output ONLY the translation:\n\n{text}",
                            temperature=0.2,
                            max_tokens=1024,
                        )
                        text = resp.text.strip() or text
                    except Exception as exc:
                        warnings.append(f"Translation fallback for scene {scene.get('scene_number')}: {exc}")
                else:
                    warnings.append(
                        f"Cross-language translation ({source_language} -> {subtitle_language}) requires a live LLM; kept original text."
                    )
            scene_cues = _split_into_cues(text, cursor, dur, idx)
            cues.extend(scene_cues)
            idx += len(scene_cues)
            cursor += dur + float(scene.get("pause_sec", 0.25))

        warnings.extend(validate_cues(cues))
        lang_tag = subtitle_language.strip().lower().replace(" ", "_") or "und"
        srt_path = output_dir / f"narration.{lang_tag}.srt"
        vtt_path = output_dir / f"narration.{lang_tag}.vtt"

        srt_blocks = [
            f"{c.index}\n{format_timestamp_srt(c.start_sec)} --> {format_timestamp_srt(c.end_sec)}\n{c.text}"
            for c in cues
        ]
        srt_path.write_text("\n\n".join(srt_blocks) + ("\n" if srt_blocks else ""), encoding="utf-8")

        vtt_blocks = [
            f"{format_timestamp_vtt(c.start_sec)} --> {format_timestamp_vtt(c.end_sec)}\n{c.text}"
            for c in cues
        ]
        vtt_path.write_text("WEBVTT\n\n" + "\n\n".join(vtt_blocks) + ("\n" if vtt_blocks else ""), encoding="utf-8")

        return SubtitleResult(
            srt_path=srt_path,
            vtt_path=vtt_path,
            language=subtitle_language,
            cues=cues,
            sync_status="synced" if not warnings else "warnings",
            warnings=warnings,
        )
