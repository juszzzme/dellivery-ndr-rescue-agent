"""IST-only (`Asia/Kolkata`) date math, Sunday exclusion, and relative date/slot parser."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

SlotName = Literal["morning", "afternoon", "evening"]
DateInvalidReason = Literal["ok", "past_date", "beyond_window", "sunday_not_allowed"]

_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")

# Check multi-word "day after tomorrow" / "நாளை மறுநாள்" BEFORE single-word "tomorrow" / "நாளை"!
_DAY_AFTER_RE = re.compile(
    r"(?:\b(?:day\s+after\s+tomorrow|day\s+after|parso|parson|naalai\s+marunaal|nalai\s+marunal)\b"
    r"|परसों|நாளை\s+மறுநாள்)",
    re.IGNORECASE,
)
_TOMORROW_RE = re.compile(
    r"(?:\b(?:tomorrow|tmrw|tomorow|kal|naalai|nalai)\b|कल|நாளை)",
    re.IGNORECASE,
)
_TODAY_RE = re.compile(
    r"(?:\b(?:today|aaj|inru|inniku)\b|आज|இன்று)",
    re.IGNORECASE,
)
_THREE_DAYS_RE = re.compile(
    r"(?:\b(?:in\s+3\s+days|3\s+days\s+later|after\s+3\s+days)\b|तीन\s+दिन|3\s+நாட்கள்)",
    re.IGNORECASE,
)

_WEEKDAY_MAP: dict[str, int] = {
    "monday": 0,
    "mon": 0,
    "somwar": 0,
    "somvar": 0,
    "सोमवार": 0,
    "திங்கள்": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "mangalwar": 1,
    "mangalvar": 1,
    "मंगलवार": 1,
    "செவ்வாய்": 1,
    "wednesday": 2,
    "wed": 2,
    "budhwar": 2,
    "budhvar": 2,
    "बुधवार": 2,
    "புதன்": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "guruwar": 3,
    "guruvar": 3,
    "गुरुवार": 3,
    "வியாழன்": 3,
    "friday": 4,
    "fri": 4,
    "shukrawar": 4,
    "shukravar": 4,
    "शुक्रवार": 4,
    "வெள்ளி": 4,
    "saturday": 5,
    "sat": 5,
    "shaniwar": 5,
    "shanivar": 5,
    "शनिवार": 5,
    "சனி": 5,
    "sunday": 6,
    "sun": 6,
    "raviwar": 6,
    "ravivar": 6,
    "रविवार": 6,
    "ஞாயிறு": 6,
}
_WEEKDAY_RE = re.compile(
    r"(?:(?<!\w)(?:"
    + "|".join(re.escape(k) for k in sorted(_WEEKDAY_MAP, key=len, reverse=True))
    + r")(?!\w))",
    re.IGNORECASE,
)

_MORNING_RE = re.compile(
    r"(?:\b(?:morning|subah|savere|kaalai|kalai)\b|सुबह|सवेरे|காலை)",
    re.IGNORECASE,
)
_AFTERNOON_RE = re.compile(
    r"(?:\b(?:afternoon|noon|dopahar|madhiyam|mathiyam)\b|दोपहर|மதியம்)",
    re.IGNORECASE,
)
_EVENING_RE = re.compile(
    r"(?:\b(?:evening|shaam|sham|maalai|malai)\b|शाम|மாலை)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DateValidationResult:
    """Result of validating a candidate reattempt date against IST + Sunday rules."""

    is_valid: bool
    reason: DateInvalidReason
    suggested_date: date


@dataclass(frozen=True)
class RelativeDateSlot:
    """Deterministic extraction of relative date/offset and delivery slot."""

    date_offset: int | None
    resolved_date: date | None
    slot: SlotName | None


def today_ist(now: datetime | None = None) -> date:
    """Return today's date in `Asia/Kolkata` (IST). Never uses naive local or UTC `date.today()`."""
    if now is None:
        return datetime.now(IST).date()
    if now.tzinfo is None:
        return now.replace(tzinfo=IST).date()
    return now.astimezone(IST).date()


def valid_reattempt_dates(today: date | None = None) -> list[date]:
    """Return valid reattempt dates in `[today .. today + 3]` excluding Sundays (`weekday() == 6`).

    Example: on Sunday `2026-12-27`, returns `[2026-12-28, 2026-12-29, 2026-12-30]`.
    """
    base = today if today is not None else today_ist()
    return [
        candidate
        for offset in range(4)
        if (candidate := base + timedelta(days=offset)).weekday() != 6
    ]


def validate_reattempt_date(
    target_date: date,
    today: date | None = None,
) -> DateValidationResult:
    """Validate `target_date` against `[today .. today + 3]` (IST) and non-Sunday rules."""
    base = today if today is not None else today_ist()
    valid_dates = valid_reattempt_dates(base)
    max_date = base + timedelta(days=3)

    if target_date < base:
        return DateValidationResult(
            is_valid=False,
            reason="past_date",
            suggested_date=valid_dates[0],
        )

    if target_date > max_date:
        return DateValidationResult(
            is_valid=False,
            reason="beyond_window",
            suggested_date=valid_dates[-1],
        )

    if target_date.weekday() == 6:
        next_after = next((d for d in valid_dates if d > target_date), valid_dates[-1])
        return DateValidationResult(
            is_valid=False,
            reason="sunday_not_allowed",
            suggested_date=next_after,
        )

    return DateValidationResult(
        is_valid=True,
        reason="ok",
        suggested_date=target_date,
    )


def parse_relative_date_and_slot(
    text: str | None,
    today: date | None = None,
) -> RelativeDateSlot:
    """Deterministically parse multilingual relative dates (`aaj/kal/parso`, `hi`, `ta`) & slots."""
    if not text or not text.strip():
        return RelativeDateSlot(date_offset=None, resolved_date=None, slot=None)

    base = today if today is not None else today_ist()
    date_offset: int | None = None
    resolved_date: date | None = None

    # 1. Explicit ISO date (YYYY-MM-DD)
    iso_match = _ISO_DATE_RE.search(text)
    if iso_match:
        try:
            resolved_date = date.fromisoformat(iso_match.group(1))
            date_offset = (resolved_date - base).days
        except ValueError:
            resolved_date = None

    # 2. Multilingual relative words (check day-after-tomorrow BEFORE tomorrow!)
    if resolved_date is None:
        if _DAY_AFTER_RE.search(text):
            date_offset = 2
            resolved_date = base + timedelta(days=2)
        elif _TOMORROW_RE.search(text):
            date_offset = 1
            resolved_date = base + timedelta(days=1)
        elif _TODAY_RE.search(text):
            date_offset = 0
            resolved_date = base
        elif _THREE_DAYS_RE.search(text):
            date_offset = 3
            resolved_date = base + timedelta(days=3)

    # 3. Weekday name (nearest upcoming occurrence in [today .. today + 6])
    if resolved_date is None:
        wd_match = _WEEKDAY_RE.search(text)
        if wd_match:
            target_wd = _WEEKDAY_MAP[wd_match.group(0).lower()]
            delta = (target_wd - base.weekday()) % 7
            date_offset = delta
            resolved_date = base + timedelta(days=delta)

    # 4. Delivery slot
    slot: SlotName | None = None
    if _MORNING_RE.search(text):
        slot = "morning"
    elif _AFTERNOON_RE.search(text):
        slot = "afternoon"
    elif _EVENING_RE.search(text):
        slot = "evening"

    return RelativeDateSlot(
        date_offset=date_offset,
        resolved_date=resolved_date,
        slot=slot,
    )
