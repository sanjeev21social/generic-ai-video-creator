"""Integration tests for FastAPI routes, SQLite/Alembic schema, and policies."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from backend.config import PROJECT_ROOT
from backend.database.session import get_engine


EXPECTED_TABLES = {
    "projects",
    "series",
    "chapters",
    "generation_jobs",
    "research_documents",
    "research_sources",
    "scripts",
    "storyboards",
    "scenes",
    "media_assets",
    "voice_configurations",
    "subtitles",
    "video_outputs",
    "provider_configurations",
    "generation_logs",
    "cost_records",
    "user_settings",
}


def test_all_17_tables_created_by_alembic(client: TestClient) -> None:
    inspector = inspect(get_engine())
    tables = set(inspector.get_table_names())
    missing = EXPECTED_TABLES - tables
    assert not missing, f"Missing tables: {missing}"


def test_alembic_downgrade_and_upgrade_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "migration_check.db"
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    assert db_file.exists()


def test_health_and_dashboard_defaults(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["zero_cost_mode"] is True

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    assert dash.json()["total_projects"] == 0
    assert dash.json()["zero_cost_mode"] is True


def test_mandatory_output_dir_and_dynamic_language_project_lifecycle(
    client: TestClient, tmp_path: Path
) -> None:
    out_dir = tmp_path / "video_outputs"
    out_dir.mkdir()

    # Unconfirmed output dir must be rejected
    bad_payload = {
        "name": "Ancient History Series",
        "topic": "Indus Valley Civilization",
        "category": "Custom Archaeology",
        "video_type": "series",
        "duration_target_sec": 600,
        "language": "Hinglish",
        "subtitle_language": "English",
        "audience": "beginners",
        "visual_style": "documentary",
        "aspect_ratio": "16:9",
        "output_base_dir": str(out_dir),
        "output_dir_confirmed": False,
        "zero_cost_mode": True,
        "budget_usd": 0.0,
    }
    rejected = client.post("/api/projects", json=bad_payload)
    assert rejected.status_code == 400
    assert "confirmed" in rejected.json()["detail"].lower()

    # Non-zero budget rejected while global zero-cost mode is active
    paid_attempt = {**bad_payload, "output_dir_confirmed": True, "budget_usd": 10.0}
    assert client.post("/api/projects", json=paid_attempt).status_code == 400

    # Valid confirmed creation creates all 11 folders and remembers default output dir
    good_payload = {**bad_payload, "output_dir_confirmed": True}
    created_resp = client.post("/api/projects", json=good_payload)
    assert created_resp.status_code == 201
    proj = created_resp.json()
    assert proj["language"] == "Hinglish"
    assert proj["subtitle_language"] == "English"
    assert proj["category"] == "Custom Archaeology"
    assert proj["output_dir_confirmed"] is True
    assert Path(proj["output_dir"]).is_dir()

    # Default output directory persisted for next project
    default_dir = client.get("/api/storage/default").json()["default_output_dir"]
    assert default_dir == str(out_dir.resolve())

    # Details include 11 directories
    detail = client.get(f"/api/projects/{proj['id']}").json()
    assert len(detail["directory_tree"]) == 11
    assert all(d["exists"] for d in detail["directory_tree"])

    # Job lifecycle: create -> pause -> resume -> cancel + logs
    job_resp = client.post(f"/api/projects/{proj['id']}/jobs", json={"stage": "research"})
    assert job_resp.status_code == 201
    job = job_resp.json()
    assert job["output_dir"] == proj["output_dir"]
    assert job["status"] == "pending"

    paused = client.post(f"/api/jobs/{job['id']}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    resumed = client.post(f"/api/jobs/{job['id']}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "pending"

    cancelled = client.post(f"/api/jobs/{job['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    logs = client.get(f"/api/jobs/{job['id']}/logs").json()
    assert len(logs) >= 4

    # Dashboard KPIs updated
    dash = client.get("/api/dashboard").json()
    assert dash["total_projects"] == 1


def test_zero_cost_blocks_enabling_paid_providers(client: TestClient) -> None:
    providers = client.get("/api/providers").json()
    paid_provider = next(p for p in providers if p["execution_mode"] == "paid")
    assert paid_provider["is_enabled"] is False

    resp = client.patch(
        f"/api/providers/{paid_provider['id']}",
        json={"is_enabled": True, "explicit_paid_approval": True},
    )
    assert resp.status_code == 400
    assert "zero-cost mode" in resp.json()["detail"].lower()

    # Disabling zero-cost mode without explicit confirmation is rejected
    settings_reject = client.patch(
        "/api/settings",
        json={"zero_cost_mode": False, "allow_paid_providers": True},
    )
    assert settings_reject.status_code == 400
    assert "explicit confirmation" in settings_reject.json()["detail"].lower()
