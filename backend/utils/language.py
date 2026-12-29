"""Language detection & strict prompt-enforcement helpers for multilingual local Ollama models."""

import re

# Unicode script ranges used to detect when a small LLM ignores the requested language
_SCRIPT_RANGES: dict[str, str] = {
    "hindi": r"[\u0900-\u097F]",
    "marathi": r"[\u0900-\u097F]",
    "nepali": r"[\u0900-\u097F]",
    "sanskrit": r"[\u0900-\u097F]",
    "bengali": r"[\u0980-\u09FF]",
    "punjabi": r"[\u0A00-\u0A7F]",
    "gujarati": r"[\u0A80-\u0AFF]",
    "tamil": r"[\u0B80-\u0BFF]",
    "telugu": r"[\u0C00-\u0C7F]",
    "kannada": r"[\u0C80-\u0CFF]",
    "malayalam": r"[\u0D00-\u0D7F]",
    "urdu": r"[\u0600-\u06FF]",
    "arabic": r"[\u0600-\u06FF]",
    "persian": r"[\u0600-\u06FF]",
    "russian": r"[\u0400-\u04FF]",
    "ukrainian": r"[\u0400-\u04FF]",
    "japanese": r"[\u3040-\u30FF\u4E00-\u9FFF]",
    "chinese": r"[\u4E00-\u9FFF]",
    "mandarin": r"[\u4E00-\u9FFF]",
    "korean": r"[\uAC00-\uD7AF\u1100-\u11FF]",
}

_SCRIPT_NAMES: dict[str, str] = {
    "hindi": "Devanagari script (हिन्दी)",
    "marathi": "Devanagari script (मराठी)",
    "bengali": "Bengali script (বাংলা)",
    "punjabi": "Gurmukhi script (ਪੰਜਾਬੀ)",
    "gujarati": "Gujarati script (ગુજરાતી)",
    "tamil": "Tamil script (தமிழ்)",
    "telugu": "Telugu script (తెలుగు)",
    "kannada": "Kannada script (ಕನ್ನಡ)",
    "malayalam": "Malayalam script (മലയാളം)",
    "urdu": "Urdu/Arabic script (اردو)",
    "arabic": "Arabic script (العربية)",
    "russian": "Cyrillic script (Русский)",
    "japanese": "Japanese script (日本語)",
    "chinese": "Chinese characters (中文)",
    "korean": "Korean Hangul (한국어)",
}

_HINGLISH_MARKERS = {
    "hai", "hain", "tha", "thi", "aur", "nahi", "kya", "kaise", "aaj", "hum",
    "aap", "yeh", "woh", "bahut", "lekin", "kyunki", "dosto", "samjho", "dekh",
    "hota", "hoti", "karna", "karte", "isliye", "jab", "tab", "bhi", "se", "mein", "ka", "ki", "ke",
}


def build_language_directive(language: str) -> str:
    """Build a crystal-clear, recency-friendly language instruction for small local LLMs."""
    lang = (language or "English").strip()
    low = lang.lower()
    if low == "english":
        return "Write strictly in natural English."
    if low == "hinglish":
        return (
            "CRITICAL LANGUAGE RULE: Write strictly in Hinglish (conversational Hindi words written in "
            "the English/Latin alphabet, e.g., 'Namaste dosto, aaj hum samjhenge ki universe kaise bana hai.'). "
            "Do NOT write pure formal English paragraphs."
        )
    script_hint = _SCRIPT_NAMES.get(low, "")
    if script_hint:
        return (
            f"CRITICAL LANGUAGE RULE: Write 100% strictly in {lang} using {script_hint}. "
            f"Do NOT respond in English. Every sentence MUST be written in {lang}."
        )
    return (
        f"CRITICAL LANGUAGE RULE: Write 100% strictly in {lang}. "
        f"Do NOT respond in English. Every sentence MUST be in {lang}."
    )


def needs_language_rewrite(text: str, language: str) -> bool:
    """Detect when a small LLM ignored the target language and responded in English."""
    cleaned = (text or "").strip()
    if not cleaned:
        return True
    low = (language or "english").strip().lower()
    if low == "english":
        return False

    if low == "hinglish":
        words = {w.lower() for w in re.findall(r"[A-Za-z]+", cleaned)}
        hits = len(words & _HINGLISH_MARKERS)
        return hits < 2 and len(words) >= 12

    pattern = _SCRIPT_RANGES.get(low)
    if not pattern:
        return False
    non_space = re.sub(r"\s+", "", cleaned)
    if not non_space:
        return True
    matched = len(re.findall(pattern, non_space))
    # Require at least 30% of non-whitespace characters to be in the expected native script
    return (matched / len(non_space)) < 0.30
