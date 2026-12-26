"""Phase 4: Series and Chapter management with continuity tracking."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agents.core_agents import ResearchAgent, TopicPlannerAgent
from backend.models import Chapter, Project, ResearchDocument, Series
from backend.providers.interfaces import LLMProvider, ResearchProvider
from backend.services.core import NotFoundError, PolicyViolationError


class SeriesService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_or_create_series(self, project_id: str) -> Series:
        project = self.session.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"Project '{project_id}' not found.")
        series = self.session.scalar(select(Series).where(Series.project_id == project.id))
        if series is None:
            series = Series(
                project_id=project.id,
                title=project.name,
                description=project.topic,
                visual_identity_json={
                    "visual_style": project.visual_style,
                    "aspect_ratio": project.aspect_ratio,
                    "accent_color": "#6366f1",
                },
                glossary_json={},
                previous_summaries_json=[],
                status="draft",
            )
            self.session.add(series)
            self.session.commit()
            self.session.refresh(series)
        return series

    def get_chapter(self, chapter_id: str) -> Chapter:
        chapter = self.session.get(Chapter, chapter_id)
        if chapter is None:
            raise NotFoundError(f"Chapter '{chapter_id}' not found.")
        return chapter

    def list_chapters(self, series_id: str) -> Sequence[Chapter]:
        stmt = (
            select(Chapter)
            .where(Chapter.series_id == series_id)
            .order_by(Chapter.chapter_number.asc())
        )
        return self.session.scalars(stmt).all()

    def generate_roadmap(
        self,
        project_id: str,
        llm_provider: LLMProvider,
        research_provider: ResearchProvider | None = None,
        chapter_count: int = 10,
    ) -> tuple[Series, list[Chapter]]:
        project = self.session.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"Project '{project_id}' not found.")
        series = self.get_or_create_series(project_id)

        research = self.session.scalar(
            select(ResearchDocument)
            .where(ResearchDocument.project_id == project.id, ResearchDocument.chapter_id.is_(None))
            .order_by(ResearchDocument.created_at.desc())
        )
        if research is None and research_provider is not None:
            research = ResearchAgent(self.session, research_provider, llm_provider).run(project)

        chapters = TopicPlannerAgent(self.session, llm_provider).generate_series_roadmap(
            project=project,
            series=series,
            chapter_count=chapter_count,
            research=research,
        )
        series.status = "awaiting_approval"
        self.session.add(series)
        self.session.commit()
        self.session.refresh(series)
        return series, chapters

    def add_chapter(
        self,
        series_id: str,
        title: str,
        summary: str = "",
        key_concepts: list[str] | None = None,
        estimated_duration_sec: int = 300,
    ) -> Chapter:
        series = self.session.get(Series, series_id)
        if series is None:
            raise NotFoundError(f"Series '{series_id}' not found.")
        existing = self.list_chapters(series_id)
        next_num = max((c.chapter_number for c in existing), default=0) + 1
        chapter = Chapter(
            series_id=series_id,
            chapter_number=next_num,
            title=title.strip()[:240],
            summary=summary.strip(),
            key_concepts_json=key_concepts or [],
            estimated_duration_sec=estimated_duration_sec,
            approval_status="pending",
            generation_status="pending",
        )
        self.session.add(chapter)
        self.session.commit()
        self.session.refresh(chapter)
        return chapter

    def update_chapter(
        self,
        chapter_id: str,
        title: str | None = None,
        summary: str | None = None,
        key_concepts: list[str] | None = None,
        estimated_duration_sec: int | None = None,
        continuity_summary: str | None = None,
    ) -> Chapter:
        chapter = self.get_chapter(chapter_id)
        if title is not None:
            chapter.title = title.strip()[:240]
        if summary is not None:
            chapter.summary = summary.strip()
        if key_concepts is not None:
            chapter.key_concepts_json = key_concepts
        if estimated_duration_sec is not None:
            chapter.estimated_duration_sec = max(30, estimated_duration_sec)
        if continuity_summary is not None:
            chapter.continuity_summary = continuity_summary.strip()
        self.session.add(chapter)
        self.session.commit()
        self.session.refresh(chapter)
        return chapter

    def delete_chapter(self, chapter_id: str) -> None:
        chapter = self.get_chapter(chapter_id)
        series_id = chapter.series_id
        self.session.delete(chapter)
        self.session.commit()
        # Renumber remaining chapters cleanly
        remaining = self.list_chapters(series_id)
        for idx, ch in enumerate(remaining, start=1):
            ch.chapter_number = idx
            self.session.add(ch)
        self.session.commit()

    def reorder_chapters(self, series_id: str, ordered_chapter_ids: list[str]) -> list[Chapter]:
        chapters = {c.id: c for c in self.list_chapters(series_id)}
        if set(ordered_chapter_ids) != set(chapters.keys()):
            raise PolicyViolationError("Reorder list must contain every chapter ID in the series.")
        # Assign temporary offset to avoid unique constraint collision on SQLite
        for idx, cid in enumerate(ordered_chapter_ids, start=1000):
            chapters[cid].chapter_number = idx
            self.session.add(chapters[cid])
        self.session.flush()
        for idx, cid in enumerate(ordered_chapter_ids, start=1):
            chapters[cid].chapter_number = idx
            self.session.add(chapters[cid])
        self.session.commit()
        return list(self.list_chapters(series_id))

    def set_chapter_approval(self, chapter_id: str, status: str) -> Chapter:
        if status not in {"pending", "approved", "rejected"}:
            raise PolicyViolationError(f"Invalid approval status: '{status}'.")
        chapter = self.get_chapter(chapter_id)
        chapter.approval_status = status
        self.session.add(chapter)
        self.session.commit()
        self.session.refresh(chapter)
        return chapter

    def approve_all_chapters(self, series_id: str) -> list[Chapter]:
        series = self.session.get(Series, series_id)
        if series is None:
            raise NotFoundError(f"Series '{series_id}' not found.")
        chapters = list(self.list_chapters(series_id))
        for ch in chapters:
            ch.approval_status = "approved"
            self.session.add(ch)
        series.status = "approved"
        self.session.add(series)
        self.session.commit()
        return chapters

    def build_continuity_context(self, chapter: Chapter) -> str:
        """Assemble summaries of prior chapters and shared terminology to prevent repetition."""
        series = self.session.get(Series, chapter.series_id)
        if series is None:
            return ""
        prior = [
            c
            for c in self.list_chapters(series.id)
            if c.chapter_number < chapter.chapter_number
        ]
        parts: list[str] = []
        if prior:
            recaps = [
                f"Ch{c.chapter_number} '{c.title}': {(c.continuity_summary or c.summary)[:140]}"
                for c in prior[-4:]
            ]
            parts.append("Previously covered (do not repeat): " + " | ".join(recaps))
        if series.glossary_json:
            terms = ", ".join(f"{k}" for k in list(series.glossary_json.keys())[:10])
            parts.append(f"Consistent series terms: {terms}")
        return " ".join(parts)

    def record_chapter_summary(self, chapter: Chapter, summary: str) -> None:
        chapter.continuity_summary = summary.strip()[:600]
        chapter.generation_status = "completed"
        series = self.session.get(Series, chapter.series_id)
        if series is not None:
            summaries: list[dict[str, Any]] = [
                item
                for item in (series.previous_summaries_json or [])
                if item.get("chapter_id") != chapter.id
            ]
            summaries.append(
                {
                    "chapter_id": chapter.id,
                    "chapter_number": chapter.chapter_number,
                    "title": chapter.title,
                    "summary": chapter.continuity_summary,
                }
            )
            summaries.sort(key=lambda x: int(x.get("chapter_number", 0)))
            series.previous_summaries_json = summaries
            # Update glossary with chapter key concepts
            glossary = dict(series.glossary_json or {})
            for term in chapter.key_concepts_json or []:
                glossary.setdefault(str(term), f"Introduced in Chapter {chapter.chapter_number}")
            series.glossary_json = glossary
            self.session.add(series)
        self.session.add(chapter)
        self.session.commit()
