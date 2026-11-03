"""NSE trading calendar: weekends plus official holiday lists, year by year.

A year is "covered" only when ``config/nse_trading_calendar.toml`` lists it with an official
source. For years that are not covered the calendar only knows that weekends are closed; callers
must treat weekday sessions in those years as unknown rather than expected.
"""

import tomllib
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from app.core.config import REPO_ROOT

DEFAULT_CALENDAR_PATH = REPO_ROOT / "config" / "nse_trading_calendar.toml"


class CalendarError(ValueError):
    """The calendar file is missing or malformed."""


@dataclass(frozen=True)
class YearCalendar:
    source: str
    holidays: dict[date, str] = field(default_factory=dict)
    special_sessions: dict[date, str] = field(default_factory=dict)


@dataclass(frozen=True)
class TradingCalendar:
    years: dict[int, YearCalendar] = field(default_factory=dict)

    def is_covered(self, year: int) -> bool:
        return year in self.years

    def is_session(self, day: date) -> bool | None:
        """True/False when known; None for a weekday in a year without an official list."""
        year = self.years.get(day.year)
        if year is not None:
            if day in year.special_sessions:
                return True
            if day in year.holidays:
                return False
        if day.weekday() >= 5:
            return False
        return True if year is not None else None

    def non_session_reason(self, day: date) -> str | None:
        """Reason code if ``day`` is known not to be a session, else None."""
        if self.is_session(day) is not False:
            return None
        year = self.years.get(day.year)
        if year is not None and day in year.holidays:
            return "exchange_holiday"
        return "weekend"

    def sessions(self, start: date, end: date) -> list[date]:
        """Known sessions in [start, end] for covered years only."""
        return [d for d in _days(start, end) if self.is_covered(d.year) and self.is_session(d)]

    def likely_sessions(self, start: date, end: date) -> list[date]:
        """Known sessions, plus weekdays in uncovered years (which may include holidays)."""
        return [d for d in _days(start, end) if self.is_session(d) is not False]

    def uncovered_years(self, start: date, end: date) -> list[int]:
        return [y for y in range(start.year, end.year + 1) if not self.is_covered(y)]


def load_calendar(path: Path = DEFAULT_CALENDAR_PATH) -> TradingCalendar:
    try:
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CalendarError(f"Calendar file not found: {path}") from None
    except tomllib.TOMLDecodeError as exc:
        raise CalendarError(f"Calendar file is not valid TOML: {exc}") from None

    years: dict[int, YearCalendar] = {}
    for key, entry in raw.get("years", {}).items():
        year = int(key)
        if not entry.get("source"):
            raise CalendarError(f"Calendar year {year} has no source")
        holidays = _dated(entry.get("holidays", []), year, "holidays")
        specials = _dated(entry.get("special_sessions", []), year, "special_sessions")
        years[year] = YearCalendar(entry["source"], holidays, specials)
    return TradingCalendar(years)


def _dated(items: list[dict], year: int, label: str) -> dict[date, str]:
    out: dict[date, str] = {}
    for item in items:
        day = item.get("date")
        if not isinstance(day, date) or day.year != year:
            raise CalendarError(f"{label} in {year}: bad date {day!r}")
        out[day] = item.get("name", "")
    return out


def _days(start: date, end: date):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)
