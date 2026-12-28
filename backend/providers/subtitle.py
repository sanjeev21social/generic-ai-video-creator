"""Local SRT/VTT + kinetic karaoke ASS subtitle builder with independent subtitle-language support."""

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


def format_timestamp_ass(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs_total, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", r"\N")
    )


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


def build_kinetic_ass(
    cues: list[SubtitleCue],
    output_path: Path,
    aspect_ratio: str = "16:9",
    highlight_color_bgr: str = "00BFFF",  # vibrant gold/amber in ASS BGR hex (BBGGRR)
) -> Path:
    """Generate a punchy YouTube/Shorts-style ASS subtitle file with word-by-word karaoke highlight."""
    if aspect_ratio == "9:16":
        play_w, play_h, font_size, margin_v, max_words = 720, 1280, 50, 165, 4
    elif aspect_ratio == "1:1":
        play_w, play_h, font_size, margin_v, max_words = 720, 720, 38, 72, 5
    else:
        play_w, play_h, font_size, margin_v, max_words = 1280, 720, 44, 58, 6

    # ASS colors are &HAABBGGRR& (AA=00 opaque, FF transparent)
    # PrimaryColour = active highlighted word (warm amber/gold #FBBF24 -> BGR 24BFFB)
    # SecondaryColour = upcoming word (crisp white)
    header = (
        "[Script Info]\n"
        "Title: Kinetic AI Captions\n"
        "ScriptType: v4.00+\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        f"PlayResX: {play_w}\n"
        f"PlayResY: {play_h}\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Kinetic,Segoe UI,{font_size},&H00{highlight_color_bgr}&,&H00FFFFFF&,"
        f"&H00080D1A&,&H88020617&,-1,0,0,0,100,100,0.4,0,1,4,2,2,42,42,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    for cue in cues:
        words = " ".join(cue.text.split()).split()
        if not words:
            continue
        dur = max(0.4, cue.end_sec - cue.start_sec)
        # Break into energetic short cards (4-6 words per beat!)
        groups = [words[i : i + max_words] for i in range(0, len(words), max_words)]
        total_chars = max(1, sum(len(w) for w in words))
        cursor = cue.start_sec
        for g_idx, group in enumerate(groups):
            g_chars = max(1, sum(len(w) for w in group))
            g_dur = dur * (g_chars / total_chars)
            g_end = cursor + g_dur if g_idx < len(groups) - 1 else cue.end_sec
            g_end = max(cursor + 0.35, g_end)
            # Build karaoke word timing (\k uses centiseconds)
            total_cs = max(len(group) * 4, int(round((g_end - cursor) * 100)))
            used_cs = 0
            k_parts: list[str] = []
            for w_idx, w in enumerate(group):
                if w_idx == len(group) - 1:
                    w_cs = max(4, total_cs - used_cs)
                else:
                    w_cs = max(4, int(round(total_cs * (len(w) / g_chars))))
                    used_cs += w_cs
                k_parts.append(f"{{\\kf{w_cs}}}{_escape_ass_text(w.upper() if len(w) <= 14 else w)}")
            # Gentle pop-in scale animation on every caption card
            line_text = r"{\fscx92\fscy92\t(0,90,\fscx100\fscy100)}" + " ".join(k_parts)
            events.append(
                f"Dialogue: 0,{format_timestamp_ass(cursor)},{format_timestamp_ass(g_end)},"
                f"Kinetic,,0,0,0,,{line_text}"
            )
            cursor = g_end

    # UTF-8 BOM helps Windows libass detect Unicode scripts reliably
    output_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8-sig")
    return output_path


def find_ass_sibling(subtitle_path: Path | None) -> Path | None:
    """Locate the matching kinetic .ass file next to an .srt/.vtt subtitle path."""
    if subtitle_path is None:
        return None
    if subtitle_path.suffix.lower() == ".ass" and subtitle_path.exists():
        return subtitle_path
    ass_path = subtitle_path.with_suffix(".ass")
    return ass_path if ass_path.exists() else None


class LocalSubtitleProvider(SubtitleProvider):
    """Generates synchronized SRT, VTT, and kinetic karaoke ASS subtitles from audio timings."""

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
            message="LocalSubtitleProvider ready (SRT/VTT + kinetic karaoke ASS captions).",
        )

    def generate_subtitles(
        self,
        scenes: list[dict[str, Any]],
        output_dir: Path,
        subtitle_language: str,
        source_language: str,
        llm_provider: LLMProvider | None = None,
        aspect_ratio: str = "16:9",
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
        ass_path = output_dir / f"narration.{lang_tag}.ass"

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

        build_kinetic_ass(cues, ass_path, aspect_ratio=aspect_ratio)

        return SubtitleResult(
            srt_path=srt_path,
            vtt_path=vtt_path,
            language=subtitle_language,
            cues=cues,
            sync_status="synced" if not warnings else "warnings",
            warnings=warnings,
        )
