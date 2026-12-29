"""Free HD moving video B-roll fetcher for cinematic documentary videos ($0.00 cost).

Sources (checked in priority order, zero paid APIs):
1. NASA Images & Video Library API (public domain, ZERO API key required!) — unbeatable for
   space, universe, black holes, galaxies, planets, rockets, Earth, and science.
2. Pexels Videos API (optional free `PEXELS_API_KEY` env var) — HD real-world B-roll for any topic.
3. Pixabay Videos API (optional free `PIXABAY_API_KEY` env var) — HD stock B-roll fallback.

All downloaded clips are cached locally under `<output_dir>/broll/`, tracked for deduplication,
and logged with license/attribution metadata. Fails gracefully to None when offline.
"""

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
from typing import Any

import httpx

_USER_AGENT = "GenericAIVideoCreator/0.5 (https://localhost; local-educational-app)"

_SPACE_KEYWORDS = (
    "space", "universe", "black hole", "galaxy", "galaxies", "nebula", "star", "stars",
    "planet", "solar system", "cosmos", "big bang", "astronomy", "astrophysics", "orbit",
    "supernova", "moon", "mars", "jupiter", "saturn", "sun", "earth", "nasa", "telescope",
    "event horizon", "gravity", "spacetime", "milky way", "quantum", "rocket", "astronaut",
    "meteor", "asteroid", "comet", "eclipse", "exoplanet",
)


@dataclass
class BRollClip:
    file_path: Path
    source: str
    title: str
    license: str
    attribution: str
    source_url: str
    query: str
    media_type: str = "video"


def is_space_or_science_topic(text: str) -> bool:
    low = (text or "").lower()
    return any(k in low for k in _SPACE_KEYWORDS)


def clean_search_query(topic: str, beat_keywords: list[str] | None = None, max_words: int = 4) -> str:
    """Build a crisp stock-footage search query that returns rich visual hits."""
    raw = " ".join([*(beat_keywords or [])[:2], topic])
    # Strip punctuation and filler words
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", raw)
    stop = {
        "the", "and", "for", "with", "from", "into", "about", "what", "how", "why",
        "when", "where", "who", "does", "happens", "inside", "understanding", "explained",
        "complete", "guide", "video", "part", "scene", "chapter", "beyond", "introduction",
    }
    words: list[str] = []
    seen: set[str] = set()
    for w in cleaned.split():
        low = w.lower()
        if len(low) < 3 or low in stop or low in seen:
            continue
        seen.add(low)
        words.append(w)
        if len(words) >= max_words:
            break
    return " ".join(words) or topic.strip()[:40]


def _download_file(client: httpx.Client, url: str, dest: Path, max_bytes: int = 35_000_000) -> bool:
    """Stream-download an MP4 safely within a low-RAM 8 GB laptop footprint."""
    tmp = dest.with_suffix(".part")
    try:
        total = 0
        with client.stream("GET", url, follow_redirects=True) as resp:
            if resp.status_code != 200:
                return False
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        tmp.unlink(missing_ok=True)
                        return False
                    fh.write(chunk)
        if total < 25_000:
            tmp.unlink(missing_ok=True)
            return False
        tmp.replace(dest)
        return True
    except Exception:
        tmp.unlink(missing_ok=True)
        return False


def fetch_nasa_video(
    query: str,
    dest_dir: Path,
    file_stem: str,
    used_ids: set[str] | None = None,
    timeout_sec: float = 10.0,
) -> BRollClip | None:
    """Fetch a public-domain HD MP4 clip from NASA's free no-key Video Library API."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(query.lower().encode("utf-8")).hexdigest()[:8]
    dest = dest_dir / f"nasa_{file_stem}_{digest}.mp4"
    if dest.exists() and dest.stat().st_size > 25_000:
        return BRollClip(
            file_path=dest,
            source="NASA Image and Video Library (cached)",
            title=query,
            license="Public Domain (NASA Media Guidelines)",
            attribution=f"Courtesy NASA / {query}",
            source_url=f"https://images.nasa.gov/search?q={query.replace(' ', '%20')}&media=video",
            query=query,
        )

    try:
        with httpx.Client(timeout=timeout_sec, headers={"User-Agent": _USER_AGENT}) as client:
            resp = client.get(
                "https://images-api.nasa.gov/search",
                params={"q": query, "media_type": "video", "page_size": "8"},
            )
            if resp.status_code != 200:
                return None
            items = resp.json().get("collection", {}).get("items", [])
            for item in items:
                data_list = item.get("data") or []
                if not data_list:
                    continue
                meta = data_list[0]
                nasa_id = str(meta.get("nasa_id", "")).strip()
                title = str(meta.get("title", query)).strip()
                if not nasa_id or (used_ids is not None and nasa_id in used_ids):
                    continue
                # Skip pure interviews/talking-heads/press conferences — keep cinematic space visuals!
                t_low = title.lower()
                if any(bad in t_low for bad in ("briefing", "interview", "conference", "panel", "podcast", "audio", "webinar", "q&a", "livestream")):
                    continue

                asset_href = str(item.get("href", "")).strip()
                if not asset_href:
                    continue
                aresp = client.get(asset_href)
                if aresp.status_code != 200:
                    continue
                urls = [str(u) for u in (aresp.json() or []) if isinstance(u, str) and u.lower().endswith(".mp4")]
                # Prefer lightweight medium/small MP4 (fast download + low RAM on 8 GB Windows)
                preferred = (
                    [u for u in urls if "~medium" in u or "~mobile" in u or "~preview" in u]
                    + [u for u in urls if "~orig" not in u and "~large" not in u]
                    + urls
                )
                if not preferred:
                    continue
                chosen_url = preferred[0]
                if chosen_url.startswith("http://"):
                    chosen_url = "https://" + chosen_url[len("http://"):]
                if _download_file(client, chosen_url, dest):
                    if used_ids is not None:
                        used_ids.add(nasa_id)
                    return BRollClip(
                        file_path=dest,
                        source="NASA Image and Video Library",
                        title=title[:120],
                        license="Public Domain (NASA Media Guidelines)",
                        attribution=f"NASA: {title[:80]}",
                        source_url=f"https://images.nasa.gov/details/{nasa_id}",
                        query=query,
                    )
    except Exception:
        return None
    return None


def fetch_pexels_video(
    query: str,
    dest_dir: Path,
    file_stem: str,
    aspect_ratio: str = "16:9",
    used_ids: set[str] | None = None,
    timeout_sec: float = 10.0,
) -> BRollClip | None:
    """Fetch a free HD stock MP4 from Pexels (optional; uses `PEXELS_API_KEY` env var if set)."""
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key:
        return None

    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(query.lower().encode("utf-8")).hexdigest()[:8]
    dest = dest_dir / f"pexels_{file_stem}_{digest}.mp4"
    if dest.exists() and dest.stat().st_size > 25_000:
        return BRollClip(
            file_path=dest,
            source="Pexels Videos (cached)",
            title=query,
            license="Pexels Free License ($0)",
            attribution=f"Video via Pexels ({query})",
            source_url=f"https://www.pexels.com/search/videos/{query.replace(' ', '%20')}/",
            query=query,
        )

    orientation = "portrait" if aspect_ratio == "9:16" else ("square" if aspect_ratio == "1:1" else "landscape")
    try:
        with httpx.Client(
            timeout=timeout_sec,
            headers={"Authorization": api_key, "User-Agent": _USER_AGENT},
        ) as client:
            resp = client.get(
                "https://api.pexels.com/videos/search",
                params={"query": query, "per_page": 6, "orientation": orientation, "size": "medium"},
            )
            if resp.status_code != 200:
                return None
            videos = resp.json().get("videos", [])
            for vid in videos:
                vid_id = f"pexels:{vid.get('id', '')}"
                if not vid.get("id") or (used_ids is not None and vid_id in used_ids):
                    continue
                files = [f for f in (vid.get("video_files") or []) if str(f.get("file_type", "")).startswith("video/mp4")]
                if not files:
                    continue
                # Pick 720p-class HD stream (small, crisp, low RAM)
                files.sort(key=lambda f: abs(int(f.get("width", 0) or 0) - (720 if orientation == "portrait" else 1280)))
                chosen_url = str(files[0].get("link", ""))
                if not chosen_url:
                    continue
                if _download_file(client, chosen_url, dest):
                    if used_ids is not None:
                        used_ids.add(vid_id)
                    user = (vid.get("user") or {}).get("name", "Pexels Creator")
                    return BRollClip(
                        file_path=dest,
                        source="Pexels Videos",
                        title=query,
                        license="Pexels Free License ($0)",
                        attribution=f"Video by {user} on Pexels",
                        source_url=str(vid.get("url") or "https://www.pexels.com"),
                        query=query,
                    )
    except Exception:
        return None
    return None


def fetch_pixabay_video(
    query: str,
    dest_dir: Path,
    file_stem: str,
    used_ids: set[str] | None = None,
    timeout_sec: float = 10.0,
) -> BRollClip | None:
    """Fetch a free HD stock MP4 from Pixabay (optional; uses `PIXABAY_API_KEY` env var if set)."""
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return None

    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(query.lower().encode("utf-8")).hexdigest()[:8]
    dest = dest_dir / f"pixabay_{file_stem}_{digest}.mp4"
    if dest.exists() and dest.stat().st_size > 25_000:
        return BRollClip(
            file_path=dest,
            source="Pixabay Videos (cached)",
            title=query,
            license="Pixabay Free Content License ($0)",
            attribution=f"Video via Pixabay ({query})",
            source_url="https://pixabay.com/videos/",
            query=query,
        )

    try:
        with httpx.Client(timeout=timeout_sec, headers={"User-Agent": _USER_AGENT}) as client:
            resp = client.get(
                "https://pixabay.com/api/videos/",
                params={"key": api_key, "q": query, "per_page": 6, "safesearch": "true"},
            )
            if resp.status_code != 200:
                return None
            hits = resp.json().get("hits", [])
            for hit in hits:
                hit_id = f"pixabay:{hit.get('id', '')}"
                if not hit.get("id") or (used_ids is not None and hit_id in used_ids):
                    continue
                vids = hit.get("videos") or {}
                chosen = vids.get("medium") or vids.get("small") or vids.get("large") or {}
                chosen_url = str(chosen.get("url", ""))
                if not chosen_url:
                    continue
                if _download_file(client, chosen_url, dest):
                    if used_ids is not None:
                        used_ids.add(hit_id)
                    user = hit.get("user", "Pixabay Contributor")
                    return BRollClip(
                        file_path=dest,
                        source="Pixabay Videos",
                        title=query,
                        license="Pixabay Free Content License ($0)",
                        attribution=f"Video by {user} on Pixabay",
                        source_url=str(hit.get("pageURL") or "https://pixabay.com/videos/"),
                        query=query,
                    )
    except Exception:
        return None
    return None


def fetch_best_broll(
    topic: str,
    category: str,
    keywords: list[str] | None,
    dest_dir: Path,
    file_stem: str,
    aspect_ratio: str = "16:9",
    used_ids: set[str] | None = None,
) -> BRollClip | None:
    """Try free video B-roll providers in priority order; returns None gracefully if offline."""
    query = clean_search_query(topic, keywords, max_words=4)
    fallback_query = clean_search_query(topic, None, max_words=3)
    space_mode = is_space_or_science_topic(f"{topic} {category}")

    if space_mode:
        # NASA's free no-key Video Library has real cinematic Hubble/Webb/space HD footage!
        clip = fetch_nasa_video(query, dest_dir, file_stem, used_ids=used_ids)
        if clip:
            return clip
        if fallback_query != query:
            clip = fetch_nasa_video(fallback_query, dest_dir, file_stem, used_ids=used_ids)
            if clip:
                return clip

    # Optional free stock video providers (active automatically if user sets env var)
    for q in (query, fallback_query):
        clip = fetch_pexels_video(q, dest_dir, file_stem, aspect_ratio=aspect_ratio, used_ids=used_ids)
        if clip:
            return clip
        clip = fetch_pixabay_video(q, dest_dir, file_stem, used_ids=used_ids)
        if clip:
            return clip

    # Last attempt: try NASA even for general science/earth/weather topics
    if not space_mode and any(w in f"{topic} {category}".lower() for w in ("earth", "climate", "ocean", "sky", "history", "physics", "tech")):
        return fetch_nasa_video(fallback_query, dest_dir, file_stem, used_ids=used_ids)
    return None


def broll_sources_status() -> dict[str, Any]:
    """Report which free video B-roll sources are active on this machine."""
    return {
        "nasa_video_api": True,  # Always available online, zero API key required
        "pexels_api_key_set": bool(os.environ.get("PEXELS_API_KEY", "").strip()),
        "pixabay_api_key_set": bool(os.environ.get("PIXABAY_API_KEY", "").strip()),
    }
