"""Unit tests for strict language enforcement and script-leak detection."""

from backend.utils.language import build_language_directive, needs_language_rewrite


def test_language_directive_explicit_for_non_english() -> None:
    hi = build_language_directive("Hindi")
    assert "Hindi" in hi and "Devanagari" in hi and "Do NOT respond in English" in hi

    hl = build_language_directive("Hinglish")
    assert "Hinglish" in hl and "Latin alphabet" in hl

    en = build_language_directive("English")
    assert "English" in en


def test_needs_language_rewrite_catches_english_leakage() -> None:
    assert needs_language_rewrite("Gravity bends spacetime near a black hole.", "English") is False
    assert needs_language_rewrite("Gravity bends spacetime near a black hole.", "Hindi") is True
    assert needs_language_rewrite("गुरुत्वाकर्षण ब्लैक होल के पास अंतरिक्ष और समय को मोड़ देता है।", "Hindi") is False
    assert needs_language_rewrite("Today we will talk about how black holes work in outer space and why light cannot escape.", "Hinglish") is True
    assert needs_language_rewrite("Aaj hum samjhenge ki black hole kaise kaam karta hai aur light bahar kyun nahi nikal sakti.", "Hinglish") is False
    assert needs_language_rewrite("Gravity bends spacetime.", "Japanese") is True
    assert needs_language_rewrite("ブラックホールの近くでは重力が時空を曲げます。", "Japanese") is False
