"""Read-only access to stored daily bars for research.

Only current, validated bars are used. Nothing dated on or after the test-period start is
returned: callers pass ``before`` and it may not be later than ``test_start``.
"""

import hashlib
from dataclasses import dataclass
from datetime import date

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import IngestionRun, Instrument, MarketBar
from pipelines.market_data.calendar import TradingCalendar
from pipelines.market_data.validation import consensus_sessions


class HeldOutPeriodError(ValueError):
    """Raised when research code asks for data from the held-out test period."""


@dataclass(frozen=True)
class DevelopmentData:
    bars: pd.DataFrame  # symbol, session_date, open, high, low, close, volume
    grid: list[date]  # exchange sessions (calendar + consensus), all < before
    before: date
    fingerprint: str  # SHA-256 of (symbol, date, close) for the bars used
    latest_ingestion_run: int | None


def load_development_data(
    session_factory: sessionmaker[Session],
    *,
    symbols: list[str],
    calendar: TradingCalendar,
    before: date,
    test_start: date,
    source: str = "yfinance",
) -> DevelopmentData:
    if before > test_start:
        raise HeldOutPeriodError(
            f"Refusing to load data from {test_start} onward (held-out test period)"
        )
    with session_factory() as session:
        rows = session.execute(
            select(Instrument.symbol, MarketBar.session_date, MarketBar.open, MarketBar.high,
                   MarketBar.low, MarketBar.close, MarketBar.volume)
            .join(MarketBar, MarketBar.instrument_id == Instrument.id)
            .where(MarketBar.is_current.is_(True), MarketBar.source == source,
                   MarketBar.interval == "1d", MarketBar.session_date < before)
            .order_by(Instrument.symbol, MarketBar.session_date)
        ).all()
        latest_run = session.scalar(select(func.max(IngestionRun.id)))

    all_bars = pd.DataFrame(rows, columns=["symbol", "session_date", "open", "high", "low",
                                           "close", "volume"])
    for col in ("open", "high", "low", "close"):
        all_bars[col] = all_bars[col].astype(float)

    grid = session_grid(all_bars, calendar, before)
    bars = all_bars[all_bars["symbol"].isin(symbols)].reset_index(drop=True)
    missing = sorted(set(symbols) - set(bars["symbol"]))
    if missing:
        raise ValueError(f"No stored bars for: {', '.join(missing)}")
    return DevelopmentData(bars, grid, before, _fingerprint(bars), latest_run)


def session_grid(all_bars: pd.DataFrame, calendar: TradingCalendar, before: date) -> list[date]:
    """Exchange sessions: the official calendar where a year is covered, otherwise the
    consensus of all stored instruments (see pipelines.market_data.validation)."""
    presence = {s: set(g["session_date"]) for s, g in all_bars.groupby("symbol")}
    consensus = consensus_sessions(presence)
    if all_bars.empty:
        return []
    start = all_bars["session_date"].min()
    official = set(calendar.sessions(start, before))
    days = {d for d in consensus.sessions if not calendar.is_covered(d.year)} | official
    return sorted(d for d in days if d < before)


def _fingerprint(bars: pd.DataFrame) -> str:
    digest = hashlib.sha256()
    for symbol, day, close in bars[["symbol", "session_date", "close"]].itertuples(index=False):
        digest.update(f"{symbol}|{day}|{close:.4f}\n".encode())
    return digest.hexdigest()
