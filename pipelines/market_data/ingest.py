"""Daily bar ingestion: fetch -> raw snapshot -> validate -> store (append-only) -> report.

Re-running is idempotent. For each accepted bar:
- no current row for that session  -> insert revision 1
- current row with the same values -> leave it (counted as unchanged)
- current row with different values -> mark it not current, insert revision n+1
Bars are never deleted or updated in place (only the ``is_current`` flag changes).
Rejected rows are quarantined once and counted as "seen" on later runs (see ``store.py``).
"""

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import IngestionRun, Instrument, MarketBar
from pipelines.market_data.calendar import TradingCalendar
from pipelines.market_data.providers.base import (
    MarketDataProvider,
    ProviderError,
    fetch_with_retries,
)
from pipelines.market_data.snapshots import SnapshotStore
from pipelines.market_data.store import (
    INTERVAL,
    current_bars,
    record_quarantine,
    retract_if_same,
    supersede_quarantine,
    write_bar,
)
from pipelines.market_data.universe import UniverseInstrument
from pipelines.market_data.validation import (
    Consensus,
    ValidationResult,
    check_freshness,
    consensus_sessions,
    find_missing_sessions,
    validate_bars,
)

logger = logging.getLogger(__name__)

PIPELINE = "market_data.daily"
# In years without an official calendar, a date counts as a session when at least this share of
# the instruments trading at the time have a valid bar (and at least this many are trading).
CONSENSUS_SHARE = 2 / 3
CONSENSUS_MIN_INSTRUMENTS = 3
MISSING_SAMPLE = 10


@dataclass
class InstrumentReport:
    symbol: str
    provider_symbol: str
    status: str = "ok"  # ok | failed
    error: str | None = None
    fetched: int = 0
    accepted: int = 0
    rejected: int = 0
    inserted: int = 0
    revised: int = 0
    unchanged: int = 0
    # Rejected rows quarantined for the first time vs. already in quarantine from earlier runs.
    quarantine_new: int = 0
    quarantine_seen: int = 0
    # Open quarantined rows resolved because a valid bar for that session now exists.
    quarantine_superseded: int = 0
    # Stored bars the provider still sends unchanged but that fail a (new) rule: no longer
    # current, kept for the record, and the row is quarantined with the reason.
    retracted: int = 0
    # Stored current bars in the requested range that the provider no longer returned.
    missing_from_provider: int = 0
    reject_reasons: dict[str, int] = field(default_factory=dict)
    first_session: str | None = None
    latest_session: str | None = None
    missing_sessions: int | None = None
    missing_sample: list[str] = field(default_factory=list)
    missing_check_basis: str = ""
    stale: bool | None = None
    sessions_behind: int | None = None
    calendar_known: bool | None = None
    snapshot: str | None = None


@dataclass
class RunSummary:
    run_id: int | None
    status: str
    dry_run: bool
    start: str
    end: str
    instruments: list[InstrumentReport]
    # Dates where the official calendar and the consensus of instruments disagree.
    calendar_conflicts: list[dict] = field(default_factory=list)

    def totals(self) -> dict[str, int]:
        keys = ("fetched", "accepted", "rejected", "inserted", "revised", "unchanged",
                "quarantine_new", "quarantine_seen", "quarantine_superseded", "retracted")
        return {k: sum(getattr(r, k) for r in self.instruments) for k in keys}

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "dry_run": self.dry_run,
            "start": self.start,
            "end": self.end,
            "totals": self.totals(),
            "instruments": [asdict(r) for r in self.instruments],
            "calendar_conflicts": self.calendar_conflicts,
        }


def run_ingestion(
    session_factory: sessionmaker[Session] | None,
    *,
    provider: MarketDataProvider,
    instruments: list[UniverseInstrument],
    calendar: TradingCalendar,
    snapshots: SnapshotStore | None,
    start: date,
    end: date,
    dry_run: bool = False,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    retry_sleep: Callable[[float], None] | None = None,
) -> RunSummary:
    """Ingest daily bars. With ``dry_run`` nothing is written (no database, no snapshots)."""
    if not dry_run and (session_factory is None or snapshots is None):
        raise ValueError("A session factory and snapshot store are required unless dry_run")

    run_id = None if dry_run else _start_run(session_factory, provider, start, end, instruments,
                                             clock)
    reports: list[InstrumentReport] = []
    try:
        conflicts = _ingest_all(session_factory, provider, instruments, calendar, snapshots,
                                start, end, dry_run, clock, retry_sleep, run_id, reports)
    except BaseException:
        if not dry_run:
            interrupted = RunSummary(run_id, "failed", dry_run, start.isoformat(),
                                     end.isoformat(), reports)
            _finish_run(session_factory, run_id, interrupted, clock,
                        error="Run interrupted before completion")
        raise

    summary = RunSummary(run_id, _run_status(reports), dry_run, start.isoformat(),
                         end.isoformat(), reports, conflicts)
    if not dry_run:
        _finish_run(session_factory, run_id, summary, clock)
    return summary


def _ingest_all(session_factory, provider, instruments, calendar, snapshots, start, end,
                dry_run, clock, retry_sleep, run_id,
                reports: list[InstrumentReport]) -> list[dict]:
    """Fetch, validate and store each instrument, then run session checks against the
    consensus of all instruments. Returns calendar conflicts."""
    retry_kwargs = {} if retry_sleep is None else {"sleep": retry_sleep}
    checked: list[tuple[InstrumentReport, UniverseInstrument, set[date]]] = []

    for inst in instruments:
        report = InstrumentReport(symbol=inst.symbol, provider_symbol=inst.yahoo_symbol)
        reports.append(report)
        try:
            response = fetch_with_retries(provider, inst.yahoo_symbol, start, end, **retry_kwargs)
        except ProviderError as exc:
            report.status, report.error = "failed", str(exc)
            logger.warning("Fetch failed", extra={"symbol": inst.symbol, "error": str(exc)})
            continue

        report.fetched = len(response.bars)
        if snapshots is not None and not dry_run:
            record = snapshots.save(provider.name, INTERVAL, response, run_id)
            report.snapshot = record.path.as_posix()

        result = validate_bars(response.bars, calendar=calendar, now=clock())
        report.accepted, report.rejected = len(result.accepted), len(result.rejected)
        report.reject_reasons = result.reason_counts()
        fetched_dates = {b.session_date for b in result.accepted} | {
            b.session_date for b in result.rejected if b.session_date is not None
        }

        stored_dates: set[date] = set()
        if not dry_run:
            try:
                stored_dates = _store(session_factory, provider, inst, result, response, run_id,
                                      report, start, end, fetched_dates, clock)
            except Exception as exc:  # noqa: BLE001 - one instrument must not stop the run
                report.status = "failed"
                report.error = f"Database write failed ({type(exc).__name__})"
                logger.exception("Store failed", extra={"symbol": inst.symbol})
                continue

        present = stored_dates | {b.session_date for b in result.accepted}
        checked.append((report, inst, present))

    # Consensus over every instrument with bars in range, including ones not fetched this run.
    presence = {} if dry_run else _stored_presence(session_factory, provider.name, start, end)
    for _, inst, present in checked:
        presence[inst.symbol] = presence.get(inst.symbol, set()) | present
    consensus = consensus_sessions(presence, min_share=CONSENSUS_SHARE,
                                   min_instruments=CONSENSUS_MIN_INSTRUMENTS)
    for report, inst, present in checked:
        _session_checks(report, inst, present, consensus, calendar, start, end, clock)
    return _calendar_conflicts(consensus, calendar, start, end)


def _stored_presence(session_factory, source: str, start: date, end: date) -> dict[str, set[date]]:
    presence: dict[str, set[date]] = {}
    with session_factory() as session:
        rows = session.execute(
            select(Instrument.symbol, MarketBar.session_date)
            .join(MarketBar, MarketBar.instrument_id == Instrument.id)
            .where(MarketBar.is_current.is_(True), MarketBar.source == source,
                   MarketBar.interval == INTERVAL, MarketBar.session_date >= start,
                   MarketBar.session_date <= end)
        )
        for symbol, day in rows:
            presence.setdefault(symbol, set()).add(day)
    return presence


def _calendar_conflicts(consensus: Consensus, calendar: TradingCalendar, start: date,
                        end: date) -> list[dict]:
    """Official sessions on which most instruments have no valid bar: a holiday missing from the
    calendar, or a provider-wide gap. (Bars on an official holiday are quarantined as
    ``holiday_session`` instead, so they never count as traded here.)"""
    if not consensus.spans:
        return []
    last = min(end, max(last for _, last in consensus.spans))
    return [
        {
            "date": day.isoformat(),
            "calendar": "session",
            "instruments_with_bars": consensus.bar_counts.get(day, 0),
            "instruments_active": consensus.active_count(day),
        }
        for day in calendar.sessions(start, last)
        if consensus.is_checkable(day) and day not in consensus.sessions
    ]


def _store(
    session_factory, provider, inst, result: ValidationResult, response, run_id, report,
    start, end, fetched_dates, clock,
) -> set[date]:
    """Write accepted bars and quarantined rows for one instrument. Returns current bar dates."""
    now = clock()
    with session_factory() as session, session.begin():
        instrument = _upsert_instrument(session, inst, now)
        existing = current_bars(session, instrument.id, provider.name, start, end)
        for bar in result.accepted:
            outcome = write_bar(
                session,
                instrument_id=instrument.id,
                bar=bar,
                current=existing.get(bar.session_date),
                source=provider.name,
                price_adjustment=provider.price_adjustment,
                retrieved_at=response.retrieved_at,
                run_id=run_id,
                now=now,
            )
            setattr(report, outcome, getattr(report, outcome) + 1)
        for bad in result.rejected:
            if retract_if_same(existing.get(bad.session_date), bad, provider.price_adjustment):
                report.retracted += 1
            outcome = record_quarantine(
                session,
                instrument_id=instrument.id,
                provider_symbol=inst.yahoo_symbol,
                source=provider.name,
                bad=bad,
                retrieved_at=response.retrieved_at,
                snapshot_path=report.snapshot,
                run_id=run_id,
                now=now,
            )
            if outcome == "new":
                report.quarantine_new += 1
            else:
                report.quarantine_seen += 1
        stored = {d for d, bar in existing.items() if bar.is_current} | {
            b.session_date for b in result.accepted
        }
        report.quarantine_superseded = supersede_quarantine(
            session, instrument_id=instrument.id, source=provider.name, bar_dates=stored,
            run_id=run_id, now=now,
        )
        report.missing_from_provider = len(set(existing) - fetched_dates)
        return stored


def _session_checks(report, inst, present, consensus: Consensus, calendar, start, end,
                    clock) -> None:
    if not present:
        report.stale, report.calendar_known = True, calendar.is_covered(end.year)
        return
    first, last = min(present), max(present)
    report.first_session, report.latest_session = first.isoformat(), last.isoformat()

    window_start = max(start, inst.active_from or first, first)
    window_end = min(end, last)
    expected: set[date] = set(calendar.sessions(window_start, window_end))
    uncovered = calendar.uncovered_years(window_start, window_end)
    bases = []
    if len(uncovered) < (window_end.year - window_start.year + 1):
        bases.append("official calendar")
    if uncovered:
        consensus_days = {d for d in consensus.sessions
                          if window_start <= d <= window_end and d.year in uncovered}
        if consensus_days:
            expected |= consensus_days
            bases.append(f"consensus of instruments for {_years(uncovered)}")
        else:
            bases.append(f"not checked for {_years(uncovered)} (no calendar or consensus)")
    missing = find_missing_sessions(present, expected)
    report.missing_sessions = len(missing)
    report.missing_sample = [d.isoformat() for d in missing[:MISSING_SAMPLE]]
    report.missing_check_basis = "; ".join(bases)

    fresh = check_freshness(last, calendar=calendar, now=clock())
    report.stale, report.sessions_behind = fresh.is_stale, fresh.sessions_behind
    report.calendar_known = fresh.calendar_known


def _years(years: list[int]) -> str:
    return str(years[0]) if len(years) == 1 else f"{years[0]}-{years[-1]}"


def _upsert_instrument(session: Session, inst: UniverseInstrument, now: datetime) -> Instrument:
    row = session.scalar(
        select(Instrument).where(Instrument.symbol == inst.symbol,
                                 Instrument.exchange == inst.exchange)
    )
    values = {
        "instrument_type": inst.instrument_type,
        "name": inst.name,
        "sector": inst.sector,
        "isin": inst.isin,
        "active_from": inst.active_from,
    }
    if row is None:
        row = Instrument(symbol=inst.symbol, exchange=inst.exchange, created_at=now,
                         updated_at=now, **values)
        session.add(row)
        session.flush()
        return row
    changed = {k: v for k, v in values.items() if getattr(row, k) != v}
    if changed:
        for key, value in changed.items():
            setattr(row, key, value)
        row.updated_at = now
    return row


def _start_run(session_factory, provider, start, end, instruments, clock) -> int:
    with session_factory() as session, session.begin():
        run = IngestionRun(
            pipeline=PIPELINE,
            source=provider.name,
            status="running",
            started_at=clock(),
            parameters={
                "start": start.isoformat(),
                "end": end.isoformat(),
                "interval": INTERVAL,
                "symbols": [i.symbol for i in instruments],
            },
        )
        session.add(run)
        session.flush()
        return run.id


def _finish_run(session_factory, run_id, summary: RunSummary, clock,
                error: str | None = None) -> None:
    with session_factory() as session, session.begin():
        run = session.get(IngestionRun, run_id)
        run.status = summary.status
        run.finished_at = clock()
        run.summary = summary.to_dict()
        failed = [r.symbol for r in summary.instruments if r.status == "failed"]
        if error is None and failed:
            error = f"Failed instruments: {', '.join(failed)}"
        run.error = error


def _run_status(reports: list[InstrumentReport]) -> str:
    failed = sum(r.status == "failed" for r in reports)
    if reports and failed == len(reports):
        return "failed"
    return "partial" if failed else "succeeded"
