"""Abstract StorageProvider and local filesystem implementation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
from typing import Any

from backend.utils.paths import (
    PROJECT_SUBDIRECTORIES,
    is_forbidden_output_dir,
    resolve_within,
    sanitize_folder_name,
)


@dataclass
class DirectoryValidationResult:
    path: str
    exists: bool
    is_directory: bool
    is_writable: bool
    free_space_gb: float
    error: str | None = None

    @property
    def is_valid(self) -> bool:
        return self.exists and self.is_directory and self.is_writable and self.error is None


class StorageProvider(ABC):
    """Storage abstraction enabling local folders now and cloud buckets later."""

    @abstractmethod
    def select_directory_native(self, initial_dir: str | None = None) -> str | None:
        """Open a native OS folder picker dialog when supported."""

    @abstractmethod
    def browse_directory(self, path: str | None = None) -> dict[str, Any]:
        """List subdirectories inside path for fallback folder selection."""

    @abstractmethod
    def create_directory(self, parent_path: str, folder_name: str) -> DirectoryValidationResult:
        """Create a new subdirectory inside parent_path and validate it."""

    @abstractmethod
    def validate_directory(self, path: str) -> DirectoryValidationResult:
        """Validate that path exists, is a directory, is safe, and is writable."""

    @abstractmethod
    def ensure_project_tree(self, base_dir: str, project_name: str) -> dict[str, Any]:
        """Create the standard 11-folder project structure inside base_dir."""

    @abstractmethod
    def write_atomic(self, project_dir: str, relative_path: str, content: bytes) -> Path:
        """Atomically write bytes strictly inside project_dir."""

    @abstractmethod
    def inspect_project_tree(self, project_dir: str) -> list[dict[str, Any]]:
        """Return status/file counts for each standard project subdirectory."""


class LocalFilesystemStorageProvider(StorageProvider):
    """Local filesystem storage provider with traversal and writability guards."""

    def select_directory_native(self, initial_dir: str | None = None) -> str | None:
        """Open a native OS folder chooser on macOS (`osascript`) or Windows (WinForms)."""
        system = platform.system()
        if system == "Darwin":
            default_clause = ""
            if initial_dir:
                candidate = Path(initial_dir).expanduser()
                if candidate.exists() and candidate.is_dir():
                    escaped = str(candidate).replace("\\", "\\\\").replace('"', '\\"')
                    default_clause = f' default location POSIX file "{escaped}"'

            script = (
                'POSIX path of (choose folder with prompt '
                f'"Select Output Folder for Video Project"{default_clause})'
            )
            try:
                result = subprocess.run(
                    ["osascript", "-e", script],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                return None

            if result.returncode != 0:
                return None
            chosen = result.stdout.strip()
            if not chosen:
                return None
            return str(Path(chosen).expanduser().resolve())

        if system == "Windows":
            init_path = ""
            if initial_dir:
                candidate = Path(initial_dir).expanduser()
                if candidate.exists() and candidate.is_dir():
                    init_path = str(candidate.resolve()).replace("'", "''")
            ps_script = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$dlg = New-Object System.Windows.Forms.FolderBrowserDialog; "
                "$dlg.Description = 'Select Output Folder for Video Project'; "
                "$dlg.ShowNewFolderButton = $true; "
                + (f"$dlg.SelectedPath = '{init_path}'; " if init_path else "")
                + "$top = New-Object System.Windows.Forms.Form; $top.TopMost = $true; "
                "if ($dlg.ShowDialog($top) -eq [System.Windows.Forms.DialogResult]::OK) { "
                "Write-Output $dlg.SelectedPath }; "
                "$top.Dispose(); $dlg.Dispose();"
            )
            try:
                result = subprocess.run(
                    ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                return None

            if result.returncode != 0:
                return None
            chosen = result.stdout.strip()
            if not chosen:
                return None
            return str(Path(chosen).expanduser().resolve())

        return None

    def browse_directory(self, path: str | None = None) -> dict[str, Any]:
        """Safely list child directories for the in-app directory picker fallback."""
        target = Path(path).expanduser() if path else Path.home()
        if not target.exists() or not target.is_dir():
            target = Path.home()
        resolved = target.resolve()

        entries: list[dict[str, Any]] = []
        try:
            for item in sorted(resolved.iterdir(), key=lambda p: p.name.lower()):
                if item.name.startswith("."):
                    continue
                if item.is_dir():
                    entries.append(
                        {
                            "name": item.name,
                            "path": str(item),
                            "writable": os.access(item, os.W_OK),
                        }
                    )
        except PermissionError:
            entries = []

        parent = str(resolved.parent) if resolved.parent != resolved else None
        return {
            "current_path": str(resolved),
            "parent_path": parent,
            "home_path": str(Path.home()),
            "entries": entries,
        }

    def create_directory(self, parent_path: str, folder_name: str) -> DirectoryValidationResult:
        """Create a sanitized subdirectory inside parent_path and validate it."""
        parent_check = self.validate_directory(parent_path)
        if not parent_check.is_valid:
            return DirectoryValidationResult(
                path=parent_path,
                exists=False,
                is_directory=False,
                is_writable=False,
                free_space_gb=0.0,
                error=parent_check.error or "Parent directory is not valid or writable.",
            )

        safe_name = sanitize_folder_name(folder_name, fallback="")
        if not safe_name:
            return DirectoryValidationResult(
                path=parent_path,
                exists=False,
                is_directory=False,
                is_writable=False,
                free_space_gb=parent_check.free_space_gb,
                error="Folder name must contain valid visible characters.",
            )

        parent_resolved = Path(parent_check.path)
        target = resolve_within(parent_resolved, safe_name)
        try:
            target.mkdir(parents=False, exist_ok=True)
        except OSError as exc:
            return DirectoryValidationResult(
                path=str(target),
                exists=False,
                is_directory=False,
                is_writable=False,
                free_space_gb=parent_check.free_space_gb,
                error=f"Could not create directory: {exc}",
            )
        return self.validate_directory(str(target))

    def validate_directory(self, path: str) -> DirectoryValidationResult:
        """Verify path exists, is a safe directory, and allows creating/deleting files."""
        raw = (path or "").strip()
        if not raw:
            return DirectoryValidationResult(
                path="",
                exists=False,
                is_directory=False,
                is_writable=False,
                free_space_gb=0.0,
                error="Output directory path is required.",
            )
        if "\x00" in raw:
            return DirectoryValidationResult(
                path=raw,
                exists=False,
                is_directory=False,
                is_writable=False,
                free_space_gb=0.0,
                error="Output directory path contains invalid characters.",
            )

        candidate = Path(raw).expanduser()
        try:
            resolved = candidate.resolve()
        except OSError as exc:
            return DirectoryValidationResult(
                path=raw,
                exists=False,
                is_directory=False,
                is_writable=False,
                free_space_gb=0.0,
                error=f"Invalid directory path: {exc}",
            )

        if is_forbidden_output_dir(resolved):
            return DirectoryValidationResult(
                path=str(resolved),
                exists=resolved.exists(),
                is_directory=resolved.is_dir(),
                is_writable=False,
                free_space_gb=0.0,
                error="System root directories cannot be used as an output folder.",
            )

        if not resolved.exists():
            return DirectoryValidationResult(
                path=str(resolved),
                exists=False,
                is_directory=False,
                is_writable=False,
                free_space_gb=0.0,
                error="Directory does not exist. Select an existing folder or create one first.",
            )

        if not resolved.is_dir():
            return DirectoryValidationResult(
                path=str(resolved),
                exists=True,
                is_directory=False,
                is_writable=False,
                free_space_gb=0.0,
                error="Selected path is a file, not a directory.",
            )

        try:
            disk = shutil.disk_usage(resolved)
            free_gb = round(disk.free / (1024**3), 2)
        except OSError:
            free_gb = 0.0

        writable = False
        probe_error: str | None = None
        try:
            with tempfile.NamedTemporaryFile(dir=resolved, prefix=".write_probe_", delete=True) as probe:
                probe.write(b"ok")
                probe.flush()
            writable = True
        except OSError as exc:
            probe_error = f"Directory is not writable: {exc}"

        return DirectoryValidationResult(
            path=str(resolved),
            exists=True,
            is_directory=True,
            is_writable=writable,
            free_space_gb=free_gb,
            error=probe_error,
        )

    def ensure_project_tree(self, base_dir: str, project_name: str) -> dict[str, Any]:
        """Validate base_dir and create <base_dir>/<sanitized-project-name>/ with 11 subfolders."""
        validation = self.validate_directory(base_dir)
        if not validation.is_valid:
            raise ValueError(validation.error or "Invalid output directory.")

        base_resolved = Path(validation.path)
        slug = sanitize_folder_name(project_name, fallback="video-project")
        project_root = resolve_within(base_resolved, slug)
        project_root.mkdir(parents=True, exist_ok=True)

        created_dirs: dict[str, str] = {}
        for subdir in PROJECT_SUBDIRECTORIES:
            sub_path = resolve_within(project_root, subdir)
            sub_path.mkdir(parents=True, exist_ok=True)
            created_dirs[subdir] = str(sub_path)

        return {
            "base_dir": str(base_resolved),
            "project_slug": slug,
            "project_dir": str(project_root),
            "subdirectories": created_dirs,
            "free_space_gb": validation.free_space_gb,
        }

    def write_atomic(self, project_dir: str, relative_path: str, content: bytes) -> Path:
        """Atomically write bytes strictly within project_dir."""
        base = Path(project_dir).resolve()
        target = resolve_within(base, relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)

        fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp_")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
        return target

    def inspect_project_tree(self, project_dir: str) -> list[dict[str, Any]]:
        """Report existence and file count for each standard subdirectory."""
        root = Path(project_dir).resolve()
        items: list[dict[str, Any]] = []
        for subdir in PROJECT_SUBDIRECTORIES:
            sub_path = resolve_within(root, subdir)
            exists = sub_path.exists() and sub_path.is_dir()
            file_count = (
                sum(1 for p in sub_path.iterdir() if p.is_file()) if exists else 0
            )
            items.append(
                {
                    "name": subdir,
                    "path": str(sub_path),
                    "exists": exists,
                    "file_count": file_count,
                }
            )
        return items


def get_storage_provider() -> StorageProvider:
    """Factory returning the configured storage provider."""
    return LocalFilesystemStorageProvider()
