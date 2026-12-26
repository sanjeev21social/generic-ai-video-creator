"""Safe filesystem path helpers and traversal protection."""

import re
from pathlib import Path

PROJECT_SUBDIRECTORIES: tuple[str, ...] = (
    "research",
    "scripts",
    "storyboards",
    "images",
    "audio",
    "subtitles",
    "scenes",
    "thumbnails",
    "final-video",
    "metadata",
    "reports",
)

FORBIDDEN_ROOT_PATHS: tuple[Path, ...] = (
    Path("/"),
    Path("/System"),
    Path("/Library"),
    Path("/usr"),
    Path("/bin"),
    Path("/sbin"),
    Path("/etc"),
    Path("/var"),
    Path("/dev"),
    Path("/proc"),
)


def sanitize_folder_name(name: str, fallback: str = "project") -> str:
    """Convert arbitrary user text into a safe, portable folder name."""
    cleaned = name.strip()
    cleaned = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "-", cleaned)
    cleaned = re.sub(r"\s+", "-", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    cleaned = cleaned.strip(".- ")
    if not cleaned or cleaned in {".", ".."}:
        return fallback
    return cleaned[:120]


def is_forbidden_output_dir(path: Path) -> bool:
    """Reject root or critical OS directories as output targets."""
    resolved = path.resolve()
    if resolved == Path("/"):
        return True
    for forbidden in FORBIDDEN_ROOT_PATHS:
        if forbidden == Path("/"):
            continue
        if resolved == forbidden:
            return True
    return False


def resolve_within(base_dir: Path, relative_path: str | Path) -> Path:
    """Resolve a path strictly inside base_dir, raising ValueError on traversal."""
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / relative_path).resolve()
    try:
        candidate.relative_to(base_resolved)
    except ValueError as exc:
        raise ValueError(f"Path traversal blocked: '{relative_path}' escapes '{base_resolved}'") from exc
    return candidate
