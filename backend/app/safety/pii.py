"""3-layer PII boundary, Indian premise tokenization, local address parser & log filter."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass

# --- Layer 1 & 2: Secret & Phone Redaction Patterns ---
_BEARER_RE = re.compile(r"(Bearer\s+)[^\s\"',;]+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"\b(?:tms|sk|pk|re)_[A-Za-z0-9_\-]{6,}\b|\bAIza[A-Za-z0-9_\-]{16,}\b")
_QUERY_KEY_RE = re.compile(r"([?&](?:api_?key|key|token)=)[^&\s]+", re.IGNORECASE)
_IN_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{9}(?!\d)")

# --- Layer 2: Expanded Indian Premise/Unit Reversible Tokenizer ---
# Matches residential, student (PG/hostel), and commercial (office/shop/gate) unit identifiers
# while avoiding false positives on bare words like "PG near..." or "Gate Road".
_UNIT_PATTERN = re.compile(
    r"\b(?:"
    r"(?:flat|apt|apartment|house|h\.?\s*no\.?|house\s*no\.?|plot|door(?:\s*no\.?)?|"
    r"room(?:\s*no\.?)?|hostel(?:\s*(?:block|no\.?))?|pg(?:\s*no\.?)?|"
    r"floor|cabin(?:\s*no\.?)?|desk(?:\s*no\.?)?|shop(?:\s*no\.?)?|"
    r"gate(?:\s*no\.?)?|quarter(?:\s*no\.?)?|survey\s*no\.?)"
    r"\s*#?:?\s*\d+[A-Za-z0-9\-/]*"
    r"|"
    r"(?:block|wing|tower|hostel\s*block)\s*#?:?\s*(?:[A-Za-z]\b|\d+[A-Za-z0-9\-/]*)"
    r")\b",
    re.IGNORECASE,
)

# --- Layer 3: Prompt Injection Sanitizer ---
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INJECTION_RE = re.compile(
    r"(?:"
    r"ignore\s+(?:all\s+)?(?:previous|above|prior)\s+(?:instructions?|prompts?|rules?)"
    r"|disregard\s+(?:all\s+)?(?:previous|above|prior)\s+(?:instructions?|prompts?)"
    r"|forget\s+(?:all\s+)?(?:previous|above|prior)\s+(?:instructions?|rules?)"
    r"|(?:^|\s)(?:system|assistant|developer|tool)\s*:"
    r"|<\|[^|]{1,40}\|>"
    r"|```[\s\S]*?```"
    r")",
    re.IGNORECASE,
)

# --- Local Deterministic Address Fast-Path Patterns ---
_CONFLICTING_INTENT_RE = re.compile(
    r"\b(?:"
    r"stop|unsubscribe|opt[\s\-]?out|cancel|rto|prepaid|online\s+pay|upi|"
    r"discount|refund|cashback|free\s+delivery|waive|waiver|"
    r"kal|parso|aaj|tomorrow|today|morning|afternoon|evening|subah|shaam|dopahar|"
    r"naalai|maalai|kaalai"
    r")\b",
    re.IGNORECASE,
)
_PINCODE_5_TO_7_RE = re.compile(r"(?<!\d)(\d{5,7})(?!\d)")
_LEADING_ADDR_PREFIX_RE = re.compile(
    r"^(?:"
    r"(?:the\s+)?(?:my\s+)?(?:new\s+|correct(?:ed)?\s+)?address\s*(?:is|hai|:|-)?\s*"
    r"|(?:the\s+)?address\s+(?:is\s+wrong|galat\s+hai)[.,!\s]*(?:it\s+is\s+|new\s+address\s*(?:is|:)?\s*)?"
    r"|house\s*(?:no\.?|number)\s+(?:is\s+)?missing[.,!\s]*(?:full\s+address\s*:?\s*)?"
    r"|ghar\s+ka\s+number\s+missing\s+tha[.,!\s]*"
    r"|it\s+is\s+"
    r"|please\s+(?:deliver|send)\s+(?:to|at)\s+"
    r"|mera\s+(?:naya\s+)?address\s*(?:hai|:)?\s*"
    r"|मेरा\s+(?:नया\s+)?पता\s*(?:है|:)?\s*"
    r"|पता\s+गलत\s+है[।.,!\s]*"
    r"|என்\s+(?:புதிய\s+)?முகவரி\s*:?\s*"
    r"|முகவரி\s+தவறு[.,!\s]*"
    r")+",
    re.IGNORECASE,
)
_LANDMARK_PREFIX_RE = re.compile(
    r"(?:,|\s+)(?:near|opposite|opp\.?|beside|behind|next\s+to|landmark\s*:?)\s+(.+)$",
    re.IGNORECASE,
)
_LANDMARK_POSTFIX_RE = re.compile(
    r"^(.*?)(?:,|\s+)([^,]{2,60}?)\s+(?:ke\s+paas|ke\s+samne|ke\s+peeche|paas|के\s+पास|के\s+सामने|பக்கத்தில்|அருகில்|எதிரில்|pakkathula)(?=\s|$|[.,।])",
    re.IGNORECASE,
)
_PIN_LABEL_RE = re.compile(
    r"(?:,|\s)*(?:pin\s*code|pincode|pin|पिनकोड|पिन|பின்கோடு)?\s*[:\-]?\s*(?<!\d)[1-9]\d{5}(?!\d)\s*[.,]*",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LocalAddressParse:
    """Result of local deterministic address extraction (0% LLM PII, ₹0 cost)."""

    line1: str
    landmark: str
    pincode: str


def _normalize_phone_digits(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 12 and digits.startswith("91"):
        return digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        return digits[1:]
    return digits


def mask_phone(phone: str) -> str:
    """Return masked phone for Ops Console / logs (e.g. `9167021521` -> `9167****21`)."""
    digits = _normalize_phone_digits(phone)
    if len(digits) < 6:
        return "****"
    return f"{digits[:4]}****{digits[-2:]}"


def hash_phone(phone: str) -> str:
    """Return deterministic SHA-256 hash of normalized phone for `opt_outs` / `conversations`."""
    normalized = _normalize_phone_digits(phone)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def first_name_only(full_name: str | None) -> str:
    """Extract sanitized first name only so customer surnames never enter LLM prompts."""
    if not full_name:
        return "Customer"
    cleaned = sanitize_untrusted_field(full_name, max_len=60)
    parts = [p for p in cleaned.split() if p]
    return parts[0] if parts else "Customer"


def scrub_text_pii(text: str) -> str:
    """Scrub 10-digit Indian phone numbers, Bearer tokens, and API keys from any text."""
    if not text:
        return ""
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", text)
    cleaned = _QUERY_KEY_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _API_KEY_RE.sub("[KEY_REDACTED]", cleaned)
    cleaned = _IN_PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    return cleaned


def sanitize_untrusted_field(text: str | None, *, max_len: int = 120) -> str:
    """Sanitize untrusted TMS fields (`courier_remark`, `customer_first_name`) against injection."""
    if not text:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub(" ", text)
    cleaned = scrub_text_pii(cleaned)
    cleaned = _INJECTION_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip()
    return cleaned


def tokenize_units(
    text: str,
    existing_tokens: dict[str, str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Reversibly tokenize Indian flat/house/room/hostel/PG/office/shop numbers pre-LLM.

    Example:
        "Room 204, Boys Hostel 3, VIT Vellore"
        -> ("[UNIT_1], [UNIT_2], VIT Vellore", {"[UNIT_1]": "Room 204", "[UNIT_2]": "Hostel 3"})
    """
    tokens: dict[str, str] = dict(existing_tokens or {})
    reverse_lookup = {val.lower(): key for key, val in tokens.items()}
    next_idx = len(tokens) + 1

    def _replace(match: re.Match[str]) -> str:
        nonlocal next_idx
        raw = match.group(0)
        key = reverse_lookup.get(raw.lower())
        if key is None:
            key = f"[UNIT_{next_idx}]"
            while key in tokens:
                next_idx += 1
                key = f"[UNIT_{next_idx}]"
            tokens[key] = raw
            reverse_lookup[raw.lower()] = key
            next_idx += 1
        return key

    tokenized = _UNIT_PATTERN.sub(_replace, text)
    return tokenized, tokens


def detokenize_units(text: str, tokens: dict[str, str] | None) -> str:
    """Restore `[UNIT_n]` tokens locally at confirmation echo and TMS write commit."""
    if not text or not tokens:
        return text
    restored = text
    for placeholder, original in tokens.items():
        restored = restored.replace(placeholder, original)
    return restored


def try_parse_address_locally(text: str) -> LocalAddressParse | None:
    """Fast-path deterministic parser for clean address turns (0% LLM PII, ₹0 cost).

    Triggers ONLY when the message contains:
      - No conflicting intent keywords (cancel/rto/prepaid/discount/slot/stop)
      - Exactly one valid 6-digit Indian pincode (5/7-digit typos return None so FSM handles them)
      - A clear multilingual landmark cue (`near`, `opposite`, `ke paas`, `के पास`, `பக்கத்தில்`, etc.)
      - Both a non-trivial `line1` (>= 5 non-space chars) and `landmark` (>= 2 chars).
    """
    if not text or not text.strip():
        return None
    scrubbed = scrub_text_pii(text).strip()
    if _CONFLICTING_INTENT_RE.search(scrubbed):
        return None

    pin_candidates = _PINCODE_5_TO_7_RE.findall(scrubbed)
    if len(pin_candidates) != 1 or len(pin_candidates[0]) != 6 or pin_candidates[0].startswith("0"):
        return None
    pincode = pin_candidates[0]

    # Remove the pincode clause so line1/landmark splitting is clean
    without_pin = _PIN_LABEL_RE.sub("", scrubbed).strip(" ,.-")
    without_pin = _LEADING_ADDR_PREFIX_RE.sub("", without_pin).strip(" ,.-")
    if not without_pin:
        return None

    line1 = ""
    landmark = ""

    # Case 1: English prefix cue ("..., near SBI ATM")
    m_pre = _LANDMARK_PREFIX_RE.search(without_pin)
    if m_pre:
        line1 = without_pin[: m_pre.start()].strip(" ,.-")
        landmark = m_pre.group(1).strip(" ,.-")
    else:
        # Case 2: Hindi / Hinglish / Tamil postfix cue ("..., Reliance Fresh ke paas")
        m_post = _LANDMARK_POSTFIX_RE.search(without_pin)
        if m_post:
            line1 = m_post.group(1).strip(" ,.-")
            landmark = m_post.group(2).strip(" ,.-")

    if not line1 or not landmark:
        return None
    if len(re.sub(r"\s+", "", line1)) < 5 or len(re.sub(r"\s+", "", landmark)) < 2:
        return None

    return LocalAddressParse(line1=line1, landmark=landmark, pincode=pincode)


class PIIScrubbingLogFilter(logging.Filter):
    """Global Python logging filter ensuring zero phones/Bearer tokens/API keys reach logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub_text_pii(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: scrub_text_pii(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    scrub_text_pii(arg) if isinstance(arg, str) else arg for arg in record.args
                )
        if isinstance(record.exc_text, str):
            record.exc_text = scrub_text_pii(record.exc_text)
        return True


def install_pii_log_filter() -> PIIScrubbingLogFilter:
    """Idempotently attach `PIIScrubbingLogFilter` to root logger and all its handlers."""
    root = logging.getLogger()
    existing = next((f for f in root.filters if isinstance(f, PIIScrubbingLogFilter)), None)
    if existing is None:
        existing = PIIScrubbingLogFilter()
        root.addFilter(existing)
    for handler in root.handlers:
        if not any(isinstance(f, PIIScrubbingLogFilter) for f in handler.filters):
            handler.addFilter(existing)
    return existing
