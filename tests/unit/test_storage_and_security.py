"""Unit tests for output folder validation, traversal defense, and secret redaction."""

from pathlib import Path

import pytest

from backend.providers.storage import LocalFilesystemStorageProvider
from backend.utils.logging import redact_secrets
from backend.utils.paths import PROJECT_SUBDIRECTORIES, resolve_within, sanitize_folder_name


def test_sanitize_folder_name_handles_unsafe_chars() -> None:
    assert sanitize_folder_name("Space & Science: Part 1/2?") == "Space-&-Science-Part-1-2"
    assert sanitize_folder_name("   ...  ", fallback="proj") == "proj"
    assert sanitize_folder_name("..") == "project"


def test_resolve_within_blocks_traversal(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Path traversal blocked"):
        resolve_within(tmp_path, "../../etc/passwd")

    safe = resolve_within(tmp_path, "scripts/intro.json")
    assert safe == (tmp_path / "scripts" / "intro.json").resolve()


def test_storage_validates_and_creates_all_11_subdirectories(tmp_path: Path) -> None:
    storage = LocalFilesystemStorageProvider()

    # Forbidden system root
    root_res = storage.validate_directory("/")
    assert not root_res.is_valid

    # Non-existent folder
    missing = storage.validate_directory(str(tmp_path / "does-not-exist"))
    assert not missing.is_valid
    assert not missing.exists

    # File instead of directory
    file_path = tmp_path / "not_a_dir.txt"
    file_path.write_text("hello")
    file_res = storage.validate_directory(str(file_path))
    assert not file_res.is_valid
    assert not file_res.is_directory

    # Valid directory + mkdir
    created = storage.create_directory(str(tmp_path), "My Outputs")
    assert created.is_valid
    assert created.is_writable

    tree = storage.ensure_project_tree(created.path, "Understanding Black Holes")
    project_dir = Path(tree["project_dir"])
    assert project_dir.exists()
    for subdir in PROJECT_SUBDIRECTORIES:
        assert (project_dir / subdir).is_dir()
    assert len(PROJECT_SUBDIRECTORIES) == 11

    # Atomic write strictly inside project dir
    written = storage.write_atomic(str(project_dir), "research/facts.json", b'{"ok": true}')
    assert written.read_text() == '{"ok": true}'

    with pytest.raises(ValueError, match="Path traversal blocked"):
        storage.write_atomic(str(project_dir), "../escape.txt", b"bad")


def test_redact_secrets_strips_keys() -> None:
    sample = "Calling provider api_key=supersecretvalue12345 with sk-abcdefghijklmnop"
    redacted = redact_secrets(sample)
    assert "supersecretvalue12345" not in redacted
    assert "sk-abcdefghijklmnop" not in redacted
    assert "[REDACTED" in redacted
