"""End-to-end integration tests for Phase 4 series continuity and Phase 8 LangGraph pipeline."""

import json
from pathlib import Path

from fastapi.testclient import TestClient


def _create_confirmed_project(client: TestClient, out_dir: Path, **overrides) -> dict:
    payload = {
        "name": "Space and Science",
        "topic": "Understanding Black Holes",
        "category": "Space and Science",
        "video_type": "individual",
        "duration_target_sec": 300,
        "language": "English",
        "subtitle_language": "English",
        "audience": "general",
        "narration_voice": "Daniel",
        "visual_style": "animated_educational_documentary",
        "aspect_ratio": "16:9",
        "music_enabled": True,
        "output_base_dir": str(out_dir),
        "output_dir_confirmed": True,
        "zero_cost_mode": True,
        "budget_usd": 0.0,
        **overrides,
    }
    resp = client.post("/api/projects", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_phase4_series_roadmap_edit_reorder_approve_continuity(client: TestClient, tmp_path: Path) -> None:
    out_dir = tmp_path / "series_out"
    out_dir.mkdir()
    proj = _create_confirmed_project(
        client, out_dir, name="Understanding the Universe", topic="Understanding the Universe", video_type="series"
    )

    gen = client.post(
        f"/api/projects/{proj['id']}/series/roadmap",
        json={"chapter_count": 10, "llm_provider": "mock", "research_provider": "mock"},
    )
    assert gen.status_code == 200
    chapters = gen.json()["chapters"]
    assert len(chapters) == 10
    series_id = gen.json()["id"]

    # Edit chapter 1
    upd = client.patch(f"/api/chapters/{chapters[0]['id']}", json={"title": "Origins of Spacetime"})
    assert upd.status_code == 200
    assert upd.json()["title"] == "Origins of Spacetime"

    # Reorder swap first two
    ids = [c["id"] for c in chapters]
    ids[0], ids[1] = ids[1], ids[0]
    reordered = client.post(f"/api/series/{series_id}/chapters/reorder", json={"ordered_chapter_ids": ids})
    assert reordered.status_code == 200
    assert reordered.json()[0]["id"] == ids[0]

    # Reject before approval when trying to generate chapter
    denied = client.post(
        f"/api/chapters/{ids[0]}/generate",
        json={"llm_provider": "mock", "research_provider": "mock", "tts_provider": "mock", "video_provider": "mock"},
    )
    assert denied.status_code == 400

    # Approve all & generate chapter 1
    app_all = client.post(f"/api/series/{series_id}/approve-all")
    assert app_all.status_code == 200
    ch_gen = client.post(
        f"/api/chapters/{ids[0]}/generate",
        json={
            "llm_provider": "mock",
            "research_provider": "mock",
            "tts_provider": "mock",
            "video_provider": "mock",
            "auto_approve_checkpoints": True,
        },
    )
    assert ch_gen.status_code == 200
    assert "final_qa" in ch_gen.json()["completed_stages"]


def test_phase8_langgraph_full_pipeline_and_checkpoint_recovery(client: TestClient, tmp_path: Path) -> None:
    out_dir = tmp_path / "demo_out"
    out_dir.mkdir()
    proj = _create_confirmed_project(client, out_dir)
    project_dir = Path(proj["output_dir"])

    # Step 1: Run with checkpoints enabled — pauses at plan approval
    first = client.post(
        f"/api/projects/{proj['id']}/pipeline/run",
        json={
            "llm_provider": "mock",
            "research_provider": "mock",
            "tts_provider": "mock",
            "video_provider": "mock",
            "auto_approve_checkpoints": False,
        },
    )
    assert first.status_code == 200
    assert first.json()["stopped_for_approval"] is True
    assert "research" in first.json()["completed_stages"]
    assert "plan" in first.json()["completed_stages"]

    # Step 2: Resume through completion (skips already completed research stage!)
    full = client.post(
        f"/api/projects/{proj['id']}/pipeline/run",
        json={
            "llm_provider": "mock",
            "research_provider": "mock",
            "tts_provider": "mock",
            "video_provider": "mock",
            "include_subtitles": True,
            "auto_approve_checkpoints": True,
        },
    )
    assert full.status_code == 200
    stages = full.json()["completed_stages"]
    for expected in ("script", "quality_review", "storyboard", "media", "voice", "subtitles", "render", "final_qa"):
        assert expected in stages

    # Verify all artifact files were created inside confirmed output directory
    assert (project_dir / "research" / "research.json").exists()
    assert (project_dir / "research" / "research.md").exists()
    assert (project_dir / "scripts" / "script_v1.json").exists()
    assert (project_dir / "storyboards" / "storyboard_v1.json").exists()
    assert (project_dir / "thumbnails" / "thumbnail.png").exists()
    assert (project_dir / "audio" / "narration_master.wav").exists()
    assert (project_dir / "audio" / "background_music.wav").exists()
    assert (project_dir / "subtitles" / "narration.english.srt").exists()
    assert (project_dir / "subtitles" / "narration.english.vtt").exists()
    assert (project_dir / "metadata" / "youtube_metadata.json").exists()
    assert (project_dir / "metadata" / "licenses.json").exists()
    assert (project_dir / "reports" / "quality_review.json").exists()
    assert (project_dir / "reports" / "final_quality_report.json").exists()
    assert (project_dir / "reports" / "cost_report.json").exists()
    assert (project_dir / "scenes" / "preview.html").exists()

    cost = json.loads((project_dir / "reports" / "cost_report.json").read_text(encoding="utf-8"))
    assert cost["paid_api_cost_usd"] == 0.0
    assert cost["mock_operations_count"] >= 1

    # Verify subtitle preview & reports APIs
    subs = client.get(f"/api/projects/{proj['id']}/subtitles").json()
    assert len(subs) == 2
    preview = client.get(f"/api/subtitles/{subs[0]['id']}/preview").json()
    assert "00:00:00,000" in preview["content"]

    reports = client.get(f"/api/projects/{proj['id']}/reports").json()
    assert reports["youtube_metadata"]["title"]
    assert reports["cost_report"]["paid_api_cost_usd"] == 0.0

    # Verify /api/providers/health returns live statuses
    health = client.get("/api/providers/health").json()
    assert len(health) >= 10
