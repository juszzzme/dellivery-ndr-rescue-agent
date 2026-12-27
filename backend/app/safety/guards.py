"""Deterministic safety guards: pre-takeover STOP, severe abuse, and post-LLM no-promise filter."""

from __future__ import annotations

import re

# Strip benign transport landmarks & non-opt-out frustration idioms so
# "near bus stop, 560038" or "stop wasting my time" never false-triggers STOP opt-out!
_HARMLESS_STOP_LANDMARK_RE = re.compile(
    r"\b(?:(?:bus|auto|metro|train|rickshaw|cab|taxi|tram)\s+stop|"
    r"stop\s+(?:wasting\s+(?:my|our)\s+time|lying|making\s+excuses|delaying))\b",
    re.IGNORECASE,
)

# Priority #1: Multilingual STOP / Opt-Out detector (runs BEFORE human takeover!)
_OPT_OUT_RE = re.compile(
    r"(?:"
    r"\b(?:stop|unsubscribe|opt[\s\-]?out|do\s+not\s+(?:message|msg|text|contact)|"
    r"don'?t\s+(?:message|msg|text|contact)|dont\s+(?:message|msg|text|contact)|"
    r"stop\s+(?:messaging|texting|sending)|remove\s+me|"
    r"band\s+karo|mat\s+bhejo|bhejna\s+band|message\s+mat|msg\s+mat|sms\s+mat|whatsapp\s+mat|"
    r"niruthu|niruthungal|message\s+vendam|message\s+venam)\b"
    r"|नहीं\s+चाहिए\s+संदेश|संदेश\s+बंद|मैसेज\s+बंद|मैसेज\s+मत|बंद\s+करो|रोको|मत\s+भेजो"
    r"|நிறுத்து|நிறுத்துங்கள்|மெசேஜ்\s+வேண்டாம்|செய்தி\s+வேண்டாம்|அனுப்ப\s+வேண்டாம்"
    r")",
    re.IGNORECASE,
)

# Deterministic severe profanity / abuse detector (en, hinglish, hi, ta)
_ABUSE_RE = re.compile(
    r"(?:"
    r"\b(?:fuck|fucking|fucker|shit|bullshit|bastard|bitch|asshole|dickhead|motherfucker|"
    r"idiot|idiots|moron|scam|scammers|fraud|thief|thieves|bloody\s+hell|go\s+to\s+hell|"
    r"bc|mc|bhenchod|madarchod|chutiya|chutiye|harami|kamina|kamine|bakwas|gadha|ullu|bewakoof|"
    r"saala|saale|ghatiya|chor|lutere|nikamme|pagal|bekaar|bekar|dimaag\s+mat\s+khao|"
    r"loosu|poda|podi|thevidiya|oombu|naaye|muttaal)\b"
    r"|चूतिया|बहनचोद|मादरचोद|हरामी|कमीना|कमीने|बकवास|चोर|घटिया|गधा|बेकार|पागल"
    r"|முட்டாள்|நாயே|போடா|போடி|லூசு|பயனற்றவர்கள்"
    r")",
    re.IGNORECASE,
)

# Post-LLM No-Promise detector (with negation lookback window so polite refusals pass!)
_PROMISE_TERM_RE = re.compile(
    r"(?:"
    r"\b(?:discount|discounts|%\s*off|percent\s+off|cashback|refund|refunds|"
    r"free\s+delivery|waive|waiver|compensation|voucher|coupon)\b"
    r"|छूट|रिफंड|मुफ्त|कैशबैक|वापसी\s+राशि"
    r"|தள்ளுபடி|பணம்\s*திரும்ப|இலவச"
    r")",
    re.IGNORECASE,
)

_NEGATION_LOOKBACK_RE = re.compile(
    r"(?:"
    r"\b(?:no|not|cannot|can'?t|cant|unable|don'?t|do\s+not|never|won'?t|wont|"
    r"not\s+authorized|not\s+able|nahi|nahin)\b"
    r"|नहीं|नही|असमर्थ"
    r"|இல்லை|முடியாது|இயலாது"
    r")",
    re.IGNORECASE,
)

# Hindi, Hinglish, and Tamil use SOV word order where negation follows the noun
# (e.g. "हम छूट नहीं दे सकते" / "தள்ளுபடி வழங்க முடியாது").
_SOV_POST_NEGATION_RE = re.compile(
    r"(?:\b(?:nahi|nahin)\b|नहीं|नही|असमर्थ|இல்லை|முடியாது|இயலாது)",
    re.IGNORECASE,
)


def is_opt_out(text: str | None) -> bool:
    """Return True if customer message requests STOP / opt-out in en/hinglish/hi/ta."""
    if not text or not text.strip():
        return False
    cleaned = _HARMLESS_STOP_LANDMARK_RE.sub(" ", text)
    return bool(_OPT_OUT_RE.search(cleaned))


def is_abusive_text(text: str | None) -> bool:
    """Return True if customer message contains deterministic severe profanity or abuse."""
    if not text or not text.strip():
        return False
    return bool(_ABUSE_RE.search(text))


def violates_no_promise(reply_text: str | None, *, lookback_chars: int = 55) -> bool:
    """Return True if an outgoing bot reply promises a discount/refund/waiver without negation.

    Polite refusals like "I am unable to offer a discount or refund" (English pre-verbal)
    or "हम छूट नहीं दे सकते" / "தள்ளுபடி வழங்க முடியாது" (Hindi/Tamil SOV post-verbal) are allowed.
    """
    if not reply_text or not reply_text.strip():
        return False

    for match in _PROMISE_TERM_RE.finditer(reply_text):
        window_start = max(0, match.start() - lookback_chars)
        preceding = reply_text[window_start : match.start()]
        for sep in (".", "!", "?", "।", "\n"):
            sep_idx = preceding.rfind(sep)
            if sep_idx != -1:
                preceding = preceding[sep_idx + 1 :]
        if _NEGATION_LOOKBACK_RE.search(preceding):
            continue

        following = reply_text[match.end() : match.end() + 45]
        for sep in (".", "!", "?", "।", "\n"):
            sep_idx = following.find(sep)
            if sep_idx != -1:
                following = following[:sep_idx]
        if _SOV_POST_NEGATION_RE.search(following):
            continue

        return True
    return False
