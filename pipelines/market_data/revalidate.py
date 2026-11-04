"""Re-check open quarantined rows against the current calendar and validation rules.

Use after the rules or calendar change (e.g. an official special session was added). For each
open row, using the raw values exactly as the provider sent them:

- still invalid                       -> stays open; its reasons are updated
- now valid, a current bar exists     -> superseded (the stored bar is kept)
- now valid, no bar for that session  -> stored as a bar (revision 1) and marked released
- "session_in_progress" rows          -> never released (their values are intraday, not final);
                                         superseded once a final bar exists, else left open
- several valid rows for one session  -> left open as duplicate_session

Released bars keep the provider's original retrieval time and are attributed to a
``market_data.revalidate`` run. With ``dry_run`` all changes are rolled back.
"""

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import IngestionRun, Instrument, QuarantinedBar
from pipelines.market_data.calendar import TradingCalendar
from pipelines.market_data.providers.yfinance_provider import YFinanceProvider
from pipelines.market_data.store import (
    INTERVAL,
    OPEN,
    RELEASED,
    SUPERSEDED,
    current_bars,
    write_bar,
)
from pipelines.market_data.validation import validate_bars

PIPELINE = "market_data.revalidate"
IN_PROGRESS = "session_in_progress"
# How each source's prices are adjusted (stored on released bars).
PRICE_ADJUSTMENT = {YFinanceProvider.name: YFinanceProvider.price_adjustment}


@dataclass
class RevalidationReport:
    symbol: str
    checked: int = 0
    released: int = 0
    superseded: int = 0
    still_invalid: int = 0
    kept_in_progress: int = 0
    kept_duplicate: int = 0
    remaining_reasons: dict[str, int] = field(default_factory=dict)


@dataclass
class RevalidationSummary:
    run_id: int | None
    dry_run: bool
    instruments: list[RevalidationReport]

    def totals(self) -> dict[str, int]:
        keys = ("checked", "released", "superseded", "still_invalid", "kept_in_progress",
                "kept_duplicate")
        return {k: sum(getattr(r, k) for r in self.instruments) for k in keys}

    def to_dict(self) -> dict:
        return {"dry_run": self.dry_run, "totals": self.totals(),
                "instruments": [asdict(r) for r in self.instruments]}


def revalidate_quarantine(
    session_factory: sessionmaker[Session],
    *,
    calendar: TradingCalendar,
    symbols: list[str] | None = None,
    dry_run: bool = False,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> RevalidationSummary:
    now = clock()
    session = session_factory()
    try:
        run = IngestionRun(pipeline=PIPELINE, source="quarantine", status="running",
                           started_at=now, parameters={"symbols": symbols, "dry_run": dry_run})
        session.add(run)
        session.flush()

        query = (
            select(QuarantinedBar, Instrument.symbol)
            .join(Instrument, QuarantinedBar.instrument_id == Instrument.id)
            .where(QuarantinedBar.status == OPEN, QuarantinedBar.interval == INTERVAL)
            .order_by(QuarantinedBar.id)
        )
        if symbols:
            query = query.where(Instrument.symbol.in_(symbols))
        grouped: dict[tuple[int, str, str], list[QuarantinedBar]] = defaultdict(list)
        for row, symbol in session.execute(query):
            grouped[(row.instrument_id, symbol, row.source)].append(row)

        reports = [
            _revalidate_instrument(session, instrument_id, symbol, source, rows, calendar,
                                   run.id, now)
            for (instrument_id, symbol, source), rows in grouped.items()
        ]
        summary = RevalidationSummary(None if dry_run else run.id, dry_run, reports)

        if dry_run:
            session.rollback()
        else:
            run.status, run.finished_at, run.summary = "succeeded", clock(), summary.to_dict()
            session.commit()
        return summary
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def _revalidate_instrument(session, instrument_id, symbol, source, rows, calendar, run_id,
                           now) -> RevalidationReport:
    report = RevalidationReport(symbol=symbol, checked=len(rows))
    stored = current_bars(session, instrument_id, source)

    passing = []
    for row in rows:
        result = validate_bars(_frame(row), calendar=calendar, now=now)
        if result.rejected:
            row.reasons = list(result.rejected[0].reasons)
            report.still_invalid += 1
            continue
        bar = result.accepted[0]
        if bar.session_date in stored:
            _resolve(row, SUPERSEDED, run_id, now)
            report.superseded += 1
        elif IN_PROGRESS in row.reasons:
            report.kept_in_progress += 1
        else:
            passing.append((row, bar))

    per_date = Counter(bar.session_date for _, bar in passing)
    for row, bar in passing:
        if per_date[bar.session_date] > 1:
            row.reasons = ["duplicate_session"]
            report.kept_duplicate += 1
            continue
        write_bar(
            session,
            instrument_id=instrument_id,
            bar=bar,
            current=None,
            source=source,
            price_adjustment=PRICE_ADJUSTMENT[source],
            retrieved_at=row.source_retrieved_at,
            run_id=run_id,
            now=now,
        )
        _resolve(row, RELEASED, run_id, now)
        report.released += 1

    report.remaining_reasons = dict(Counter(
        reason for row in rows if row.status == OPEN for reason in row.reasons
    ))
    return report


def _frame(row: QuarantinedBar) -> pd.DataFrame:
    """Rebuild the provider row exactly as received (timestamp string and raw values)."""
    values = row.raw_values or {}
    return pd.DataFrame([{
        # The original string; validation parses it (and flags it if it cannot).
        "timestamp": row.raw_timestamp,
        **{k: values.get(k) for k in ("open", "high", "low", "close", "volume")},
    }])


def _resolve(row: QuarantinedBar, status: str, run_id: int, now: datetime) -> None:
    row.status, row.resolved_at, row.resolved_by_run_id = status, now, run_id
