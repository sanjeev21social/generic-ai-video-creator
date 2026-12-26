"""Safe filesystem path helpers and traversal protection (macOS, Windows, Linux)."""

import re
from pathlib import Path, PureWindowsPath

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

WINDOWS_FORBIDDEN_DIRS = {
    "windows",
    "system32",
    "program files",
    "program files (x86)",
    "programdata",
}

WINDOWS_RESERVED_NAMES = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def sanitize_folder_name(name: str, fallback: str = "project") -> str:
    """Convert arbitrary user text into a safe, portable folder name (Windows-safe)."""
    cleaned = name.strip()
    cleaned = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "-", cleaned)
    cleaned = re.sub(r"\s+", "-", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    cleaned = cleaned.strip(".- ")
    if not cleaned or cleaned in {".", ".."}:
        return fallback
    if cleaned.lower() in WINDOWS_RESERVED_NAMES:
        cleaned = f"{cleaned}-{fallback}"
    return cleaned[:120]


def is_forbidden_windows_path(raw_path: str) -> bool:
    """Detect Windows drive roots (e.g. C:\\) and top-level OS system folders."""
    text = (raw_path or "").strip()
    if not text:
        return False
    win = PureWindowsPath(text)
    if not win.drive:
        return False
    # Drive root such as C:\ or D:/
    parts = [p for p in win.parts if p not in {win.drive, "\\", "/", f"{win.drive}\\", f"{win.drive}/"}]
    if not parts:
        return True
    first = parts[0].strip().lower()
    if len(parts) == 1 and first in WINDOWS_FORBIDDEN_DIRS:
        return True
    if first == "windows" and len(parts) <= 2:
        return True
    return False


def is_forbidden_output_dir(path: Path) -> bool:
    """Reject root or critical OS directories on POSIX and Windows."""
    if is_forbidden_windows_path(str(path)):
        return True
    resolved = path.resolve()
    if is_forbidden_windows_path(str(resolved)):
        return True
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
