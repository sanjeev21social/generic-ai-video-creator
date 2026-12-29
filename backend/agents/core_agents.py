"""Phase 3 Agents: ResearchAgent, TopicPlannerAgent, and ScriptWriterAgent."""

import json
from typing import Any

from sqlalchemy.orm import Session

from backend.models import Chapter, Project, ResearchDocument, ResearchSource, Script, Series
from backend.providers.cost_guard import ZeroCostGuard
from backend.providers.interfaces import LLMProvider, ResearchProvider
from backend.providers.storage import StorageProvider, get_storage_provider
from backend.utils.language import build_language_directive, needs_language_rewrite

EXACT_SCRIPT_MARKER = "[USE_EXACT_SCRIPT]"


def _parse_user_context(raw: str) -> tuple[bool, str]:
    """Extract optional exact-script flag and clean user-supplied topic context/content."""
    text = (raw or "").strip()
    if text.startswith(EXACT_SCRIPT_MARKER):
        return True, text[len(EXACT_SCRIPT_MARKER) :].strip()
    return False, text


def _split_user_script_into_sections(text: str, total_duration_sec: int, fallback_title: str) -> list[dict[str, Any]]:
    """Split user-supplied script/content cleanly into balanced narration sections."""
    paragraphs = [p.strip() for p in text.replace("\r\n", "\n").split("\n\n") if p.strip()]
    if len(paragraphs) == 1:
        # Try single-line breaks if user pasted line-by-line
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if len(lines) >= 2:
            paragraphs = lines
    if not paragraphs:
        paragraphs = [text.strip()]

    total_words = max(1, sum(len(p.split()) for p in paragraphs))
    est_total = max(15, total_duration_sec)
    sections: list[dict[str, Any]] = []
    for idx, para in enumerate(paragraphs, start=1):
        w_count = max(1, len(para.split()))
        dur = max(6, round(max((w_count / 140.0) * 60, est_total * (w_count / total_words))))
        short_title = " ".join(para.split()[:5]).rstrip(".,;:!?।") or f"{fallback_title} ({idx})"
        sections.append(
            {
                "section_number": idx,
                "title": short_title[:70],
                "narration": para,
                "estimated_duration_sec": dur,
            }
        )
    return sections


class ResearchAgent:
    """Agent 1: Collects grounded facts, uncertain claims, and source URLs."""

    name = "research_agent"

    def __init__(
        self,
        session: Session,
        research_provider: ResearchProvider,
        llm_provider: LLMProvider | None = None,
        storage: StorageProvider | None = None,
    ) -> None:
        self.session = session
        self.research_provider = research_provider
        self.llm_provider = llm_provider
        self.storage = storage or get_storage_provider()
        self.guard = ZeroCostGuard(session)

    def run(self, project: Project, chapter: Chapter | None = None, job_id: str | None = None) -> ResearchDocument:
        self.guard.authorize(self.research_provider, project=project, user_approved=True)
        query_topic = f"{project.topic}: {chapter.title}" if chapter else project.topic
        use_exact_script, user_context = _parse_user_context(project.additional_instructions)
        if use_exact_script and user_context:
            from backend.providers.interfaces import ResearchFact, ResearchResult, ResearchSourceItem

            ctx_chunks = [c.strip() for c in user_context.split("\n\n") if c.strip()][:8]
            result = ResearchResult(
                topic=query_topic,
                language=project.language,
                summary=user_context[:1200],
                facts=[
                    ResearchFact(statement=chunk[:420], source_url="user://provided-context", confidence="user_provided")
                    for chunk in ctx_chunks
                ],
                uncertain_claims=[],
                sources=[
                    ResearchSourceItem(
                        title="User-Provided Exact Script",
                        url="user://provided-context",
                        source_language=project.language,
                        credibility_note="Provided directly by the user.",
                    )
                ],
                provider_name="user_context",
                is_mock=False,
            )
        else:
            try:
                result = self.research_provider.research(
                    topic=query_topic,
                    category=project.category,
                    language=project.language,
                )
            except Exception as exc:
                if not user_context:
                    raise
                from backend.providers.interfaces import ResearchFact, ResearchResult, ResearchSourceItem

                ctx_chunks = [c.strip() for c in user_context.split("\n\n") if c.strip()][:8]
                result = ResearchResult(
                    topic=query_topic,
                    language=project.language,
                    summary=user_context[:1200],
                    facts=[
                        ResearchFact(statement=chunk[:420], source_url="user://provided-context", confidence="user_provided")
                        for chunk in ctx_chunks
                    ],
                    uncertain_claims=[f"Web lookup skipped/unavailable ({exc}); grounded on user-provided context."],
                    sources=[
                        ResearchSourceItem(
                            title="User-Provided Context / Source Content",
                            url="user://provided-context",
                            source_language=project.language,
                            credibility_note="Supplied directly by the user as primary topic grounding.",
                        )
                    ],
                    provider_name="user_context",
                    is_mock=False,
                )
        # Prioritize user-supplied context/content so small local models stay strictly on topic!
        if user_context and result.provider_name != "user_context":
            from backend.providers.interfaces import ResearchFact, ResearchSourceItem

            ctx_chunks = [c.strip() for c in user_context.split("\n\n") if c.strip()][:6]
            user_facts = [
                ResearchFact(statement=chunk[:420], source_url="user://provided-context", confidence="user_provided")
                for chunk in ctx_chunks
            ]
            result.summary = user_context[:1200]
            result.facts = [*user_facts, *result.facts][:12]
            result.sources = [
                ResearchSourceItem(
                    title="User-Provided Context / Source Content",
                    url="user://provided-context",
                    source_language=project.language,
                    credibility_note="Supplied directly by the user as primary topic grounding.",
                ),
                *result.sources,
            ][:6]
        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.research_provider,
            operation="research",
            units=float(len(result.sources)),
        )

        # Persist files inside confirmed output directory
        prefix = f"ch{chapter.chapter_number:02d}_" if chapter else ""
        payload = {
            "topic": query_topic,
            "category": project.category,
            "language": project.language,
            "provider": result.provider_name,
            "is_mock": result.is_mock,
            "summary": result.summary,
            "facts": [f.__dict__ for f in result.facts],
            "uncertain_claims": result.uncertain_claims,
            "sources": [s.__dict__ for s in result.sources],
        }
        json_path = self.storage.write_atomic(
            project.output_dir,
            f"research/{prefix}research.json",
            json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
        )
        md_lines = [
            f"# Research Report: {query_topic}",
            "",
            f"- **Category:** {project.category}",
            f"- **Language:** {project.language}",
            f"- **Provider:** `{result.provider_name}` ({'MOCK' if result.is_mock else 'LIVE'})",
            "",
            "## Summary",
            result.summary,
            "",
            "## Key Verified Facts",
            *[f"- {f.statement} ([source]({f.source_url}))" for f in result.facts],
            "",
            "## Uncertain / Open Questions",
            *[f"- {u}" for u in result.uncertain_claims],
            "",
            "## Sources",
            *[f"- [{s.title}]({s.url}) — {s.credibility_note}" for s in result.sources],
        ]
        self.storage.write_atomic(
            project.output_dir,
            f"research/{prefix}research.md",
            "\n".join(md_lines).encode("utf-8"),
        )

        doc = ResearchDocument(
            project_id=project.id,
            chapter_id=chapter.id if chapter else None,
            language=project.language,
            summary=result.summary,
            key_facts_json=[f.__dict__ for f in result.facts],
            disputed_claims_json=[{"claim": c} for c in result.uncertain_claims],
            file_path=str(json_path),
            approval_status="pending",
        )
        self.session.add(doc)
        self.session.flush()
        for src in result.sources:
            self.session.add(
                ResearchSource(
                    research_doc_id=doc.id,
                    title=src.title,
                    url=src.url,
                    source_language=src.source_language,
                    credibility_note=src.credibility_note,
                )
            )
        self.session.commit()
        self.session.refresh(doc)
        return doc


class TopicPlannerAgent:
    """Agent 2: Builds logical video outlines or non-overlapping chapter roadmaps."""

    name = "topic_planner_agent"

    def __init__(
        self,
        session: Session,
        llm_provider: LLMProvider,
        storage: StorageProvider | None = None,
    ) -> None:
        self.session = session
        self.llm = llm_provider
        self.storage = storage or get_storage_provider()
        self.guard = ZeroCostGuard(session)

    def _build_default_series_chapters(self, project: Project, count: int) -> list[dict[str, Any]]:
        low = project.topic.lower()
        per_chapter = max(120, project.duration_target_sec)
        if "universe" in low or "black hole" in low or "space" in project.category.lower():
            templates = [
                ("Beginning of the Universe", "Origins of spacetime, cosmic scales, and early conditions.", ["spacetime", "cosmic scale", "inflation"]),
                ("The Big Bang", "Expansion of space, cosmic microwave background, and element formation.", ["big bang", "CMB", "nucleosynthesis"]),
                ("Formation of Galaxies", "How gravity assembled early gas clouds into rotating galaxies.", ["gravity wells", "spiral galaxies", "halos"]),
                ("Birth and Death of Stars", "Stellar nurseries, fusion lifecycles, and supernovae.", ["nuclear fusion", "nebulae", "supernova"]),
                ("Understanding Black Holes", "Event horizons, accretion disks, and gravitational warping.", ["event horizon", "accretion disk", "singularity"]),
                ("Neutron Stars and Pulsars", "Ultra-dense remnants, rapid spin, and electromagnetic beams.", ["degeneracy pressure", "pulsar", "magnetar"]),
                ("Dark Matter", "Invisible mass inferred from galaxy rotation and lensing.", ["rotation curves", "lensing", "dark matter"]),
                ("Dark Energy", "Accelerated expansion and the largest unknown energy budget.", ["cosmological constant", "acceleration"]),
                ("The Expanding Universe", "Hubble's law, redshift, and observable horizons.", ["redshift", "Hubble law", "expansion"]),
                ("Future of the Universe", "Long-term cosmic scenarios from heat death to stellar remnants.", ["entropy", "heat death", "cosmic timeline"]),
            ]
            return [
                {
                    "chapter_number": idx + 1,
                    "title": title,
                    "summary": summary,
                    "key_concepts": concepts,
                    "estimated_duration_sec": per_chapter,
                }
                for idx, (title, summary, concepts) in enumerate(templates[:count])
            ]

        generic_angles = [
            ("Foundations and Big Picture", f"Core introduction to {project.topic} and why it matters.", ["overview", "context"]),
            ("Historical Origins", f"How early ideas around {project.topic} emerged and evolved.", ["origins", "milestones"]),
            ("Core Mechanisms", f"Step-by-step look at how {project.topic} works in practice.", ["principles", "mechanics"]),
            ("Key Evidence and Examples", f"Concrete examples illustrating {project.topic}.", ["evidence", "case study"]),
            ("Common Misconceptions", f"Clarifying myths and frequent misunderstandings about {project.topic}.", ["myths", "clarification"]),
            ("Real-World Impact", f"Practical consequences and modern applications of {project.topic}.", ["applications", "impact"]),
            ("Advanced Perspectives", f"Deeper nuances explored by researchers in {project.category}.", ["nuance", "analysis"]),
            ("Comparisons and Connections", f"How {project.topic} relates to neighboring ideas in {project.category}.", ["comparison", "synthesis"]),
            ("Open Questions and Debates", f"Uncertainties and active debates surrounding {project.topic}.", ["open questions", "debates"]),
            ("Future Outlook", f"Where {project.topic} is heading next and key takeaways.", ["future", "takeaways"]),
        ]
        return [
            {
                "chapter_number": idx + 1,
                "title": title,
                "summary": summary,
                "key_concepts": concepts,
                "estimated_duration_sec": per_chapter,
            }
            for idx, (title, summary, concepts) in enumerate(generic_angles[:count])
        ]

    def _build_default_outline(self, project: Project) -> dict[str, Any]:
        total = max(60, project.duration_target_sec)
        weights = [
            ("Opening Hook", 0.10, "Captivating question and core promise."),
            ("Foundational Concepts", 0.22, "Clear definitions and intuitive analogies."),
            ("How It Works", 0.28, "Core mechanism and step-by-step explanation."),
            ("Real-World Evidence & Examples", 0.22, "Concrete discoveries, data, and visuals."),
            ("Misconceptions & Open Questions", 0.10, "Common myths and what remains unknown."),
            ("Conclusion & Takeaway", 0.08, "Memorable summary and closing thought."),
        ]
        sections = [
            {
                "section_number": i + 1,
                "title": title,
                "estimated_duration_sec": max(15, round(total * w)),
                "goal": goal,
            }
            for i, (title, w, goal) in enumerate(weights)
        ]
        return {
            "topic": project.topic,
            "language": project.language,
            "audience": project.audience,
            "video_type": project.video_type,
            "sections": sections,
            "provider": self.llm.provider_name,
            "is_mock": self.llm.execution_mode == "mock",
        }

    def run_outline(
        self, project: Project, research: ResearchDocument | None = None, job_id: str | None = None
    ) -> dict[str, Any]:
        self.guard.authorize(self.llm, project=project, user_approved=True)
        use_exact_script, user_context = _parse_user_context(project.additional_instructions)
        if use_exact_script and user_context:
            plan = {
                "topic": project.topic,
                "language": project.language,
                "audience": project.audience,
                "video_type": project.video_type,
                "sections": [
                    {
                        "section_number": s["section_number"],
                        "title": s["title"],
                        "estimated_duration_sec": s["estimated_duration_sec"],
                        "goal": "Deliver user-provided narration segment.",
                    }
                    for s in _split_user_script_into_sections(user_context, project.duration_target_sec, project.topic)
                ],
                "provider": "user_provided_script",
                "is_mock": False,
            }
        elif self.llm.execution_mode == "mock":
            plan = self._build_default_outline(project)
        else:
            lang_rule = build_language_directive(project.language)
            prompt = (
                f"Create a compact 5-section video outline in {project.language} for a "
                f"{project.duration_target_sec}-second video on '{project.topic}' "
                f"(category: {project.category}, audience: {project.audience}). "
                f"Keep each title under 6 words and each goal under 12 words. "
                f"{lang_rule}\n"
                "Return JSON: {\"sections\": [{\"section_number\": 1, \"title\": \"...\", "
                "\"estimated_duration_sec\": 30, \"goal\": \"...\"}]}"
            )
            try:
                data = self.llm.generate_json(
                    prompt=prompt,
                    system_prompt=lang_rule,
                    max_tokens=1536,
                )
                sections = data.get("sections")
            except Exception:
                # Small local models (qwen2.5:1.5b) occasionally emit truncated JSON in Hindi/non-Latin scripts.
                # Fall back cleanly to the structured default outline so the pipeline keeps running!
                sections = None
            plan = (
                {
                    "topic": project.topic,
                    "language": project.language,
                    "audience": project.audience,
                    "video_type": project.video_type,
                    "sections": sections,
                    "provider": self.llm.provider_name,
                    "is_mock": False,
                }
                if isinstance(sections, list) and sections
                else self._build_default_outline(project)
            )

        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.llm,
            operation="topic_plan",
            model_name=getattr(self.llm, "model", ""),
        )
        self.storage.write_atomic(
            project.output_dir,
            "metadata/roadmap.json",
            json.dumps(plan, indent=2, ensure_ascii=False).encode("utf-8"),
        )
        return plan

    def generate_series_roadmap(
        self,
        project: Project,
        series: Series,
        chapter_count: int = 10,
        research: ResearchDocument | None = None,
        job_id: str | None = None,
    ) -> list[Chapter]:
        self.guard.authorize(self.llm, project=project, user_approved=True)
        count = max(2, min(25, chapter_count))
        if self.llm.execution_mode == "mock":
            items = self._build_default_series_chapters(project, count)
        else:
            prompt = (
                f"Design a non-overlapping {count}-chapter educational series roadmap in {project.language} "
                f"for series '{series.title}' on topic '{project.topic}' "
                f"(category: {project.category}, audience: {project.audience}, "
                f"approx {project.duration_target_sec}s per chapter). "
                f"Research summary: {(research.summary if research else '')[:600]}. "
                "Return JSON: {\"chapters\": [{\"chapter_number\": 1, \"title\": \"...\", "
                "\"summary\": \"...\", \"key_concepts\": [\"...\"], \"estimated_duration_sec\": 300}]}"
            )
            try:
                data = self.llm.generate_json(prompt=prompt, max_tokens=2048)
                raw_chapters = data.get("chapters")
            except Exception:
                raw_chapters = None
            items = (
                raw_chapters
                if isinstance(raw_chapters, list) and len(raw_chapters) >= 2
                else self._build_default_series_chapters(project, count)
            )

        # Replace pending roadmap chapters cleanly without deleting completed ones
        existing = list(series.chapters)
        for ch in existing:
            if ch.generation_status == "pending":
                self.session.delete(ch)
        self.session.flush()

        start_num = max((c.chapter_number for c in series.chapters if c.generation_status != "pending"), default=0)
        created: list[Chapter] = []
        for idx, item in enumerate(items, start=1):
            chapter = Chapter(
                series_id=series.id,
                chapter_number=start_num + idx,
                title=str(item.get("title", f"Chapter {idx}"))[:240],
                summary=str(item.get("summary", "")),
                key_concepts_json=list(item.get("key_concepts", [])),
                estimated_duration_sec=int(item.get("estimated_duration_sec", project.duration_target_sec) or project.duration_target_sec),
                approval_status="pending",
                generation_status="pending",
            )
            self.session.add(chapter)
            created.append(chapter)

        self.session.commit()
        for ch in created:
            self.session.refresh(ch)

        roadmap_payload = {
            "series_id": series.id,
            "series_title": series.title,
            "language": project.language,
            "provider": self.llm.provider_name,
            "is_mock": self.llm.execution_mode == "mock",
            "chapters": [
                {
                    "id": c.id,
                    "chapter_number": c.chapter_number,
                    "title": c.title,
                    "summary": c.summary,
                    "key_concepts": c.key_concepts_json,
                    "estimated_duration_sec": c.estimated_duration_sec,
                }
                for c in created
            ],
        }
        self.storage.write_atomic(
            project.output_dir,
            "metadata/roadmap.json",
            json.dumps(roadmap_payload, indent=2, ensure_ascii=False).encode("utf-8"),
        )
        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.llm,
            operation="series_roadmap",
            model_name=getattr(self.llm, "model", ""),
        )
        return created


class ScriptWriterAgent:
    """Agent 3: Writes complete narration scripts sized to target duration and language."""

    name = "script_writer_agent"

    def __init__(
        self,
        session: Session,
        llm_provider: LLMProvider,
        storage: StorageProvider | None = None,
    ) -> None:
        self.session = session
        self.llm = llm_provider
        self.storage = storage or get_storage_provider()
        self.guard = ZeroCostGuard(session)

    def _target_words(self, duration_sec: int, language: str) -> int:
        # Approximate natural documentary speaking rate
        wpm = 140 if language.lower() in {"english", "spanish", "hinglish"} else 125
        return max(90, round((duration_sec / 60.0) * wpm))

    def _build_mock_script(
        self,
        project: Project,
        research: ResearchDocument | None,
        outline: dict[str, Any],
        chapter: Chapter | None,
        continuity_context: str,
    ) -> dict[str, Any]:
        subject = chapter.title if chapter else project.topic
        facts = (research.key_facts_json if research else []) or []
        uncertain = (research.disputed_claims_json if research else []) or []
        sources = [f.get("source_url", "") for f in facts if f.get("source_url")]
        is_black_hole = "black hole" in subject.lower()

        if is_black_hole:
            raw_sections = [
                (
                    "Opening Hook",
                    "Imagine a place in the universe where gravity becomes so overwhelming that even a beam of light cannot climb back out. "
                    "A region where time itself slows to a crawl, and the familiar rules of space bend beyond everyday intuition. "
                    "That place is real, astronomers have photographed its shadow, and today we are going to understand exactly how black holes work.",
                ),
                (
                    "What Is a Black Hole?",
                    "Contrary to popular myths, a black hole is not a cosmic vacuum cleaner roaming the galaxy to swallow everything in sight. "
                    "If the Sun were magically replaced by a black hole of the exact same mass, Earth would continue orbiting along the same path, though in permanent darkness. "
                    "What makes a black hole extraordinary is extreme density: packing immense mass into a remarkably small region creates an escape velocity higher than the speed of light. "
                    "The boundary where that happens is called the event horizon — a one-way door in spacetime where anything that crosses can never send a signal back out.",
                ),
                (
                    "How Black Holes Are Born",
                    "Most stellar-mass black holes begin inside giant stars at least twenty times more massive than our Sun. "
                    "Throughout a star's lifetime, nuclear fusion in its core pushes outward while gravity pulls inward in a delicate balance. "
                    "When the star burns through its fuel, fusion halts almost instantaneously. Gravity wins in a fraction of a second, triggering a violent core-collapse supernova. "
                    "While the outer layers blast into deep space, enriching future generations of planets with heavy elements, the remaining core collapses into an astonishingly compact object — a newly born black hole.",
                ),
                (
                    "Anatomy: Event Horizon, Accretion Disk & Time Dilation",
                    "Even though the black hole itself emits no light, its neighborhood can outshine an entire galaxy. "
                    "Gas, dust, and torn-apart stellar material spiral inward to form a superheated accretion disk, glowing intensely across X-ray and radio wavelengths. "
                    "Meanwhile, Einstein's general relativity reveals something even stranger: near intense gravity, clocks run more slowly relative to a distant observer. "
                    "To someone watching from afar, an object falling toward the event horizon would appear to slow down, fade, and redshift toward invisibility. "
                    "Closer to the center lies the photon sphere, where light can briefly orbit in circles before plunging inward or escaping into space.",
                ),
                (
                    "Giants in the Dark: Evidence & Discoveries",
                    "For decades, black holes lived mainly in equations. Then modern astronomy changed everything. "
                    "In 2015, the LIGO observatory detected faint ripples in spacetime called gravitational waves, produced by two colliding black holes over a billion light-years away. "
                    "Then, in 2019, the Event Horizon Telescope linked radio dishes across Earth into a planet-sized observatory to capture the first direct image of a black hole's shadow in galaxy M87. "
                    "Three years later, astronomers imaged Sagittarius A*, the supermassive black hole weighing roughly four million solar masses at the heart of our own Milky Way.",
                ),
                (
                    "What We Still Do Not Know",
                    "Honest science draws a sharp line between what is confirmed and what remains unsolved. "
                    "Inside the event horizon, classical equations predict a singularity of infinite density — a clear signal that we still need a tested theory of quantum gravity to describe what actually happens at the core. "
                    "Stephen Hawking also predicted that quantum effects near the horizon should cause black holes to emit faint Hawking radiation and slowly evaporate over unimaginably long timescales, though that glow is far too weak to observe directly in space today. "
                    "And physicists continue debating the information paradox: whether information falling into a black hole is lost forever or subtly preserved.",
                ),
                (
                    "Conclusion & Closing Thought",
                    "Black holes are far more than terrifying voids. They sculpt galaxies, forge ripples across spacetime, and push physics to its absolute frontier. "
                    "By studying regions where gravity hides light itself, we learn how space, time, and matter truly behave. "
                    "Keep looking up — because the darkest objects in the cosmos are illuminating the deepest truths of our universe.",
                ),
            ]
        else:
            raw_sections = []
            plan_sections = outline.get("sections", []) if isinstance(outline, dict) else []
            if not plan_sections:
                plan_sections = [
                    {"title": "Opening Hook", "goal": "Introduce the topic vividly."},
                    {"title": "Core Foundations", "goal": "Explain essential concepts clearly."},
                    {"title": "Key Insights & Examples", "goal": "Walk through concrete evidence."},
                    {"title": "Open Questions & Misconceptions", "goal": "Address uncertainty accurately."},
                    {"title": "Conclusion", "goal": "Summarize key takeaways."},
                ]
            for idx, sec in enumerate(plan_sections):
                title = sec.get("title", f"Section {idx + 1}")
                fact_snippet = facts[idx % len(facts)].get("statement", "") if facts else ""
                if idx == 0:
                    body = (
                        f"Welcome to this {project.audience}-friendly exploration of {subject} "
                        f"(language: {project.language}, category: {project.category}). "
                        + (f"Recap context: {continuity_context} " if continuity_context else "")
                        + f"{fact_snippet} Let us break down the core idea step by step so every concept feels intuitive and memorable."
                    )
                elif idx == len(plan_sections) - 1:
                    u_text = uncertain[0].get("claim", "") if uncertain else ""
                    body = (
                        f"To wrap up {subject}, remember how the foundational principles connect to real-world evidence. "
                        + (f"One important open question remains: {u_text} " if u_text else "")
                        + f"Thank you for watching — stay curious as we continue exploring {project.category}."
                    )
                else:
                    body = (
                        f"Now let us examine {title} in the context of {subject}. "
                        f"{fact_snippet} "
                        f"By breaking this concept into visual building blocks, audiences at the {project.audience} level "
                        f"can clearly trace cause, effect, and real-world meaning without getting lost in unnecessary jargon. "
                        f"Notice how this builds naturally on the previous section and prepares us for what comes next."
                    )
                raw_sections.append((title, body))

        sections_out = []
        total_duration = chapter.estimated_duration_sec if chapter else project.duration_target_sec
        per_sec = max(15, round(total_duration / max(1, len(raw_sections))))
        full_parts = []
        for idx, (title, text) in enumerate(raw_sections, start=1):
            sections_out.append(
                {
                    "section_number": idx,
                    "title": title,
                    "narration": text,
                    "estimated_duration_sec": per_sec,
                    "source_urls": sources[:2],
                }
            )
            full_parts.append(f"## {title}\n\n{text}")

        full_text = "\n\n".join(text for _, text in raw_sections)
        return {
            "title": subject,
            "language": project.language,
            "audience": project.audience,
            "provider": self.llm.provider_name,
            "is_mock": True,
            "sections": sections_out,
            "full_narration": full_text,
            "markdown": f"# {subject}\n\n" + "\n\n".join(full_parts),
        }

    def run(
        self,
        project: Project,
        research: ResearchDocument | None = None,
        outline: dict[str, Any] | None = None,
        chapter: Chapter | None = None,
        continuity_context: str = "",
        job_id: str | None = None,
    ) -> Script:
        self.guard.authorize(self.llm, project=project, user_approved=True)
        duration_sec = chapter.estimated_duration_sec if chapter else project.duration_target_sec
        target_words = self._target_words(duration_sec, project.language)

        use_exact_script, user_context = _parse_user_context(project.additional_instructions)
        subject = chapter.title if chapter else project.topic

        if use_exact_script and user_context:
            sections = _split_user_script_into_sections(user_context, duration_sec, subject)
            full_text = "\n\n".join(s["narration"] for s in sections)
            md = f"# {subject}\n\n" + "\n\n".join(
                f"## {s['title']}\n\n{s['narration']}" for s in sections
            )
            script_data = {
                "title": subject,
                "language": project.language,
                "audience": project.audience,
                "provider": "user_provided_script",
                "is_mock": False,
                "sections": sections,
                "full_narration": full_text,
                "markdown": md,
            }
        elif self.llm.execution_mode == "mock":
            script_data = self._build_mock_script(
                project, research, outline or {}, chapter, continuity_context
            )
        else:
            facts_list = [
                str(f.get("statement", "")).strip()
                for f in (research.key_facts_json if research else [])[:8]
                if f.get("statement")
            ]
            # Ground user context directly in every section so small Ollama models stay strictly on topic
            ctx_chunks = [c.strip() for c in user_context.split("\n\n") if c.strip()] if user_context else []
            # Use outline sections so small local models (qwen2.5:1.5b) write full-length
            # scripts reliably ONE focused section at a time instead of truncating a mega-JSON!
            plan_sections = list(outline.get("sections", [])) if isinstance(outline, dict) else []
            if not plan_sections:
                plan_sections = self._build_default_outline(project)["sections"]

            # Scale section count cleanly for short 30-90s demos vs full 5+ min videos
            if duration_sec <= 75 and len(plan_sections) > 4:
                plan_sections = plan_sections[:4]

            per_sec_target = max(10, round(duration_sec / max(1, len(plan_sections))))
            words_per_sec = max(28, round(target_words / max(1, len(plan_sections))))
            sections: list[dict[str, Any]] = []
            prev_titles: list[str] = []

            for idx, psec in enumerate(plan_sections, start=1):
                sec_title = str(psec.get("title", f"Part {idx}")).strip()
                sec_goal = str(psec.get("goal", "")).strip()
                sec_dur = max(10, int(psec.get("estimated_duration_sec") or per_sec_target))
                sec_words = max(28, round((sec_dur / 60.0) * 140))
                if duration_sec <= 90:
                    sec_words = words_per_sec
                relevant_fact = facts_list[(idx - 1) % len(facts_list)] if facts_list else ""
                relevant_ctx = ctx_chunks[(idx - 1) % len(ctx_chunks)][:900] if ctx_chunks else ""
                lang_rule = build_language_directive(project.language)
                prompt = (
                    f"{lang_rule}\n"
                    f"Write ONLY the spoken narration paragraph (no headings, no bullets, no JSON, no stage directions) "
                    f"for section {idx}/{len(plan_sections)} titled '{sec_title}' "
                    f"of an engaging {project.audience} educational video on '{subject}' ({project.category}).\n"
                    f"Section goal: {sec_goal}\n"
                    f"Target length: approximately {sec_words} words.\n"
                    + (f"USER-PROVIDED SOURCE CONTENT (base this section STRICTLY on this context):\n{relevant_ctx}\n" if relevant_ctx else "")
                    + (f"Fact to include (translate into {project.language} if needed): {relevant_fact}\n" if relevant_fact and not relevant_ctx else "")
                    + (f"Already covered (do not repeat): {', '.join(prev_titles)}\n" if prev_titles else "")
                    + (f"Continuity context: {continuity_context}\n" if continuity_context and idx == 1 else "")
                    + f"\nREMINDER: {lang_rule}"
                )
                try:
                    resp = self.llm.generate(
                        prompt=prompt,
                        system_prompt=(
                            f"You are an expert documentary scriptwriter. {lang_rule} "
                            "Output ONLY spoken narration."
                        ),
                        temperature=0.5,
                        max_tokens=max(240, min(800, sec_words * 4)),
                    )
                    narration = " ".join(resp.text.replace("#", "").replace("*", "").split())
                except Exception:
                    narration = relevant_fact or f"{sec_title}: {subject}."

                # Guardrail: small local models (qwen2.5:1.5b) often slip back into English.
                # Automatically rewrite/translate the narration into the exact selected language!
                if narration and needs_language_rewrite(narration, project.language):
                    try:
                        rewrite = self.llm.generate(
                            prompt=(
                                f"{lang_rule}\n"
                                f"Translate and rewrite the following narration strictly into {project.language}. "
                                f"Output ONLY the translated narration in {project.language}:\n\n{narration}"
                            ),
                            system_prompt=f"You are a professional translator. {lang_rule}",
                            temperature=0.25,
                            max_tokens=max(280, min(900, sec_words * 5)),
                        )
                        candidate = " ".join(rewrite.text.replace("#", "").replace("*", "").split())
                        if candidate:
                            narration = candidate
                    except Exception:
                        pass

                if len(narration.split()) < max(10, sec_words // 3) and project.language.strip().lower() == "english":
                    narration = (
                        f"{narration} {relevant_fact} "
                        f"Understanding {sec_title.lower()} reveals why {subject} behaves this way in the real world."
                    ).strip()
                sections.append(
                    {
                        "section_number": idx,
                        "title": sec_title,
                        "narration": narration,
                        "estimated_duration_sec": sec_dur,
                    }
                )
                prev_titles.append(sec_title)

            full_text = "\n\n".join(str(s.get("narration", "")) for s in sections)
            md = f"# {subject}\n\n" + "\n\n".join(
                f"## {s.get('title', 'Section')}\n\n{s.get('narration', '')}" for s in sections
            )
            script_data = {
                "title": subject,
                "language": project.language,
                "audience": project.audience,
                "provider": self.llm.provider_name,
                "is_mock": False,
                "sections": sections,
                "full_narration": full_text,
                "markdown": md,
            }

        word_count = len(script_data["full_narration"].split())
        est_duration = max(30, round((word_count / 140.0) * 60))

        existing_versions = (
            self.session.query(Script)
            .filter(
                Script.project_id == project.id,
                Script.chapter_id == (chapter.id if chapter else None),
            )
            .count()
        )
        version = existing_versions + 1
        prefix = f"ch{chapter.chapter_number:02d}_" if chapter else ""
        json_path = self.storage.write_atomic(
            project.output_dir,
            f"scripts/{prefix}script_v{version}.json",
            json.dumps(script_data, indent=2, ensure_ascii=False).encode("utf-8"),
        )
        self.storage.write_atomic(
            project.output_dir,
            f"scripts/{prefix}script_v{version}.md",
            script_data["markdown"].encode("utf-8"),
        )

        script = Script(
            project_id=project.id,
            chapter_id=chapter.id if chapter else None,
            version=version,
            language=project.language,
            estimated_duration_sec=est_duration,
            word_count=word_count,
            content_path=str(json_path),
            qa_report_json={},
            approval_status="pending",
        )
        self.session.add(script)
        self.session.commit()
        self.session.refresh(script)

        self.guard.record_usage(
            project_id=project.id,
            job_id=job_id,
            provider=self.llm,
            operation="script_generation",
            model_name=getattr(self.llm, "model", ""),
            units=float(word_count),
        )
        return script
