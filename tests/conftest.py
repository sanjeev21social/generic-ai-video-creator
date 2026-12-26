"""Shared pytest fixtures with isolated SQLite database per test."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.config import get_settings
from backend.database.init_db import init_database
from backend.database.session import reset_engine
from backend.main import create_app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_studio.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    reset_engine(db_url)
    init_database(use_migrations=True)

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    reset_engine(None)
    get_settings.cache_clear()
