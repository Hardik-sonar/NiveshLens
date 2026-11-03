"""Validation of daily bars. Pure functions: no database, no network.

Invalid rows are never dropped or corrected here. ``validate_bars`` splits the input into
accepted rows and rejected rows, each rejected row carrying every reason code that applies,
so the caller can quarantine and report them.
"""

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import ROUND_HALF_EVEN, Decimal
from zoneinfo import ZoneInfo

import pandas as pd

from pipelines.market_data.calendar import TradingCalendar

IST = ZoneInfo("Asia/Kolkata")
PRICE_PLACES = Decimal("0.0001")
# Yahoo's end-of-day bar is treated as final only after this local time on the session day.
DEFAULT_FINAL_AFTER = time(18, 0)

REASONS: dict[str, str] = {
    "bad_timestamp": "Timestamp is missing or cannot be parsed",
    "timestamp_missing_timezone": "Timestamp has no timezone, so the session date is ambiguous",
    "timestamp_not_session_start": "Daily bar timestamp is not 00:00 Asia/Kolkata",
    "missing_price": "Open, high, low or close is missing",
    "non_positive_price": "A price is zero or negative",
    "high_below_low": "High is below low",
    "open_outside_range": "Open is outside the low-high range",
    "close_outside_range": "Close is outside the low-high range",
    "no_trades_placeholder": (
        "Open = high = low = close with zero or missing volume: a provider filler row for a day "
        "without trading (e.g. an exchange holiday), not a real price"
    ),
    "negative_volume": "Volume is negative",
    "non_integer_volume": "Volume is not a whole number",
    "duplicate_session": "More than one bar for the same session date",
    "weekend_session": "Bar dated on a Saturday or Sunday",
    "holiday_session": "Bar dated on an official exchange holiday",
    "future_session": "Session date is after today (Asia/Kolkata)",
    "session_in_progress": "Today's session is not final yet",
}


@dataclass(frozen=True)
class CleanBar:
    session_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int | None
    raw_timestamp: str


@dataclass(frozen=True)
class RejectedBar:
    session_date: date | None
    raw_timestamp: str | None
    raw_values: dict[str, object]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ValidationResult:
    accepted: list[CleanBar]
    rejected: list[RejectedBar]

    def reason_counts(self) -> dict[str, int]:
        return dict(Counter(r for bar in self.rejected for r in bar.reasons))


@dataclass(frozen=True)
class Freshness:
    latest_session: date | None
    expected_latest_session: date
    sessions_behind: int | None
    is_stale: bool
    calendar_known: bool  # False when the check relied on weekdays in an uncovered year


def to_price(value: float) -> Decimal:
    return Decimal(repr(float(value))).quantize(PRICE_PLACES, rounding=ROUND_HALF_EVEN)


def validate_bars(
    bars: pd.DataFrame,
    *,
    calendar: TradingCalendar,
    now: datetime,
    final_after: time = DEFAULT_FINAL_AFTER,
) -> ValidationResult:
    """Check every row of a provider frame (timestamp, open, high, low, close, volume)."""
    now_ist = now.astimezone(IST)
    today = now_ist.date()

    parsed: list[tuple[date | None, str | None, list[str], dict[str, object]]] = []
    for row in bars.itertuples(index=False):
        reasons: list[str] = []
        session_date, raw_ts = _session_date(row.timestamp, reasons)
        raw_values = {k: _jsonable(getattr(row, k)) for k in ("open", "high", "low", "close",
                                                              "volume")}
        _check_prices(row, reasons)
        _check_volume(row.volume, reasons)
        if _is_placeholder(row):
            reasons.append("no_trades_placeholder")
        if session_date is not None:
            if session_date > today:
                reasons.append("future_session")
            elif session_date == today and now_ist.time() < final_after:
                reasons.append("session_in_progress")
            not_session = calendar.non_session_reason(session_date)
            if not_session == "weekend":
                reasons.append("weekend_session")
            elif not_session == "exchange_holiday":
                reasons.append("holiday_session")
        parsed.append((session_date, raw_ts, reasons, raw_values))

    counts = Counter(d for d, _, _, _ in parsed if d is not None)
    for session_date, _, reasons, _ in parsed:
        if session_date is not None and counts[session_date] > 1:
            reasons.append("duplicate_session")

    accepted: list[CleanBar] = []
    rejected: list[RejectedBar] = []
    for (session_date, raw_ts, reasons, raw_values), row in zip(
        parsed, bars.itertuples(index=False), strict=True
    ):
        if reasons:
            rejected.append(RejectedBar(session_date, raw_ts, raw_values, tuple(reasons)))
            continue
        volume = None if _is_missing(row.volume) else int(row.volume)
        accepted.append(
            CleanBar(
                session_date=session_date,  # type: ignore[arg-type]  (no reasons => parsed)
                open=to_price(row.open),
                high=to_price(row.high),
                low=to_price(row.low),
                close=to_price(row.close),
                volume=volume,
                raw_timestamp=raw_ts or "",
            )
        )
    return ValidationResult(accepted, rejected)


@dataclass(frozen=True)
class Consensus:
    """Sessions inferred from many instruments: a date is a session when at least ``min_share``
    of the instruments trading at the time (between their first and last bar) have a valid bar.
    Dates with fewer than ``min_instruments`` such instruments are not checkable."""

    sessions: frozenset[date]
    spans: tuple[tuple[date, date], ...]
    min_instruments: int
    bar_counts: dict[date, int] = field(default_factory=dict)

    def active_count(self, day: date) -> int:
        return sum(first <= day <= last for first, last in self.spans)

    def is_checkable(self, day: date) -> bool:
        return self.active_count(day) >= self.min_instruments


def consensus_sessions(
    presence: dict[str, set[date]], *, min_share: float = 2 / 3, min_instruments: int = 3
) -> Consensus:
    spans = tuple((min(d), max(d)) for d in presence.values() if d)
    counts = Counter(day for days in presence.values() for day in days)
    probe = Consensus(frozenset(), spans, min_instruments)
    sessions = frozenset(
        day for day, n in counts.items()
        if probe.is_checkable(day) and n >= min_share * probe.active_count(day)
    )
    return Consensus(sessions, spans, min_instruments, dict(counts))


def find_missing_sessions(present: Iterable[date], expected: Iterable[date]) -> list[date]:
    """Expected sessions with no bar, in date order."""
    have = set(present)
    return sorted(d for d in set(expected) if d not in have)


def check_freshness(
    latest_session: date | None,
    *,
    calendar: TradingCalendar,
    now: datetime,
    max_sessions_behind: int = 0,
    final_after: time = DEFAULT_FINAL_AFTER,
) -> Freshness:
    """Compare the latest stored session with the latest session that should be available."""
    now_ist = now.astimezone(IST)
    expected = _expected_latest_session(calendar, now_ist, final_after)
    if latest_session is None:
        return Freshness(None, expected, None, True, calendar.is_covered(expected.year))
    first_year = min(latest_session, expected).year
    calendar_known = not calendar.uncovered_years(date(first_year, 1, 1), expected)
    behind = 0
    if latest_session < expected:
        window = calendar.likely_sessions(latest_session, expected)
        behind = len([d for d in window if d > latest_session])
    return Freshness(
        latest_session, expected, behind, behind > max_sessions_behind, calendar_known
    )


def _expected_latest_session(
    calendar: TradingCalendar, now_ist: datetime, final_after: time
) -> date:
    day = now_ist.date()
    if now_ist.time() < final_after:
        day = date.fromordinal(day.toordinal() - 1)
    while calendar.is_session(day) is False:
        day = date.fromordinal(day.toordinal() - 1)
    return day


def _session_date(value: object, reasons: list[str]) -> tuple[date | None, str | None]:
    if value is None or (isinstance(value, float) and math.isnan(value)) or value is pd.NaT:
        reasons.append("bad_timestamp")
        return None, None
    raw = str(value)
    try:
        ts = pd.Timestamp(value)
    except (TypeError, ValueError):
        reasons.append("bad_timestamp")
        return None, raw
    if ts is pd.NaT:
        reasons.append("bad_timestamp")
        return None, raw
    if ts.tzinfo is None:
        reasons.append("timestamp_missing_timezone")
        return None, raw
    local = ts.tz_convert(IST)
    if local.time() != time(0, 0):
        reasons.append("timestamp_not_session_start")
    return local.date(), raw


def _check_prices(row: object, reasons: list[str]) -> None:
    values = {n: _finite_or_none(getattr(row, n)) for n in ("open", "high", "low", "close")}
    if any(v is None for v in values.values()):
        reasons.append("missing_price")
    present = {k: to_price(v) for k, v in values.items() if v is not None}
    if any(v <= 0 for v in present.values()):
        reasons.append("non_positive_price")
    high, low = present.get("high"), present.get("low")
    if high is None or low is None:
        return
    if high < low:
        reasons.append("high_below_low")
        return  # range checks are meaningless with an inverted range
    for name, code in (("open", "open_outside_range"), ("close", "close_outside_range")):
        value = present.get(name)
        if value is not None and not (low <= value <= high):
            reasons.append(code)


def _is_placeholder(row: object) -> bool:
    prices = [_finite_or_none(getattr(row, n)) for n in ("open", "high", "low", "close")]
    if any(p is None or p <= 0 for p in prices):
        return False  # already reported as missing or non-positive
    if len({to_price(p) for p in prices}) != 1:
        return False
    volume = _finite_or_none(row.volume)
    return volume is None or volume == 0


def _check_volume(value: object, reasons: list[str]) -> None:
    if _is_missing(value):
        return  # stored as NULL; index volumes are often absent or zero
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        reasons.append("non_integer_volume")
        return
    if number < 0:
        reasons.append("negative_volume")
    elif not number.is_integer():
        reasons.append("non_integer_volume")


def _finite_or_none(value: object) -> float | None:
    """A finite float, or None for missing, non-numeric or infinite values."""
    if _is_missing(value):
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _is_missing(value: object) -> bool:
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _jsonable(value: object) -> object:
    if _is_missing(value):
        return None
    if isinstance(value, (int, float, str, bool)):
        return value
    try:
        return float(value)  # numpy scalars
    except (TypeError, ValueError):
        return str(value)
