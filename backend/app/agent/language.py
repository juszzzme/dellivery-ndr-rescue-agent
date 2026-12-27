"""Script-aware language detector (`en`, `hinglish`, `hi`, `ta`) with Latin preservation."""

from __future__ import annotations

import re
from typing import Literal

Language = Literal["en", "hinglish", "hi", "ta"]
_VALID_LANGUAGES: frozenset[str] = frozenset({"en", "hinglish", "hi", "ta"})

_HINGLISH_MARKERS_RE = re.compile(
    r"\b(?:"
    r"kal|parso|parson|aaj|shaam|sham|subah|savere|dopahar|"
    r"haan|haa|nahi|nahin|sahi|galat|bhej|bhejo|bhejna|paas|karo|kardo|"
    r"mera|meri|mere|bhai|theek|thik|ghar|chahiye|mat|band|kripya|"
    r"hai|hain|samne|peeche|rahega|hoga|kijiye|dijiye|naya|pata|rakh"
    r")\b",
    re.IGNORECASE,
)

_TANGLISH_MARKERS_RE = re.compile(
    r"\b(?:"
    r"naalai|nalai|maalai|malai|kaalai|kalai|madhiyam|mathiyam|inru|inniku|"
    r"aam|aama|illai|illa|sari|seri|venam|vendam|anuppunga|anupunga|"
    r"pakkathula|mudiyathu|niruthu|niruthungal|marunaal"
    r")\b",
    re.IGNORECASE,
)

_SHORT_CARRYOVER_RE = re.compile(
    r"^(?:ok|okay|k|kk|yes|yep|yeah|no|nope|stop|unsubscribe|thanks|thank\s+you|thx|fine|sure|confirm|confirmed|[\d\s\-+,./]+)$",
    re.IGNORECASE,
)


def normalize_language(lang: str | None, *, default: Language = "en") -> Language:
    """Normalize a TMS `preferred_language` or fallback value into `{en, hinglish, hi, ta}`."""
    if not lang:
        return default
    lowered = lang.strip().lower()
    if lowered in _VALID_LANGUAGES:
        return lowered  # type: ignore[return-value]
    if lowered.startswith("hi"):
        return "hi"
    if lowered.startswith("ta"):
        return "ta"
    return default


def detect_language(text: str | None, fallback_lang: str | None = "en") -> Language:
    """Detect customer language preserving native Devanagari/Tamil even with Latin addresses.

    Priority:
      1. Unicode Devanagari (`\u0900-\u097f`) >= 2 chars -> `hi`
      2. Unicode Tamil (`\u0b80-\u0bff`) >= 2 chars -> `ta`
      3. Tanglish lexical markers -> `ta`
      4. Hinglish lexical markers -> `hinglish`
      5. Short/numeric turns (`"411021"`, `"ok"`, `"yes"`) -> inherit `fallback_lang`
      6. Default -> `en`
    """
    fallback = normalize_language(fallback_lang, default="en")
    if not text or not text.strip():
        return fallback

    stripped = text.strip()

    # 1. Unicode script scan (handles mixed-script Tamil/Hindi + Latin street addresses!)
    devanagari_count = sum(1 for ch in stripped if "\u0900" <= ch <= "\u097f")
    tamil_count = sum(1 for ch in stripped if "\u0b80" <= ch <= "\u0bff")
    if devanagari_count >= 2 and devanagari_count >= tamil_count:
        return "hi"
    if tamil_count >= 2:
        return "ta"

    # 2. Code-mixed lexical scan (Latin script)
    if _TANGLISH_MARKERS_RE.search(stripped):
        return "ta"
    if _HINGLISH_MARKERS_RE.search(stripped):
        return "hinglish"

    # 3. Numeric / short universal acknowledgement carry-over
    if _SHORT_CARRYOVER_RE.match(stripped):
        return fallback

    return "en"
