"""Research providers using permitted free sources plus deterministic offline mock."""

from urllib.parse import quote

import httpx

from backend.providers.interfaces import (
    ProviderHealth,
    ResearchFact,
    ResearchProvider,
    ResearchResult,
    ResearchSourceItem,
)


_WIKI_USER_AGENT = "GenericAIVideoCreator/0.3 (https://localhost; local-educational-app)"


def _language_to_wiki_code(language: str) -> str:
    low = language.strip().lower()
    mapping = {
        "english": "en",
        "hindi": "hi",
        "hinglish": "en",
        "spanish": "es",
        "french": "fr",
        "german": "de",
        "japanese": "ja",
        "bengali": "bn",
        "tamil": "ta",
        "telugu": "te",
        "portuguese": "pt",
        "arabic": "ar",
    }
    return mapping.get(low, low[:2] if len(low) >= 2 and low[:2].isalpha() else "en")


class FreeWebResearchProvider(ResearchProvider):
    """Permitted zero-cost research adapter querying Wikipedia REST API (no paid keys)."""

    provider_name = "free_web"
    execution_mode = "free_remote"
    requires_api_key = False

    def __init__(self, timeout_seconds: int = 12) -> None:
        self.timeout_seconds = timeout_seconds

    def health_check(self) -> ProviderHealth:
        try:
            with httpx.Client(timeout=5, headers={"User-Agent": _WIKI_USER_AGENT}) as client:
                resp = client.get("https://en.wikipedia.org/api/rest_v1/page/summary/Science")
                ok = resp.status_code == 200
            return ProviderHealth(
                provider_name=self.provider_name,
                capability=self.capability,
                execution_mode=self.execution_mode,
                available=ok,
                message="Wikipedia REST API reachable." if ok else f"Unexpected HTTP status {resp.status_code}.",
            )
        except Exception as exc:
            return ProviderHealth(
                provider_name=self.provider_name,
                capability=self.capability,
                execution_mode=self.execution_mode,
                available=False,
                message=f"Free web research unavailable ({exc}). Use RESEARCH_PROVIDER=mock offline.",
            )

    def _search_wiki(
        self, client: httpx.Client, wiki_lang: str, query: str, max_sources: int
    ) -> tuple[list[ResearchSourceItem], list[ResearchFact], list[str]]:
        search_url = (
            f"https://{wiki_lang}.wikipedia.org/w/api.php"
            f"?action=query&list=search&srsearch={quote(query)}&format=json&srlimit={max_sources}"
        )
        sources: list[ResearchSourceItem] = []
        facts: list[ResearchFact] = []
        summary_parts: list[str] = []
        resp = client.get(search_url)
        resp.raise_for_status()
        hits = resp.json().get("query", {}).get("search", [])[:max_sources]
        for hit in hits:
            title = hit.get("title", "")
            if not title:
                continue
            sum_url = f"https://{wiki_lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title.replace(' ', '_'))}"
            sresp = client.get(sum_url)
            if sresp.status_code != 200:
                continue
            sdata = sresp.json()
            extract = str(sdata.get("extract", "")).strip()
            page_url = (
                sdata.get("content_urls", {}).get("desktop", {}).get("page")
                or f"https://{wiki_lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
            )
            sources.append(
                ResearchSourceItem(
                    title=title,
                    url=page_url,
                    source_language=wiki_lang,
                    credibility_note="Wikipedia summary (verify primary citations for technical claims).",
                )
            )
            if extract:
                summary_parts.append(extract)
                for sentence in extract.split(". ")[:3]:
                    clean = sentence.strip().rstrip(".")
                    if len(clean) > 25:
                        facts.append(ResearchFact(statement=clean + ".", source_url=page_url, confidence="medium"))
        return sources, facts, summary_parts

    def research(
        self, topic: str, category: str, language: str, max_sources: int = 5
    ) -> ResearchResult:
        wiki_lang = _language_to_wiki_code(language)
        headers = {"User-Agent": _WIKI_USER_AGENT}

        # Build clean fallback queries for bilingual titles like "How Did the Universe Begin? | ब्रह्मांड..."
        raw_parts = [p.strip() for p in topic.replace("|", "\n").replace("—", "\n").splitlines() if p.strip()]
        candidates: list[tuple[str, str]] = [(wiki_lang, topic.strip())]
        for part in raw_parts:
            clean_part = part.strip("?।! ")
            if clean_part and (wiki_lang, clean_part) not in candidates:
                candidates.append((wiki_lang, clean_part))
        # Always try English Wikipedia as a fallback when a non-English query yields zero hits
        if wiki_lang != "en":
            candidates.append(("en", topic.strip()))
            for part in raw_parts:
                clean_part = part.strip("?।! ")
                if clean_part and clean_part.isascii() and ("en", clean_part) not in candidates:
                    candidates.append(("en", clean_part))

        sources: list[ResearchSourceItem] = []
        facts: list[ResearchFact] = []
        summary_parts: list[str] = []

        last_err: Exception | None = None
        with httpx.Client(timeout=self.timeout_seconds, headers=headers) as client:
            for lang_code, query in candidates:
                try:
                    sources, facts, summary_parts = self._search_wiki(client, lang_code, query, max_sources)
                    if sources:
                        break
                except Exception as exc:
                    last_err = exc
                    continue

        if not sources:
            # Never crash the entire video pipeline on a zero-hit or blocked Wikipedia query;
            # continue cleanly so Ollama / user-provided content can still generate the video.
            note = (
                f"Wikipedia lookup returned no hits for '{topic}' ({language})"
                + (f": {last_err}" if last_err else ".")
                + " Proceeding without external web citations."
            )
            return ResearchResult(
                topic=topic,
                language=language,
                summary=f"Topic overview for '{topic}' ({category}) in {language}.",
                facts=[],
                uncertain_claims=[note],
                sources=[],
                provider_name=self.provider_name,
                is_mock=False,
            )

        return ResearchResult(
            topic=topic,
            language=language,
            summary=" ".join(summary_parts[:2])[:1200],
            facts=facts[:12],
            uncertain_claims=[
                "Verify latest empirical discoveries and numerical figures against peer-reviewed papers or official agency releases."
            ],
            sources=sources,
            provider_name=self.provider_name,
            is_mock=False,
        )


class MockResearchProvider(ResearchProvider):
    """Offline deterministic research provider for development, CI, and demo preparation."""

    provider_name = "mock"
    execution_mode = "mock"
    requires_api_key = False

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            message="MockResearchProvider ready (offline curated/generic references — is_mock=True).",
            details={"is_mock": True},
        )

    def research(
        self, topic: str, category: str, language: str, max_sources: int = 5
    ) -> ResearchResult:
        slug_lower = topic.lower()
        if "black hole" in slug_lower:
            return ResearchResult(
                topic=topic,
                language=language,
                summary=(
                    "A black hole is a region of spacetime where gravity is so strong that nothing, "
                    "including light, can escape beyond its event horizon. Formed primarily when "
                    "massive stars collapse at the end of their life cycles, black holes warp space "
                    "and time, power bright accretion disks, and have been directly imaged by the "
                    "Event Horizon Telescope."
                ),
                facts=[
                    ResearchFact(
                        statement="The event horizon marks the boundary beyond which the escape velocity exceeds the speed of light.",
                        source_url="https://science.nasa.gov/universe/black-holes/",
                    ),
                    ResearchFact(
                        statement="Stellar-mass black holes typically form when stars with roughly 20 or more solar masses collapse in core-collapse supernovae.",
                        source_url="https://science.nasa.gov/universe/black-holes/anatomy/",
                    ),
                    ResearchFact(
                        statement="Supermassive black holes containing millions to billions of solar masses sit at the centers of most large galaxies, including Sagittarius A* in the Milky Way.",
                        source_url="https://eventhorizontelescope.org/about",
                    ),
                    ResearchFact(
                        statement="In 2019 the Event Horizon Telescope released the first direct image of a black hole shadow, M87*, followed by Sagittarius A* in 2022.",
                        source_url="https://eventhorizontelescope.org/blog/astronomers-reveal-first-image-black-hole-heart-our-galaxy",
                    ),
                    ResearchFact(
                        statement="In 2015 LIGO directly detected gravitational waves from two merging black holes, confirming a key prediction of general relativity.",
                        source_url="https://www.ligo.caltech.edu/news/ligo20160211",
                    ),
                    ResearchFact(
                        statement="Near a black hole, extreme gravity causes gravitational time dilation, meaning clocks tick more slowly relative to distant observers.",
                        source_url="https://en.wikipedia.org/wiki/Gravitational_time_dilation",
                    ),
                    ResearchFact(
                        statement="Black holes do not act like cosmic vacuum cleaners; objects orbiting at a safe distance follow stable gravitational paths just like around a star of equal mass.",
                        source_url="https://science.nasa.gov/universe/black-holes/",
                    ),
                ],
                uncertain_claims=[
                    "The exact physical state of matter at the classical singularity awaits a tested theory of quantum gravity.",
                    "Hawking radiation is theoretically predicted by quantum field theory in curved spacetime but has not yet been directly observed for astrophysical black holes.",
                    "The black hole information paradox remains an active area of theoretical physics research.",
                ],
                sources=[
                    ResearchSourceItem(
                        title="NASA Science — Black Holes",
                        url="https://science.nasa.gov/universe/black-holes/",
                        source_language="en",
                        credibility_note="Primary space agency educational reference (mock offline snapshot).",
                    ),
                    ResearchSourceItem(
                        title="Event Horizon Telescope Collaboration",
                        url="https://eventhorizontelescope.org/about",
                        source_language="en",
                        credibility_note="Peer-reviewed international astrophysics collaboration.",
                    ),
                    ResearchSourceItem(
                        title="LIGO Caltech — Gravitational Waves Detection",
                        url="https://www.ligo.caltech.edu/news/ligo20160211",
                        source_language="en",
                        credibility_note="Primary observatory announcement.",
                    ),
                    ResearchSourceItem(
                        title="Wikipedia — Black Hole",
                        url="https://en.wikipedia.org/wiki/Black_hole",
                        source_language="en",
                        credibility_note="General overview reference.",
                    ),
                ][:max_sources],
                provider_name=self.provider_name,
                is_mock=True,
            )

        encoded = quote(topic.replace(" ", "_"))
        wiki_lang = _language_to_wiki_code(language)
        base_url = f"https://{wiki_lang}.wikipedia.org/wiki/{encoded}"
        return ResearchResult(
            topic=topic,
            language=language,
            summary=(
                f"[OFFLINE MOCK RESEARCH] Structured overview for '{topic}' in the '{category}' category "
                f"(target language: {language}). Connect free web research or local Ollama for live topic synthesis."
            ),
            facts=[
                ResearchFact(
                    statement=f"'{topic}' is studied within '{category}' through foundational principles, historical context, and real-world applications.",
                    source_url=base_url,
                    confidence="mock",
                ),
                ResearchFact(
                    statement=f"Core concepts of '{topic}' build progressively from intuitive analogies toward measurable evidence and modern perspectives.",
                    source_url=base_url,
                    confidence="mock",
                ),
                ResearchFact(
                    statement=f"Understanding common misconceptions around '{topic}' helps learners retain accurate mental models.",
                    source_url=base_url,
                    confidence="mock",
                ),
                ResearchFact(
                    statement=f"Future developments in '{category}' continue to refine how experts interpret '{topic}'.",
                    source_url=base_url,
                    confidence="mock",
                ),
            ],
            uncertain_claims=[
                "Replace mock research with live Wikipedia/OpenAlex research or verified user references before publishing."
            ],
            sources=[
                ResearchSourceItem(
                    title=f"Wikipedia Reference — {topic}",
                    url=base_url,
                    source_language=wiki_lang,
                    credibility_note="Placeholder offline reference generated by MockResearchProvider.",
                )
            ],
            provider_name=self.provider_name,
            is_mock=True,
        )
