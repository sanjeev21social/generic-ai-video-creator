"""Zero-cost visual intelligence: beat splitting, keyword/stat extraction, and Wikimedia Commons fetcher."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from typing import Any

import httpx

_WIKI_USER_AGENT = "GenericAIVideoCreator/0.4 (https://localhost; local-educational-app)"

_STOP_WORDS = {
    "the", "and", "for", "that", "this", "with", "from", "your", "have", "more",
    "will", "what", "when", "where", "which", "while", "into", "about", "there",
    "their", "they", "them", "than", "then", "also", "been", "being", "very",
    "just", "like", "only", "over", "such", "some", "most", "many", "even",
    "each", "does", "could", "would", "should", "these", "those", "because",
    "through", "between", "after", "before", "during", "without", "within",
    "around", "across", "along", "under", "still", "make", "made", "take",
    "come", "came", "goes", "going", "know", "known", "much", "here", "both",
    "once", "upon", "back", "down", "good", "well", "said", "says", "very",
    "that's", "it's", "don't", "can't", "aren't", "isn't", "wasn't", "were",
    "using", "used", "every", "thing", "things", "really", "actually", "today",
    "never", "always", "often", "sometimes", "become", "becomes", "called",
}

_NUMBER_RE = re.compile(
    r"(?<!\w)(\d{1,4}(?:,\d{3})*(?:\.\d+)?(?:\s*(?:%|billion|million|thousand|trillion|"
    r"km|miles|years|light-years|solar masses|times|x|°C|°F|K|Hz|m/s|kg|hours|minutes|seconds|days))?)(?!\w)",
    re.IGNORECASE,
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")


@dataclass
class FetchedVisual:
    file_path: Path
    title: str
    source: str
    license: str
    attribution: str
    source_url: str


def split_into_sentences(text: str) -> list[str]:
    clean = " ".join((text or "").split())
    if not clean:
        return []
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(clean) if p.strip()]
    return parts or [clean]


def extract_keywords(text: str, limit: int = 6) -> list[str]:
    """Extract clean, high-signal topic keywords from narration without any LLM call."""
    tokens = re.findall(r"[\w'-]{3,}", text or "", flags=re.UNICODE)
    counts: dict[str, int] = {}
    display: dict[str, str] = {}
    for tok in tokens:
        low = tok.lower().strip("'-")
        if len(low) < 3 or low in _STOP_WORDS or low.isdigit():
            continue
        counts[low] = counts.get(low, 0) + 1
        if low not in display or (tok[0].isupper() and not display[low][0].isupper()):
            display[low] = tok.strip("'-")
    ranked = sorted(counts.items(), key=lambda item: (item[1], len(item[0])), reverse=True)
    return [display[k].title() if display[k].islower() else display[k] for k, _ in ranked[:limit]]


def extract_stat_highlight(text: str) -> tuple[str, str] | None:
    """Pull a compelling statistic or year from text for a punchy stat-callout visual."""
    match = _NUMBER_RE.search(text or "")
    if not match:
        return None
    stat = match.group(1).strip()
    # Skip lone single digits like "1" or "2" unless paired with a unit
    if len(stat) == 1 and stat.isdigit():
        return None
    start = max(0, match.start() - 36)
    end = min(len(text), match.end() + 48)
    snippet = text[start:end].strip(" ,;:-")
    return stat, snippet


def split_scene_into_beats(
    narration_text: str,
    scene_title: str,
    scene_duration_sec: float,
    target_beat_sec: float = 8.0,
    max_beats_per_scene: int = 6,
) -> list[dict[str, Any]]:
    """Split a long scene into engaging 6–10s visual beats synced proportionally to text length."""
    total_dur = max(1.0, float(scene_duration_sec))
    sentences = split_into_sentences(narration_text)
    if not sentences:
        return [
            {
                "beat_index": 0,
                "text": scene_title,
                "headline": scene_title,
                "duration_sec": round(total_dur, 3),
                "keywords": extract_keywords(scene_title, limit=5),
                "stat": None,
            }
        ]

    # Decide ideal number of visual beats (~1 every 7-9 seconds for high retention)
    desired_beats = max(1, min(max_beats_per_scene, int(round(total_dur / max(4.5, target_beat_sec)))))
    if len(sentences) == 1 or desired_beats == 1:
        # Even a single long sentence can stay as 1 beat if short
        chunks = [narration_text.strip()]
    else:
        target_beats = min(desired_beats, len(sentences))
        # Group consecutive sentences evenly by character count
        total_chars = max(1, sum(len(s) for s in sentences))
        goal_chars = total_chars / target_beats
        chunks = []
        bucket: list[str] = []
        bucket_len = 0
        for idx, sent in enumerate(sentences):
            bucket.append(sent)
            bucket_len += len(sent)
            remaining_sents = len(sentences) - idx - 1
            remaining_slots = target_beats - len(chunks) - 1
            if remaining_slots > 0 and (bucket_len >= goal_chars or remaining_sents == remaining_slots):
                chunks.append(" ".join(bucket))
                bucket = []
                bucket_len = 0
        if bucket:
            chunks.append(" ".join(bucket))

    total_len = max(1, sum(len(c) for c in chunks))
    beats: list[dict[str, Any]] = []
    allocated = 0.0
    for i, chunk in enumerate(chunks):
        if i == len(chunks) - 1:
            dur = max(1.5, round(total_dur - allocated, 3))
        else:
            dur = max(2.0, round(total_dur * (len(chunk) / total_len), 3))
            allocated += dur
        kws = extract_keywords(chunk if i > 0 else f"{scene_title} {chunk}", limit=5)
        headline = _build_beat_headline(scene_title, chunk, kws, is_first=(i == 0))
        beats.append(
            {
                "beat_index": i,
                "text": chunk,
                "headline": headline,
                "duration_sec": dur,
                "keywords": kws,
                "stat": extract_stat_highlight(chunk),
            }
        )
    return beats


def _build_beat_headline(scene_title: str, beat_text: str, keywords: list[str], is_first: bool) -> str:
    if is_first and scene_title:
        return scene_title[:60]
    stat = extract_stat_highlight(beat_text)
    if stat:
        return f"KEY FIGURE: {stat[0].upper()}"[:60]
    if len(keywords) >= 2:
        return f"{keywords[0]} & {keywords[1]}"[:60]
    if keywords:
        return keywords[0][:60]
    words = beat_text.split()
    return " ".join(words[:5]).rstrip(".,;:!?")[:60] or scene_title[:60]


def pick_beat_template(
    beat: dict[str, Any],
    scene_index: int,
    total_scenes: int,
    beat_index: int,
    total_beats: int,
    category: str,
) -> str:
    """Choose a visually varied layout template suited to the beat's content."""
    text_low = str(beat.get("text", "")).lower()

    # Opening hook of the video
    if scene_index == 0 and beat_index == 0:
        return "hero_hook"
    # Closing takeaway
    if scene_index == total_scenes - 1 and beat_index == total_beats - 1:
        return "quote_spotlight"
    # Content-driven picks for maximum relevance
    if beat.get("stat") and (beat_index % 2 == 1 or "percent" in text_low or "%" in text_low):
        return "key_stat_card"
    if any(w in text_low for w in ("myth", "instead", "contrary", "versus", "vs.", "unlike", "compared", "difference")):
        return "split_comparison"
    if any(w in text_low for w in ("step", "first", "then", "finally", "timeline", "decade", "century", "born", "evolv")):
        return "process_timeline"
    if any(w in text_low for w in ("percent", "data", "scale", "grow", "increase", "decrease", "chart", "mass", "size", "measure")):
        return "infographic_bars"

    # Varied rotation so consecutive beats never look identical
    cat_low = category.lower()
    if any(k in cat_low for k in ("space", "science", "physics", "astronomy", "universe")):
        cycle = ["orbital_diagram", "network_nodes", "infographic_bars", "process_timeline", "quote_spotlight", "hero_hook"]
    else:
        cycle = ["network_nodes", "process_timeline", "quote_spotlight", "infographic_bars", "split_comparison", "hero_hook"]
    return cycle[(scene_index * 3 + beat_index) % len(cycle)]


def fetch_wikimedia_image(
    query: str,
    dest_dir: Path,
    file_stem: str,
    min_width: int = 640,
    timeout_sec: float = 8.0,
    used_urls: set[str] | None = None,
) -> FetchedVisual | None:
    """Fetch a single free, properly attributed photo from Wikimedia Commons (no API key).

    Returns None gracefully on network issues, offline use, or when no suitable image exists.
    """
    clean_query = " ".join((query or "").split())[:90]
    if not clean_query:
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(clean_query.lower().encode("utf-8")).hexdigest()[:8]
    cached_jpg = dest_dir / f"{file_stem}_{digest}.jpg"
    if cached_jpg.exists() and cached_jpg.stat().st_size > 10_000:
        return FetchedVisual(
            file_path=cached_jpg,
            title=clean_query,
            source="Wikimedia Commons (cached)",
            license="Creative Commons / Public Domain (verify per source URL)",
            attribution=f"Wikimedia Commons search: {clean_query}",
            source_url=f"https://commons.wikimedia.org/w/index.php?search={clean_query.replace(' ', '+')}",
        )

    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"{clean_query} filetype:bitmap",
        "gsrnamespace": "6",
        "gsrlimit": "6",
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1280",
        "format": "json",
    }
    headers = {"User-Agent": _WIKI_USER_AGENT}
    try:
        with httpx.Client(timeout=timeout_sec, headers=headers, follow_redirects=True) as client:
            resp = client.get("https://commons.wikimedia.org/w/api.php", params=params)
            if resp.status_code != 200:
                return None
            pages = resp.json().get("query", {}).get("pages", {})
            if not pages:
                return None

            candidates = []
            for page in pages.values():
                info_list = page.get("imageinfo") or []
                if not info_list:
                    continue
                info = info_list[0]
                mime = str(info.get("mime", ""))
                if mime not in {"image/jpeg", "image/png", "image/webp"}:
                    continue
                w = int(info.get("width", 0) or 0)
                h = int(info.get("height", 0) or 0)
                if w < min_width or h < 360:
                    continue
                # Avoid extreme aspect ratios (banners, tall vertical strips)
                aspect = w / max(1, h)
                if aspect < 0.7 or aspect > 2.4:
                    continue
                url = str(info.get("thumburl") or info.get("url") or "")
                if not url or (used_urls is not None and url in used_urls):
                    continue
                title = str(page.get("title", "")).replace("File:", "")
                # Skip icons/logos/diagrams that look clunky as full-bleed photos
                t_low = title.lower()
                if any(bad in t_low for bad in ("logo", "icon", "flag", "coat of arms", "stamp", "signature", "map_of")):
                    continue
                ext = info.get("extmetadata") or {}
                lic = str((ext.get("LicenseShortName") or {}).get("value", "CC / Public Domain"))
                artist = re.sub(r"<[^>]+>", "", str((ext.get("Artist") or {}).get("value", "Wikimedia contributor"))).strip()
                desc_url = str(info.get("descriptionurl") or url)
                score = abs(aspect - 1.77)  # prefer landscape ~16:9 photos
                candidates.append((score, url, title, lic, artist[:100], desc_url))

            if not candidates:
                return None
            candidates.sort(key=lambda c: c[0])
            _, img_url, title, lic, artist, desc_url = candidates[0]

            img_resp = client.get(img_url)
            if img_resp.status_code != 200 or len(img_resp.content) < 12_000:
                return None
            cached_jpg.write_bytes(img_resp.content)
            if used_urls is not None:
                used_urls.add(img_url)
            return FetchedVisual(
                file_path=cached_jpg,
                title=title,
                source="Wikimedia Commons",
                license=lic or "CC / Public Domain",
                attribution=f"{title} by {artist or 'Wikimedia contributor'} ({lic})",
                source_url=desc_url,
            )
    except Exception:
        return None
